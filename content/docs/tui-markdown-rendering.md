# Transcript rendering in the TUI

The transcript paints every reply through the markdown renderer
(`internal/tui2/widgets/markdown`). This page describes links (the same in the
web chat), the three block kinds with special handling — tables, OpenUI
component blocks and Mermaid fences — and what a reader sees when a block
arrives slightly malformed.

## Links

A reply's links are clickable in both clients. A written link
(`[label](https://...)`) links its label, and a bare `http://` or `https://`
address links itself, also inside bold text, lists and table cells:

```text
The PR is open: **https://src.krea.to/kreato/yazi/pulls/95**.
```

Both clients read a bare address the same way: it starts at `http://` or
`https://` that is not inside a word, runs to the next space, and leaves
sentence punctuation and closing brackets (`.` `,` `)` `>` and the like) outside
the link, so `<https://example.com>` and `(https://example.com).` link the
address alone. An `_` or `*` inside the address is part of it, not emphasis. An
address inside a code span, or inside a written link's label, stays text. In the
terminal a click (or `Enter` on a focused link) opens it; in the web chat a link
opens in a new tab, so the chat stays where it was. Other schemes
(`javascript:`, `file:`) never become links.

(`bareLink` in `internal/tui2/widgets/markdown/inline.go`, `TestLinks`;
`bareLinkAt` and the link renderer in `web/src/lib/markdown.ts`,
`web/tests/markdownlinks.test.ts`.)

## Markdown tables

A table is a header row followed by a delimiter row (`| --- | --- |`, with
optional `:` alignment markers). Columns are sized to their widest cell and
shrunk together when the terminal is too narrow; a cell wraps inside its
column instead of being cut, so a sentence in a table stays a sentence.

Two details about cell content:

- A pipe inside a code span never splits a cell: `` `a|b` `` is one cell. A
  backtick opens a code span only when a later run of the same length closes
  it, so a stray backtick is literal text and does not swallow the pipes after
  it, and a code span whose text holds a doubled backtick still ends at the
  matching single run. To write a literal pipe outside a code span, escape it
  as `\|`; the backslash does not reach the screen.
- A tab has no printable width of its own, so it is expanded to four spaces in
  every cell before the column is measured, keeping the separator lined up.
- A column is never shrunk below the widest single character it contains. A
  two-column-wide glyph (emoji, CJK) in a one-column-wide cell would paint
  over the column separator and push the columns after it out of line —
  earlier builds could leave the last column of such a table empty. When the
  terminal is too narrow to hold every column even at that minimum, the table
  falls back to one prose line per row so no cell is lost.

## OpenUI component blocks

