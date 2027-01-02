# Notifications in the terminal

The terminal UI is one of the clients of the daemon's notification router
([notifications.md](notifications.md) explains what is sent, where and when). It does three things:

1. It **reports whether you are looking at it**, so "Only when I'm away" works.
2. It **shows the notifications the router addresses to it**, through the terminal's own
   notification escape, or the system's notifier, and stays quiet while you are looking at it.
3. It has the **Notifications page** in `/settings`, which edits the same daemon-stored settings as
   the web UI's Notifications tab.

## Opening the page

`/settings`, then the first row, **Notifications**; or type `/settings notifications`. Esc goes back
to the settings list. While the settings are managed the row says so: its value reads
`open · managed`.

```text
────────────────────────────────────────────────────────────────────────────────
Settings › Notifications   shared with the web UI

Where
  Terminal               ● kitty notifications · 1 terminal open
  Phone                  ● 1 phone
  ntfy                   on   ntfy.sh · yazi-k7f2q9
  Gotify                 off
  This browser           set in each browser

What                     Browser  Terminal  Phone  ntfy  Gotify
  Sandbox prompt         [x]      [x]       [x]    [x]    ·      default
› Agent is blocked       [ ]      [x]       [x]    [ ]    ·
  Agent needs input      [ ]      [ ]       [x]    [ ]    ·
  Agent finished a task  [ ]      [ ]       [x]    [ ]    ·
  Turn finished          [ ]      [ ]       [x]    [ ]    ·
  Turn failed            [ ]      [ ]       [x]    [ ]    ·
  · means that output is off.

When
  Only when I'm away     on
  Quiet hours            off   23:00–08:00
  Agent notifications    6 an hour per session



  ↑↓ move · ←→ column · Space toggle · Enter edit · t test · Esc back
────────────────────────────────────────────────────────────────────────────────
```

The capture uses the test sample's six events, so `TestNotificationsCapturesInTheDocsAreCurrent`
(`internal/tui2/app/panels/notifications_docs_test.go`) can keep it current. Today's daemon lists
two more, *Spec waiting for your review* and *Usage limits*; the longer label widens the label
column, and the matrix of a fresh install then ends like this at 80 columns (ntfy and Gotify off):

```text
  Turn failed                   [ ]      [ ]       [x]     ·     ·
  Spec waiting for your review  [ ]      [ ]       [x]     ·     ·
  Usage limits                  [ ]      [ ]       [ ]     ·     ·
    90%, 100%, fallback
  · means that output is off.
```

The page has the web UI's three sections with the same names:

