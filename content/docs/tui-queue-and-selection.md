# Waiting messages, the activity line, and selecting text

This page covers three behaviours of the terminal conversation window Yazi's
new interface shows: how a message waits for a running turn to finish, where
the queue block and the activity line sit, and how drag-selection scrolls and
copies.

## Sending a message while a turn is running

While a turn is running, sending a message parks it instead of stealing the
answer you are reading:

```
Enter          or Alt+Enter    queue the draft as a follow-up
Ctrl+Enter                     inject the draft into the running turn
```

With [Queue behavior](#queue-behavior-queue-or-steer) set to **Steer**, `Enter`
injects and `Ctrl+Enter` queues. `Alt+Enter` always queues.

The queued message is listed in the queue block above the prompt, whose last
row counts the block: `╰─ 2 queued · Alt+Up to browse and edit queued
messages` (`queueLines`, `internal/tui2/app/queue.go`; the status row no longer
carries the count). While [Queue behavior](#queue-behavior-queue-or-steer) is
**Queue** and at least one follow-up waits, the row also advertises the
steer-now key: `╰─ 1 queued · Alt+Up to browse and edit queued messages ·
Alt+i to steer now`. The key comes from your `keybindings.json` like every
hint, an unbound key is left out, and on a narrow window the steer part is
dropped whole before anything is cut mid-word. Its chat bubble is not painted the moment you send it: a
queued message has no turn of its own yet, so the bubble appears exactly once,
when the daemon starts the turn for it. While the message is queued the
conversation still shows it in the queue block, so re-entering the session
never leaves a stray "already sent" bubble above a row that is still waiting.
The same rule applies to a draft with a pasted image: the queue holds it on the
daemon side, and its bubble waits for the queued turn like any text-only
follow-up. It also applies to a message that steers: the queue block lists it as
`Steering: …` until the turn's next step takes it, and that is when its bubble
appears. Only an idle send, which starts a turn immediately, shows its bubble at
once.

Both the terminal and the web chat list a queued message the moment you press
Enter, so a slow daemon or connection does not hide it. Until the daemon has it,
it cannot be edited or removed (the web dims the row). In the web chat you can
type and send the next one meanwhile: they are sent one after another, in the
order you typed them. A row the daemon took leaves the web's on-its-way list
as soon as the daemon's queue shows it or, when the chat is read again, no
longer holds it (delivered, or edited or deleted from another client); one
still on its way stays. Proven by `web/tests/queue_send.test.ts` and
`internal/tui2/app/queue_sending_test.go`.

Example: the turn answers, you type "also try the second config", press
`Alt+Enter`. The queue block shows `Follow-up: also try the second config`, the
status row counts it, and the conversation is unchanged. When the running turn
ends, the queued turn starts and the message appears as a normal user bubble
with its reply below it.

### Steering a queued follow-up at once

With **Queue** behavior, `Enter` parks every message you type while a turn
runs, and many terminals send `Ctrl+Enter` as an ordinary `Enter`, so a parked
follow-up used to be reachable only through the browse gesture: `Alt+Up` to
load it, then `Enter` to steer it. `Alt+I` (`app.queue.steerNext`,
`internal/tui2/app/queue.go`) does both presses at once: it takes the oldest
queued follow-up — a row the terminal holds or one only the daemon holds, such
as a message queued from the web — and moves it into the steering lane, where
the running turn reads it at its next step. Pressing it again steers the next
follow-up. The move does not rewrite the row: it goes to the turn exactly as
it was queued, so a follow-up that carries a pasted image keeps the image, and
a queued notice keeps its harness headline. A daemon-held row is moved through
the daemon (`session.connection.queue_mutate`, the steer action), so the web
and every other attached client see the row change lane at once, and the
daemon refuses the move when the row has changed under you, which the status
row reports.

Only follow-ups you queued yourself steer this way. Rows the harness queued —
a `subagent completed` notice, a heartbeat beat — are skipped: steering them
would deliver the harness's bookkeeping ahead of your own words. When nothing
of yours is queued, the key does nothing and the status row says so
(`Only harness messages are queued`).

With **Steer** behavior the key still works the same way, but the queue
block's last row does not advertise it: `Enter` already steers there. With no
turn running, or nothing queued, the key does nothing and the status row says
so (`No turn is running — nothing to steer`, `No follow-up is queued`). While
a queued message sits in the editor, the key steps aside: finish the edit and
press `Enter`, which steers it.

Example: a long refactor is running, you queue "also bump the flake lock" with
`Enter`, then change your mind and press `Alt+I`. The queue block drops the
row, the running turn reads "also bump the flake lock" before its next step,
and pressing `Alt+I` again would steer the next follow-up the same way.

### Queue behavior: queue or steer

**Queue behavior** in `/settings` (and in the web's Settings > Conversation)
chooses what `Enter` and the web's send button do with a message you type while a
turn is running. The other key does the other thing, so both stay one press away:

| Queue behavior | `Enter`, web send button | `Ctrl+Enter` (web on a Mac: `⌘Enter`) |
| --- | --- | --- |
| **Queue** (default) | sent after the turn | sent into the turn |
| **Steer** | sent into the turn | sent after the turn |

"Into the turn" means at its next step: after the tools that are running now, and
before the next request to the model. If the model is already writing its final
answer there is no next step, and the message starts a new turn right after it.
When no turn is running, both keys start one as always.

Three settings sit next to each other and answer different questions:

- **Queue behavior** — which of the two ways `Enter` takes.
- **Steering mode** (web: *Steering messages*) — when several messages wait to
  go into the turn: one per step, or all at the next one.
- **Follow-up mode** (web: *Follow-up messages*) — when several messages wait
  for the turn's end: one per turn, or all in the next one.

Example: open `/settings`, choose **Queue behavior** until it says *Steer*. Ask
for something long, type "use bun, not npm" while it works and press `Enter`: the
queue block shows `Steering: use bun, not npm`, and the running turn reads it
before its next step.

What to expect in special cases:

- **Images** steer like text. The one exception is a session run by an external
  agent (Claude Code, Codex, opencode): a picture cannot be handed to a running
  agent, so that message waits for the turn's end, and the queue lists it as a
  `Follow-up` (no **Steer** tag on the web).
- **External agents** read a steered text with the result of their next yazi
  tool. An agent that uses no yazi tool in that turn gets it right after the turn.
- **Slash commands** run at once, as always. If a command sends a prompt (a
  plugin's command can), that prompt goes the way your key chose. One exception
  is as old as the key: in the terminal with **Queue**, `Ctrl+Enter` puts the line
  itself into the turn, so run commands with `Enter`. There are no `!` shell
  lines: a line that starts with `!` is an ordinary message.
- **The turn ends just before your message arrives:** the message starts the next
  turn.
- **The chat is compacted before the next step:** the message is in that step,
  after the summary.
- **A subagent's chat** works the same: the message goes into the subagent's turn.
- **A goal:** a steered message goes ahead of the goal's own next prompt.
- **The daemon cannot be reached:** the terminal keeps what you sent with `Enter`
  in the queue block and sends it when the connection is back, the way you chose
  when you pressed the key, also when the setting has changed since. A message with
  an image, and one sent with `Ctrl+Enter` while the setting is **Queue**, goes back
  to the prompt instead. The web always puts the text back in the box.
- **Editing, moving and deleting** queued messages is not affected.
- **Buttons in a reply, plugins, other agents and API callers** are not affected;
  the setting is only about what you type.

The setting is the preference `queue_behavior` (`"queue"` or `"steer"`). The
daemon stores it, so every terminal and browser shares it, an open client follows
a change at once, and it holds after a restart. Set in `config.json`
(`"preferences": {"queue_behavior": "steer"}`) or with home-manager's
`pinned.queue_behavior`, the row is locked and says so.

Code: `sendTyped` and `route` (`internal/tui2/app/root_events.go`),
`web/src/lib/queuebehavior.ts`, and the `session.prompt` handler for the
external-agent rule (`internal/app/service_handle.go`). Tests:
`internal/tui2/app/queue_behavior_test.go`,
`internal/app/queue_behavior_test.go`, `web/tests/queue_behavior.test.ts`.

The queue block itself keeps a fixed size around three visible rows and a
fixed count of the rest, so a long queue cannot push the activity line and the
composer off the frame; the oldest queued rows scroll out of the top. The
block's source of rows is the daemon's queue first, and any message the local
composer has typed but the daemon has not yet echoed last, so the message you
have just typed is never the row that scrolls away.

## Browsing, editing, and reordering queued messages

`Alt+Up` puts the newest pending message in the editor; pressing it again walks
to older ones, `Alt+Down` walks back, and past the newest the draft you were
writing comes back. Every row of the queue block answers these keys — including
messages that wait only in the daemon's queue, such as a follow-up queued while
a turn runs, or a message queued from the web or another attached client.

While a queued message sits in the editor:

```
Enter                          send the edit (empty editor deletes the row)
Alt+Enter                      send the edit, keeping it a follow-up
Esc                            cancel; the parked draft comes back
Ctrl+Alt+Up / Ctrl+Alt+Down    move the browsed message earlier / later
```

For a message the terminal holds itself, the edit replaces the queued one and a
plain `Enter` steers it into the running turn. For a message only the daemon
holds, the edit goes to the daemon (`session.connection.queue_mutate`), so it
takes effect for the web and every other attached client too; the daemon
refuses the change if the row has moved or been rewritten elsewhere, and the
terminal then says so and reloads the queue from the daemon instead of editing
a message that is no longer there. A row that another client only *steered* while
you were editing it is not refused: your new words are saved to it, and it stays
in the steering lane (`TestSavingARowThatWasSteeredElsewhere`). `Alt+Enter`
changes the words and the lane, and a picture pasted with the message stays on it
(`TestAReplaceWithoutPartsKeepsThePicture`). `Esc` never sends anything: the
queue is untouched and the draft is restored.

A refused edit is not thrown away: the daemon's own reason is shown (for
example "queued message not changed: queued text changed — the edit stays in
the editor") and the text you wrote stays in the editor, so you can copy it out
or press `Enter` again once the queue has settled. Browsing stops at the ends
of the list: `Alt+Up` on the oldest message and `Alt+Down` past the newest keep
the edit where it is instead of quietly clearing it, so the message in the
editor is always the message `Enter` will send.

When the message leaves the queue while you edit it, because it was sent or removed in another
window, the status row says "No longer queued". `Enter` then sends your changed text as a new
message and `Esc` cancels; either way your draft comes back. Text you did not change is not sent a
second time. In the web chat the changed text moves to the message box.

Example: a turn is running, you queue "try the second config" with
`Alt+Enter`, and change your mind. Press `Alt+Up`, edit the text, press
`Enter` — the daemon's queued row is rewritten in place, visible in the web UI
as well. Press backspace until the editor is empty and `Enter` instead, and the
queued message is deleted.

The `╰─ Alt+↑ to browse and edit queued messages` hint under the rows shows
whenever any message is pending: the pending rows paint first and the hint is
the block's last row, directly above the prompt. It used to paint on top of
the rows, and it used to appear only for messages the terminal held itself,
which left daemon-held rows impossible to edit or delete from the terminal.

## The activity line and the prompt

The activity line — the spinner plus "working", the expansion-mode hint and the
status row — stays directly above the message box, and the queue block sits
above that line, not between the activity line and the prompt.

The spinner belongs to work in flight: a running turn, a prompt waiting on
runtime admission, an endpoint attempt, a compaction. A notice that is not an
activity — "AGENTS.md changed; applies after the next compaction or /agents.md
reload", "Draft cleared; Up restores it", or an error left over after the work
ended — paints with a static middle dot instead (`· AGENTS.md changed; …`),
because the spinner's frame kept advancing with the last turn and froze at
whatever braille dot was up when it ended, which read as a stuck spinner beside
a sentence that was merely a note (`activityState` in
`internal/tui2/app/root_view.go`; `TestIdleNoticePaintsTheStaticMarkerNotASpinnerFrame`,
`TestActivityKeepsTheSpinnerGlyph`, `internal/tui2/app/root_status_marker_test.go`).

```
     conversation
     ───────────────
     Follow-up: also try the working config
     ╰─ Alt+↑ to browse and edit queued messages
     ● working · Collapsed mode (Ctrl+O to expand)
     > your prompt here_
```

### While a message is being sent

Between Enter and the start of the reply the line shows what the wait is:

- **sending 3s** — the daemon is accepting the message. This is the usual wait,
  and it can take a few seconds (signing in to the provider again, preparing the
  conversation).
- **starting runtime 8s** — the daemon reported that it is starting (or
  replacing) this session's runtime for the message: the sandbox, the Python
  kernel and the tools. After 5 seconds the line adds that a first run may be
  downloading the sandbox image or runc.

The terminal asks the daemon which of the two it is once a second while the
clock shows (`sandbox.status`, its `runtime_starting` field). Before it answers,
or when it answers "no runtime start", the line says **sending**. It used to call
every wait "starting runtime", which looked like a stuck runtime when the daemon
was only accepting the message. The web chat only dims its Send button while a
message is being sent (not for one queued behind a turn, which shows in the
queue instead); it does not yet say whether the wait is a runtime start (not
done yet, the next task for the web client). What proves it:
`TestRootSlowSubmitOnALiveRuntimeSaysSending` and
`TestRootSubmitShowsRuntimeStartup` (`internal/tui2/app/root_admission_test.go`),
`TestSandboxStatusReportsARuntimeStartInFlight`
(`internal/app/sandbox_status_request_test.go`).

Menus and submenus (the slash-command palette, the model picker, the @ file
list) share one edge style: a heavier top edge one weight above their inner
rules, so a popup does not look pinned together from two different widgets.

## Selecting text with the mouse

Mouse selection works over the conversation in the inline window, in
fullscreen, and in the modal panels. Dragging past the top edge of the
transcript scrolls further back through history while the drag continues, the
same way dragging past the bottom edge scrolls forward, and the selection keeps
covering the line the drag started on while the text scrolls.

The selection covers the conversation only. The brand header above it ("Yazi
v…" and the working directory line) is decoration: a drag that starts there or
that runs past it selects the nearest conversation text and the copy never
carries the banner's lines. A click on the banner, or on the splash page above
the first message, copies nothing either: the click ends the gesture without
putting anything on the clipboard, because those rows belong to the header, not
to the conversation. (`internal/tui2/app/root_key.go`: `pressOnBanner`, pinned
by `TestAClickOnTheSplashBannerCopiesNothing` and
`TestAClickOnTheSplashPageCopiesNothing`
(`internal/tui2/app/banner_click_test.go`).) Modifying the highlight while the
frame is still open is normal; the copy happens on release.

A drag belongs to the frame it started on. Switching fullscreen, closing the
side conversation, changing session or reloading the transcript ends it: the
highlight goes away, the release copies nothing, and a drag inside the prompt
leaves no live editor selection behind, so the next key you type inserts
instead of replacing part of your draft.

With the side conversation open (`/btw`), the conversation on screen is the
side one: a click on a side bubble toggles that side message, and a drag over
it selects and copies the side text, not the main conversation's rows.
(`root_key.go`: `activeTranscript`, pinned by `TestSideClickTogglesTheSideBubble`
and `TestSideDragCopiesTheSideTranscript`
(`internal/tui2/app/selection_regression_test.go`).)

A gesture stays in the area it started in. A drag that begins on the prompt
selects the prompt's own text — like any text field: the press starts the
selection and dragging extends it, over wrapped rows and wide characters, even
while a long draft is scrolled inside its box. Releasing copies exactly the
selected draft text and nothing else, and the prompt paints its own highlight
instead of the reverse-video the conversation uses. A drag that begins in the
conversation never copies the prompt, the hint row or the banner, no matter how
far up or down it travels: rows and columns are clamped to the conversation's
own area. (`internal/tui2/app/root_key.go`: `MouseDown`, `MouseDrag`,
`MouseUp`, pinned by `TestComposerDragCreatesAnEditorSelection`,
`TestComposerDragCopiesOnlyTheComposer`
(`internal/tui2/app/selection_drag_test.go`) and
`TestDragPastTheComposerEdgeAutoscrollsIt`
(`internal/tui2/app/composer_scroll_test.go`).)

A click on the prompt — a press and a release without a drag — places the
caret on the clicked cell and clears any selection, the way every text field
does. The press does the placing: it maps through the same soft-wrap layout
the prompt paints, so wrapped rows, wide characters (a click on either half of
one lands before the whole rune), the prompt prefix and a window scrolled away
from the caret all put the caret where the pointer is, and starting a drag from
the same press anchors the selection there. (`internal/tui2/app/root_key.go`:
`MouseDown` maps the press through `editor.SelectAt`;
`internal/tui2/widgets/editor/selection.go`: `posAt`, pinned by
`TestComposerClickPlacesTheCaret` and
`TestComposerClickMapsThroughTheScrolledView`
(`internal/tui2/app/composer_click_test.go`).)

Dragging into the last two rows of the conversation — its top or bottom edge
band — scrolls while the button is held, even when the pointer stops moving:
the view keeps stepping on its own, the step grows the longer you hold (one,
two, up to eight rows per beat), and the highlight and the copy grow with the
rows the scroll brings in. The scrolling stops the moment you release the
button or the pointer leaves the band, and a drag that leaves the band and
comes back starts stepping again. A drag parked in the band when there is
nothing left to scroll — the view is already at the tail, or at the top of the
history — stops ticking as well: the held drag cannot move anything, so the
loop does not keep repainting on its own, and a running turn's spinner does not
redraw the selected area every few milliseconds. Moving the pointer again arms
the band exactly as before, and it steps for as long as a scroll is possible. The gesture also ends cleanly without a
release event: a fullscreen toggle, a session switch, a transcript reset or a
modal panel taking the release all disarm it, and if the button comes up in
another window, the next pointer motion without a button ends the drag and
copies the selection like a release. (`root_key.go`:
`updateDragScroll`, `dragScrollTick`, `endSelection`, `autoScrollMargin`;
`loop.go`: `dragScrollInterval`, `noButton`; pinned by
`TestDragToTheTopRowsAutoscrollsUp` and
`TestHeldAtTheEdgeKeepsScrollingOnTicks`
(`internal/tui2/app/selection_drag_test.go`) and by
`TestHeldTicksGrowTheSelectionUpward`,
`TestPanelReleaseEndsTheGesture`, `TestFullscreenToggleEndsTheGesture`,
`TestSessionSwitchEndsTheGesture`, `TestTranscriptResetEndsTheGesture`,
`TestMotionWithoutButtonEndsTheGesture` and
`TestReenteringTheBandRearmsTheTicker`
(`internal/tui2/app/selection_regression_test.go`).)

Example: hold the left button next to a sentence, move the mouse above the top
of the conversation, and keep it there — earlier history scrolls in and the
highlight grows upward with it. Release, and the clipboard holds the sentences
from that reply, including the ones that scrolled in while you held, and
nothing from the "Yazi v…" banner.

### A selection can be longer than the screen

A drag that scrolls copies everything it passed over, not just the screenful
that is visible when you let go. The selection is anchored to the conversation
itself — the message it started on and the row within that message — so it
survives the scrolling, a window resize that re-wraps the text, and a reply that
is still streaming in while you drag. Only the visible part of the selection is
highlighted, because only that part is on screen.

Example: in a long conversation, press the left button on a line near the top,
drag below the bottom edge and hold until the view reaches the end, then
release. The clipboard holds every line between those two points, not the last
screenful. The same works upward from the bottom.

The two rows the drag ends on are cut, the rows between them are copied whole,
and the cuts follow reading order, whatever way the drag went: the earlier of
the two ends starts the copy and the later one ends it, the cell under each
pointer end included. Dragging downward from column 0 to a middle column
copies the first row from the press column and cuts the last row at the
release column. Dragging upward from a middle column to column 0 copies the
top row from the release column on — the tail after the release column is
kept; an older build cut that row at the release column and lost everything
after it (a Turkish transcript row lost its tail mid-sentence) — and ends the
copy on the pressed row at the press column. The highlight is drawn from the
same columns, so what is reversed on screen is exactly what the copy holds.
(`internal/tui2/app/root_key.go`: `spanColumn`, pinned by
`TestSpanCopyUpwardDragStartsTheFirstRowAtTheReleaseColumn`,
`TestSpanCopyUpwardDragEndsThePressedRowAtThePressColumn`,
`TestTheSelectionHighlightMatchesTheCopy`,
`TestSpanCopyCutsTheFirstRowAtTheAnchorColumn` and
`TestSpanCopyCutsTheLastRowAtTheHeadColumn`
(`internal/tui2/app/selection_span_cuts_test.go`).)

Copying a user bubble that is shown in full leaves the bubble's own decoration
out of the clipboard: the blank background rows above and below the text, the
"… show less" note of an expanded long message, and the two columns the bubble
indents its text by are layout, not content. A bubble the terminal folds still
copies as its full prompt, as before.
(`internal/tui2/app/transcript/user_card.go`: `UserCards`; pinned by
`TestCopyingAnUnfoldedBubbleLeavesOutItsPadding`
(`internal/tui2/app/selection_span_cuts_test.go`).)

### Code blocks wrap, so a copy keeps every character

Fenced code in the transcript wraps at the terminal width instead of stopping
at the last column, so selecting a multi-line command and copying it returns
the whole command — including a line whose alignment padding runs to the
edge, such as `hostname                # ip-10.0.0.1 …`. Before, everything
past the last visible column was clipped from the screen and from every
selection copy. (`internal/tui2/widgets/markdown/block.go` wraps the code
spans, pinned by `TestACodeLineWrapsInsteadOfClipping` and
`TestACodeLineKeepsItsSpaceRuns`
(`internal/tui2/widgets/markdown/code_wrap_test.go`); the copy end-to-end is
pinned by `TestCopyingACodeBlockKeepsEveryCharacter` and
`TestCopyingHighlightedCodeLinesCopiesThemVerbatim`
(`internal/tui2/app/selection_code_block_test.go`).)

A line the wrap split across rows copies back as the single line it is: every
continuation row is marked when it is laid out (`render.Cell.Soft`, set by
`renderCode` in `internal/tui2/widgets/markdown/block.go`), and the selection
copy rejoins those rows without a newline and without the layout's inset, so
a wrapped `J23=$(cat …)` command pastes back into a shell byte-for-byte.
Prose paragraphs are deliberately left alone — their wrapped rows still copy
with a line break at each wrap point. (Pinned by
`TestCopyingAWrappedCommandCopiesOneLine`
(`internal/tui2/app/selection_code_block_test.go`) and
`TestAWrappedCodeRowMarksItsContinuation`
(`internal/tui2/widgets/markdown/code_wrap_test.go`).)

### Quote bars are decoration the copy leaves out

The `│` bar and its padding column in front of a quoted line, and a fenced
code block's two-column inset, are drawn by the system, not written by the
agent: they are marked when the row is laid out (`render.Cell.Gutter`, set by
`renderQuote` and `renderCode` in `internal/tui2/widgets/markdown/block.go`)
and a selection copy skips them, starting at the first content cell — while
each quoted row keeps its own break, because a quote's rows are separate
lines. (Pinned by `TestCopyingAQuoteLeavesTheBarOut`
(`internal/tui2/app/selection_quote_test.go`) and the render-level
`TestQuoteRowsMarkTheBarAsGutter`,
`TestCodeRowsMarkTheInsetAsGutter` and
`TestTableSeparatorsStayUnmarked`
(`internal/tui2/widgets/markdown/gutter_flag_test.go`); a table's
` │ ` separators are the table grammar's content and stay in the copy.)

### What the copy tells you

The clipboard is filled by the platform helper first (`pbcopy` on macOS,
`wl-copy`, `xclip` or `xsel` on Linux). When that succeeds, yazi does not also
send the text to the terminal.

If no helper is installed — over SSH, for example — yazi falls back to the
terminal's own clipboard (`OSC 52`, which needs a terminal that supports it and
`clipboard` allowed in its settings). That sequence carries the whole selection
as text, so it has a limit: about 1 MiB of selected text. Past that, or if the
terminal does not take the sequence, the footer says the copy failed instead of
claiming it worked — a truncated clipboard sequence copies nothing at all, and
"Copied" over an empty clipboard is worse than an honest error. Install a
clipboard helper to copy more than that.

## User prompts keep their line breaks and fold when long

Line breaks you type or paste into a prompt stay where you put them: each line
is shown on its own row in the conversation, instead of being joined into one
long line. A completely blank line still starts a new paragraph.

A prompt longer than ten rows is folded to its first ten rows plus a dim note
row: "… N more lines", "… 1 more line" for one, and on a narrow column the
shorter "… +N lines" or "… +N" so the count stays visible. Click anywhere on
the message bubble to expand it; an expanded prompt ends with a dim
"… show less" row, and clicking again folds it back. A prompt short enough not
to fold has no toggle: a plain click on it copies the message instead, so your
own short prompts are one click to put on the clipboard, and a drag over them
copies exactly the selected rows as everywhere else. Links inside your message
stay clickable and do not toggle the bubble. The fold only changes what is
shown: sending the prompt keeps every byte, and so does copying it — a
selection that touches any row of a folded bubble copies the whole prompt,
hidden lines included and the note row left out.

(`internal/tui2/app/transcript/entry.go`: `userLines`,
`DefaultUserMessageLines`, pinned by `TestUserKeepsTypedLineBreaks`,
`TestUserMessageCollapsesToTenRows` and `TestUserBubbleCarriesToggleLink`
(`internal/tui2/app/transcript/user_test.go`); the click is wired in
`internal/tui2/app/root_key.go` (`MouseUp`), pinned by
`TestUserMessageClickTogglesExpansion`
(`internal/tui2/app/user_message_click_test.go`), and the click-to-copy of a
prompt that cannot fold by `TestClickingAShortUserBubbleCopiesIt`
(`internal/tui2/app/user_bubble_copy_test.go`); the copy takes the folded
prompt's full text through `transcript.Model.FoldedUsers`
(`internal/tui2/app/transcript/folded_user.go`) in `selectedTranscriptText`
(`internal/tui2/app/root_key.go`), pinned by
`TestCopyingAFoldedBubbleCopiesTheWholePrompt`
(`internal/tui2/app/selection_regression_test.go`).)

## Clearing the prompt, and the "/" command menu

`Ctrl+C` or `Esc` clears the draft and `Up` restores it. A slash command is not
a new draft: typing or pasting `/…` after a clear does not discard the parked
text, and submitting the command leaves it parked for a later `Up`. Accepting a
command suggestion from the menu (`Enter`, or `Tab` when the menu holds a
single candidate) counts as typing the command, not a new draft, so the
parked text survives it too. Typing
or pasting anything else is new work and replaces the parked draft.
(`draft_test.go`: `TestClearedDraftSurvivesSlashCommandForUp` and
`TestAcceptedCommandSuggestionKeepsTheParkedDraft`, with the composer half
pinned by `TestPasteDropsTheClearedDraft` and
`TestPasteKeepsTheClearedDraftForASlashCommand`
(`internal/tui2/app/composer/composer_test.go`).)

A bare `/` opens the command menu, and `Up` and `Down` walk it — the draft
stays `/`. `Tab` completes the highlighted command and appends one space, and
the command's sub-command menu opens on that space (`/mcp ` immediately
offers `list`); with several candidates in the menu, `Tab` instead cycles
them, rewriting the draft with each one, and `Enter` accepts the highlighted
candidate while the `Enter` after that runs it. Every command gets the space,
including the ones whose argument choices come from the hint table rather
than the command's own usage text, because without it the argument keystroke
merged into the command name and no menu appeared. A completed sub-command
such as `/mcp list` carries no trailing space; there is nothing further to
complete. The full completion behaviour — fuzzy matching, cycling, when
`Enter` runs — is described in
[Slash-command completion](tui-completion.md).
(`acceptSuggestion` and `cycleSuggestion` in `internal/tui2/app/suggest.go`,
pinned by `TestSlashCompletionAppendsTheArgumentSpace` in
`internal/tui2/app/suggest_test.go` and the completion tests in
`internal/tui2/app/suggest_completion_test.go`.)

There is no slash-command history: `Up` after a command menu is
open always moves the menu, never recalls an older command line. (The in-app
help's key table no longer lists a "slash history" row; `commands_panels.go`
holds that table.) Pinned by `TestUpOnSlashMovesTheCommandMenu` and
`TestDownOnSlashMovesTheCommandMenu`
(`internal/tui2/app/root_test.go`).

## Where the behaviour lives

- Queued follow-ups and their bubble timing:
  `internal/tui2/app/root_events.go` (`submitted`, `submit`),
  `internal/tui2/app/queue.go` (`queueView`, `queueLines`),
  pinned by `TestQueuedFollowUpBubbleWaitsForItsTurn`,
  `TestEnterWhileRunningQueuesWithoutABubble` and the image-path
  `TestQueuedImageFollowUpWaitsForItsTurn` (`internal/tui2/app/queue_test.go`).
- Steering the oldest queued follow-up at once (`Alt+I`,
  `app.queue.steerNext`): `internal/tui2/app/queue.go`
  (`steerNextQueued`, `steerLocalQueued`, `steerRemoteQueued`), the hint in
  `queueLines`/`queueSteerHint` and the chord in
  `internal/tui2/keymap/keymap.go`, pinned by `TestSteerNextKeySteersTheOldestFollowUp`,
  `TestSteerNextKeySteersADaemonHeldFollowUp`,
  `TestSteerNextSendsALaneMoveNotARewrite`, `TestSteerNextSkipsHarnessRows`,
  `TestSteerNextKeyWithoutATurnDoesNothing`,
  `TestSteerNextKeyWithoutAFollowUpDoesNothing`, `TestQueueHintAdvertisesSteerNow`,
  `TestQueueHintDropsSteerNowInSteerMode` and
  `TestQueueHintDropsTheSteerPartWholeWhenNarrow`
  (`internal/tui2/app/queue_test.go`), with the default chord pinned in
  `internal/tui2/keymap/queue_steer_default_test.go`.
- Browsing, editing and reordering every queued row, local or daemon-held:
  `internal/tui2/app/queue.go` (`browseQueue`, `queueCommit`, `queueCommitTo`,
  `queueRemoteCommit`, `queueMutate`, `queueMutated`) with the
  `BeginEdit`/`EndEdit` pair in `internal/tui2/app/composer/composer.go`,
  pinned by `TestDaemonQueuedFollowUpIsBrowsableAndEditable`,
  `TestDaemonQueuedMessageCommitCallsQueueMutate`,
  `TestDaemonQueuedMessageEmptyCommitDeletes`,
  `TestDaemonQueuedMessageReorders` and `TestDaemonQueuedEditEscRestoresDraft`
  (`internal/tui2/app/queue_test.go`).
- Activity line above the composer and the popup edges:
  `internal/tui2/app/root_view.go` (`layout`, `bodyRows`),
  `internal/tui2/app/panels/list_panel.go`, pinned by the queue-block row-order
  tests in `internal/tui2/app/queue_test.go` and the palette edge test in
  `internal/tui2/app/suggest_test.go`.
- Upward drag-scroll and the transcript clamp:
  `internal/tui2/app/root_key.go` (`MouseDown`, `MouseDrag`, `autoscrollDrag`,
  `transcriptRows`), pinned by `TestDragPastTheTranscriptEdgeAutoscrollsIt`
  (`internal/tui2/app/composer_scroll_test.go`) and
  `TestDragSelectionNeverCopiesTheHeaderBanner`
  (`internal/tui2/app/selection_test.go`).
- A selection longer than the screen: `internal/tui2/app/root_key.go`
  (`selSpan`, `spanRows`, `spanColumn`, `endRow`, `transcriptEndAt`), pinned by
  `TestALongDragCopiesTheWholeRange`, `TestAnUpwardLongDragCopiesTheWholeRange`,
  `TestAResizeMidSelectionKeepsTheRange`,
  `TestAStreamingEntryGrowingDuringTheDrag`,
  `TestAWheelScrollDuringTheDragDoesNotMoveTheSelection` and
  `TestADragPastTheTopEdgeNeverPaintsOutsideTheFrame`
  (`internal/tui2/app/selection_long_test.go`).
- The copy's limits and what it reports: `internal/tui2/app/root.go` (`Copy`,
  `copyLimit`, `errCopyTooLarge`, `errCopyFailed`) and
  `internal/tui2/app/native_copy.go` (`platformClipboardCopy`), pinned by
  `TestASuccessfulHelperSendsNoOSC52`, `TestTheFallbackCarriesTheWholeSelection`,
  `TestTextPastTheLimitIsRefusedNotTruncated`,
  `TestAQueueThatRefusesTheSequenceIsAnError` and
  `TestTheSelectionCopyReportsTheTruth`
  (`internal/tui2/app/copy_limit_test.go`). The clipboard helper is stubbed for
  every test in the package by `TestMain`
  (`internal/tui2/app/clipboard_guard_test.go`), so a test run cannot overwrite
  the clipboard of whoever runs it.