A ` ```openui ` fenced block (or a bare `root = Card([...])` paragraph) renders
as components — cards, tables, buttons and forms — instead of as code. The
renderer is deliberately forgiving, because agents emit small syntax slips:

- A statement may continue onto the next line when it was reflowed, whether
  the break fell between arguments or inside a string literal.
- A missing closing parenthesis, a stray closing one, or a trailing comma
  before a closer are repaired.
- A button action written as a quoted string — `Button("Label",
  "@ToAssistant('Why?')")` — still becomes a clickable send link, and
  `@ToComposer` becomes a clickable fill link. A plain string with no call —
  `Button("Label", "Send this")` — is the message itself, the same as an
  `@ToAssistant` call.
- A label that contains unescaped quotes is recovered whole.
- A component name the renderer does not know is shown as plain text built
  from its string arguments.
- A statement nothing can recover is shown as raw text after the rendered
  parts, and a block with no usable `root` falls back to its raw source. No
  malformed block ever disappears without a trace.
- References are expanded with a bounded budget: a block whose graph expands
  past the depth or size limit falls back to its raw source instead of
  spending seconds laying out an exponentially large tree.

## Fill-in buttons (`@ToComposer`)

Most buttons send a message: `Button("Add places to eat",
@ToAssistant("Add places to eat"))` puts that text in the transcript as your
next turn. Some buttons instead ask *you* for a value. "Şu değişkenleri
tanımla: " is the start of a sentence, not a turn, and clicking it used to send
that half-sentence as a prompt. A button like that now fills your input
instead, and sends nothing:

```openui
root = Card([head, ask])
head = TextContent("Deploy needs three variables", "title")
ask = Button("Şu değişkenleri tanımla", @ToComposer("Şu değişkenleri tanımla: {}"))
```

- The text lands in the composer — the TUI draft, or the web chat's message
  box — and nothing is sent. You finish the sentence and press Enter.
- The text must carry a literal `{}`: it marks where the caret lands, and
  the marker itself is removed. A button without `{}` sends its text, even
  when it is written `@ToComposer`; the marker is the only signal, because
  ordinary send buttons end in a colon or an ellipsis too.
- If you had already typed something, the text is inserted at the caret
  instead of replacing your draft, with one space added when the two pieces
  would otherwise run together.
- A fill button is drawn with a trailing pencil — `[Şu değişkenleri tanımla
  ✎]` — so you can tell it from a send button before clicking.
- An `@ToAssistant` message that carries `{}` fills the input the same way,
  for a model that never learned `@ToComposer`. A colon, an ellipsis or a
  question mark at the end changes nothing: without `{}` the button sends.
- The action argument may also be a plain string instead of a call:
  `Button("Define the variables", "Define {}")` is read as the message it
  holds, under the same `{}` rule. With the marker the click fills, without
  it the click sends, so the web chat and the TUI do the same thing with the
  same button.

The same rules apply in both surfaces. The TUI renderer emits a
`yazi://composer/<text>` link and the click handler in
`internal/tui2/app/root_key.go` prefills the draft and moves the caret; the web
chat reads the action in `web/src/openui/action.ts` and hands the text to the
composer through the draft inbox. The web renderer's language has no
`ToComposer` built-in, so a block's `@ToComposer` is read as `@ToAssistant`
before parsing (`web/src/openui/render.ts`); the two calls are the same rule,
and only the `{}` marker decides. The behaviour is proven by
`TestOpenUIComposerButtonFillsTheDraft`, `TestOpenUIComposerPrefill` and
`TestOpenUIComposerButtonPrefillsTheDraftAndCaret` (Go) and by
`web/tests/openui_composer.test.ts`.

## OpenUI tier 1: every component, and the keyboard