- **Where** - *Terminal* (this terminal's method and how many terminals the daemon has heard
  from), *Phone* (how many signed-in phones registered for [push notifications](notifications.md#phone),
  or "no phone yet"), *ntfy*, *Gotify*, and *This browser* ("set in each browser": the browser's permission
  belongs to the browser, so it is only a note here).
- **What** - one row per event and one column per output. The rows and the columns come from the
  daemon's list (`notifications.settings.get` -> `catalog`), in its order, so an event the daemon
  adds later shows up without a terminal update. A `·` instead of `[ ]` means that output is off
  under *Where*: the cell keeps its value but cannot be changed until the output is on. A row may
  carry the daemon's hint after its label: *Usage limits* reads `90%, 100%, fallback`, the points
  where it fires: a plan window at 90% and at 100% (see
  [usage.md](usage.md#the-usage-limits-notification)), and a switch to the quota fallback model
  (see [quota-fallback.md](quota-fallback.md#notifications)). The hint moves to its own
  line when the table or the narrow page leaves no room for it (`TestNotificationsShowTheCategoryHint`,
  `internal/tui2/app/panels/notifications_test.go`).
- **When** - *Only when I'm away*, *Quiet hours* (sandbox prompts still notify), and how many
  notifications an agent may send per session per hour.

## Managed by home-manager

While `pinned.notifications` is set in home-manager, the whole settings object
is config.json's and `notifications.settings.put` is refused (see
[What locked means](home-manager.md#what-locked-means)). The
page shows it instead of letting you fight the refusal:

- A banner under the title reads **Managed by home-manager in config.json**.
- Every control that would change something answers with the daemon's own
  sentence - *notification settings are managed by config.json
  (home-manager); change them there and reload* - and sends no patch: Space on
  a toggle or a matrix cell, Enter on an output (the ntfy/Gotify form never
  opens), quiet hours and the per-hour rate included.
- **Send test keeps working**: `t` still sends the real test to the output
  under the cursor; the lock is about writing, not about seeing.
- The hint row drops the editing keys it cannot honour (`↑↓ move · t test ·
  Esc back`).

The flag arrives as `managed` on `notifications.settings.get`; a daemon from
before it leaves the page exactly as before. Pinned by
`TestManagedNotificationsBannerPaints`, `TestManagedNotificationsPageRefusesEveryPatch`,
`TestManagedNotificationsPageStillSendsTests` and
`TestManagedNotificationsPageHint` (`internal/tui2/app/panels/notifications_managed_test.go`)
and `TestNotificationsPageCarriesTheManagedFlag`
(`internal/tui2/app/managed_tui_test.go`).

| Key | Does |
| --- | --- |
| Up / Down | move between rows |
| Left / Right | in the table, move between columns; on *Agent notifications*, step the number |
| Space | switch ntfy / Gotify, or the table cell, or the away and quiet-hours rows |
| Enter | on ntfy / Gotify open the form; on *Quiet hours* type `HH:MM-HH:MM`; on *Agent notifications* type a number (1-120); in the table, same as Space |
| t | send a test to the output under the cursor |
| Esc | close a field, then the form, then go back to the settings list |

Everything you change is sent to the daemon at once (`notifications.settings.put`, one patch per
key press) and the page repaints from the daemon's answer. A refusal ("ntfy needs a topic") is
shown on the page and nothing changes. A change made in the web UI or another terminal arrives as
the daemon's `notifications.settings` event and repaints the open page without a reload.

### Narrow terminals

Below the width the table needs (72 columns with today's eight event labels; the longest, *Spec waiting for your review*, sets it) the page does what the web
page does on a phone: **What** becomes one block per event with its outputs on a line, and Left / Right
still move between them. Values that do not fit next to their label wrap under it, and the key hint wraps
onto a second line. Nothing is cut off, down to about 24 columns, so you can use it over SSH from a phone.
Here is 40 columns, with the cursor on *Agent is blocked* and the Terminal column:

```text
────────────────────────────────────────
Settings › Notifications

Where
  Terminal
    ● kitty notifications · 1 terminal
    open
  Phone                  ● 1 phone
  ntfy
    on ntfy.sh · yazi-k7f2q9 · token
    stored
  Gotify                 off
  This browser
    set in each browser

What
  Sandbox prompt  default
    [x] Browser  [x] Terminal  [x] Phone
    [x] ntfy   ·  Gotify
› Agent is blocked
    [ ] Browser  [x] Terminal  [x] Phone
    [ ] ntfy   ·  Gotify
  Agent needs input
    [ ] Browser  [ ] Terminal  [x] Phone
    [ ] ntfy   ·  Gotify
  Agent finished a task
    [ ] Browser  [ ] Terminal  [x] Phone
    [ ] ntfy   ·  Gotify
  Turn finished
    [ ] Browser  [ ] Terminal  [x] Phone
    [ ] ntfy   ·  Gotify
  Turn failed
    [ ] Browser  [ ] Terminal  [x] Phone
    [ ] ntfy   ·  Gotify
  · = that output is off

When
  Only when I'm away     on
  Quiet hours
    off 23:00–08:00
  Agent notifications
    6 an hour per session

  ↑↓ move · ←→ column · Space toggle
  Enter edit · t test · Esc back
────────────────────────────────────────
```

The ntfy form at the same width:

```text
────────────────────────────────────────
Settings › Notifications › ntfy

› Server                 https://ntfy.sh
  Topic                  yazi-k7f2q9
    Anyone who knows this name can read
    your notifications
  Access token
    stored, never shown
  Titles only            on
  Hide chat details      off
  Send test              (t)

  ↑↓ move · Enter edit · Space toggle
  x clear token · t test · Esc back
────────────────────────────────────────
```

*Terminal* and *Phone* have no switch of their own, and neither has *This browser*: the columns of the
table decide which events use them (the same in the web UI). Space on the row only points you at the table.

### ntfy and Gotify

Enter on the row opens the form: *Server*, *Topic* (ntfy only), *Access token* / *App token*, *Titles
only*, *Hide chat details* and *Send test*. Each field is saved when you press Enter on it.

```text
────────────────────────────────────────────────────────────────────────────────
Settings › Notifications › ntfy

  Server                 http://192.168.1.5:8080
  Topic                  yazi
    Anyone who knows this name can read your notifications
› Access token           stored, never shown   (x) clear
  Titles only            on   no message text is sent
  Hide chat details      off   no chat name, question or text
  Send test              (t)

  ! Plain HTTP: the token is sent unencrypted

  Access token: •••••••••▏
  Enter save · Esc cancel
────────────────────────────────────────────────────────────────────────────────
```

- **A topic is suggested** when none is saved yet: `yazi-` and 24 random hex characters (from the
  operating system's random source), shown in the *Topic* row as "not saved yet" with the warning that
  anyone who knows the name can read your notifications. It is not sent until you press Enter on the
  field (which starts with it, so you can change it) or turn ntfy on with Space, which saves the topic
  together with `enabled`. The page makes one suggestion and keeps it, so what the form showed is what
  gets saved. A topic you have saved is never replaced.

```text
────────────────────────────────────────────────────────────────────────────────
Settings › Notifications › ntfy

› Server                 https://ntfy.sh
  Topic                  yazi-0123456789abcdef01234567   not saved yet
    Anyone who knows this name can read your notifications
  Access token           not set (optional)
  Titles only            on   no message text is sent
  Hide chat details      off   no chat name, question or text
  Send test              (t)

  ↑↓ move · Enter edit · Space toggle · x clear token · t test · Esc back
────────────────────────────────────────────────────────────────────────────────
```

- The **token is write-only**. It is typed as dots, sent once, and the page afterwards says only
  "stored, never shown". `x` on the token row removes it. The page never holds a token after you
  press Enter, and nothing about it is written to the transcript or the status row.
- A server that starts with `http://` while a token is stored or being typed shows
  **"Plain HTTP: the token is sent unencrypted"**, the same words as the web page.

### Send test

`t` on *Terminal* sends a test notification that targets **this terminal** (the request carries
this terminal's client id), so it lands here and not in another terminal you have open. A test
ignores focus, so you see the real escape even while you look at the terminal. The page says what
happened: sent, skipped (and why: no terminal has reported yet, the output is not set up) or
failed (with the daemon's safe error). `t` on *Phone*, ntfy or Gotify sends the real push.

## What the terminal shows

When the daemon's router addresses a notification to this terminal the TUI checks, in order:

1. It is for this terminal (`target_client_id` is this process's client id) and for the terminal
   output.
2. It is new: an event id is shown once, an event the stream replays after a reconnect is
   ignored, and one older than five minutes is dropped.
3. **Are you looking at the terminal?** If so (and it is not a test) it puts one line in the
   status row for eight seconds instead of writing an escape: "Blocked: migration - keep the old
   schema?". If you are away it uses the method below.

### The method

| Terminal | How it is recognised | Escape |
| --- | --- | --- |
| kitty | `KITTY_WINDOW_ID`, `TERM=xterm-kitty`, `TERM_PROGRAM=kitty` | OSC 99 |
| iTerm2 | `TERM_PROGRAM=iTerm.app`, `ITERM_SESSION_ID`, `LC_TERMINAL=iTerm2` (this one travels over ssh) | OSC 9 |
| WezTerm | `TERM_PROGRAM=WezTerm`, `WEZTERM_PANE` | OSC 9 |
| Ghostty | `TERM_PROGRAM=ghostty`, `TERM=xterm-ghostty`, `GHOSTTY_RESOURCES_DIR` | OSC 9 |
| rxvt-unicode, foot, mintty | `TERM=rxvt*`, `TERM=foot*`, `TERM_PROGRAM=mintty` | OSC 777 |
| anything else, on your own machine | macOS with `osascript`, Linux with `notify-send` | the system notifier |
| anything else, over SSH | - | none: the line goes into the transcript |

Because the escape is just output, it works over SSH: the terminal on your desk shows it. The
system notifier would notify the *remote* machine, so it is never used when `SSH_CONNECTION`,
`SSH_CLIENT` or `SSH_TTY` is set. `YAZI_TERMINAL_NOTIFY` overrides the choice: `osc9`, `osc777`,
`osc99`, `command` (the system notifier), `off`, or `auto` (default); use it for a terminal the
table does not know.

**In tmux** the escape is wrapped in tmux's passthrough (`ESC P tmux; ... ESC \`), which tmux
forwards only when you allow it (tmux 3.3 or newer):

```text
set -g allow-passthrough on
set -g focus-events on
```

The second line makes tmux pass focus reports through, which the next section needs. tmux changes
`TERM_PROGRAM` and sets `TERM` to its `default-terminal`, so the terminal is recognised from its own
variables (the table's second column). foot and rxvt-unicode set none, so when no variable names the
terminal, yazi asks tmux once at start which terminal its client runs in
(`tmux display-message -p '#{client_termname}|#{client_termtype}'`, the terminfo name and the
terminal's XTVERSION answer, such as `foot|foot(1.28.0)`). With several clients attached from
different terminals, tmux answers for the one it considers current.
GNU screen is not supported. Apple's Terminal and GNOME Terminal have no notification escape
and use the system notifier when you are local.

### How it knows you are looking

You are looking at a terminal when it has focus **and** you used it in the last 2 minutes: a key,
the mouse or a paste. Starting yazi and coming back to the window count too. A terminal left open
and focused stops counting two minutes after your last input; the rule is the same as in the
[browser](notifications.md#when-a-client-counts-as-active).

The terminal asks for **focus reports** (DECSET 1004) when it starts: it then hears when the window
gains or loses focus. A terminal that does not send them (or tmux without `focus-events`) is judged
by input alone. After the first focus report, input in an unfocused window does not count.

### What it will not do

- Nothing from a title or body can reach the terminal as a control character: every string is
  stripped of control characters (including ESC, BEL and the C1 range), bidirectional overrides and
  invalid UTF-8, whitespace collapses, and the title is cut to 120 and the body to 600 characters
  before it is put in an escape. In OSC 777 `;` becomes `,` (it is the field separator); an OSC 9
  message that starts with a digit gets a `yazi:` prefix (some terminals read `9;4;` as progress).
- The system notifier is started with arguments, never through a shell: the title and body are
  separate arguments (on macOS they are `argv` items of the script, not part of its text; for `notify-send` the body is escaped as markup, so `<a href>` cannot become a link), they
  follow `--`, the notifier is found once at start-up and run by its absolute path (a later change to
  `PATH` cannot swap it), the run is cut off after five seconds, and a failure says only that the notifier
  failed, not what it was given.

## Presence

The terminal tells the daemon (`notifications.presence`, kind `tui`) whether it is active, how long
it has had no input (`idle_ms`) and which session it shows: when anything changes (focus, the first
input after being away, the two minutes running out, switching session), every 20 seconds as a
heartbeat, and `active: false` when you quit. The id is stable for the
process (`tui-<pid>-<random>`). The daemon forgets a terminal after 75 seconds of silence, so a
crashed one stops counting by itself. A daemon without these methods is asked once, not every 20
seconds.

## Limits

- No notification when no terminal is open; that is what ntfy and Gotify are for
  ([notifications.md](notifications.md)).
- A terminal that supports an escape but has notifications switched off in the system still shows
  nothing: the escape cannot know.
- The terminal output is only for events whose router answer is "terminal"; whether an event
  notifies at all is the router's call.

## Where the code and the tests are

| Claim | Code | Proof |
| --- | --- | --- |
| Escape chosen per terminal, tmux, ssh, override | `internal/tui2/app/termnotify/termnotify.go` (`Detect`) | `TestDetectPerTerminal`, `TestDetectFallsBackToTheSystemNotifierOnlyLocally`, `TestDetectOverride`, `TestDetectInTmuxWrapsTheEscape`, `TestDetectAsksTmuxForTheClientTerminal`, `TestParseTmuxClient` (`internal/tui2/app/tmux_pane.go`, `queryTmuxClient`) |
| Sanitising, length caps, exact bytes, tmux wrap | `Sanitize`, `Plan.Encode`, `TmuxWrap` | `TestSanitize`, `TestSanitizeCapsLength`, `TestEncodeNeverCarriesControlCharactersFromTheText`, `TestEncodeExactBytes`, `TestEncodeOSC777SemicolonsCannotSplitFields`, `TestTmuxWrap` |
| Fallback runs with arguments, with a timeout | `Plan.Argv`, `Exec` | `TestArgvNeverBuildsAShellLine`, `TestExecPassesArgumentsVerbatimWithoutAShell`, `TestExecTimesOut`, `TestExecReportsFailureWithoutTheCommandLine`, `TestNotifySendBodyIsEscapedAsMarkup`, `TestSystemNotifierIsRunByTheAbsolutePathResolvedOnce` |
| Target, focus gate, test ignores focus, dedupe, stale, ssh | `internal/tui2/app/notify_root.go` | `TestTerminalNotificationBackgroundKitty`, `...PerEmulator`, `...FocusedShowsANotice`, `...UsesKeysWhenFocusIsNotReported`, `TestTerminalTestNotificationIgnoresFocus`, `...IgnoresOtherTargetsAndOutputs`, `...DedupesReplaysAndStale`, `...SanitisesBeforeWriting`, `...FallsBackToTheSystemNotifier`, `...NeverRunsTheNotifierOverSSH` |
| Focus reports | `internal/tui2/term/key.go`, `tty_unix.go` | `TestDecoderFocusReports`, `TestDecoderFocusAmongKeys`, `TestDecoderFocusSplitAcrossReads`, `TestFocusReportingModes` |
| Presence | `internal/tui2/app/notify_presence.go` | `TestPresenceKeyWindow`, `TestPresenceFocusedButUntouchedGoesAway`, `TestPresenceFocusedReportsAwayWhenTheWindowEnds`, `TestPresenceReportsToADaemonWithoutIdle`, `TestMouseReachesPresence`, `TestLeavingTheEditorReachesPresence`, `TestPresenceFocusOverridesKeys`, `TestPresenceReportFields`, `TestPresenceReportsChangesAndHeartbeats`, `TestPresenceRunLoop`, `TestPresenceStopSendsGoodbye`, `TestRootReportsPresenceAndSaysGoodbyeOnClose` |
| The page: keys, patches, catalog rows, masked token, http warning | `internal/tui2/app/panels/notifications.go`, `app/commands_notifications.go` | `TestNotifications*` in `panels/notifications_test.go` and `commands_notifications_test.go`; nothing clipped from 24 to 120 columns: `TestNotificationsNothingIsClippedOnNarrowTerminals` |
| Esc goes back one step: field, form, page | `Notifications.SteppedBack`, `internal/tui2/app/root_key.go` (`steppedBack`) | `TestNotificationsEscStepsBackOneAtATime` (`internal/tui2/app/commands_notifications_test.go`) |
| The captures above | the page's own paint | `TestNotificationsCapturesInTheDocsAreCurrent` |
