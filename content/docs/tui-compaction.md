# Compaction in the terminal UI

Compaction replaces older conversation with a summary so the session fits the model's window. The
web UI and the TUI show it with the same words and the same five states, so a user never learns
one client's version (the web page is described in [docs/web-ui.md](web-ui.md#compaction)). The daemon
decides what is happening; the clients only word it.

| State | Where | Wording |
| --- | --- | --- |
| Background checkpoint | the activity line above the composer, beside the turn's own state | `◆ Compacting in the background · part 3 of 8 · 0:41` |
| Before the next step | the activity line replaces `working`; a live row in the transcript | `Compacting before the next step · 0:12` and `Summarizing older messages · part 5 of 8 · the agent continues as soon as it is done` |
| Manual `/compact` | the activity line and a live row | `Compacting context · 0:12` and `Summarizing older messages · part 2 of 4` |
| Done | a quiet divider in the transcript | `◆ Context compacted 182k → 24k tokens · 1m 12s · Summary ▸`; `Extract only ▸` instead of `Summary ▸` when no model could write the summary |
| Failed | a two-line row | `◆ Compaction failed · <reason>` (first line of the error, trailing dots trimmed) and `Nothing was removed from the conversation · run /compact to try again` |
| Stopped | one quiet line | `◆ Compaction stopped · the conversation is unchanged` |

## When automatic compaction starts

A background compaction starts once the context reaches a share of the model's context window.
That share is the **Auto-compact at** row directly under **Auto-compaction** in both clients: a
percentage shown like `75%`, moving in steps of 5 from 10 to 95, with the hint *Share of the
context window*. It is disabled while **Auto-compaction** is off, and shows the managed lock when
home-manager pins it (`pinned.compaction_threshold_percent`).

The value is the `compaction_threshold_percent` UI preference (integer 10–95, default 75;
validated in `internal/uiprefs/schema.go`). The daemon's proactive trigger is
`max(min(window * percent / 100, hard - 1), 1)`: 60% of a 200000-token window fires at 120000
tokens, and a percentage that lands above the hard budget is clamped to `hard - 1`
(`proactiveCompactionThreshold` and `currentProactiveCompactionThreshold` in
`internal/app/compaction_summary.go`). The percentage is the trigger itself.

The part of the conversation kept verbatim is `max(min(default target, (trigger + 1) / 2),
8192)`, where the default target is normally 36384 tokens. The kept part therefore shrinks with
the trigger instead of jumping: on a 200000-token window 18% keeps 18000 and 19% keeps 19000,
where both used to keep 36384 (which made every percentage below 18% behave the same and fire
again on the next message; `proactiveRetainedTarget`). A 32000-token window already has a
default target of 12000, and 75% keeps 12000 there. The 8192 floor can exceed a very small
trigger (32000 at 10%); such a checkpoint cannot get below its trigger and declines rather than
looping. When the kept part was lowered, a newest turn already at or above the trigger also
skips the background checkpoint.

After a checkpoint, another background one starts only once the part it could newly summarize
(messages after the newest compaction) has grown by at least `max(2048, trigger/4)` tokens.
The same growth is required after a failed checkpoint, but that wait is
`max(2048, min(trigger/4, (hard - trigger)/4))` so it still fits below the hard budget; a
cancelled checkpoint sets no wait. The trigger and the growth after a checkpoint are tokens as the
chat's model counts them, see [How yazi knows the size](compaction.md#how-yazi-knows-the-size). When
the model counts more than yazi estimates, the growth has to be at least as much as the kept part, so
that a low percentage does not summarize every few messages. The wait after a failed one goes by the provider's count and the plain estimate of newer text. A
background checkpoint makes at most three summary attempts.

This matters because a request carries fixed overhead the transcript does not: the system
prompt and the tool definitions. The daemon notes their size with every reply
(`request_estimate`). When that overhead alone is at or above the trigger, the percentage is
below what every request already costs: no background compaction fires on every message, the
daemon says so once per session, and only more context (the same growth rule) lets another one
start. Blocking compaction near the full window is never held back by any of this. At 75% the
trigger and the kept part are unchanged on all four windows.

| Window | 10% before | 10% after | 75% before and after |
| --- | --- | --- | --- |
| 32000 | fires at 12001, keeps 12000 | fires at 3200, keeps 8192 | fires at 23999, keeps 12000 |
| 128000 | fires at 36385, keeps 36384 | fires at 12800, keeps 8192 | fires at 96000, keeps 36384 |
| 200000 | fires at 36385, keeps 36384 | fires at 20000, keeps 10000 | fires at 150000, keeps 36384 |
| 1000000 | fires at 100000, keeps 36384 | fires at 100000, keeps 36384 | fires at 750000, keeps 36384 |