An ` ```openui ` block can reach the whole OpenUI component library, not only the
original ten (`docs/openui.md` is the component reference; `AccordionItem`,
`Chips`, `Slider`, the seven charts and the rest are in it). The terminal draws
every one of them from the same program the web chat draws: a tab strip with
`←`/`→`, an accordion that opens and folds, a numbered step list, a coloured
callout, tag rows, a boxed code block with a copy gesture, metric rows, image
tiles, lists, follow-up suggestions, form fields, chips, option cards and the
charts.

```openui
root = Card([head, tabs, pick, go])
head = TextContent("Which model for the review?", "title")
tabs = Tabs([t1, t2])
t1 = TabItem("model", "Model", [pick])
pick = OptionCards("model", "single", [o1, o2], null, "opus")
o1 = OptionCard("opus", "opus", "Deepest review · slower")
o2 = OptionCard("flash", "flash", "Fast · cheap · your default")
t2 = TabItem("notes", "Notes", [note])
note = TextArea("notes", "What changed", 3)
go = Button("Review with opus", @ToAssistant("Review the change with opus"))
```

### Reading and working a block

* **`Alt+B` focuses the newest block** and `Esc` leaves it. A click on any
  control also focuses it. `Tab` and `Shift+Tab` move between the controls on
  screen, the way they move between fields in a form.
* `←`/`→` switch a tab, move a radio choice, step a select or a slider.
  `↑`/`↓` do the same inside a group, and otherwise leave the group.
* `Space` ticks a checkbox, flips a switch, chooses a chip or a card, and
  opens or folds an accordion section. `Enter` does the same, and also presses
  a button, runs a follow-up and opens an image.
* Typing goes into the focused field — a text field, a text area or a date. A
  date accepts digits and `-` only. `Backspace` deletes; nothing here moves a
  caret inside a field, because the field is a value, not a document.
* `y` copies the focused code block's source or the focused chart's CSV; `t`
  switches a chart between its plot and its numbers, and back — the table is the
  same control in another shape, so the focus, `t` and `y` all keep working.
  `Enter` on a chart copies its CSV.
* A button paints the keyboard's place like every other control: the focused
  button carries the selection background, and a form's first button is filled
  over exactly its own label (brackets and the composer's pencil included).
* **Nothing is sent on its own.** A field only holds its answer in the block.
  The button that follows carries the reader's answers (`Label: value`, one
  per answered field) and only a press sends or fills the composer. A
  follow-up sends its own text verbatim; the `{}` caret marker is a `Button`'s
  `@ToComposer` rule and means nothing to a follow-up.

The focus and the answers are the entry's own state, keyed by a hash of the
block's source, so a repaint, a resize, a relayout or a scrolled-away block
does not lose them. `Alt+B` is a rebindable action (`tui.openui.focus`, see
`docs/keybindings.md`); every other key belongs to the block while it is
focused, except the quit chord, which always quits.

### Narrow terminals

At 40 columns a block still shows every value: a tab strip drops its key
legend, a table cell wraps, a step's details move under the step, a form's
label column narrows and a wide label goes on its own row, an image gallery
puts one tile per row (one row of up to three pictures once they load), a bar chart prints one row per label, and every row is
measured in cells so a wide glyph cannot spill. No row is ever clipped: a tab's
panel and an accordion's body wrap in the columns they have left after their
indent, so a full row keeps its last word.

### Images and charts in a terminal

While pictures are off, or before one has loaded, an image is a framed tile:
its alt text on the rule, two rows of a colour picked from the image's own
address, and for a web address every cell linked to it — `Enter` opens it in
the browser. With the default setting the tile is replaced by the real picture
once you allow its site; see [Pictures in replies](#pictures-in-replies)
below. An address with no scheme, or a `file:///…` address, is a picture file
too (see below); its tile carries no browser link. Unsafe schemes
(`javascript:`, `blob:`, SVG data URLs) never become a link; the alt text is
shown instead.

Every chart names itself: the plot's first row carries the component name at
the right (the chart package paints it beside the agent's heading, or alone when
there is none), and the table view paints the same tag over its numbers.

Charts are drawn by `internal/tui2/widgets/chart`: eighth-block bars, braille
lines and areas, points for a scatter, percentage bars for a pie and a table
for a radar. A value the model wrote as `null` is a gap, never a zero. The
corner tag names the chart, so an unlabelled plot still says what it is.

### Pictures in replies

An OpenUI `Image` or `ImageGallery` can show its real picture in the
transcript. Whether it loads is the **Load images in replies** setting (ask,
on, off; ask by default) and the **Allowed image sites** list; the daemon
fetches and cleans the picture. Both settings, the privacy reasons and the
daemon's limits are in [Pictures in replies](reply-pictures.md). This section
is what the terminal draws.

**What a picture goes through.** A picture is fetched only once its box is on
screen (`PicturePlacements` in `internal/tui2/app/root_pictures.go`,
`TestPicturesFetchOnlyWhatIsInView`). Until the answer comes it is the framed
tile with `Loading…` in it. In ask mode, a picture whose site is not allowed
yet is the tile with **Load from &lt;site&gt;** in it
(`TestPictureAskTileNamesTheSiteAndHasABox` in
`internal/tui2/widgets/markdown/picture_test.go`). A picture that fails for
any reason goes back to the plain tile and is not retried on its own
(`TestPictureFailureFallsBackToTheTile`, `TestRefusedApproveAsksAgainWithoutLooping`).
With the setting off nothing is fetched and the tiles are drawn exactly as
before (`TestPicturesOffKeepTheTile`, `TestPictureTilesUnchangedWhenTheAppAnswersTile`).

