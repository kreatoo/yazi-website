# Spec-driven development

The yazi-store service stores specs in its own SQLite database, `store.db`.
SQLite is authoritative. Specs are not Markdown files, and Python never opens
the database. The daemon keeps the conversation side - sessions, transcript,
notifications and the task execution journal - in `agent.db`, and talks to the
store over a unix socket by default or HTTPS when a team shares a central one.
[The yazi-store](yazi-store.md) covers running it, keys, project members,
offline behaviour, matching projects across machines and pushing a project.

A spec has an objective, requirements, tasks, evidence, a lifecycle status, and a
monotonically increasing revision. Every successful edit writes an append-only
revision event in the same transaction. Existing-record mutations require
`expected_revision`. On a conflict, reload the spec and review the changes; do
not blindly retry an old edit.

There are two parties and the daemon keeps them apart:

- **The agent** proposes: requirements, tasks, evidence, status moves up to
  `review`. It uses the Python `spec` facade (the kernel host methods `spec.*`).
- **The user** decides: approves or rejects requirements, approves the spec,
  accepts completion, releases, blocks, cancels or reopens a task, supersedes or
  cancels a spec, attaches. The user acts through the daemon methods below, from the web UI and
  the terminal UI. They are not in the kernel host dispatch and not reachable
  from a plugin. The Projects page ([docs/projects.md](projects.md)) is where
  both clients show them.

## What the user sees

The daemon serves a *view model*, so a client never derives lifecycle rules or
revision numbers itself. Both clients call the same methods and show the same
wording. (The web and terminal screens are described in `docs/web-ui.md` and the
TUI doc.)

| Method | What it answers |
| --- | --- |
| `specs.list` | Every spec (one project, or all) with progress counts, `needs_user`, the last-seen revision and which sessions are attached. Specs that need the user come first. |
| `spec.view` | One spec in full, the items the **agent** changed since the user last looked (`changed`), and the actions that are legal right now (`actions`, `requirement_actions`, `task_actions`). `edit` in `actions` means requirements and tasks may be written; a completed, cancelled or superseded spec has no `edit`, and neither client draws an add or edit control for it. It never marks anything seen. |
| `spec.revisions` | The revision log, newest first, each row worded by the daemon ("The agent edited requirement R5"). |
| `spec.diff` | Two revisions compared item by item and field by field (`before`/`after`). The revision rows in the reply are capped at 200 (the newest; `revisions_truncated` says so) and read with a SQL `LIMIT`; `evidence_added` holds at most 100 records with summaries cut at 300 bytes (`evidence_added_truncated`). The item diff is never cut. |
| `spec.seen` | The user looked at revision N. |
| `spec.review.apply` | The one write: a verb plus the revision the user was shown. |
| `projects.list` | Every project - one per (endpoint, folder) - with its spec and task counts and last activity, plus an `all` row. |
| `project.board` | One project's task board (or every project's): columns, cards, owners, filters by spec and owner. |
| `project.task` | One task's detail: description, dependencies, files, validation, evidence, owner session, the moves the user may make, and `actions` (`edit` while the spec is open). |

`specs.list` is plural because the agent's host methods already own `spec.list`
and `spec.get`.

**What "needs you" means.** A spec needs the user when its status is `review`
(approve requirements and the spec) or `verifying` (accept completion). A draft
is the agent still writing. `store.SpecNeedsUser` is the only definition.

**What "changed since you looked" means.** The daemon stores one last-seen
revision per spec, shared by every client (the web and the terminal agree).
`spec.seen` only moves it forward and tells the clients only when it did. Viewing in one client does not clear the
marks by itself: a client calls `spec.seen` when the user is really looking
(the pane is open, the banner dismissed), and every client is told through the
`spec.changed` event. Marks come only from the agent's revisions: your own
approvals, and attach or detach, never mark. A spec you have never opened has no
marks.

### Acting: `spec.review.apply`

The request carries `revision_seen`, the revision the client displayed, so the
user never types a revision. Verbs:

