# Footer statistics

The line under the transcript, above the prompt, carries the session's numbers on
its right-hand side. They are all read from the daemon's `session.connection.stats`,
which answers for the **branch you are on**, not for the whole session.

```
project · $0.42 · openai/gpt-4.1:high · ↑ 12.3k · ↓ 4.1k · ↺ 88.2k (87%) · ◔ 34.5k (3%)
```

| Reading | What it counts |
| --- | --- |
| `$0.42` | What this branch has spent, at the price each answer was billed at. A branch on a subscription reads `plan`, a mixed one `$0.42 + plan` (see [Sessions on a plan](#sessions-on-a-plan)); the **Session cost** setting can show the money with plan calls at API prices instead ([usage.md](usage.md#session-cost)). Writing the summary of a compaction is not in it; the session list and the Usage page count it. |
| `↑ 12.3k` | Fresh prompt tokens: the input that was not served from cache. |
| `↓ 4.1k` | Output tokens the model generated. |
| `↺ 88.2k (87%)` | Cache-read tokens and their share of the prompt. |
| `◔ 34.5k (3%)` | The size of the context the model will be sent, and its share of the model's window. |

The model segment names the model by its full identity, `provider/model-id`,
with the reasoning effort joined by a colon (`opencode-go/glm-5.3:high`); a
model without an effort shows no colon. See [model-picker.md](model-picker.md).

A client does not have to guess where the identity comes from:

- **The session snapshot** (`session.connection.snapshot`) is the footer's own
  read: `session.provider` (the provider), `session.model` (the canonical
  model id), and `preferences.reasoning` (the effort, empty when none). A
  session running on an ACP agent reports the agent as the provider
  (`<agent>-acp`) and the agent's model value as the id.
- **The roster** (`agents.view.list`) carries the same triple per row under
  the frozen names `provider`, `model_id` and `effort` (next to the older
  `Model` and `Thinking` spellings), so the sidebar and a web header can render
  `provider/model-id:effort` from one read.
- **`session.settings`** answers the same after a change: its `model` field is
  the provider-prefixed `provider/model-id` string — split on the **first**
  slash only, because a canonical id may itself contain slashes (for example
  `z.ai/glm-5.3-flash`) — and its `reasoning` field is the effort. The
  `settings_changed` event carries the same pair.

The canonical model id always comes from the catalog (`models.list` rows carry
`provider` and `id`), so a client can resolve a display name without inventing
one. Proven by `TestAgentsViewRowsCarryTheModelIdentity`
(`internal/app/agents_view_identity_test.go`).

## The numbers follow the branch

Moving through the tree — Escape for the branch tree, then picking a checkpoint,
or `/tree` — moves the session's active leaf. Everything above is scoped to that
leaf's ancestry, so after a rewind the footer shows what the branch you are now
on has spent and how large its context is. The abandoned branch's turns are still
stored; they simply stop counting.

The daemon publishes the move to every attached client, and each client re-reads
its own stats. Because a move and a turn end can each have a stats read in
flight, a reply is only painted if it still describes the branch on screen: a
reply for a branch you have already left is dropped rather than shown. The same
rule drops a reply for a session you have switched away from.

## Rewinds, compaction and forks

The footer follows the active leaf's ancestry, so the input, output, cache, cost
and context readings are the sum of the turns on that path only. Moving back
from `d` to `c` drops everything after `c`; moving back to `b` drops what was
between `b` and `c` as well.

A compaction is an entry on that ancestry. While the compaction is on the
branch, the context meter measures the compacted projection (summary plus the
retained tail), so the used reading drops. Move the leaf to an entry before the
compaction and the compaction is no longer on the branch: the meter measures
the full pre-compaction ancestry again, as if the compaction had not happened.
The model's window does not change; only the used reading does.

Picking a checkpoint in the branch tree has two cases:

- An assistant message moves the leaf to that message.
- A user message moves the leaf to its **parent** and puts the message back in
  the composer, the edit-and-resend path. Until it is sent, that turn is not on
  the branch, so its tokens, cost and context are not counted and its old reply
  stays off-branch.

Every user prompt is a row, even when its text is not. The tree's rows come from
a bounded projection (`tree.projection`): a message stored over 64 KiB travels
as its role alone, and an image-only prompt travels without text. Such a row is
listed as `user: (no preview)` rather than dropped, because the row is the
rewind point and must exist even when its preview does not — before this rule a
session whose only user prompt was a big first one opened the tree on
`(0/0) [user]` with nothing to pick. The flat messages list
(`history_mode` `standard`) follows the same rule. Proven by
`TestTreeRowsKeepAFirstPromptTheProjectionBounds`
(`internal/tui2/app/commands_test.go`).

Moving the leaf appends nothing, so a rewind on its own does not fork the tree:
the old child stays attached and the checkpoint keeps the children it already
had. Sending a new message from the rewound leaf appends a second child, and
that is the moment the tree gets a new fork.

## While the first reading is in flight

The daemon's stats query walks the branch, so it is not part of the first frame.
Until it answers, the context slot shows `◔ …` rather than a zero that would read
as "the context is empty". The cost and token readings fill in at the same time.

## A repeated reading costs nothing

The footer asks the daemon for the context reading several times in one prompt:
its stats refresh, the extras the turn-end snapshot answers in the same reply,
and `compact.inspect` when the agent asks how full the context is. Every one of
those used to read the branch and decode it twice — once to drop an ACP agent's
reply usage before measuring, once to measure — so a long session paid two full
JSON decodes of the whole transcript per ask.

Now the strip and the measurement are one pass, and the daemon keeps the decoded
messages of the branch it last measured. A read of the same branch answers from
memory without touching the store; a read of a branch that only appended decodes
the append and reuses everything before it. Nothing about the number changes: an
unknown window still reports the tokens alone, an ACP agent's reply in the
history of a session that switched to a yazi model is still estimated rather than
trusted, and a compaction still measures its summary plus the retained tail.

Until the first reply after a compaction, and for text newer than the last reply, the
size is an estimate, corrected by how the chat's model has counted so far (see
[How yazi knows the size](compaction.md#how-yazi-knows-the-size)). The next reply
replaces it with the provider's own count, or the one after it when the compaction
came in the middle of the model's work.

The cache is invalidated by the entries themselves, never by a clock: a branch
switch, a rewind or a fork is not an extension of the cached branch and is
decoded in full, a compaction that rewrites an entry under the same id is
re-decoded because its payload bytes changed, and a model switch re-measures
because the window is part of the key. A recorded usage event does not invalidate
it — the meter reads the provider usage stored in the message, not the usage
table.

Proof: `TestOneContextUsageReadDecodesEachEntryOnce` and
`TestSecondContextUsageReadOfAnUnchangedBranchDecodesNothing` in
`internal/app/connection_context_usage_cache_test.go` (the second reads a branch,
appends one entry, and asserts exactly one decode), `TestMeterCacheMatchesAFullDecode`
and `TestMeterCacheDecodesOnlyTheAppend` in `internal/context/meter_decode_test.go`
(same measurement as a full decode across an append, a branch switch, a
compaction and a branch that does not decode), and
`TestContextUsageReadingIsUnchangedByTheSingleDecodePass`, which compares the
reading against the two-pass one over plain, ACP, compaction and unknown-window
branches.

## The meter does not disappear

A narrow footer drops readings in a fixed order: the token breakdown goes first,
then the project name and the cost, and finally the model name is shortened with
an ellipsis. The context meter is the last segment and is never dropped by that
process; without this rule a long model name or a wide token count could push
the meter past the right edge and make it look like it came and went at random.

When the daemon has a measurement but no window for the model (a window the
catalog and the operator's `context_window` setting both leave unknown), the
meter keeps showing the token total without the share: `◔ 34.5k` instead of
`◔ 34.5k (3%)` (see `internal/app/connection_context_usage.go`,
`TestConnectionContextUsageKeepsTokensWithoutAWindow`). It switches to a number
as soon as the stats reply carries one, and to `◔? (unknown)` when the window is
known but the measurement is not.

`◔? (unknown)` is different: it means the daemon has a context window for the
model but no measurement to put in it. That happens for an ACP agent that has not
reported a reading yet. The client does not settle on it immediately: it re-reads
the stats after 1, 3 and 10 seconds, so a reading that arrives just after the
first reply fills the meter without the reader leaving the session. A reading
that is still missing after the last try is genuinely unknown until the agent
reports one; the next turn end, branch move or session switch starts the tries
over. A failed stats read leaves the last known numbers on screen and never
replaces them with zeros.

## When the window is unknown

The daemon knows a model's window only when the model catalog carries it: the
shipped snapshot names the built-in gateways, and live discovery fills the
rest. There is no fallback guess. While the window is unknown:

- the footer shows the measured size with no share: `◔ 34.5k` rather than
  `◔ 34.5k (3%)`. A reading without a window is never projected into a percent,
  and the reading itself is never dropped — the daemon sends the token count with
  `context_window: 0` and no percent, and the web meter draws the same
  tokens-only form the TUI footer does;
- automatic compaction does not run, because a trigger is a share of a window
  the daemon does not know — the bare `128000` fallback it used to substitute
  fired compaction at 96k tokens on models whose real window is one million.
  Manual `/compact` still works, and so does the context-overflow recovery that
  runs when the provider itself rejects a prompt: with no window to respect, the
  acceptance rule is "materially smaller than the branch that was measured", not
  "below half of it", because every legal cut keeps the newest turn and a turn
  that dominates the branch can only shed a little;
- a `/model` pick from the picker always resolves through the catalog, so after
  picking a model the window (and the meter) are known;
- setting `context_window` in `config.json` gives the daemon a window outright,
  for a model no catalog and no provider list names. The daemon forwards it to
  the app at start (`cmd/yazi-runtime/main.go`, `daemonAppConfig`), where it wins
  over the catalog.

Proof: `TestUnknownWindowDoesNotGuessBudgets`, `TestUnknownWindowDoesNotAutoCompact`
and `TestKnownWindowStillAutoCompacts` in `internal/app/compaction_unknown_window_test.go`;
`TestUnknownBudgetSkipsAutomaticCompaction`,
`TestUnknownBudgetDoesNotBlockDispatch` and `TestUnknownBudgetKeepsManualCompaction`
in `internal/context/controller/controller_test.go`; and for the forced paths
`TestUnknownWindowForcedCompactionThroughTheDaemonWiring`
(`internal/app/compaction_unknown_window_reduction_test.go`) and
`TestUnknownBudgetForcedCompactionAcceptsARealReduction`
(`internal/context/controller/unknown_budget_reduction_test.go`). The
tokens-only reading is pinned by `TestConnectionContextUsageKeepsTokensWithoutAWindow`
(`internal/app/context_budget_review_test.go`), `TestACPContextUsageKeepsTokensWithoutAWindow`
(`internal/app/acp_context_usage_test.go`) and `a measured size with no window is
a reading, not nothing` (`web/tests/contextmeter.test.ts`).

### How the daemon learns a window

A model's window comes from the provider's own model list. At start the daemon
asks each configured provider once, keeps the answer on disk for six hours so the
next start does not spend a request, and replaces it whenever a new answer
arrives. Nothing is hardcoded: a model the bundled snapshot does not name gets
its window from this answer alone, and until there is one it stays unknown.

The request is retried at most three times inside a ten-second budget, and only
for failures a second attempt can fix: a timeout, a dropped connection, a 5xx, or
a 429. A refused credential (401 or 403) or a missing endpoint (404) is final,
because asking again cannot change the answer.

A failed discovery never empties a provider and never invents a window. The last
list that provider itself answered is served instead — even after its six-hour
TTL — so a gateway you have used for weeks keeps its models through a bad
minute. The failure is remembered for one minute, which spares a burst of
restarts without hiding a provider that was merely down. It is logged once, with
the provider's name and the class of the failure, and never the URL: a configured
gateway's URL can carry its key. When there is no earlier list at all, the
bundled snapshot stays, and a model it does not name keeps an unknown window
until live discovery answers or you set `context_window` in the config.

Proof: `TestDiscoveryRetriesATimedOutAttempt`, `TestDiscoveryRetriesAServerError`,
`TestDiscoveryDoesNotRetryAnUnauthorized` and
`TestDiscoveryFailureDoesNotLeakTheEndpoint` in
`internal/catalog/loader/openai_discovery_retry_test.go`;
`TestFailedDiscoveryKeepsTheLastKnownGoodList` and
`TestFailedDiscoveryIsLoggedOnceWithTheProviderName` in
`cmd/yazi-runtime/provider_discovery_lastgood_test.go`;
`TestFailureCacheLastsAMinuteNotTen` and `TestLastKnownGoodListOutlivesItsTTL`
in `internal/app/catalog_failure_ttl_test.go`.

## Sessions on a plan

Every answer is priced from the model catalog when it is recorded, at the model's
per-token API rate, including answers on a subscription (commit 4ddc53ca, "price
every answer from the catalog"). Cache writes and the higher prices some models have for
long prompts are part of it ([usage.md](usage.md#how-a-request-is-priced)). That price is
still stored on every usage row, and a later change of the catalog does not alter it. What
changed is how it is shown: a call made on a subscription (the ChatGPT sign-in, the
Antigravity sign-in, or Anthropic with a Claude sign-in token) is not money you were
billed, so it is no longer added to the cost.

- Every call on a plan: the cost segment reads `plan`.
- Some calls on a plan: it reads `$0.42 + plan`, where `$0.42` is the billed calls only.
- None: the money, as before.

What the plan calls would have cost at API prices is shown apart, as
`At API prices: $3.40`: in the terminal in the session picker's header for the
highlighted session (the footer has no detail view), and in the web's context-ring panel
under the composer, as the hover title of *Cost this session* and as a dim line under it. The
session picker's cost column and the roster totals use the same billed-only rule. In the
terminal footer the `+` of a partly priced branch (below) still marks the billed part:
`$1.50+ + plan`.

The daemon sends this on `session.connection.stats`: `total_cost_micros` is billed
money only (plan rows add 0), `plan_cost_micros` is the plan calls at API prices, and
`plan` is `""`, `"some"` or `"all"`. The roster rows (`agents.view.list`) carry `Cost`
billed only, plus `plan` and `plan_cost`. Whether a call was on a plan is recorded with
the call; see [usage.md](usage.md#cost-and-plan).

Proof: `ConnectionStats` (`internal/app/connection_live.go`), `UsageSummary.Plan` and
`SessionCost` (`internal/store/usage.go`); `TestPlanRowsAreNotBilledInEverySummary`
(`internal/store/usage_plan_cost_test.go`), `TestPlanCallsAreNotBilledOnAnySessionSurface`
(`internal/app/usage_plan_cost_test.go`); the wording rule `usage.SessionCost`
(`internal/usage/format.go`, chosen by the Session cost setting, see
[usage.md](usage.md#session-cost)) and the terminal's `apiPrices`
(`internal/tui2/app/root_status.go`, `sessionFacts` in `internal/tui2/app/header_splash.go`)
with `TestFooterCostSaysPlan`, `TestSessionPickerCostSaysPlan` and
`TestSessionMetaCarriesThePlan` (`internal/tui2/app/plan_cost_test.go`) and
`TestProjectExtrasCarriesThePlan` (`internal/tui2/host/plan_cost_test.go`); the web's
`costText` and `apiPriceText` (`web/src/lib/usagereading.ts`,
`web/src/ui/composer/UsageReading.svelte`) with `web/tests/usagereading_plan.test.ts`.

## When only part of the spend has a price

Some answers carry no price, for example from a model the catalog has no rate for. When at
least one answer in the branch is priced but some are not, the cost is shown as a lower bound
with a trailing `+`, such as `$1.50+`: the branch has spent at least that much. When no answer
has a price, no cost is shown at all. Proven by `internal/tui2/app/footer_cost_partial_test.go`.

## The working timer

The same footer row shows what the session is doing: a spinner with the word
`working` and, after the first second, the time the running turn has spent, for
example `working 1m 12s`. The clock counts from when the turn started, not from
when this client started watching: the daemon stamps each turn's start in the
session snapshot (`session.StateSnapshot.StartedAt`), so opening a session — a
subagent's, or one you left running in another window — shows the time that turn
has really spent. A daemon that does not send a stamp, and an idle session, keep
the older behaviour of counting from the moment the client attached. A stamp
that lands slightly in the future (a skewed clock on a remote endpoint) reads as
zero until real time catches up with it.

Proven by `TestSnapshotAdoptsTheDaemonTurnStart` and
`TestSnapshotWithoutTurnStartKeepsTheAttachStamp` in
`internal/tui2/app/root_working_test.go`.

## The tok/s readout

With `/speed` on (or the `settings.speed` default), the footer's speed row shows
how fast the model is generating. The number is one provider call's output
tokens divided by the time that call spent generating them, where both halves
come from the daemon: it watches each call's stream, decides once what the
numerator and the window are, and reports the pair on the usage event (and
persists the same pair for the branch rate). The client never re-derives the
rule, so the footer, the average and the web usage bar's `Speed` reading all
use the same numbers.

The window always starts at a delta the call really streamed and ends when the
call settles. While text streams, the row is a live estimate from the
characters seen so far; the moment the call settles, the provider's own counts
replace it.

How reasoning is handled, per provider:

- **The reasoning streamed as deltas** (Anthropic thinking, Gemini with
  `includeThoughts`, OpenAI reasoning summaries, ACP agents that stream
  thoughts): the thought is inside the window, so every output token counts
  over the whole window, from the first delta of any kind.
- **The reasoning was hidden** and the provider reports how many tokens it
  was (OpenAI `completion_tokens_details.reasoning_tokens` / Codex
  `output_tokens_details.reasoning_tokens`, ACP `thoughtTokens`): those tokens
  never streamed, so a window that starts at the first visible delta cannot
  contain them. The daemon subtracts them and measures the visible remainder
  over that window. A round with 4308 output tokens of which 4200 were hidden
  reasoning, over a 1 s visible window, reads ~108 tok/s — not 4308.
- **The provider reports no separate count** (Anthropic and Bedrock stream
  their thinking; Gemini's `candidatesTokenCount` already excludes the
  thoughts it reports in `thoughtsTokenCount`): nothing is subtracted, because
  there is nothing hidden left in the numerator.

A tool or command execution never contributes to the speed. The clock stops
when the model finishes its reply, and the tool's runtime and its output arrive
as tool events that the readout ignores. Each tool-call round is measured on
its own, so the next round's window never includes the previous round's tool
time.

Two kinds of rounds contribute no sample, because the numerator and the window
would not describe the same generation:

- a round with no measurable window: nothing observable streamed (a reply
  delivered in one buffered burst), or the window is under 100 ms — delivery
  speed, not generation speed;
- a round the daemon could not reduce to a visible numerator (hidden reasoning
  with no provider count for it).

A skipped sample leaves the previous reading on the footer and does not enter
the average; the average is taken over the accepted samples of the session.
The same persisted numbers feed the branch rate the daemon computes for the
web usage bar's `Speed` reading: rows without a measured window stay out of
that average while their tokens still count in the totals. Rows written before
the rate columns existed (migration 030) carry no persisted window; they keep
the earlier rule - output tokens over first output to the end - and do enter
the average, so an older session can still show a high average from a round
that mostly reasoned. A compact fork copies the source session's usage rows
with their reasoning and rate columns intact
(`copySession`, `internal/store/treeops.go`), so the fork reads the same tok/s
as the source instead of falling back to that legacy rule.

For OpenAI Responses and Codex the streamed reasoning is a summary of the
hidden reasoning, not the reasoning itself, so the "reasoning streamed" window
starts at the first summary delta and the reading is approximate for those
providers.

There is no upper bound on the displayed rate: a fast model's real generation
speed is shown as measured. The estimate is only fed by deltas this client
received after it attached — the history a mid-stream attach replays arrives
in one burst, which is delivery, not generation, and it neither starts nor
feeds the estimate. The events a rebind replays to catch the client up count
the same way: the connection marks the updates its flush returns as replayed
(`internal/connection` `Update.Replayed`, set where a flush publishes the
events the stream missed), and the host projects them as `Event.Replay`
(`internal/tui2/host` `pump`), so a burst the daemon buffered while the
transport was down cannot become a reading either.

Proof: `TestSpeedSampleMeasuresAHiddenReasoningRoundOverItsVisibleWindow`,
`TestSpeedSampleUsesTheWholeWindowWhenReasoningStreamed`,
`TestSpeedEstimateIgnoresAReplayedBurst`,
`TestRebindCatchUpIsMarkedReplay` (`internal/tui2/host/daemon_test.go`) and
`TestSpeedEstimateSurvivesAFastModel` in
`internal/tui2/app/speed_sample_test.go` and
`internal/tui2/app/speed_estimate_cap_test.go`;
`TestAssistantRoundRateMatchesTheWindowToTheNumerator` and
`TestRecordAssistantUsagePersistsTheHiddenReasoningRate`
(`internal/app`); `TestSpeedSampleRule` in `internal/usage/usage_test.go`;
`TestUsageSummaryRatesUseThePersistedNumbers` and
`TestUsageSummaryRateLeavesOutBursts` in `internal/store/usage_test.go`; the
provider splits are pinned per provider:
`TestStreamParsesReasoningTokens` (`internal/provider/openai`,
`internal/provider/codex`), `TestStreamKeepsReasoningTokensZero`
(`internal/provider/google`), `TestUsageOfMapsThoughtTokens`
(`internal/acpbackend`), and `TestUsageReasoningTokensRoundTrip`
(`internal/provider/pluginstream`).

## The workspace branch

The stats reply also carries `git_branch`: the branch checked out in the
session's workspace, such as `main` or `feature/roster`.

```json
{"session_id": "…", "git_branch": "feature/roster", "usage": {"…": "…"}}
```

- It is set only for a session on the **local** endpoint whose directory is
  inside a git work tree. A session on an SSH endpoint, a directory outside any
  repository, and a **detached HEAD** all answer `""`. A detached HEAD has no
  branch name, so no short sha is shown in its place.
- The daemon reads `.git/HEAD` itself and runs no `git` process. Worktrees
  work: their `.git` file is followed to their own `HEAD`.
- An answer is reused for five seconds per directory. After a `git switch` the
  new branch can take up to that long to appear.

## What proves it

- `internal/app/git_branch.go` reads the branch; `internal/app/git_branch_test.go`
  pins it: `TestWorkspaceGitBranchReadsHEAD` (subdirectories, worktrees, detached),
  `TestWorkspaceGitBranchCacheExpires`, and
  `TestConnectionStatsCarriesGitBranchOnlyForLocalSessions`.
- `internal/tui2/app/footer_branch_test.go` drives the real TUI against a real
  daemon service: the meter survives a snapshot that lands after the stats, the
  placeholder shows until the first reply, a reply for an abandoned branch is
  dropped, and a session switch does not carry the previous session's spend.
- `internal/tui2/app/usage_retry_test.go` pins the bounded re-reads of a
  window-without-measurement reading.
- `TestContextUsageShrinksAfterBranchMove` (input, output, cache and the
  snapshot stats), `TestContextUsageDropsAtCompactionAndReturnsAfterRewind` and
  `TestBranchMoveDoesNotForkUntilANewEntry` in
  `internal/app/context_rewind_test.go` pin the rewind, compaction and fork
  behaviour described above.
- `TestContextMeterSurvivesEveryFooterWidth` and
  `TestContextMeterShowsPlaceholderWithoutUsage` in
  `internal/tui2/app/queue_test.go` pin that the meter survives every footer
  width and an empty session.
- `internal/tui2/host/daemon_test.go` pins that a bounded snapshot does not
  project a context meter it did not carry.