**Pictures that are files.** An `Image` or `ImageGallery` src that has no
scheme (`/tmp/chart.png`, `mockups/home.png`) or is `file:///…` is a picture
file; it must not be empty, must be at most 4000 characters, must not carry
control characters and must not begin with `//` (`IsFilePicture` in
`internal/tui2/widgets/markdown/picture.go`, `TestIsFilePictureRules`). The
daemon saved a copy of the file with the reply, so the terminal asks
`session.picture` for the reply entry's copy and never opens the path itself.
A live reply has no durable entry id until its `message_end`; until then the
tile says `Loading…` and no request is made. The cache key is the chat, reply
entry, src and box (a reply in another chat, or another entry, never shares a
copy); switching chats drops answers still in flight
(`TestFilePictureLoadsOnlyOnceTheEntryIsNamed`,
`TestFilePictureSameSourceInTwoEntriesIsTwoFetches`,
`TestFilePictureSwitchDoesNotDrawIntoTheOtherChat`,
`TestProjectMessageEndCarriesEntryID` in `internal/tui2/host`).

When a file cannot be shown, the framed tile carries the contract's sentence
inside it instead of the fill: `<file> was not found`, `<file> is not allowed
in this chat`, `<file> is too large`, `<file> is not a picture`, or `<file>
could not be read` for a failed or timed-out call; an old daemon without
`session.picture` says `Update yazi on the computer to see this picture`
(`PictureProblemText`, `TestPictureProblemTextsMatchTheContract`,
`TestFilePictureProblemsShowInsideTheTile`,
`TestFilePictureFailedCallAndOldDaemonWords`). A failed call is forgotten on a
reset or resync after a reconnect and asked once more, while a problem the
daemon answered stays (`forgetFailedPictures`,
`TestFilePictureCallFailureRetriedOncePerReconnect`,
`TestFilePictureDaemonProblemSurvivesReconnect`). A message that streams text,
thinking and text again gives its entry id to every assistant block of that
turn (`TestSetAssistantEntryIDNamesEveryAssistantBlockOfTheMessage`), the live
head keeps history paging from asking with a later live id
(`TestLiveReplyEntryIDDoesNotDisturbHistoryPagingOrResync`), and a side
thread's reply has no durable entry to ask for, so its file picture stays the
description tile (`TestSideThreadFilePictureDrawsDescriptionAndNeverAsks`). `<file>` is the src without
`file://`. When the sentence does not fit, the file name is cut from its front
so the end of the name and the reason stay visible
(`TestFilePictureProblemCutsTheNameKeepingItsEnd`). A file picture has no
browser address: `o` does nothing on it and on its larger view, and the larger
view's hint names only close (`TestFilePictureEnterLargeEscAndNoBrowser`).
The larger view asks `session.picture` with `full: true` only when the screen
box has fewer pixels than the file; otherwise it asks for the box, which the
daemon never enlarges (`TestFilePictureEnterLargeEscAndNoBrowser`,
`TestFilePictureSmallFileUsesABoxForTheLargeView`). File pictures use the same
kitty, iTerm2, sixel and half-block paths, at 80 and 40 columns and across a
resize (`TestFilePictureHalfBlocksAndPixelsAt80And40`), and a gallery keeps its
one row of whole pictures (`TestImageGalleryFilePicturesKeepOneRow`). With the
setting off the description tile is drawn and nothing is called
(`TestFilePictureOffDrawsTheDescriptionTileAndCallsNothing`).

**Size.** A picture keeps its shape, is as wide as its block at most, and is
at most 12 rows tall (`MaxPictureRows` in
`internal/tui2/widgets/markdown/picture.go`,
`TestPictureRowsAreBoundedAndRectangular`). Its caption is drawn under it. A
gallery with loaded pictures is one row of up to three pictures side by side,
each up to 24 columns wide; items past the third keep the framed tiles below
it, so every image is still on screen and `Tab` still reaches each one
(`imageGallery` in `internal/tui2/widgets/markdown/openui_content.go`,
`TestPictureGalleryKeepsOneRow`, `TestPictureGalleryNarrowFitsAtLeastOne`).

