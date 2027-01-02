# Keybindings

Yazi reads your keybindings from one file and every hint in the interface - the
footer, the help table, the queued-message block, the new-output note, every
modal panel - is drawn from the same set. What you see is what fires.

## Where the file lives

The TUI reads `keybindings.json` from the state directory at start-up:

- default: `~/.local/state/yazi/keybindings.json`
- honouring `XDG_STATE_HOME`: `$XDG_STATE_HOME/yazi/keybindings.json`
- with Home Manager: `programs.yazi-agent.ui.keybindings` writes the file for
  you; see [Home Manager](home-manager.md).

A missing file leaves the built-in defaults in place, silently: that is the
normal case. A file that is there but cannot be read or parsed - a trailing
comma, a truncated edit, a permission problem - prints one warning on stderr
naming the file and the error, and the built-in defaults take over:

```
Yazi: /home/you/.local/state/yazi/keybindings.json: invalid character '}' looking for beginning of object key string; the file is ignored
```

One broken file warns once, even though the state directory and the XDG
fallback can name the same path. Keys that cannot be parsed are skipped, so
one unknown spelling cannot disable the rest of the file.

## File shape

The file maps an action id to the list of keys that trigger it:

```json
{
  "tui.viewport.follow": ["ctrl+f"],
  "app.message.navigateOlder": ["alt+left", "ctrl+b"]
}
```

Key names are lowercase, joined with `+`. Modifiers are `ctrl`, `alt` (or
`option`), `shift`, and `super` (or `cmd`). The key itself is a single
letter, digit or punctuation character, or one of `up`, `down`, `left`,
`right`, `home`, `end`, `pageup`, `pagedown`, `insert`, `delete`,
`backspace`, `tab`, `enter` (or `return`), `escape` (or `esc`), `space`, and
`f1` through `f12`.

With Shift on a digit or punctuation key, write the key, not the character:
`alt+shift+7`, `alt+shift+/`, `alt+shift+\\` (in JSON). Most terminals,
and tmux with `extended-keys`, report that press as the character Shift makes
(`Alt+&`, `Alt+?`), while the kitty keyboard protocol reports the key with
Shift; both match the binding, and so does a binding that names the character
(`alt+&`). The character is read from a US keyboard layout (`&` is
`Shift+7`). On another layout the shifted symbols sit on other keys: bind the
character your terminal sends instead, with the modifiers it reports. For
`Alt+Shift+7` on a Turkish Q layout that is `alt+/` where the terminal drops
Shift (the legacy Alt prefix, tmux) and `alt+shift+/` where it reports it.
The same rule holds in the prompt editor's `tui.editor.*` and `tui.input.*`
bindings.

## A listed action replaces its defaults

Every action ships with default keys (table below). When you list an action,
your keys **replace** all of its default keys - the old chord stops working,
and the hints change with it. A key you bind is also removed from every other
action it contends with, so a user key always wins where both would fire.

Actions are grouped into scopes by the part of the interface that listens to
them: the global table (application and viewport keys), `tui.select.*` for
list and menu navigation, `app.tree.filter.*` for the session tree's filters,
and the `tui.editor.*` / `tui.input.*` editing keys. Two actions in the same
scope never share a chord. Actions in different scopes can: the menu's
`tui.select.confirm` and the composer's `tui.input.submit` both use `Enter`,
because the menu is open exactly when the composer is not taking the key.
Rebinding one keeps the other working in its own place, and each hint names
the same chord its handler waits for.

A chord that the global table shares with a modal scope belongs to the panel
only while that panel is up and its scope actually claims the key
(`Root.panelClaims`, `internal/tui2/app/root_key.go`;
`TestSharedQuitChordsFireFromPanelsThatDoNotClaimThem`). In practice:
`Ctrl+D` and `Ctrl+Q` quit, and `Ctrl+O` cycles the transcript detail, from
everywhere - including while any panel other than the session tree is open.
Only inside the session tree panel do `Ctrl+D` and `Ctrl+O` act on the
filters the panel's footer advertises (`app.tree.filter.default` and
`app.tree.filter.cycleForward`); before the keymap existed the same press
quit the app from inside the tree and left those advertised filter keys
dead. Press them with no panel open and they quit and cycle exactly as
always. The detail chord (`app.tools.expand`) never changes the transcript
from inside the session tree, even when it is rebound away from the tree's
filter cycle: there it does nothing, and the footer names the tree's own keys
(`TestDetailChordDoesNotFireBehindTheSessionTree`).