The table is the logged matrix in `TestProactivePercentTable`.

A session can override the global value through `session.settings`
(`SessionSettingsRequest.CompactionThresholdPercent`, applied by `applyRuntimeSettings` and
resolved by `runtimePreferences` in `internal/app/runtime_settings.go`); like every other
automatic trigger, it does not run for a model whose context window is unknown.

Tests: `TestCompactionThresholdUsesConfiguredPercent`,
`TestCompactionThresholdAboveHardBudgetClampsToHardMinusOne`,
`TestCompactionThresholdDefaultIs75`, `TestCompactionThresholdValidationRejectsOutOfRange` and
`TestCompactionThresholdSessionOverrideBeatsGlobal` in `internal/app/compaction_output_budget_test.go`,
`TestCompactionThresholdPercentPreference` in `internal/uiprefs/schema_test.go`, and the
before/after table plus the lowered-tail tests in
`internal/app/compaction_proactive_target_test.go`,
`internal/context/controller/proactive_percent_test.go` (including the six-shape growth
bounds, the retry below the hard budget and the cancelled checkpoint) and
`internal/session/proactive_growth_test.go`.

## Per-model settings

One model can carry its own threshold and its own summary model: a big model can
compact earlier, and a cheaper model can write the summary. The same two fields
exist as a preference (`model_compaction`, keyed `<provider>/<model>`, edited
from **Settings > Model > Compaction** in the web and the **Compact <model>**
rows of `/settings` in the terminal) and in `config.json`:

```json
{
  "models": {
    "anthropic/claude-sonnet-4-6": {
      "compaction": {
        "threshold_percent": 70,
        "summary_model": "anthropic/claude-haiku-4-5"
      }
    }
  }
}
```

A field set in `config.json` wins over the preference and is shown as managed
(`model_compaction_managed` in the daemon's answer;
`TestUIPreferencesAnswersModelCompactionMetadata` in
`internal/app/model_compaction_test.go`). **Add model** (**Add a model** in the
web) creates a row; both lists of models can be searched by name, model id or
provider (`web/src/lib/selectsearch.ts` for the web). In the web the limit is
the same − / + control as the global one: until it is changed it shows the
global value, muted, and the arrow beside a changed one goes back to it
(`web/tests/ui_settings.test.ts`). A row's remove action
drops it; a managed row cannot be removed (`TestModelCompactionWriteRefusesManagedField`,
`TestModelCompactionPanelEditsAndRemoves` in `internal/tui2/app/commands_compaction_test.go`).

The threshold resolves **chat > model > global**: a value set on this chat
through `session.settings` wins, then the current model's entry, then the global
`compaction_threshold_percent` (75% when nobody set anything). The daemon's
`runtimePreferences` still fills the global value into the chat's field for
clients that show one number; `compactionThresholdPercent` reads the stored chat
row itself, so "set on this chat" stays distinguishable from "inherited"
(`TestCompactionThresholdPrecedence`, `TestCompactionThresholdModelUnsetBehavesAsToday`,
`TestModelConfigCompactionWinsOverPreference` in `internal/app/model_compaction_test.go`).

The summary model is resolved at every compaction from the session's current
model, so switching models mid-chat picks up the new model's setting
(`TestSummaryModelResolvesPerCompaction`). It is reached through the normal
credential path; if its provider is unavailable, the request fails, or its
known context window cannot fit the summary request, the chat's own model
writes the summary and one notice says so
(`TestSummaryModelUsesChosenModel`, `TestSummaryModelFailureFallsBackOnce`,
`TestSummaryModelContextWindowMustFit`, `TestSummaryModelUnavailableIsReported`).
A cancelled compaction never falls back
(`TestCancelledCompactionNeverFallsBack`). Deciding this makes no request
beyond the summary's own - the context window is catalog metadata - and a
failed summary model costs one attempt before the chat's model takes over
(`TestSummaryModelUsesChosenModel` and `TestSummaryModelFailureFallsBackOnce`
count provider requests). A plugin compaction seam still replaces the
summarizer, so a seam's choice keeps precedence over a per-model summary model
(`internal/app/session_runtime.go` builds the per-model summarizer first and
then assigns `session.NewCompactionSummarizer(compactionSeam, ...)` over it;
`internal/session/compaction_seam_test.go`).

## The agent keeps working

An automatic checkpoint runs **beside** the active turn. The turn keeps streaming, running tools and
printing into the transcript; the checkpoint is a part of the activity line and puts nothing in the
transcript until it ends (the elapsed clock and the part count tick in place). Only the overflow
and compact-before-dispatch paths make the next step wait, and only then does the line say
`Compacting before the next step` and show the live row. The daemon marks those events
`blocking`; an event without it is a background checkpoint (`internal/tui2/host/daemon.go`,
`daemonCompaction`; the wording is chosen in `internal/tui2/app/root_events.go`,
`showCompactionProgress`, and `internal/tui2/app/root_status.go`, `CompactionStatus.text`).