**How it is drawn.** Under every loaded picture the terminal paints a preview
in coloured half blocks (`▀`, two pixels per cell) made from the same PNG
(`term.PictureRowsEnv` in `internal/tui2/term/halfblock.go`). On a terminal
with a graphics protocol the real pixels are placed over that preview. The
protocol is the one the startup probe found for the header logo, including
the tmux rules and `YAZI_IMAGE_PROTOCOL` (see
[the header brand mark](platforms.md#the-header-brand-mark)):

| Terminal | Loaded picture | Partly scrolled out or covered |
| --- | --- | --- |
| kitty graphics | real pixels | real pixels, cropped to the rows still visible |
| iTerm2 inline images | real pixels | half-block preview until it is wholly visible again |
| sixel, cell size known | real pixels | half-block preview until it is wholly visible again |
| sixel, cell size unknown | half-block preview | half-block preview |
| kitty or iTerm2 through tmux passthrough, fullscreen | real pixels, as above | as above |
| tmux passthrough, inline mode or pane position not yet known | half-block preview | half-block preview |
| colour, no graphics protocol | half-block preview | half-block preview, cut at the edge |
| `NO_COLOR` set | the framed tile; nothing is fetched | the framed tile |

The protocol choice is `pictureProtocol` in `internal/tui2/app/root_pictures.go`
(sixel needs a measured cell size); the cropping rules are `term.Place`
(`TestPlaceKittyCropsToTheClip`, `TestPlaceCellProtocolsAreWholeOnly` in
`internal/tui2/term/place_test.go`); the lifecycles are
`TestKittyReplyPictureLifecycle` and `TestCellProtocolReplyPictureLifecycle`;
the fallback is `TestPictureHalfBlockFallback`; `NO_COLOR` is
`picturesActive`, `TestPictureNoColor` and `TestPictureRowsEnvHonoursNoColor`.

**Inside tmux.** With `allow-passthrough on`, tmux hands a wrapped picture to
the outer terminal at the outer terminal's cursor, which a cursor move sent to
the pane does not reach. So each placement carries its own move inside the
wrapper, to the pane's position on the outer terminal plus the picture's
cell. The TUI asks tmux where the pane is (`tmux display-message`) at startup
and again after every settled resize; until the answer arrives, if tmux cannot
be asked, and in the inline (non-fullscreen) mode, whose rows on the outer
terminal are unknown, pictures and the header mark show their half-block
preview instead of guessing (`pixelsBlocked` and `placeAt`;
`TestTmuxPassthroughPlacementMovesInsideTheWrapper`,
`TestTmuxPassthroughWithoutAPaneOffsetPlacesNoPixels`). A sixel that tmux
draws itself is unaffected.

tmux also drops a passthrough, silently, while it is still catching up on a
redraw of the pane (a burst of output to a slow client), and it never replays
one. So inside tmux a kitty picture is sent whole with every placement: its
pixels and the placement travel in one passthrough, on the frame it appears
or moves (not on every frame), and arrive together or not at all. One that is
dropped leaves the half-block preview under it showing until the picture next
moves or scrolls; the preview cells are never cleared under a picture in tmux,
the header mark's included. A picture too large for one passthrough (tmux
reads at most 1 MiB) keeps its preview (`placeAtWith` in
`internal/tui2/app/logo_place.go`; `TestTmuxKittyPlacementCarriesItsPixels`,
`TestTmuxKittyPictureTooLargeKeepsItsPreview`,
`TestTmuxPixelMarkKeepsItsHalfBlockCells`). A pane that moves without
changing size (`swap-pane`) is noticed only at the next resize.

A sixel or iTerm2 picture inside tmux (the header logo and reply pictures)
also needs the frames around it written without a synchronized update.
tmux 3.8 repaints, whole, every row a synchronized update touched once the
update ends, and that repaint erases the outer terminal's pixels of a picture
on those rows without drawing the picture again; it came back only with
tmux's next full redraw (its status refresh). That was the logo vanishing on a
mouse wheel over the start page, or on any repaint, and reappearing a few
seconds later. Inside tmux those frames are therefore plain writes, which tmux
batches for the outer terminal anyway; outside tmux, and for kitty inside it,
every frame stays one synchronized update (`cellPictureInTmux` in
`internal/tui2/app/loop.go`, `term.Options.NoSync`;
`TestTmuxKeepsTheCellPictureOnAWheelOverTheStartPage`,
`TestFramesStaySynchronizedOutsideTmuxAndForKitty`, against a terminal model
that applies tmux 3.8's repaint rule; checked against a real tmux 3.8 with a
foot-like sixel client).

- At most six pictures are placed as pixels per screen, top to bottom; the
  rest show their half-block preview (`maxPlacedPictures`,
  `TestAtMostSixPicturesArePlaced`).
- A picture is placed only on cells that still belong to it in the frame being
  drawn, so it never paints over the header, the composer, the footer or a
  dialog (`TestPicturesNeverPaintOverChromeOrAModal`).
- A picture is written when it appears, moves or changes, not on every frame,
  and it waits for a window resize to settle
  (`internal/tui2/app/picture_place.go`,
  `TestReplyPicturesWaitForTheResizeToSettle`). Kitty pictures are removed
  before an editor hand-off and a screen switch
  (`TestEditorHandoffDeletesKittyPictures`,
  `TestScreenSwitchDeletesKittyPicturesBeforeTheSwitch`).
- Fetched pictures are kept in memory for the open conversation (64 pictures,
  32 MiB) and dropped when you switch conversations or turn the setting off and on again
  (`pictureCacheEntries`, `pictureCacheBytes`, `syncPictureRows`).

**Keys and clicks.** Focus a picture like any other block control (`Alt+B`,
then `Tab`).

| Gesture | On a picture | On a "Load from &lt;site&gt;" tile |
| --- | --- | --- |
| `Enter` or `Space` | opens the larger view | allows the site and loads the picture |
| `o` | opens the address in the browser; does nothing on a file picture | opens the address in the browser |
| click | opens the address in the browser; on a file picture opens the larger view | allows the site and loads the picture |

The larger view is a panel the width of the screen with the picture fetched
again at that size; it shows the caption and a hint naming the close key and `o open in browser`.
`Esc` closes it, `o` opens the address, and a terminal resize fetches the
right size again (`internal/tui2/app/root_picture_overlay.go`;
`TestPictureOverlayEnterEscAndO`, `TestLargerViewRefetchesOnResize`).
Turning pictures off closes it (`TestTurningPicturesOffClosesTheLargerView`).
Only `http` and `https` addresses open in a browser; a `data:` picture does
not (`browserURL`, `TestOpenUIImageClickNeverOpensADataURL`).

A click counts only inside the picture's own box. The cells of a picture carry
a private `yazi://picture/` link, and an agent can write that link into plain
text too; a click on such text neither loads a site nor opens anything
(`pictureAt`; `TestPictureClickOpensItsAddressAndForgedLinksDoNot`,
`TestForgedPictureLinkToAnAskingPictureDoesNothing`). A press on **Load from**
is the only way a site is allowed (`TestAskTileLoadsTheSiteAfterEnter`,
`TestAskTileClickLoadsAndOOpens`). While the allowed sites are managed by
home-manager there is no **Load from**: the tile is the plain one and `Enter`
or a click opens the address (`TestManagedSitesShowThePlainTile`). Nothing a
picture does is sent to the agent.

**Not yet checked on a real screen.** The protocol behaviour above is proven
against recorded escape sequences in the tests. Checking it by eye in kitty,
iTerm2, WezTerm, a sixel terminal and inside tmux is still to be done.

### Security and bounds

A block is model output, so the terminal treats it as untrusted in both
directions:

* **A hostile block cannot exhaust the client.** Component nesting is bounded in
  the parser (128 levels; a deeper reply falls back to its source instead of
  exhausting the stack), a block paints at most 400 rows, a table at most 200
  rows and 24 columns, one authored string is cut at 4,000 characters, a code
  body at 20,000, and a button's message at 4,096. Every list and group has its
  contract ceiling as well.
* **Text is text.** C0/C1 controls, DEL and the bidi/format controls
  (`U+202E` and its family) are removed before a cell is painted and before a
  value is copied, so a label cannot re-order the cells around it and a copied
  CSV cannot carry an override.
* **A field is one line.** A form's summary writes a newline as the two
  characters `\n`, so a value cannot forge an extra "System: …" line in the
  message the reader sends; two fields with one name are one answer, and the
  first is the one sent.
* **State belongs to the reply.** A block's key mixes the entry's identity into
  the hash of its source, so the same program sent twice has two state maps, and
  a click on the older reply cannot change the newer one's hidden answers.
* **Only the renderer's gestures act.** A `yazi://openui/` link changes state or
  copies something only when it names a control that entry actually painted, and
  a copy is the control's own source — never the URL's payload. Agent prose can
  contain such a URL; clicking one does nothing.
* **Only web addresses open.** Every open path — a markdown link, an image tile,
  a button, a sign-in — passes the same `http`/`https` check before a process is
  started, and an image is a link only for `http(s)` and base64 raster data URLs
  (never SVG).
* **The keyboard belongs to one thing.** A click in the draft or a panel opening
  ends a block's focus, so typing goes to the message and `Enter` sends it.

### What proves it

* `internal/tui2/widgets/markdown/openui_parity_test.go` — every component in
  `web/src/openui/library.ts` has a terminal renderer, one program per
  component renders at 80 and at 40 columns with its text on screen, and each
  chart's table view carries its values.
* `internal/tui2/app/openui_state_test.go` — a form's fields can all be worked
  with no effect and an empty composer; `Alt+B`/`Tab`/`Space`/`Enter`/`Esc`, a
  send button carrying the on-screen summary, a follow-up sending its text, a
  click ticking a box, quitting from a focused block, the answers surviving a
  relayout, a form's summary naming exactly what the screen shows (a select
  seeded by an item's value, a multiple choice by `defaultValue`, a range date,
  one line per field, a duplicate name once), identical blocks in two replies
  keeping separate answers, forged links doing nothing, only web addresses
  opening, the focus ending on a click in the draft or a panel, and the measured
  cost of a keypress in a large block.