For example, rebinding `tui.viewport.follow` to `ctrl+f` retires the built-in
`Ctrl+Shift+Down` chord and the new-output note then shows `Ctrl+F`. This
applies to the editor actions too (`tui.editor.*`, `tui.input.*`).

On macOS the follow action also accepts `Alt+Shift+Down` (shown as
`Option+Shift+Down`), because macOS terminals do not report
`Ctrl+Shift+arrows`; the hint names that chord there, and `Ctrl+Shift+Down`
keeps working on every platform.

## Undo and redo

`Ctrl+Z` undoes the composer draft (`Ctrl+-` and `Ctrl+_` do the same), and
`Ctrl+Shift+Z` redoes what undo took back. Both chords can be rebound with the
`tui.editor.undo` and `tui.editor.redo` action ids.

One undo step is one edit gesture, not one keystroke:

- a run of typing is grouped into words, so Ctrl+Z takes back the last word
  rather than the last character, and a space starts a new group;
- deleting a selection with the mouse or the keyboard, a backspace, a word or
  line deletion, and replacing a selection by typing are each one step;
- a paste (bracketed paste or Ctrl+Y) is one step, so Ctrl+Z removes it whole;
- recalling an older draft from history can be undone back to what you had
  typed.

`Ctrl+Y` is not redo: it pastes the most recently deleted text (the same ring
`Ctrl+K` and `Ctrl+U` feed). Keep redo on `Ctrl+Shift+Z`.

One terminal caveat: a terminal that does not report Shift on `Ctrl`+letter
chords sends the same byte for `Ctrl+Z` and `Ctrl+Shift+Z`, so undo fires for
both presses and redo stays unreachable. Terminals that support the kitty
keyboard protocol or xterm's modifyOtherKeys mode 2 (including tmux
passthrough) distinguish the two and redo works as documented.

## Defaults

The table is generated from the code, and a test
(`TestKeybindingsDocMatchesDefaults`) fails when the documentation and the code
drift apart.