`part N of M` appears only once the daemon reports how many parts there are; until then, and
whenever the count is unknown, there is no part text at all. The clock is `m:ss`, and `h:mm:ss`
from an hour.

A checkpoint can turn into a wait: when the next step needs the context and a checkpoint is
already running, the daemon marks a later event `blocking`. From then on the line says
`Compacting before the next step` and the live row appears, and the checkpoint's own progress does
not switch it back. If a snapshot reports no compaction and no running turn while one is shown (its
end was lost across a reconnect), the status is cleared.

## The done divider and its summary

Counts read `950`, `12.3k`, `23.4k`, `182k`, `1.5M`; durations round to the nearest second (`<1s`,
`8s`, `1m 12s`, `1h 02m`), the same as the web page. The divider shows only figures the client really has:

- **before** comes from the daemon's compaction event (or the durable entry, for history);
- **after** is the context size the daemon reports right after the compaction, read once; it is left
  out when the read fails or is not smaller than before;
- **duration** is measured by the client from the start event to the end event. A client that
  attached mid-compaction, and every compaction loaded from history, shows no duration.

`Summary ▸` (or `Extract only ▸`) is the fold. In Details mode (the default) a click on the divider opens what the model
now remembers (`What the model now remembers` and the durable summary) and a second click folds it.
Collapsed mode shows the headline alone; Expanded mode (the expand key, `Ctrl+O` by default) opens
every summary. The row is read-only text plus the click: the TUI has no per-row focus, so there is
no Enter-on-a-row.

## Your messages under the summary

A summary is the model's retelling, so yazi also keeps what you typed yourself. The opened row
lists those messages under the summary, oldest first, as you wrote them, and the model reads the
same list after the compaction. There is nothing to turn on, and the closed row looks as before.

```
◆ Context compacted · Summary ▾
  What the model now remembers
  The user is redesigning the checkout into one page.

  Your messages · 84
  • Redesign the checkout. Today it's three pages, I want one page.
  • Don't touch anything under payments/ without asking me first.
  • Start with the address step only.
  … show 78 more
  • and round per line, not on the total
  • check that against an order with three different rates
  • good, ship it behind the flag
```

- With more than 8 messages you see the 3 oldest and the 3 newest. Click **show more** to see all
  of them and **show less** (at the end of the list) to fold them again. After **show more**
  nothing above the clicked line moves, so you read on from there, even at the bottom of the chat.
  After **show less**, **show more** is back under the pointer, or as near as the length of the
  chat allows.
- A click on a message does nothing, so the row stays open. A click on the headline or the summary
  still closes the row.
- Line breaks and indentation are kept. A long message is shortened and ends in `… [cut]`; the
  model can open it in full.
- The list has a size limit. In a very long chat the line `47 older messages left out for space`
  says how many of the oldest no longer fit.
- Expanded mode (`Ctrl+O`) shows every message, without a **show more** line. Overview mode shows
  the headline alone.
- A compaction made by an older yazi, or one in a chat where you typed nothing, has no list.
- There is no key for **show more**; without a mouse, use Expanded mode.

The web UI shows the same list ([docs/web-ui.md](web-ui.md#compaction)). The terminal lays it out
in `internal/tui2/app/transcript/compaction.go` (`keptLines`) and keeps the clicked line in place
in `internal/tui2/app/scroll_follow.go` (`toggleKept`); `internal/tui2/app/kept_test.go`,
`internal/tui2/app/transcript/kept_test.go` and `internal/tui2/host/kept_test.go` pin both.

## Failures and stops

A failure is a warning for a background checkpoint (the daemon sets `error_severity: warning`) and
an error for a manual `/compact`; both say that nothing was removed from the conversation. The
retry is the `/compact` command the row names; there is no retry key. A compaction that ends with
neither a summary nor an error changed nothing: a background one leaves no trace, a live row turns
into `Nothing needed compacting · the conversation is unchanged`.

There is no way to stop a background compaction from the terminal: the daemon has no method for it,
so the TUI offers none. When the daemon reports a compaction as aborted (a cancelled context), it
settles into the stopped line.

## Tests

`internal/tui2/app/compaction_test.go` covers every state, the replayed and stale terminals, the
after-token rules and the click; `internal/tui2/app/transcript/compaction_test.go` pins the exact
rows; `internal/tui2/host/daemon_test.go` (`TestDaemonProjectsCompactionBlockingAndEntry`) pins the
projection.