| Verb | Needs | Effect |
| --- | --- | --- |
| `approve_requirement` | `key` | requirement `approved` (a rejected one too: the user may change their mind) |
| `reject_requirement` | `key`, `comment?` | requirement `rejected` with the comment; the spec stays in `review` |
| `approve_requirements` | `keys[]` | approve all of them or none, as one revision |
| `approve_spec` | | `review` -> `approved` (every requirement must be approved) |
| `send_back` | | `draft` -> `review` (opens the review), `approved`/`planned` -> `review` (withdraws the approval) |
| `approve_completion` | | `verifying` -> `completed` |
| `release_task` | `task_key`, `generation_seen` | free a stuck claim |
| `block_task` | `task_key`, `generation_seen` | pending/claimed -> blocked, owner kept |
| `unblock_task` | `task_key`, `generation_seen` | blocked -> the status before blocking (pending if unknown) |
| `cancel_task` | `task_key`, `generation_seen` | any but completed/cancelled -> cancelled |
| `reopen_task` | `task_key`, `generation_seen` | cancelled -> pending, owner cleared |
| `supersede` | `by` | -> `superseded`, naming the replacement spec |
| `cancel` | | any status that is not `completed`, `cancelled` or `superseded` -> `cancelled`, for good |
| `attach` / `detach` | `session_id`, `mode?` | attach or detach a session; a mode chosen here is the user's |

**Stale views are refused, but only when it matters.** If something the verb
depends on changed after `revision_seen`, the daemon applies nothing and answers
with an error `spec_conflict` whose data is
`{current_revision, changed: [{kind, key}]}`. For a requirement verb that means
an edit, approval or rejection of one of *those* requirements; for a spec-level
verb it means any requirement, task, title, objective or status change.
Evidence and claims by the agent while you read do not refuse "approve R5" or
"approve spec". The one exception is `approve_completion`: accepting completion
is judging the evidence, so evidence added after the revision you saw refuses it
and the conflict names the new evidence. The
check and the write are one compare-and-set on the revision, so an edit landing
in between is re-checked rather than missed. The conflict survives
`command.execute` (the receipt keeps the error code and data, and a replay
returns the same).

