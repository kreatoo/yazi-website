# Projects

Projects is the page that replaced the Specs page in both clients: one project
per folder per machine, each with a **Specs** tab (the spec list and detail,
scoped to the project) and a **Board** tab (a Kanban view of the spec tasks).
The approved design is the mockup in `.yazi/curios/projects/index.html`; the
frozen daemon interface is `.yazi/projects/CONTRACT.md`.

The daemon surface is three user-only methods - `projects.list`,
`project.board`, `project.task` - declared in `internal/app/projects.go`, plus
the four task-move verbs on `spec.review.apply` (`internal/app/spec_review.go`).
They are user-only in the generated plugin API (`scripts/generate-plugin-api.py`
`USER_EXACT`; `internal/pluginapi/surface.go` says `exposure: user-only`), so a
plugin cannot read every project of the machine or move a task.

## A project is a machine and a folder

A project is the pair `(endpoint, path)`. `endpoint` is `local` or an endpoint
name, `path` is the spec's project folder, and `project_id` is
`endpoint + ":" + path` (opaque to clients: `store.ProjectID` /
`store.SplitProjectID`). The endpoint is stored on the spec when it is created,
from the creating session's execution endpoint (`specs.endpoint`,
`internal/store/migrations/036_spec_projects.sql`; `sessionExecutionEndpoint`
in `internal/store/specs.go`), and existing rows were backfilled from their
creating session's stored preferences (`local` when unknown).

The same folder on this computer and on an endpoint are therefore **two
projects**, and the endpoint project shows the folder it really works in
(`display_path`: the creating session's remote folder when known, else the
path). Proof: `TestListProjectsGroupsByEndpointAndPath`
(`internal/store/projects_test.go`), `TestProjectsListSplitsEndpoints` and
`TestProjectBoardIsPerEndpoint` (`internal/app/projects_test.go`).

The pair is indexed (`specs_endpoint_project_idx`). A board for one project is
bounded by that pair: its specs, tasks and evidence queries each filter on
`(endpoint, project_path)`, and its header lookup reads the same pair. The home
is the exception: it answers every project at once, so its two aggregates (specs
by status, tasks by status) read the whole `specs` and `spec_tasks` tables once
each - that is the price of the home's rows, not a per-project scan. The home's
remote-folder lookup splits its endpoint range around `local` so SQLite's
multi-index OR uses the endpoint index instead of scanning every spec
(`TestProjectsRemoteCWDUsesTheEndpointIndex`).

## The home

`projects.list` answers one row per project that has at least one spec (a folder
with no spec is not a project) and an `all` row:

- each row: `id`, `name`, `endpoint`, `path`, `display_path`, `specs` (total,
  by status, `needs_user`), `tasks` (pending, in progress, blocked, done,
  cancelled) and `last_activity_ms`;
- rows are sorted by last activity, newest first;
- `all`: number of projects and specs, active tasks (`tasks_active` = pending +
  in progress + blocked), in progress, blocked, and specs needing the user;
- superseded and cancelled specs still count in `specs.by_status`, but their
  tasks are not counted (they are not on a board either);
- `needs_user` counts `review` and `verifying` specs (`store.SpecNeedsUser`).

The empty state is the client's, drawn when `projects` is empty; the daemon
answers an empty list, not an error (`TestProjectsListSplitsEndpoints`).

## The Specs tab

The project page keeps today's Specs page as one tab: `specs.list`, `spec.view`,
`spec.revisions`, `spec.diff`, `spec.seen` and `spec.review.apply`
(`internal/app/spec_view.go`, `internal/app/spec_review.go`), scoped to the
project. Nothing the old page could do is lost; the existing spec UI tests are
the proof (the web's `web/tests/specs_store.test.ts` and
`web/tests/ui_spec_pane.test.ts`, the terminal's spec panel tests under
`internal/tui2/app`). The tab you were last on is remembered per project by the
client (`ProjectTab` in `web/src/lib/projects.ts`).

`/specs` still works in the terminal: it opens Projects on the Specs tab of the
current project (`/projects` opens the project list). The command is registered
in `internal/surfaces/surfaces.go`.

