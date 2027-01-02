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
| `↑ 12.3k` | Fresh prompt tokens: the input that was not served from cache, including the part written to the cache for next time. |
| `↓ 4.1k` | Output tokens the model generated. |
| `↺ 88.2k (87%)` | Cache-read tokens and their share of the prompt, which is `↺` out of `↑` and `↺` together. |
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

The speed row under the prompt shows how fast the model writes. It is on by default;
`/speed` hides it.

```text
92.4 tok/s · avg 88.0 tok/s
```

- The first number is the last finished call: the tokens the model wrote over the time
  the call took, from sending the request to the end of the answer.
- `avg` is the same over all calls on the branch: all their tokens divided by all
  their time. The daemon works out both, so they are right as soon as you open a session.

Thinking counts. A provider that reports thinking tokens outside its output count
(Gemini, in `thoughtsTokenCount`) adds them to the sample, because the model spent the
call writing them. A provider whose output count already contains its thinking
(Anthropic, OpenAI) adds nothing, so nothing is counted twice
(`usage.RateSample`, `internal/usage/usage.go`, with the `separate` count set only by
the Google adapter, `internal/provider/google/google.go`).

The web chat shows the first number in the row under the message box, and both in the panel
of the context ring.

The time includes the wait for the first token, so the number is a little lower than the
speed at which text appears. That is on purpose. Many providers let the model think without
saying so, or hold the answer back and send it in one go. Measured from the first piece of
text, a call that wrote 1,004 tokens in 10.8 seconds read 9,045 tok/s, because they arrived
in the last 0.1 seconds. It now reads 93.

- While an answer is being written the row keeps the last finished call. Counting the
  letters that arrive would measure the delivery again.
- Tools do not count: a call ends when the model asks for the tool, and the next one starts
  after it.
- An ACP agent reports the tokens of a whole prompt at its end. They are divided by the
  time of all its answers in that prompt, without the tools between them.
- A call without a number leaves the last one: a stopped or failed answer, one without
  output, and one shorter than 100 ms. Compaction summaries are not part of it either.
- The span starts when the daemon asked the provider for the stream, not when the
  answer's message began. The work a request needs in front of that ask - the branch
  read and projection, a compaction the request itself triggered, a first attempt the
  provider refused outright, and the retry that followed it - is not part of the call
  that wrote the tokens, and it is not counted. Inside the ask, the open and the wait
  for the first token stay in: that is the model call being slow, which the whole-call
  rule above is about. An account switch the provider stack makes on its own (a plan
  running out, an in-dispatch retry ladder) still counts; it happens inside the one
  dispatch the answer came from.

The rows recorded before the whole-call rule are measured again when the database is
upgraded. The upgrade itself only prepares the change (migration 043); the daemon then
re-derives the stored samples in the background, a few thousand rows per step, and goes on
where it was after a restart (`internal/store/usage_recompute.go`). It measures the calls of
deleted chats too, which the Usage page still counts
(`TestUsageRateBackfillCoversDeletedChats`); a database whose walk had already finished with
an earlier build keeps their old readings. Until that walk is
done, the medians and averages on the Usage page mix samples of both rules — a row it has
not reached yet shows the old reading of the same call, not a wrong one. Calls recorded
from the upgraded daemon carry the new rule from the first moment. Only the old rows of
ACP agents have no speed: their times did not cover the whole prompt.

A database that ran an earlier build of this change recorded these migrations under the
numbers 41 and 42, which the search index and the Storage page now use. Its next start
repairs that by itself: the two rows are re-recorded as 43 and 44, the search index applies
as 41, and the samples are not measured a second time.

Rows recorded before the thinking rule are left as they are, and no migration recomputes
them: the only samples that change meaning are Gemini's, and the calls behind them never
reported how many of their tokens were thoughts, so the old rate cannot be corrected from
what was stored. A Gemini sample from an older daemon runs a little low for exactly this
reason; every call recorded from this one includes the thoughts.

### Undoing the whole-call change

The change is migration 043. It keeps every sample it replaces in the `usage_rate_before_041`
table of the daemon's `state.db` (the name keeps the number the table was first made under).
The background walk copies a sample into the table before it overwrites the row, so the copy
is complete once the walk is done; a database that ran an earlier build of this change
already has its copy, made when its migration ran in one transaction. To go back to the old
numbers, stop the daemon, back up `state.db`, and run:

```sql
UPDATE usage_events SET rate_tokens = b.rate_tokens, rate_span_ms = b.rate_span_ms
  FROM usage_rate_before_041 AS b WHERE usage_events.id = b.id;
UPDATE deleted_usage SET rate_tokens = b.rate_tokens, rate_span_ms = b.rate_span_ms
  FROM usage_rate_before_041 AS b WHERE deleted_usage.id = b.id;
```

A daemon from this version measures new calls with the new rule either way; the table only
brings back the rows that existed before the upgrade.

What proves it: `usage.RateSample` (`internal/usage/usage.go`) is the only rule, with
`TestRateSampleIsOverTheWholeCall`; the span's start is the provider dispatch
(`internal/app/assistant_round_dispatch.go`), with
`TestRateSpanStartsAtTheDispatchNotAtMessageStart`,
`TestRateSpanStartsAtTheRetryNotAtTheRefusedAttempt` and
`TestRateSpanKeepsMessageStartWithoutADispatchOfItsOwn`
(`internal/app/rate_span_dispatch_test.go`);
`TestAssistantRoundRateIsOverTheWholeCall` and
`TestACPRateIsOverAllSegmentsOfThePrompt` (`internal/app/assistant_round_test.go`);
`TestUsageSummaryRateIsOverWholeCalls` (`internal/store/usage_test.go`) and
`TestUsageRateBackfillMeasuresOldRowsOverTheWholeCall`,
`TestUsageRateBackfillBacksUpEveryReplacedSampleOnce` and
`TestUsageRateMigrationOpenIsFastOnHundredThousandsOfRows`
(`internal/store/usage_recompute_test.go`);
`TestSpeedIsTheLastSettledCall` and `TestSpeedAverageIsTheDaemons`
(`internal/tui2/app/speed_sample_test.go`).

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