The refusal's `message` is the one sentence both clients show, word for word:
"The spec changed while you were reading: R3 was edited. Nothing was approved."
(verbs that approve end "Nothing was approved.", the others "Nothing was
changed."; evidence alone reads "The agent added evidence while you were
reading."; more than five items are cut with "and N more"). Automation gets the
same error from `yazi --mode rpc`: the numeric code stays `-32000`, and the
daemon's stable code and data arrive in `error.data`, for example
`{"code":"spec_conflict","current_revision":5,"changed":[{"kind":"requirement","key":"R3"}]}`.

### Reject, with a comment

`reject_requirement` sets the requirement to `rejected` and stores the comment.
The agent is told at once (see "What the agent is told when you act"): the notice
quotes the comment and says to revise or replace the requirement. Its spec
context lists the requirement with `rejected_by_user` and `user_comment` and
says the same. Putting the requirement again with a change
(`spec.requirement.put`) returns it to `proposed` and clears the comment;
putting it again unchanged is refused, so the agent cannot clear a rejection
without answering it. The spec cannot be approved while any requirement is
rejected. Rejecting is for a spec in `draft` or `review`: approved work is sent
back with `send_back` first. The old status `satisfied` is gone as
a concept (nothing ever wrote it); a legacy row counts as approved.

### Approval-required means it

Nobody can claim a task of a spec in `approval-required` mode until the spec is
`approved` (or later). `spec.task.claim` is refused with "spec is `review`:
approval-required applies to this spec, so tasks cannot be claimed until the
user approves the spec", and the agent's spec context says the same before it
tries. The gate covers the session attached in that mode and, when the *user*
chose the mode (`attach` through `spec.review.apply` or `spec.user`), every
other session too, so a subagent cannot claim around it. A mode the agent chose
for itself gates only that agent. Advisory mode is unchanged.

Every attachment the *user* makes (the `attach` verb of `spec.review.apply`, or
`spec.user`) is locked, in either mode: the agent cannot change its mode,
re-attach elsewhere or detach (otherwise the mode would be a request the agent
could waive). An attachment the agent made itself, including the advisory one a
claim records, stays the agent's to change. The lock ends when the spec is
completed, cancelled or superseded, so a session is never stuck on a finished
spec.

### Push and notification

Every committed spec change, from any path (agent host, `spec.user`, review,
task claims), is broadcast to every client as `spec.changed`:
`{spec_id, project_path, title, revision, status, needs_user, reason
(created|mutated|seen), by (agent|user|system), kind, seen_revision,
attached_sessions}`. Clients refetch on it; badges use `needs_user` directly.
Events can arrive out of order when two changes commit at once: ignore an event
whose `revision` is lower than the one you already hold (a `reason:"seen"` event
carries `seen_revision` and is announced only when that value moved forward).

A notification category `spec_review` ("Spec waiting for your review") fires
when the **agent** moves a spec into `review`, or edits a requirement of a spec
already in `review`. It goes through the notification router like any other
category and is **off by default except for a
[phone](notifications.md#phone)**; turn it on per output in the
notification settings (both clients show it, the daemon sends the catalog). Your
own actions never notify you. It is raised once per revision, bursts inside two
minutes after the first are coalesced (entering review always notifies), and it
is capped at 12 an hour per session tree.

### What the agent is told when you act

Your actions on a spec reach the agent as a harness notice, so it does not wait
until its next turn to find out that the spec moved. These notify: the approval
that leaves every requirement approved, rejecting a requirement, approving the
spec, sending it back to review, approving completion, releasing a task,
superseding, cancelling, attaching, detaching, and changing an evidence item's
search state (`set_evidence_state`). The first line of the notice names the action; the rest
is factual, in the spec's title and revision:

```text
[all requirements approved]
Notifications (rev 12): R4 approved, so every requirement is approved.
```

**Approving one requirement of several notifies nobody.** The agent cannot act
on a partial approval, so one notice per click only cost a wake-up and an
answer each. It hears once, when your approval completes the set; a rejection
still reaches it at once, because that is something it must act on. Each
approval still shows in the spec context on its next turn
(`specAllRequirementsApproved` in `internal/app/spec_notice.go`;
`TestOnlyTheApprovalThatCompletesTheSetNotifies` in
`internal/app/spec_notice_test.go`).

```text
[spec approved]
Notifications (rev 27). You can claim tasks now.
```

```text
[requirement rejected]
Notifications (rev 30): R5 rejected by the user: no retry on timeout. Revise or replace it.
```

A rejection quotes your comment, sanitised and cut at 300 characters. The other
tags are `[spec sent back to review]`,
`[completion approved]`, `[task released]`, `[spec superseded]`, `[spec cancelled]`,
`[spec attached]`, `[spec detached]` and `[evidence updated]`.

**One notice per burst.** Your actions on the same spec that follow each other
within two seconds are held and sent together once you stop, so rejecting two
requirements is one wake-up and one answer:

```text
[spec updated by the user]
Notifications (rev 29): R1 rejected by the user: too vague, R2 rejected by the user: out of scope.
```

It lists at most six actions, counting the rest as "and N more", and the whole
body is bounded at 1200 characters.

**Where it goes.** To every session attached to the spec and to the session that
created it, once each; an `attach` or `detach` also reaches the session it
names, which a detach has already removed from that list. It is queued as a
follow-up on that session, the channel a subagent completion notice uses: a busy
session reads it when its turn ends, an idle one wakes for it. In the transcript
it is a harness notice, not a message from you: one collapsible line labelled
with the action (`spec approved: Notifications (rev 27). You can claim tasks now.`)
that expands to the text the model received.

**The limits.** Only your actions notify. An agent edit, an automatic status
change and `spec.seen` notify nobody, and the agent has no way to produce one,
because the trigger is the store's classification of the committed revision as
the user's (`specUserAction`, `internal/app/spec_notice.go`). A plugin can only
do it by holding the install-time `unsafe` grant, which
[the plugin platform](plugin-platform-plan.md) documents as your own full
authority: such a plugin can approve a spec outright, so this is that act and not
a forgery of one. A session whose runtime is not running has no queue to receive
it and learns of the change from its spec context on its next turn. This is the mirror of the
`spec_review` notification above: that one tells you a spec waits, this one
tells the agent that you acted.

<!-- BEGIN web client -->
## The web client

The browser is a client of the methods above, with the same wording as the
terminal panel. What you see and do is described in
[The web UI](web-ui.md) and [Projects](projects.md); this section is the
contract between the page and the daemon.

- **The bridge.** The page cannot call the daemon directly. `internal/remoteui`
  forwards exactly `specs.list`, `spec.view`, `spec.revisions`, `spec.diff`,
  `spec.seen`, `spec.review.apply` and the Projects reads (`projects.list`,
  `project.board`, `project.task`), each through its own handler that rebuilds
  the request from named, validated fields and refuses any other key. `spec.user`,
  `command.execute` and the agent's `spec.*` host methods are not reachable from
  the page. Proof: `TestSpecMethodsAreInTheDispatchTableAndNothingElse`,
  `TestSpecSeatsRefuseUnknownParams`, `TestSpecApplyBoundsParamsAndCharacters`
  (`internal/remoteui/api_specs_test.go`).
- **Which session.** A call may name the open conversation (`session_id`, which must
  be a valid id; an empty one is refused, never read as "none"). Then the daemon
  checks the spec belongs to that conversation's project, and the bridge asks first,
  so an out-of-project spec is refused before anything is written. The Projects
  page has no conversation, so it calls without one: the paired browser is the user,
  the same trust as deleting a session. `attach` and `detach` always need a session.
  Proof: `TestSpecReviewApplyWithASessionChecksTheProjectFirst`,
  `TestSpecSeatsRefuseEmptyOrInvalidSessionIDs`.
- **The write runs under a receipt.** `spec.review.apply` goes through
  `command.execute` as client `web:<device>` (the device the bridge authenticated,
  never something the page names) with the page's per-click `request_id` as the
  command id. A click re-sent after a lost reply is the same command and gets the
  stored answer; a new click is a new command. A failed receipt keeps the daemon's
  error code, and the one structured error the page sees is the `spec_conflict`
  data, rebuilt field by field. Proof: `TestSpecReviewApplyRunsAsAReceiptWithNamedFields`,
  `TestSpecConflictKeepsCodeAndChangedKeys`, `TestSpecReceiptFailuresStayNarrow`;
  in the page `web/tests/specs_store.test.ts` ("a retry after a lost reply is the
  same command").
- **Each verb takes its own fields.** `approve_*` cannot carry a mode or a
  comment, `attach` cannot carry a key, a comment is at most 2000 bytes of text
  without control characters. Proof: `TestSpecReviewApplyVerbsTakeOnlyTheirFields`.
- **The page shows what the daemon allows.** Buttons come from `spec.view`'s
  `actions`, `requirement_actions` and `task_actions` and are never derived in the
  page. The click carries the revision the pane displayed. Proof:
  `web/tests/specs_store.test.ts` ("an approve carries the revision the pane
  displays", "a stale click is a conflict"), `web/tests/ui_spec_pane.test.ts`.
- **Seen.** `spec.view` never marks anything seen. The pane reports it is on screen
  and the page calls `spec.seen` after a short moment, never from a background
  tab, with the revision on screen then. Marks already showing stay until the pane
  closes or you dismiss the banner. Proof: `web/tests/specs_store.test.ts` ("seen
  is sent only once the pane reports it is on screen", "a seen is not starved by
  refetches").
- **Push.** The daemon's `spec.changed` reaches every open page as `spec_changed`
  (rebuilt, bounded, control and bidi characters removed). It updates the badge at
  once and makes the page reread; an older revision than the one held is ignored
  (out-of-order delivery). If the bridge had to drop one (a full queue, a lost
  subscription) it sends a single `{"resync": true}` and the page rereads
  everything, as it does when the tab returns to the foreground or the connection
  comes back. Proof: `TestSpecChangedIsRelayedToEverySocket`,
  `TestSpecChangedDroppedOnAFullQueueOwesAResync`, `TestSpecChangedCleansBidiOverrides`;
  `web/tests/specs_store.test.ts` ("a spec_changed older than the revision already
  held is ignored", "a resync push ... rereads").
- **Spec text is data.** Titles, objectives, requirements, comments, evidence and
  history are shown as plain text with control and bidi characters removed. There
  is no HTML or markdown rendering for them. Proof: `web/tests/ui_spec_pane.test.ts`
  (hostile-title and no-raw-HTML tests).
- **Not in the web client:** a control for `supersede` (use the terminal).
- **Cancel** asks first: `web/tests/spec_cancel_browser.test.ts`.
<!-- END web client -->

## Cancelling a spec

When you no longer want a spec, cancel it. It works from any state that is not
finished yet, also after you approved it and while the agent works on it.

- **Web** (desktop and phone): open the spec, then the ⋯ menu, **Cancel spec**,
  and answer **Cancel spec** to the question (**Keep** leaves it as it is).
- **Terminal:** press `C` in the spec panel, or type `/spec cancel` (with an id
  prefix for another spec). Enter cancels, Esc keeps.

The answer is about the spec as it was when you were asked: if the agent changed
it meanwhile, nothing is cancelled and you are shown what changed. A shared spec
store must be updated along with yazi; an older one refuses with
`unknown review verb "cancel"`.

It cannot be reopened. The spec no longer waits for you, the header button moves
on by the rule below, and the agent reads `[spec cancelled]` in its chat. Task
claims stay as they were, as when a spec is superseded: nothing more can be
claimed or completed on it. Only you can do this: the agent may cancel only a
proposal you never approved.

## Which spec opens

A conversation can have several specs. The checklist button in the web's header (with its dot and
tooltip), **Open spec** in the ⋯ menu and the palette, and `/spec` in both clients open the latest one:

1. the conversation's newest spec that waits for you (in review, or finished and to be accepted);
2. else its newest live spec;
3. else its newest finished, replaced or cancelled spec;
4. without a spec of its own, the project's live one that waits for you, else the one changed last.

Newest means created last. When the agent adds a line to an older spec, the button stays on the newer one.

A spec is the conversation's own when it was written there or is attached to it. Opening one does not
change what the agent works with: that is the attached spec, and only attach and detach move it.

`focusSpec` in `web/src/lib/spec.ts` and `internal/tui2/app/commands_spec_focus.go` hold the rule, and one
table of cases tests both (`internal/tui2/app/testdata/spec-focus-cases.json`).

<!-- BEGIN terminal client (TUI) -->
## The terminal panel and the `/spec` shortcuts

`/spec`, or the key shown in the chip above the prompt (`● spec: review needed · Alt+s`), opens the spec panel on
the conversation's latest spec, the same one the web's button opens (see
[Which spec opens](#which-spec-opens)), with the tabs Requirements, Tasks, Evidence and History.
`/spec list` shows the project's specs, the ones that need you first. `a` approves the requirement under the cursor, `x` rejects it with a comment,
`A` approves every waiting one after listing their keys, `S` approves the spec or accepts completion,
`d` shows the diff, `r` releases a claim after naming its owner. The panel sends every review through
`spec.review.apply` with the revision it displayed, enables a key only when the view's own action lists
name it, and keeps your place and shows the daemon's message when a click was refused as stale. Keys,
the chip, narrow terminals and the limits are in [tui-specs.md](tui-specs.md).

The old verbs are shortcuts over the same call. They no longer need a revision or, usually, an id: the
client reads the spec (the id or id prefix you typed, else the conversation's own that `/spec` opens, else
the only one that needs you; `attach` and `detach` without an id mean the attached one) and sends the revision the daemon last recorded as seen for it, so a shortcut only approves what you
have looked at; a spec you never opened is refused ("Open the spec first"). A revision you do type is sent
as the one you saw. `spec.user`
still serves scripts and `/spec create`.

```text
/spec                                  # open the panel
/spec list
/spec show <id>
/spec create "Safe export" "Export a project without exposing credentials"
/spec attach [id] [advisory|approval-required]
/spec detach [id]
/spec review [id]                      # send an approved spec back to review
/spec cancel [id]                      # cancel a spec for good (asks first)
/spec approve requirement [id] <requirement-key>
/spec approve all [id]
/spec reject [id] <requirement-key> [comment]
/spec approve spec [id]
/spec approve completion [id]
/spec release [id] <task-key>
```

The pre-panel forms with explicit revisions (`/spec approve requirement <id> <revision> <key>`,
`/spec release <id> <revision> <key> <generation>`) are still accepted.
<!-- END terminal client (TUI) -->

Quote titles or objectives containing spaces. `spec.user` also carries
`supersede` (with `superseded_by`) and `set_evidence_state` (`evidence_id`,
`search_status`, `superseded_by_evidence`, `applicability`), which tags evidence
as active, stale or retracted and scopes it to a workspace: it decides what an
agent's evidence search can see, so it is user-only.

Approval is not available through the Python `spec` facade or the kernel host
API. This is a local daemon trust boundary, not protection against arbitrary
code running with the daemon user's OS credentials.

## Lifecycle statuses

| Status | Reached by | Meaning |
| --- | --- | --- |
| `draft` | `spec.create` | The agent's proposal; nothing is approved. |
| `review` | agent or user | Ready for the user to look at. |
| `approved` | user only | The user accepted this objective, requirement list and task list. |
| `planned`, `implementing`, `verifying`, `blocked` | agent | Work in progress. |
| `completed` | user only | The user accepted completion. |
| `cancelled` | agent from `draft`/`review`, user from any non-terminal state | Terminal. |
| `superseded` | user only, from `approved` and later, with a replacement spec id | Terminal; `superseded_by` names the live spec. |

An agent may cancel its own proposal (`draft` or `review`), but cancelling or
superseding a spec the user approved requires the user: both statuses are
terminal, so an agent could otherwise destroy approved work irreversibly.

Withdrawing an approval is the user's decision, so the agent cannot take a spec
out of `approved` at all: `spec.transition` to `review` from `approved` is
refused, and so is every agent edit of an approved spec - the title and objective
(`spec.update`), requirements (`spec.requirement.put`) and tasks
(`spec.task.put`). `send_back` (or `spec.user` `review`) sends an approved spec
back, and once it is in `review` the agent may edit it again; that edit keeps it
in `review`, because a changed list is not the list the user approved. The
refusal to cancel a spec the user approved reads the append-only revision log
rather than the current status, so an approved spec that is back in `review`
still needs the user to cancel it. Evidence cannot be added to a terminal spec,
and a cancelled task can be re-opened by putting it again as `pending`.

## The revision log and diffs

The log (`spec_revisions`) used to be write-only. It is now read by
`spec.revisions` and `spec.diff`. Each row also keeps a snapshot of the spec as
it stood at that revision, which is what lets `spec.diff` say what a requirement
said before. Revisions written before this feature have no snapshot: a diff that
starts there answers `precise: false`, listing the touched items without their
fields, and the next change to such a spec records the snapshot it starts from.

## Agent workflow

The persistent Python kernel provides `spec`. It supports listing, reading,
creating, editing, agent-safe transitions, proposed requirements, task claims,
evidence, and session attachment. See the Python runtime README for examples.
A requirement the user rejected carries `review_comment`.

`spec.create` attaches the new spec to the calling session in `advisory` mode, in
the creating transaction, as the agent's own attachment: one revision, not two,
and the agent can change the mode or detach it while the user can still replace
it (`internal/app/spec_host.go` `createdSpec`, `internal/store/specs.go`
`CreateSpec`). If the session already has a spec attached, the new one is created
but not attached, on purpose: a create never moves the session off the spec it works
with, whether you or an earlier create attached it. The result says so: `attached:
false` and a `note` telling the agent to detach first. You still find the new one: it is
the conversation's latest, so the button and `/spec` open it.

Claims include a generation. Completion and release require both the current
spec revision and the claim generation. Releasing and reclaiming work advances
the generation, so an earlier worker cannot finish the reassigned claim.
The user can release a stopped worker's claim (`release_task`, or
`/spec release`); another agent can then claim the pending task with a new
generation. Evidence records can reference a task, transcript entry, and commit.

An attached spec adds bounded current context to model requests. The context
contains stable IDs and the revision, plus current requirements and tasks,
rejected requirements with the user's comment, and, in approval-required mode
before approval, the instruction not to claim. Compaction and resume reload
current database authority rather than treating old transcript text or a Python
snapshot as the current spec. Use `spec.get` when the bounded context omits
details.

A plugin that holds the `unsafe` grant reaches these methods the same way it
reaches `spec.user` (the plugin host's user-only case); without that grant none
of them is reachable from a plugin, the kernel, or `command.execute`. Be clear
about what that grant buys: an `unsafe` plugin can approve, reject, supersede
and detach on the user's behalf, and can advance `spec.seen` so the user's marks
clear. `approval-required` therefore constrains the agent's tool surface, not
code the agent gets loaded with the full-access grant; the grant is host-only
(a plugin cannot install or grant it) and must stay that way. The generated
Python SDK lists these methods but says in each docstring that they are
user-only. A plugin's own `command.execute` ids live under `plugin:<id>:` so
they can never collide with a browser's.

## Scope

This feature does not make Markdown authoritative. Markdown import/export is
not included. Attachment modes: `advisory` is workflow intent and blocks
nothing; `approval-required` blocks task claims until approval but does not
automatically prevent every shell or file operation. Existing sessions and data
are preserved by an additive migration (`033_spec_review.sql`).

## What proves each claim

| Claim | Test |
| --- | --- |
| The revision log is readable, with actor and changed items per kind | `TestListSpecRevisionsKindsActorsAndPaging`, `TestSpecRevisionActorAndClassifyRevision` (`internal/store/spec_log_test.go`) |
| A diff names before and after per field; a pre-log revision is `precise: false` and the next change backfills it | `TestDiffSpecPreciseFieldChanges`, `TestDiffSpecLegacyRevisionIsImpreciseAndBackfilled` |
| The diff's revision rows are capped | `TestDiffSpecCapsRevisionRows` (`spec_fixes_test.go`) |
| Last-seen is monotonic, shared, and announced only on an advance | `TestMarkSpecSeenIsMonotonicAndBackfills`, `TestMarkSpecSeenOnlyAnnouncesAnAdvance`, `TestSpecSeenExplicitMonotonicAndSharedAcrossClients` (`internal/app/spec_view_test.go`) |
| Marks come only from agent revisions after the seen one | `TestSpecViewChangedMarksAreAgentRevisionsAfterSeen`, `TestSpecViewUsersOwnActionMakesNoMarks`, `TestSpecViewDoesNotMarkSeen` |
| What is legal now is decided by the daemon | `TestSpecViewActionsPerState`, `TestSpecViewActionsAreAllApplicable`, `TestSpecReviewApplyVerbsOnlyFromTheirLegalStates` |
| Reject keeps the comment, only while reviewable; the agent sees it | `TestSpecUserRejectRequirement`, `TestSpecUserRejectRequirementOnlyWhileReviewable` (`spec_review_test.go`), `TestSpecReviewApplyRequirementVerbs`, `TestRePuttingARejectedRequirementUnchangedIsRefused` |
| Multi-approve is all or nothing, one revision | `TestSpecUserApproveRequirementsIsAtomic`, `TestSpecReviewApplyApproveRequirementsIsAtomic` |
| A stale click is refused with `spec_conflict` and what changed; unrelated moves do not refuse | `TestSpecReviewApplyStaleRevisionConflict`, `TestSpecReviewApplyIrrelevantRevisionMovesDoNotRefuse`, `TestSpecReviewApplySpecLevelVerbRefusedOnContentChange`, `TestSpecReviewApplyConcurrentAgentEditIsRechecked` |
| An incomplete log refuses | `TestReviewApplyRefusesWhenTheLogDoesNotCoverTheGap` (`internal/app/spec_fixes_test.go`) |
| The conflict survives `command.execute` and its replay | `TestCommandExecuteSpecConflictKeepsCodeAndDataInTheReceipt`, `TestEncodeCommandFailureShapes` |
| A plugin cannot reach the new methods or burn a browser's command id | `TestSpecReviewMethodsAreUserOnly`, `TestCommandExecuteRefusesSpecReviewMethodsForPlugins`, `TestCommandExecuteNamespacesAPluginsClientID` |
| Approval-required blocks claims for every session on the spec; the user's lock holds and ends with the spec | `TestSpecApprovalRequiredBlocksClaimsUntilApproved`, `TestApprovalRequiredGatesEverySessionOnTheSpec`, `TestSpecUserSetAttachmentLock`, `TestUserSetLockEndsWithTheSpec` |
| An edit that flips status is in the log | `TestImplicitStatusFlipIsRecordedInTheLog` |
| `spec.changed` follows every mutation, in the right shape | `TestSpecChangedPublishedAfterEveryMutation`, `TestSpecChangedNotPublishedForRefusedWrites`, `TestSpecChangedAttachedSessionsArePerSpec` |
| The notification is off by default outside the phone, agent-caused only, once per revision, coalesced | `TestSpecNotifyCategoryIsOffByDefaultOutsideThePhone`, `TestSpecNotifyFiresWhenTheAgentMovesASpecToReview`, `TestSpecNotifyNeverForTheUsersOwnActionsOrDrafts`, `TestSpecNotifyCoalescesBurstsAndEnteringReviewBypassesCooldown`, `TestSpecNotifyOncePerRevision` |
| Your actions reach the agent as one harness notice, and nothing else does | `TestUserApprovalReachesTheAttachedAndCreatingSessions`, `TestCreatorHearsTheActionAfterItWasDetached`, `TestAgentEditsAndSeenSendNoNotice`, `TestUserActionsInOneBurstCoalesceIntoOneNotice`, `TestRejectNoticeCarriesTheSanitisedComment`, `TestSpecUserNoticeWording` (`internal/app/spec_notice_test.go`) |
| `spec.create` attaches to the creating session, or says why it did not | `TestCreateAttachesTheSpecToTheCreatingSession`, `TestCreateWhileAttachedLeavesTheAttachment` (`internal/app/spec_notice_test.go`), `TestCreateSpecAttachesToTheCreatingSession` (`internal/store/spec_create_attach_test.go`) |
| The user's attach and detach are user revisions, not system events | `TestUserAttachAndDetachAreUserRevisions` (`internal/store/spec_create_attach_test.go`) |
| The web `/spec` is a page, never daemon text | `TestSpecCommandIsAWebPage` (`internal/commands`), `TestCommandRunRefusesSpec` |
| Completion approval refuses evidence the user never saw | `TestSpecReviewApplyApproveCompletionRefusesUnseenEvidence` |
| `spec.view` says when the log cannot account for a change; stale views are bounded | `TestSpecViewChangedIncomplete`, `TestSpecRevisionsBetweenCappedAndGuardBound` |
| Key charset on new keys only | `TestNewRequirementAndTaskKeysAreValidated` |
| `spec.diff` bounds rows and evidence | `TestDiffSpecReadsOnlyTheNewestRows`, `TestDiffSpecBoundsEvidence` |
| The conflict message is one verb-aware sentence | `TestSpecConflictMessageIsOneVerbAwareSentence` |
| `yazi --mode rpc` keeps the daemon's error code and data | `TestRPCErrorKeepsTheDaemonsCodeAndData` (`cmd/yazi-runtime/automation_error_test.go`) |
| A rejected requirement can be rejected again; `spec.view` has no `changed_by` | `TestSpecViewActionsPerState`, `TestSpecReviewApplyRequirementVerbs`, `TestSpecViewChangedMarksAreAgentRevisionsAfterSeen` |
| Refusals name the real obstacle | `TestVerbRefusalNamesTheRealObstacle` |
| Only the user's own attachments are locked, advisory ones included | `TestAgentsOwnAttachmentStaysTheAgents`, `TestSpecUserSetAttachmentLock` |
| Infrastructure failures are not "bad request" | `TestSpecStoreErrorKeepsInfrastructureFailuresInternal`, `TestIsDriverErrorRecognisesTheRealDriver` |