A summary carries its project's `endpoint` (`store.SpecSummary.Endpoint`), and
both clients scope the tab to `(endpoint, path)`: `specs.list` filters by folder
only, so the same folder's specs from another machine arrive too
(`TestSpecsTabIsScopedToTheProjectEndpoint`; the web's `scopedSpecs`).

## The Board tab

`project.board` takes `project_id` (a project or `all`), and optionally
`spec_id` and `owner`, and answers:

- `project` (or `null` for `all`), `specs` (filter chips with a stable 0-7
  `color`, `store.SpecColor`), `owners` (each owning agent with its live
  `state`), `columns`, `done_more`, `cancelled_count` and `now_ms`;
- each card: `spec_id`, `spec_title`, `spec_revision`, `key`, `title`, `status`
  (the raw task status), the owner session and agent name, `owner_state`,
  `owner_idle_ms`, `claim_generation`, `waits_on` (depends_on tasks not
  completed), `evidence_count`, `files_count`, `updated_at_ms`.

**Columns** are the task status, one meaning each (`columnOf` in
`internal/store/projects.go`, pinned by `TestTaskColumnMappingAndMoves`):

| Column | Task status |
| --- | --- |
| Pending | `pending` |
| In progress | `claimed`, `in_progress` |
| Blocked | `blocked` |
| Done | `completed` |
| Cancelled | `cancelled` |

Tasks of superseded or cancelled specs are not on the board. Done shows the
newest 20 cards and `done_more` says how many are left; the cancelled column is
behind a toggle and its total is `cancelled_count`
(`TestProjectBoardColumnsFiltersAndCounts`).

**Filters.** `spec_id` narrows the cards to one spec; `owner` is `mine` (no
agent owns the task), `agents` (an agent does) or an agent's name. The owners
list is not narrowed by the owner filter, so the chips stay usable
(`TestProjectBoardColumnsFiltersAndCounts`, `TestProjectBoardThroughTheDaemon`).

**The live dot.** A card's owner is `working` while its session runs a turn,
`waiting` for input otherwise, and `idle` once the session has been quiet for 15
minutes (`owner_idle_ms` says how long; the client draws a grey dot and
"idle <time>"). `none` is an unowned task. The classification is
`ownerStateAt` (`internal/app/projects.go`), tested with a fixed clock by
`TestOwnerStateFixedClock`, which is also the stale-claim test: nothing here
reads the wall clock except the one call that passes `now_ms`.

**Live updates.** `spec.changed` now carries `endpoint` and `task_keys` - the
tasks the revision touched - so a client knows which project to refetch and
which card moved (`SpecChangedEvent`, `internal/app/spec_events.go`). Clients
debounce 250 ms (`projectsDebounce` in `internal/tui2/app/commands_projects.go`;
`web/src/lib/projects.svelte.ts`) and highlight a card claimed in the last 3 s.
The daemon's half is proven by `TestSpecChangedCarriesTaskKeysWithinASecond` (a
claim publishes the event with the task key) and
`TestTaskClaimReachesASubscriberWithinASecond`, which times the claim to the
event a subscribed client receives and requires at most one second. Neither
measures a client's refetch or its paint; those are the clients' own tests.

## Card detail and moving a task

`project.task` takes `spec_id` and `task_key` and answers the card, description,
`depends_on` (key, title, status), affected files, validation, evidence
(id, kind, summary, created at, by), the owner session link, and `moves`: every
column except the current one with the verb to send and, when refused, why
(`TestProjectTaskDetail`). `actions` holds `edit` while the task's spec is
open: a completed, cancelled or superseded spec is read-only, so neither client
offers to edit its tasks or add to it
(`TestSpecEditIsOfferedWhileTheStoreTakesIt`).

The user may move a task with the verbs on `spec.review.apply`
(`internal/app/spec_review.go`, store in `internal/store/projects.go`):

| Verb | From | To |
| --- | --- | --- |
| `release_task` | claimed, in progress | Pending |
| `block_task` | pending, claimed, in progress | Blocked (owner kept) |
| `unblock_task` | blocked | the status before blocking, if its owner holds no other active claim in the spec (pending otherwise, or if unknown; a pending target clears the owner) |
| `cancel_task` | any but completed, cancelled | Cancelled |
| `reopen_task` | cancelled | Pending (owner cleared) |

A blocked task does not reserve its owner's claim slot, so the owner may have
claimed another task while it was blocked; unblocking then returns the task to
Pending, unowned, instead of giving one session two claims. `project.task`'s
`moves` names that real destination - In progress only when the claim will be
restored - so a client's move menu and its success message cannot promise the
wrong column.

Each request carries the spec revision the user saw and the task's
`claim_generation`. A stale view is refused with the `spec_conflict` code and
the task named in `changed`, and nothing is written: the checks run under the
spec row's write lock (`store.RevisionGuard`) and the store's `UPDATE` matches
the generation again. Proof: `TestUserTaskMoves` (`internal/store`),
`TestUserTaskMovesThroughTheDaemon` (`internal/app`).

