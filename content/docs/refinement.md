# Automatic refinement

Refinement lets the agent learn from its own work. A *review* reads a recent slice of a
conversation and may propose up to four small edits to that session's **harness**: a prompt
note, a memory, a skill description, or a sub-agent specification. The agent hears about an
applied edit with its next request (see [How the agent learns about a
change](#how-the-agent-learns-about-a-change)), so it shapes what the agent does from then
on. Every applied edit is recorded and can be undone.

This is the loop from the paper
[Continual Harness](https://arxiv.org/abs/2605.09998): the agent works, a refiner reads the
recent trajectory every so often, the refined harness is in the agent's context on its
next step, and nothing is restarted. In yazi the refiner is the session's own model.

## When a review runs

| Trigger | Which sessions | Default |
| --- | --- | --- |
| Every N completed turns | Top-level sessions (including forks) | N = 20 |
| After a compaction (automatic, overflow recovery, or `/compact`) | Every session, sub-agents included | Always |
| `/refine` | The session you run it in | Only when you ask |

Sub-agents are short-lived and numerous, so they are reviewed only when they compact,
never every N turns.

A compaction review reads the conversation **as it stood before the compaction**, so the
material the summary is about to replace is what the reviewer sees. It does not read the
summary.

At most one review of each kind runs per session at a time; a review that would overlap
one already running is skipped and the log says so.

A review that runs consumes its interval whether or not it works. If the model call fails,
if the answer is not a proposal, or if the proposal is refused as a whole, nothing is
applied — but the call was paid for, so the next turn-interval review waits a full interval
instead of retrying on the very next turn. Consecutive failures back that wait off: after
one failure the next attempt is two intervals away, then four, then eight, and it stays at
eight for as long as reviews keep failing. The first review that succeeds puts the normal
cadence back. A review that legitimately proposes no edits is a success, not a failure. Edits
that cannot be written are rolled back (see `Controller.apply` in
`internal/refinement/controller.go`), and a review whose proposal could not be applied counts
as a failure. Compaction reviews are not backed off: each compaction may still review once.

## How the agent learns about a change

A chat's system prompt lists its notes: the **harness digest**, up to 20 entries with one
line each. That list is read once and then stays as it is. It stands near the start of every
request, and a provider only reuses its cache of a conversation up to the first difference,
so changing the list would make the provider read the whole chat again at full price.

When notes change after that, the next request carries a short notice at the end of the chat:

```
[notes updated]
The yazi daemon wrote this, not the user. Notes in the Continual Harness State changed. ...

new:
- [local:memory] "style" (rev 1): prefer small diffs
removed:
- [local:memory] "old-build"
```

- It does not matter who made the change: a review, `/refine apply`, an undo, the agent
  itself, or another chat that changed a global note.
- Several edits before the next request make one notice, and each is told once. An edit that
  is undone before the next request makes none.
- The notice waits for a request that is made anyway. It never starts a turn. While the agent
  works through tool calls, it comes after the results of the current step.
- You see it as a dimmed `notes: 1 new, 1 removed` row. It does not count as a message
  you typed.
- At most 20 entries are listed; the rest are counted. The agent can always read its notes with
  `rlm.harness`, which answers with the current state.
- When the notice is told at the boundary that dispatches the agent's next turn, the context the
  model receives stands it **before** your message, not after it: providers merge consecutive user
  turns, and a notice standing after your message once read over it — its head says the daemon
  wrote it and there is nothing to answer — so the model refused to act on the request it shared a
  turn with. The stored transcript keeps the notice in the order it was written; only the request
  reorders (`hoistNoticesBeforePrompt` in `internal/context/harness_notice.go`). A notice told in
  the middle of a turn keeps its place after the tool result it describes.
- Only notices the dispatch boundary itself appends are hoisted: it marks them as it stores
  them (`before_prompt` in the notice's payload). A notice that starts a turn of its own — an
  agent message, a heartbeat beat, a scheduled prompt, a background process that wakes the chat —
  is not marked, keeps its place, and stays the last word of the request it opens. Chats an older
  build stored carry no marks, so an update reorders nothing and a provider's cached prompt
  survives the update.

The list in the system prompt is read again when the start of the request is new anyway:

- in a new chat, a fork and a sub-agent;
- at the first request after a compaction. The new list has the current notes, and the notices
  from before are no longer sent;
- after a daemon restart, and when a chat has had no running agent for an hour. The list is kept
  in memory only, so this costs a chat its cache once if notes changed since the list was read.
  Notices already in the chat stay, and a new one follows if they no longer match.

Agents that run over ACP (Claude Code, Codex and others) keep a conversation of their own and the
instructions they were started with. yazi remembers for each of their sessions which notes it
knows, across a restart too, and sends the difference with the next prompt. So they hear of a
change after a compaction or a rewind as well.

A side question (`/btw`) gets the notice too, without storing it in the chat. A chat started with
your own system prompt (`--system-prompt`) has no list and gets no notices.

**Limit:** the list shows 20 entries, global ones first. With more notes than that, a note a
notice told the agent about can be missing from the list after a compaction. It still counts as
one of the "more" entries, and the agent can read it with `rlm.harness`.

Tests: `internal/app/harness_notes_test.go` — `TestHarnessNoticeStandsBeforeThePromptItFollowed`
pins the notice's place in the request and in the body the Anthropic client sends.
`TestAppliedReviewKeepsTheCachedPrefix` compares the
request before and after an applied review byte by byte, as the Anthropic and OpenAI clients
send them. The code is `internal/app/harness_notes.go` and the projection's
`hoistNoticesBeforePrompt` in `internal/context/harness_notice.go`.

## Turning it up, down or off

Set `refinement` in `config.json` (restart the daemon after a change; `/reload` does not
re-read it):

```json
{
  "refinement": {
    "interval": 10
  }
}
```

- Leave `interval` out for the default of 20 turns.
- `"interval": 0` switches the turn trigger off. Reviews still run at compactions.
- `max_edits` (default 4, at most 32) and `max_content_bytes` (default 16384) bound one
  proposal.

There is no setting that disables the compaction trigger. A review only ever writes the
session's own local scope; an automatic review is refused if it proposes a global entry.

## What it costs

A review is one extra model call on the session's own provider. It sends the harness
entries (at most 32 KiB), and the newest part of the conversation (at most 128 KiB, cut
between messages). With the default interval, that is one extra call per 20 turns, and
it runs in the background without delaying the turn. Choose a larger `interval`, or 0,
if you pay per token and do not want the loop.

## Seeing what it did

Each review that runs writes one line to the daemon log (`<state>/daemon.log`):

```
refinement review: session=3f2a... trigger=interval outcome=applied proposed=2 applied=2 refused=0 duration=4.2s
refinement review: session=3f2a... trigger=compaction outcome=no-edits proposed=0 applied=0 refused=0 duration=3.1s
refinement review: session=3f2a... trigger=interval outcome=refused proposed=1 applied=0 refused=1 duration=2.0s error="review attempted an unrequested global edit"
refinement review: session=3f2a... trigger=compaction outcome=skipped reason="a compaction review is already running for this session"
```

`outcome` is `applied`, `no-edits`, `refused` (the proposal was rejected as a whole and
nothing was written), `failed` (the model call or the trajectory could not be read; the
line says why), or `skipped`. A line that carries an `error=` (so `failed`, and `refused`
too) also carries `reason_class` — `trajectory` (the conversation could not be read),
`harness` (the harness entries could not be read), `review` (the model call failed or its
answer was not a proposal), or `apply` (the edits could not be written) — and
`next_attempt_in`, the number of turns until the next turn-interval review is due after the
backoff, or `none` when turn-interval reviews are off:

```
refinement review: session=3f2a... trigger=interval outcome=failed proposed=0 applied=0 refused=0 duration=1.1s reason_class=review next_attempt_in=40turns error="review did not return a valid proposal: invalid character 'o'"
```

The log never contains the edit text. At startup the daemon logs one line saying whether
turn reviews are on and how often.

```sh
grep 'refinement' "${YAZI_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/yazi}/daemon.log"
```

## Undoing an edit

Every applied edit is a refinement record with an id. Calling the `refine.undo` method with
no id returns the list of records; `/refine undo <id>` rolls one back, which removes the
entry again, and the agent is told so with its next request.

A bare `/refine undo` in the TUI undoes the last edit **you** applied with `/refine apply`
in that TUI. It does not know about edits the daemon applied by itself, and it does not
list records, so for an automatic edit you need the id from the `refine.undo` list. (The log
line does not carry record ids yet.)

## Limits

- Reviews are only as good as the model and the slice it reads; the log records that a
  review happened, not that its edits were good. Read the harness (`rlm.harness`)
  now and then, and undo what you do not want.
- A manual review (`/refine`) still needs `/refine apply`; only the automatic ones apply
  on their own, and only to local scope.
- Tests: `internal/app/refine_auto_test.go` (defaults, sub-agents, compaction trajectory,
  log), `internal/app/refine_backoff_test.go` (a failing reviewer reviews once per interval
  and backs off, a success restores the cadence) and `internal/app/refine_e2e_test.go` (a
  real turn loop: review, next prompt, undo). The policy itself is
  `refinement.Policy.ReviewBackoff` in `internal/refinement/controller.go`, and the counter
  it is compared against is `knowledge.Coordinator.ObserveLazy`.