<!-- BEGIN generated default bindings -->
| Action | macOS | Linux and other |
|---|---|---|
| app.agents.back | Left | Left |
| app.agents.delete | Ctrl+X | Ctrl+X |
| app.agents.endpoint | Ctrl+E | Ctrl+E |
| app.agents.new | Ctrl+N | Ctrl+N |
| app.clear | Ctrl+C | Ctrl+C |
| app.clipboard.pasteImage | Option+v / Ctrl+V | Alt+v / Ctrl+V |
| app.editor.external | Ctrl+G | Ctrl+G |
| app.exit | Ctrl+D / Ctrl+Q | Ctrl+D / Ctrl+Q |
| app.goal.focus | Option+g | Alt+g |
| app.input.clear | Esc | Esc |
| app.message.followUp | Option+Enter | Alt+Enter |
| app.message.moveEarlier | Ctrl+Option+Up | Ctrl+Alt+Up |
| app.message.moveLater | Ctrl+Option+Down | Ctrl+Alt+Down |
| app.message.navigateNewer | Option+Down | Alt+Down |
| app.message.navigateOlder | Option+Up | Alt+Up |
| app.message.steer | Ctrl+Enter | Ctrl+Enter |
| app.model.favorite | Ctrl+F | Ctrl+F |
| app.model.select | Ctrl+L | Ctrl+L |
| app.prompt.stash | Ctrl+S | Ctrl+S |
| app.providers.add | Ctrl+P | Ctrl+P |
| app.queue.steerNext | Option+i | Alt+i |
| app.spec.open | Option+s | Alt+s |
| app.tools.expand | Ctrl+O | Ctrl+O |
| app.tree.filter.all | Ctrl+A | Ctrl+A |
| app.tree.filter.cycleBackward | Ctrl+Shift+O | Ctrl+Shift+O |
| app.tree.filter.cycleForward | Ctrl+O | Ctrl+O |
| app.tree.filter.default | Ctrl+D | Ctrl+D |
| app.tree.filter.labeledOnly | Ctrl+L | Ctrl+L |
| app.tree.filter.noTools | Ctrl+T | Ctrl+T |
| app.tree.filter.userOnly | Ctrl+U | Ctrl+U |
| tui.editor.bufferEnd | Ctrl+End | Ctrl+End |
| tui.editor.bufferStart | Ctrl+Home | Ctrl+Home |
| tui.editor.cursorDown | Down | Down |
| tui.editor.cursorLeft | Left / Ctrl+B | Left / Ctrl+B |
| tui.editor.cursorLineEnd | End | End |
| tui.editor.cursorLineStart | Home / Ctrl+A | Home / Ctrl+A |
| tui.editor.cursorRight | Right / Ctrl+F | Right / Ctrl+F |
| tui.editor.cursorUp | Up / Ctrl+P | Up / Ctrl+P |
| tui.editor.cursorWordLeft | Option+Left / Ctrl+Left | Alt+Left / Ctrl+Left |
| tui.editor.cursorWordRight | Option+Right / Ctrl+Right / Option+f | Alt+Right / Ctrl+Right / Alt+f |
| tui.editor.deleteCharBackward | Backspace / Shift+Backspace / Ctrl+H | Backspace / Shift+Backspace / Ctrl+H |
| tui.editor.deleteCharForward | Delete | Delete |
| tui.editor.deleteToLineEnd | Ctrl+K | Ctrl+K |
| tui.editor.deleteToLineStart | Ctrl+U | Ctrl+U |
| tui.editor.deleteWordBackward | Option+Backspace / Ctrl+Backspace / Ctrl+Shift+Backspace / Ctrl+W | Alt+Backspace / Ctrl+Backspace / Ctrl+Shift+Backspace / Ctrl+W |
| tui.editor.deleteWordForward | Option+Delete / Ctrl+Delete / Option+d | Alt+Delete / Ctrl+Delete / Alt+d |
| tui.editor.pageDown | Shift+PageDown | Shift+PageDown |
| tui.editor.pageUp | Shift+PageUp | Shift+PageUp |
| tui.editor.redo | Ctrl+Shift+Z | Ctrl+Shift+Z |
| tui.editor.selectAll | Ctrl+Shift+A | Ctrl+Shift+A |
| tui.editor.selectBufferEnd | Ctrl+Shift+End | Ctrl+Shift+End |
| tui.editor.selectBufferStart | Ctrl+Shift+Home | Ctrl+Shift+Home |
| tui.editor.selectDown | Shift+Down | Shift+Down |
| tui.editor.selectLeft | Shift+Left | Shift+Left |
| tui.editor.selectLineEnd | Shift+End | Shift+End |
| tui.editor.selectLineStart | Shift+Home | Shift+Home |
| tui.editor.selectRight | Shift+Right | Shift+Right |
| tui.editor.selectUp | Shift+Up | Shift+Up |
| tui.editor.selectWordLeft | Option+Shift+Left / Ctrl+Shift+Left | Alt+Shift+Left / Ctrl+Shift+Left |
| tui.editor.selectWordRight | Option+Shift+Right / Ctrl+Shift+Right | Alt+Shift+Right / Ctrl+Shift+Right |
| tui.editor.undo | Ctrl+- / Ctrl+_ / Ctrl+Z | Ctrl+- / Ctrl+_ / Ctrl+Z |
| tui.editor.yank | Ctrl+Y | Ctrl+Y |
| tui.editor.yankPop | Option+y | Alt+y |
| tui.form.fieldBackward | Shift+Tab | Shift+Tab |
| tui.input.newLine | Shift+Enter / Ctrl+Shift+Enter / Ctrl+J | Shift+Enter / Ctrl+Shift+Enter / Ctrl+J |
| tui.input.submit | Enter | Enter |
| tui.input.tab | Tab | Tab |
| tui.openui.focus | Option+b | Alt+b |
| tui.select.cancel | Esc | Esc |
| tui.select.confirm | Enter | Enter |
| tui.select.down | Down | Down |
| tui.select.pageDown | PageDown | PageDown |
| tui.select.pageUp | PageUp | PageUp |
| tui.select.up | Up | Up |
| tui.viewport.follow | Option+Shift+Down / Ctrl+Shift+Down | Ctrl+Shift+Down |
| tui.viewport.pageDown | PageDown | PageDown |
| tui.viewport.pageUp | PageUp | PageUp |
| tui.viewport.top | Option+Shift+Up | Alt+Shift+Up |
<!-- END generated default bindings -->