**Done is the agent's.** A user move to Done is always refused with
"needs evidence: the agent completes it": evidence is the agent's to add and
completion is its act. `TestCompletedTaskIsNotAUserMove` sends one anyway and
gets a refusal; `TaskMoves` never offers it allowed.

A task of a terminal spec (completed, cancelled or superseded) offers no move:
`TaskMoves` takes the spec status as well as the task's and marks each one
refused with `the spec is <status>`, the same rule `specActions` applies
(`TestTerminalSpecOffersNoTaskMoves`).

**Notices.** A release, block or cancel of an **owned** task sends one notice to
the owner agent through the existing spec-notice path
(`internal/app/spec_notice.go`); an unowned task notifies nobody. `unblock_task`
and `reopen_task` send none: unblock gives the task back to its owner and reopen
makes it unowned, so no claim is taken away. Proof: `TestSpecUserNoticeWording`
(wording), `TestTaskMoveNoticeReachesOnlyTheOwner` (the owner, not the creator),
`TestEachOwnedTaskMoveNotifiesOnce` (exactly one delivery for each of release,
block and cancel) and `TestUnblockAndReopenNotifyNobody` (none for unblock and
reopen).

Pending notices are kept per spec **and recipient group**, and the burst's
single debounce delivers them merged per session: one window can hold a
spec-level action and a task move without one silencing the other, and a session
that is both attached and a task owner gets ONE notice carrying both phrases
(`TestMixedBurstKeepsEachRecipientGroup`).

## Endpoints

Each endpoint's projects are separate rows, and `All projects` includes every
endpoint's projects. A remote project carries its endpoint's name as a chip
(`endpoint` on every row and on `spec.changed`). See
`TestProjectsListSplitsEndpoints` and `TestProjectBoardIsPerEndpoint`.

The pair is the boundary, not just a display key: `superseded_by` must point
into the same `(endpoint, path)` (`TestSpecSupersedeRecordsTheReplacement`), and
a spec call from a session is checked against the session's execution endpoint
too (`TestSpecBoundaryComparesTheEndpoint`).

## The terminal

`/projects` opens the project list; `/specs` opens the current project on its
Specs tab. In the board (spec P7): left/right switch column, up/down card, Enter
opens the detail, `m` moves, `f` filters, Tab switches Specs/Board; at 80 columns
four columns fit, at 40 one column at a time with its name and count. The
terminal implementation is `internal/tui2/app/panels/projects.go` and
`projects_view.go`.

## Speed

On a store with 2,000 specs, a project with 200 tasks over 20 specs answers in
well under the 50 ms budget (median of 20): **projects.list 2.08 ms** and
**project.board 0.48 ms** on the development machine. The measurement is
`TestProjectsAnswerFastOnALargeStore` (`internal/app/projects_test.go`). It
times the daemon method end to end on the daemon side - the store work plus the
owner-state fill - not a client's refetch or paint.

The live half is measured separately: `TestTaskClaimReachesASubscriberWithinASecond`
times a task claim to the `spec.changed` event a subscribed client receives and
requires at most 1 s.

The statements per call are fixed:

- `projects.list`: 3 in one read transaction (specs by status, the
  remote-folder lookup, tasks by status);
- `project.board`: 3 (specs, tasks, evidence), plus 1 for the project header
  when the project is on a non-local endpoint;
- `project.task`: 3 (the task, the spec's task statuses, the evidence), plus 1
  for the owner's other active claim when the task is owned.

There is no per-task round trip: dependency resolution and the column split run
in memory over rows already read. Every board and detail statement is bounded by
the project pair or by `spec_id`; only the home's two aggregates are global,
because the home counts every project.

## Where the code lives

- Store: `internal/store/projects.go` (plus `specs.go` for the endpoint),
  migration `internal/store/migrations/036_spec_projects.sql`.
- Daemon: `internal/app/projects.go`, `internal/app/spec_events.go`,
  `internal/app/spec_review.go`, `internal/app/spec_view.go`,
  `internal/app/spec_notice.go`.
- Plugin API: `scripts/generate-plugin-api.py` and its generated output.
- Surfaces: `internal/surfaces/surfaces.go`.
- Tests: `internal/store/projects_test.go`, `internal/app/projects_test.go`,
  and the spec review tests in `internal/app/spec_*_test.go`.