* `internal/tui2/widgets/markdown/openui_security_test.go` — control
  characters become visible replacement characters, bidi overrides never reach a
  cell or a copied CSV, a follow-up sends its text verbatim, only safe image
  schemes become links, deeply nested replies fall back instead of crashing, a
  500-tag block and every other container stop at their bound, and a non-finite
  chart value never reaches the grid.
* `internal/tui2/app/picture_test.go`, `internal/tui2/app/picture_file_test.go`,
  `internal/tui2/widgets/markdown/picture_test.go`,
  `internal/tui2/widgets/markdown/picture_file_test.go`,
  `internal/tui2/host/sessionpicture_test.go`, `internal/tui2/term/place_test.go`
  and `internal/tui2/app/transcript/pictures_test.go`
  — pictures in replies: what is fetched and when, the ask tile, the cap of six,
  the per-protocol placement and cropping, the half-block fallback, `NO_COLOR`,
  the larger view, clicks that count only inside a picture's box, and file
  pictures: the session.picture wire, the entry id from message_end, the
  problem sentences, the cache key and the larger view's full rule.
* `internal/tui2/render/clean_bidi_test.go` — the cell boundary strips the bidi
  and format controls and keeps a zero-width joiner intact.
* Captures at 80 and 40 columns of one block holding every component were
  taken from the renderer for this change; the parity test is the regression
  net that keeps taking them.

## Mermaid fences

A ` ```mermaid ` fenced block is handed to the diagram renderer
(`internal/tui2/widgets/mermaid`). When it can lay the diagram out, the
picture is drawn as preformatted box-drawing lines in the code-block style —
unwrapped, and selectable like any code block. When the source cannot be
rendered, the fence falls back to an ordinary code block, so the source is
never hidden. The renderer supports flowcharts only and is capped at 400
nodes and 2000 edges (`docs/mermaid.md` has the details).
