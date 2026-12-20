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
| Done | a quiet divider in the transcript | `◆ Context compacted 182k → 24k tokens · 1m 12s · Summary ▸` |
| Failed | a two-line row | `◆ Compaction failed · <reason>` (first line of the error, trailing dots trimmed) and `Nothing was removed from the conversation · run /compact to try again` |
| Stopped | one quiet line | `◆ Compaction stopped · the conversation is unchanged` |

## When automatic compaction starts

A background compaction starts once the context reaches a share of the model's context window.
That share is the **Auto-compact at** row directly under **Auto-compaction** in both clients: a
percentage shown like `75%`, moving in steps of 5 from 10 to 95, with the hint *Share of the
context window*. It is disabled while **Auto-compaction** is off, and shows the managed lock when
home-manager pins it (`settings.preferences.compaction_threshold_percent`).

The value is the `compaction_threshold_percent` UI preference (integer 10–95, default 75;
validated in `internal/uiprefs/schema.go`). The daemon's proactive trigger is
`max(min(window * percent / 100, hard - 1), 1)`: 60% of a 200000-token window fires at 120000
tokens, and a percentage that lands above the hard budget is clamped to `hard - 1`
(`proactiveCompactionThreshold` and `currentProactiveCompactionThreshold` in
`internal/app/compaction_summary.go`). The blocking trigger near the full window is unchanged.
A session can override the global value through `session.settings`
(`SessionSettingsRequest.CompactionThresholdPercent`, applied by `applyRuntimeSettings` and
resolved by `runtimePreferences` in `internal/app/runtime_settings.go`); like every other
automatic trigger, it does not run for a model whose context window is unknown.

Tests: `TestCompactionThresholdUsesConfiguredPercent`,
`TestCompactionThresholdAboveHardBudgetClampsToHardMinusOne`,
`TestCompactionThresholdDefaultIs75`, `TestCompactionThresholdValidationRejectsOutOfRange` and
`TestCompactionThresholdSessionOverrideBeatsGlobal` in `internal/app/compaction_output_budget_test.go`,
and `TestCompactionThresholdPercentPreference` in `internal/uiprefs/schema_test.go`.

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

`Summary ▸` is the fold. In Details mode (the default) a click on the divider opens what the model
now remembers (`What the model now remembers` and the durable summary) and a second click folds it.
Collapsed mode shows the headline alone; Expanded mode (the expand key, `Ctrl+O` by default) opens
every summary. The row is read-only text plus the click: the TUI has no per-row focus, so there is
no Enter-on-a-row.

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