## Limits

- Rebinding an action replaces its default keys entirely; a `keybindings.json`
  that lists only some actions keeps the defaults of every action it does not
  list. Editing around `[image #N]` tokens in the prompt has no action ids and
  cannot be rebound yet.
- All modal panels take their keys from the same table: list panels and
  dialogs move with `tui.select.up`/`tui.select.down` and confirm/cancel with
  `tui.select.confirm`/`tui.select.cancel` (Enter/Escape by default), and a
  dialog's answer rows can also be clicked with the mouse, which answers the
  row the click landed on. A dialog that opens on its own keeps the keys that
  were in flight going into the message for about a second (see
  [the sandbox prompts](sandbox.md#how-a-prompt-lists-its-answers)); a click
  on one of its rows is a deliberate act and answers at once — except in the
  moment the dialog appeared, when a click was aimed at what the screen
  showed before it did, tabbed
  panels switch tabs with `tui.input.tab`, the custom-provider form in the
  login panel walks its fields with `tui.input.tab`/`tui.form.fieldBackward`
  and is opened with `app.providers.add`, the session tree's filter keys are
  `app.tree.filter.*`, and Ctrl+C in a text prompt follows `app.clear`.
  Rebinding any of these in keybindings.json moves the key everywhere it is
  used and retires the old default; the panel hints show the new keys.
- A few keys stay literal because they are single, unmodified keys or glyphs,
  not chords: the approval prompt's `y`/`n`/`a`/`p`/`g`/`d`/`h`/`j`/`k`/`l`, the
  extension dialog's `j`/`k`, the trace consent's `h`/`l`/`y`/`n`. In a prompt
  that opens on its own they only move the highlight: Enter answers, and a second,
  different letter is taken as typing (see
  [the sandbox prompts](sandbox.md#how-a-prompt-lists-its-answers)). Also literal:
  the sandbox dialog's `y`, `Space` to activate a list row, and the `↑`/`↓`/
  `←`/`→` glyphs panel footers draw next to the keys that come from the
  table.
- Hints follow the key you bound, so their spelling changes with it: a hint
  renders through the same formatter as the table above (`keymap.Format`), so
  `PageUp` and `PageDown` are written out in full, a letter carries its
  modifier prefix (`Ctrl+K`), and an action with no key left drops its clause
  instead of naming a chord that no longer fires.
- What `tui.input.submit` and `app.message.steer` do while a turn runs follows
  the [Queue behavior](tui-queue-and-selection.md#queue-behavior-queue-or-steer)
  setting: with **Steer** the send key steers and the steer key queues.
  `/hotkeys` and `/help` show the current meaning. `app.message.followUp` always
  queues.
- `Alt+Up` and `Alt+Down` are listed under the queue keys
  (`app.message.navigateOlder`/`Newer`), and that is the whole truth: they
  browse and edit the queued messages, and with nothing queued they do
  nothing - the composer claims the chord before the editor's history
  gestures (`tui.editor.historyPrev`/`Next`) could see it, which is why those
  two editor rows have no keys in the table above.
- `Alt+i` (`app.queue.steerNext`) steers the oldest queued follow-up into the
  running turn at once, the same move as `Alt+Up` and then `Enter` on that
  row; pressing it again steers the next one. It does something only while a
  turn runs and a follow-up waits in [Queue
  mode](tui-queue-and-selection.md#queue-behavior-queue-or-steer), and the
  queue block's last row advertises it there.
- Because a replaced default is gone, rebinding an action can leave its old
  chord doing something weaker instead of nothing. Rebinding
  `tui.input.submit` away from `Enter` leaves a bare `Enter` doing nothing in
  the composer (there is no Enter-inserts-newline default), but rebinding
  `app.message.followUp` away from `Alt+Enter` leaves `Alt+Enter` inserting a
  new line in the composer - the editor still owns that chord for
  `tui.input.newLine`, it just no longer queues a follow-up
  (`keybindings_regression_test.go` pins both). Give such an action a second
  key or a new chord.
- `Left` is the back gesture (`app.agents.back` opens the session selector on
  an empty prompt) and the editor's `cursorLeft` at the same time, so the
  table lists `Left / Ctrl+B` for `cursorLeft`. The two live in disjoint
  scopes (`empty-prompt` and the editor): Root dispatches `app.agents.back`
  only on an empty prompt, where the composer is not taking keys, and hands
  every other press to the composer, which still moves the caret with the
  bare arrow. Rebinding `tui.editor.cursorLeft` does not retire the back
  gesture - the scopes do not contend (`scopeConflict`,
  `internal/tui2/keymap/keymap.go`; `TestResolveKeepsLeftWhenTheUserBindsTheEditorCursorLeft`
  and `TestLeftOpensSessionSelectorWithAUserEditorBinding`), so a
  `keybindings.json` that lists `tui.editor.cursorLeft` keeps `Left` opening
  the session selector on an empty prompt.
- The editor's buffer-edge and selection gestures are in the table above
  (`tui.editor.bufferStart`, `tui.editor.bufferEnd`, `tui.editor.select*`)
  and rebind like any other action. The prompt's editing chords are rebindable
  too: `Ctrl+A` is `tui.editor.cursorLineStart`, `Ctrl+E` is
  `tui.editor.cursorLineEnd`, `Ctrl+N` is `tui.editor.cursorDown`, `Ctrl+U` is
  `tui.editor.deleteToLineStart`, `Ctrl+K` is `tui.editor.deleteToLineEnd`, and
  `Ctrl+W` is `tui.editor.deleteWordBackward`. Listing one of those ids in
  `keybindings.json` moves the chord and retires the default
  (`TestEditorEditingChordsAreRebindable`, `internal/tui2/app/keybindings_doc_test.go`).
  What really stays fixed: `Home`/`End` and `Esc` in a fullscreen viewport
  (`Root.key`, `internal/tui2/app/root_key.go`), `Home`/`End` and the
  `←`/`→` fold arrows inside panels, the `Backspace` that edits a panel's
  search field, and `Up` restoring a parked draft. None of those has an action
  id yet, so their hint text stays plain.
- Some editor chords fire but cannot appear in the table above, because the
  table prints the *resolved* set and the app table owns the chord first. They
  are still defaults, and they still work in the composer:

  | Action | Chord | Who dispatches it first |
  |---|---|---|
  | `tui.editor.cancel` | Esc | `app.input.clear` and `tui.select.cancel` |
  | `tui.editor.cursorLineEnd` | Ctrl+E | `app.agents.endpoint` |
  | `tui.editor.cursorDown` | Ctrl+N | `app.agents.new` |
  | `tui.editor.deleteCharForward` | Ctrl+D | `app.exit` and `app.tree.filter.default` |
  | `tui.editor.historyPrev` | Alt+Up | `app.message.navigateOlder` |
  | `tui.editor.historyNext` | Alt+Down | `app.message.navigateNewer` |
  | `tui.editor.pageUp` | PageUp | `tui.viewport.pageUp` |
  | `tui.editor.pageDown` | PageDown | `tui.viewport.pageDown` |
  | `tui.input.newLine` | Alt+Enter, Ctrl+Enter | `app.message.followUp`, `app.message.steer` |

  A row is missing from the table exactly when every one of an action's default
  chords is claimed this way; the chords that survive are listed. Rebinding one
  of those actions moves the chords it still owns - listing
  `tui.editor.cursorLineEnd` in `keybindings.json` moves `End` and leaves
  `Ctrl+E` with `app.agents.endpoint`. The chord in the middle column does not
  come back to the editor by rebinding the action that dispatches first: the
  editor's defaults are pruned against the built-in table before your file is
  applied. Give the editor action a different key instead
  (`TestEveryDefaultChordAppearsInTheDocTable`, `internal/tui2/app/keybindings_doc_test.go`,
  fails if a default chord is in neither the table nor this section).
- An id that no handler claims (a typo, or an id from another version) is
  read but does nothing, and it claims nothing either: its keys are dropped
  before the defaults are merged, so it cannot take a chord away from a real
  action (`keymap.Resolve`, `internal/tui2/keymap/keymap.go`;
  `TestUnknownIdClaimsNothing`). The TUI records it in the daemon log next to
  the file (`<state dir>/daemon.log`), one line per unknown id:
  `keybindings: … binds "the.id", which no handler claims; the binding will do
  nothing`. A key name that is not a key (`"ctrl+nosuchkey"`) is skipped and
  logged the same way, naming the spelling and its action. Nothing is printed
  on the terminal when `yazi` starts; look for these with
  `grep keybindings: ~/.local/state/yazi/daemon.log`
  (`logUnmatchedKeybindings`, `cmd/yazi-runtime/interactive.go`, pinned by
  `TestLoadKeybindingsWarnsOnUnknownIds` and
  `TestLoadKeybindingsLogsKeyNamesThatAreNotKeys`).
- A `keybindings.json` that is not valid JSON is reported the same way, one
  stderr line naming the file and the parse error, and the built-in keymap
  stays in place (`loadKeybindings`, `cmd/yazi-runtime/interactive.go`,
  `TestLoadKeybindingsWarnsOnMalformedFile`). A missing file is silent: that
  is the normal case, and one broken file warns once even when the state
  directory and the XDG fallback name the same path
  (`TestLoadKeybindingsWarnsOnceWhenStateDirIsTheFallback`).
- The web interface does not read this file; its shortcuts are fixed (see
  [Web interface shortcuts](#web-interface-shortcuts)).

## Web interface shortcuts

The web UI's shortcuts are listed in its shortcuts dialog (press `?`) and are
defined in one place, `web/src/lib/keys.ts`, so the hints, the dialog and the
key handlers always agree (`web/tests/keys.test.ts` fails if a component spells
a shortcut out by hand). They cannot be rebound yet.

| Action | macOS | Other platforms |
|---|---|---|
| New conversation | ⌥N | Alt+N |
| Steer the running turn (queue a follow-up when Queue behavior is Steer) | ⌘↵ (⌃↵ works too) | Ctrl+Enter (Meta+Enter works too) |
| Send, or queue a follow-up while a turn runs (steer it when Queue behavior is Steer) | ↵ | Enter |
| New line | ⇧↵ | Shift+Enter |
| Cycle the detail mode | ⌃O (the Control key) | Ctrl+O |
| Open the shortcuts dialog | ? | ? |

## Terminal notes

- **macOS**: the `Option` key must be set to send `Alt`/`Meta` in your
  terminal (Terminal.app: *Use Option as Meta key*; iTerm2: left/right Option
  = `Esc+`), or `alt+…` bindings never arrive.
- **macOS**: `Ctrl+Shift+arrows` are not sent by Terminal.app and are claimed
  by Kitty; macOS also reserves `Ctrl+arrows` for Mission Control. That is why
  the follow default differs on macOS.
- **Linux/BSD**: chords work as written in most terminals; a few omit
  `Ctrl+Shift+letter` sequences.

The file is read when the client starts. Restart `yazi` (or start a new
client) after editing it.

## The sessions panel header

The session selector you reach with `Left` on an empty prompt, `/resume` with
no argument, or `Ctrl+N` shows the brand header above the roster. While the
cursor sits on a session other than the one this client is attached to, the
header describes that session instead of this client: the highlighted
session's creation date, its working directory, and its model, cost, message
count and endpoint replace the endpoints summary line, and the `cwd` line
shows the highlighted session's working directory rather than yours. A session
that runs on an SSH endpoint shows the directory on that endpoint, since the
row's own path is your local directory. Moving the cursor back onto the
current session - or searching for something that matches nothing - puts your
own header back.

The header keeps the same height in every state, so the roster does not jump
while you move through it (`internal/tui2/app/header_session_test.go`).

Example of the header while the cursor rests on a remote session:

```
              :=**+:           Yazi v1.2.3
    .    .-+***+-             sessions 1 running, 2 idle, 3 inactive
   :=+=:-**+=.                created 4 Mar 15:06 · opus · $1.25 · 12 msgs · buildbox
.-++=::--::                   cwd /srv/work
```

No key or hint in the panel changes.

## Removing a session

`app.agents.delete` (Ctrl+X) on a highlighted row removes that session, after a
second press confirms. The footer says exactly what the second press will take,
because a delete is not one row. For example:

```
Delete the open conversation buildbox-refactor and its 2 subagents? Ctrl+X again
Delete draft-notes? Ctrl+X again
```

The first line names the row this terminal has open - deleting it closes the
conversation on screen, so the footer says so - and the second is any other row;
the subagent clause appears only when the row has subagents under it,
and says `subagent` rather than a count for a single one
(`internal/tui2/app/session_panel.go`, `deleteConfirm`).

The row this terminal is attached to can be deleted too. Before the request goes
out, the client stops following that session's event stream, so the daemon
ending the stream of the conversation it is erasing is not painted as
"connection closed" and is not retried; once the daemon confirms, the TUI opens
a fresh conversation in the same working directory, exactly as `/new` does, and
says `Deleted <name>` - in the new conversation's transcript and, for a few
seconds, in the footer above the composer (`internal/tui2/app/commands_sessions.go`,
`deleteSession` and `newSessionNotice`). The footer copy is the one that lasts:
every attach resets the transcript from the daemon's own state, and the daemon
has no copy of a notice this client wrote, so a transcript line alone used to
flash and go. The fresh conversation is opened before the delete is sent, so a
delete that cannot open one leaves everything where it was and says why.

A refusal - a session the daemon will not delete, say - is shown in the daemon's
own words as `Could not delete the conversation: <message>`; the reader stays on
that session with the draft, the queued messages and the selection untouched,
and only the event stream is reopened, so a refused delete costs nothing but the
message. The empty conversation the TUI had opened to land in is deleted again,
the way the web drops the conversation a refused first message created, so a
refusal leaves no stray row behind. Deleting any other row leaves the roster open
and refreshed, with `Deleted <name>` in its footer, where the row simply
vanishing used to be the only sign that anything had happened. The test file
`internal/tui2/app/session_delete_test.go` walks each of those paths.

Removing a session also removes its subagent sessions: the daemon deletes the
whole subagent tree below the removed parent, and a child that is still running
is stopped first, so no orphaned child rows are left scattered through the
roster. The deletion is permanent: a subagent's transcript (turns, tool output,
queued work) is removed together with its parent and cannot be recovered by
resuming it. The delete itself is one transaction, so a failure part-way through
the tree leaves every session in it - descendants and parent - exactly as it
was. The daemon's `MethodSessionDelete` handler is what does this
(`internal/app/service_handle.go`: stop the descendants, then
`deleteDescendantSessions`), so every client that asks for a delete gets the
same tree removal.

The web app's session delete reaches that same daemon method (`session.delete`)
and asks twice the same way, and the rest of the rules match: the whole subagent
tree goes with the row, and deleting the conversation that is open ends the
reader in a fresh one - a new conversation in the same working directory in the
TUI, the chat's landing state on the web. The CLI runs the same operation:
`yazi session delete <id>` (also `yazi session clear <id>`) calls
`session.delete` and prints the daemon's result, taking the same subagent tree
with it.
