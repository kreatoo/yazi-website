# Generative UI: OpenUI blocks

An answer can carry a small, interactive interface instead of only text. The agent
writes a fenced ` ```openui ` block of OpenUI Lang, and both clients — the web chat
and the terminal — draw the same block. The block is plain text in the transcript:
nothing is compiled, nothing is fetched, and the same message still reads correctly
with JavaScript off.

```openui
root = Card([head, plan, go])
head = TextContent("Deploy plan: notifications", "title")
plan = Steps([s1, s2])
s1 = StepsItem("Specs redesign", "5baf5a9e · gate green")
s2 = StepsItem("Sandbox status fix", "e1bbbd32")
go = Button("Ship it", @ToAssistant("Ship the notifications release"), "primary")
```

Paste that into a message box (or ask "show me the deploy plan as an openui block")
and both clients render it.

## Nothing is sent on its own

This is the rule everything else is built on, in the web chat and in the terminal
alike:

* **A field, chip, checkbox, radio, switch, slider, date, tab or accordion only
  holds its value locally.** The value lives in the block's own state — in the
  terminal in the transcript entry's own state, in the web chat in the browser,
  under the conversation entry the block belongs to. The agent sees nothing.
* **Only a press sends.** The reader presses a send button and that press is the
  message: the button's own text plus one `Label: value` line per answered field
  when it sits in a `Form`. Nothing else produces a turn, and no background
  process, timer or repaint sends anything.
* **What a press sends is text, never a command.** A card's message goes to the
  agent as it is, also when it starts with `/`. In the terminal it runs no slash
  command, takes no pasted image from your draft, and leaves what you were typing
  in the box. Up does not bring back one that starts with `/`, holds an `@` or
  names a pasted image, in either client. A press that fails does not put it in
  the box (press the button again). Where a sent card message does come back into
  the box (the session tree, revert, edit, a refused regenerate), `> ` goes
  before a leading `/` and `[image #1]` becomes `[image 1]`, so that nothing in
  it runs or attaches, also after you set it aside. Pressing Enter without editing
  it sends it as text once more. `internal/tui2/app/openui_send_test.go` and
  `web/tests/ui_messageedit.test.ts` hold this.
  The web chat and the terminal also mark what a card sends, so that an outside agent cannot take it
  for one of its commands or open a file it names ([ACP agents](acp.md#what-an-agent-reads-in-a-message)).
* **A fill cannot run by itself.** When the draft starts with `/` after a card
  filled it (also a command you had half typed), it gets `> ` in front, so Enter
  sends it as a message; delete the `> ` to run it yourself. The web chat and the
  terminal do the same. Only the card itself can fill or send: a link written in
  the answer's prose does neither.
* **The terminal says what a press sends too**, under the control, by the web's
  rules (point 5 of [Interaction](#interaction-how-a-value-reaches-the-agent)). A label too wide for the terminal gets the line as well,
  buttons with a line have a row each, and a block so long that it is cut short
  turns off the buttons that have a line.
* **`@ToComposer("… {}")` fills, it does not send.** The text lands in the message
  box (web) or the draft (terminal) with the caret at the `{}` marker, and the
  reader edits and sends it themselves. A button without a literal `{}` sends its
  text even when written `@ToComposer`, because the marker is the only signal.
  `@ToAssistant` with `{}` follows the same rule.
* **A `FollowUpBlock` is the one other send gesture.** Each suggestion is a button
  whose text *is* the next message; pressing one sends it verbatim, and a `{}` in a
  follow-up stays literal because the caret marker belongs to a button's
  `@ToComposer` only. A `ListBlock` row with an `action` behaves like a button; a
  row without one is plain text.

The web chat proves this with `web/tests/openui_tier1_interact.test.ts` (no field
can send) and `web/tests/openui_composer.test.ts` (the composer fill); the terminal
proves it with `TestNoOpenUIValueLeavesWithoutAPress`, `TestOpenUIFollowUpSendsItsOwnText`,
`TestOpenUIComposerButtonFillsTheDraft`, `TestOpenUIFollowUpSendsItsTextVerbatim` and
`TestOpenUIComposerButtonPrefillsTheDraftAndCaret`.

## Where a block starts

Name the top component `root`. The web chat also finds it without that name: a
bare `Card([…])` line, or a `Card` given any other name, is drawn with everything
in it. The terminal needs `root =` or the bare `Card([…])` line
(`parseOpenUIProgram` in `internal/tui2/widgets/markdown/openui.go`).

## What the two clients share

* Same component names, same positional arguments, same values. A block moved
  between the web and the terminal looks different and reads the same.
* **Nothing acts on its own.** See the section above: values stay local until a
  button, follow-up or list action is pressed, and the agent learns the readable
  summary, not a map of internal names.
* **Text is text.** An agent-authored string is a text node in both clients: never
  markup, never a link unless the component is a link, never a control character
  (a bidi override or an escape sequence is stripped before it is drawn).
* **A long block is cut, not failed.** Every list has a ceiling and says what it
  left out ("60 of 500 tags shown"). A block never fails to parse because it is
  big.
* **A component one client cannot draw shows its data as text** rather than
  nothing. In the web the same rule applies to a malformed block: it falls back to
  its own source with the parser's first complaint, and an image the client will
  not load is drawn as its alt text.

## Interaction: how a value reaches the agent

1. The reader types in a field, picks a chip, ticks a checkbox or drags a slider.
   That writes **local form state** only. In the terminal the answers live in the
   transcript entry and survive a relayout; in the web chat an answered form
   survives a reload too, because the answers are kept per conversation entry in
   the browser and are cleared when the conversation is deleted.
2. Nothing is sent. The agent sees nothing.
3. The reader presses a button. Inside a `Form` in the web chat, the button first
   validates the fields (`rules`) and refuses on a blocker; in the terminal the
   button carries the answers currently on screen. Then it sends its own message
   plus one line per answered field:

   ```
   Release the plan

   Channel: stable
   Platforms: macOS arm64, Linux amd64
   Rollout: 10% first
   Max parallel builds: 4
   Release date: 2026-12-18
   Focus: security, concurrency
   Model: opus
   ```

   The label comes from the `FormControl` the field sits in. Empty fields are left
   out, every line is a single line (a newline inside a value is sent as the two
   characters `\n`, so a value can never forge a second "System: ..." line), and
   the whole summary is capped at 12 lines of 200 characters.
   `@ToComposer("release plan: {}")` fills the message box with exactly that text
   instead of sending it, so the reader can edit before sending.
4. **Only a form's own button carries that form's answers.** A follow-up, a list
   row or a button outside a form sends its own text and nothing else, even when
   other fields in the same block hold values. Two fields given the same name:
   the first keeps it and the form says so. Two forms with the same name are kept
   apart.
5. A button says what its click sends. The only one with no line under it is one
   whose message *is* its label. Capitals, runs of spaces and line breaks, and
   quotes, brackets, dashes or `…` at either end do not count, nor do `. , ; : ? !`
   at the end (`Go` that sends `go?!` is quiet). Nothing else falls away: `Logout`
   that sends `/logout` gets the line, and so do `notes.txt` sending `@notes.txt`
   and `env` sending `.env`. Every word counts, in order: `Yes` that sends
   `Yes, do it` gets the line, and so does `Push to main` that sends
   `Do not push to main`.
   Anything else shows `Sends:` (or `Fills the box with:`) and the whole message in small
   text under the button, or under the row for a list item. The line is also
   there when the message holds characters that cannot be seen (they are written
   out, as in `[U+202E]`), when it is longer than 4000 characters (its beginning
   and its end are shown), when a label is cut short on screen, and when a label
   without a letter or digit, such as a lone 👍, is not exactly the message. A
   button in a form also writes out what cannot be seen in the answers it would
   send (a value, a label, an option), and the line follows as you type. The line
   changes nothing in what is sent.
6. A `FollowUpBlock` is a row of buttons that send their own text — pressing one
   *is* the button press. A `ListBlock` row with an `action` behaves like a button;
   a row without one is plain text.

Outside a `Form`, a choice still only holds its value and the button that follows
sends only its own text: write the choice into the button — for example
`Button("Review with opus", @ToAssistant("Review with opus"))`. Both clients keep
that rule (the web action target drops the renderer's block-wide field state when
there is no form name), so a block never invents a second pipeline. The TUI keys
that work the same controls are in "In the terminal: keys and rendering" below.

## The components

Names and argument order follow the official OpenUI library
(`@openuidev/react-ui`), so a model that knows OpenUI already knows these.
Arguments are positional: `AccordionItem(value, trigger, content)` means exactly
that order, and an optional argument is skipped with `null`.

### Layout

| Component | Arguments | What it draws |
| --- | --- | --- |
| `Card` | `children` | the bordered surface holding one answer |
| `Stack` | `children, direction?, gap?` | a row or column with a fixed gap |
| `Tabs` / `TabItem` | `items` / `value, trigger, content` | a tab strip; one pane at a time, first shown |
| `Accordion` / `AccordionItem` | `items` / `value, trigger, content` | collapsible sections; first open, one at a time |
| `Steps` / `StepsItem` | `items` / `title, details` | a numbered list of steps |
| `Separator` | `orientation?, decorative?` | a rule; `decorative` hides it from screen readers |

The web tab strip is keyboard operable (`←`/`→`, `Home`, `End`); an accordion head
is a real button with `aria-expanded`.

### Content

| Component | Arguments | What it draws |
| --- | --- | --- |
| `TextContent` | `text, size?` | a paragraph; `title` is the card heading |
| `Callout` | `variant, title, description, visible?` | a banner: `info`, `warning`, `error`, `success`, `neutral` |
| `Tag` / `TagBlock` | `text, icon?, size?, variant?` / `tags, size?` | one badge / a wrapped row of badges |
| `CodeBlock` | `language, codeString` | monospace body with a language label and a Copy button |
| `Image` | `alt, src?` | one image from a file path or web address (alt first, as official has it) |
| `ImageGallery` | `images` | a grid of `{src, alt?, details?}` from file paths or web addresses; a tile opens larger (Escape closes) |
| `Icon` | `name, category?` | a named glyph, or its name as text |

A picture's `src` can be a file path in the project (relative, absolute, a
Linux sandbox's `/workspace/...`, or `file:///...`), an `http(s)` URL, or
`data:image/<raster>;base64,` data. Anything else — `javascript:`, `blob:`,
SVG data URLs — is dropped and the alt text is drawn instead. A `ListItem`'s
`image` is the same `{src, alt}` object.

An `Image` or `ImageGallery` shows the real picture in both clients. For a
file, the daemon copies the file when the reply is saved and renders it
through `session.picture`; for a web address it fetches the address with
`image.fetch`, checks and re-encodes it, and the client draws the PNG it gets
back. Neither client opens a path or contacts a picture's host itself. A
`data:` picture in the reply is drawn from its own bytes. Whether pictures
load is the **Load images in replies** setting:

* **Ask** (the default) — a picture from a site you have not allowed shows
  **Load from &lt;site&gt;**. Pressing it adds the site to **Allowed image
  sites** and loads the picture, and every other picture waiting on that site
  loads with it. Later pictures from that site load without asking. A file
  picture loads without asking: nothing leaves the computer.
* **On** — every picture loads.
* **Off** — nothing is fetched. The terminal shows the framed tile; the web
  chat shows the alt text with an **Open** link. A file picture shows its
  description and reason instead.

Loading a picture tells its host that the conversation was opened, and the
address is written by the model, so a picture can carry data out of the
conversation in its query string; that is why ask is the default. The
settings, the privacy note, the daemon's limits (8 MiB downloads and 4096 px a
side for web pictures; 20 MiB, 16 megapixels and 16384 px a side for files;
PNG/JPEG/GIF/WebP) and how to show a screenshot or chart you made are in
[Pictures in replies](reply-pictures.md). In the web chat a gallery tile that
shows its picture opens an enlarged view (Escape or **Close** closes it); a
picture is fetched only when it comes within 400 px of the visible page, and
the page's image policy stays `img-src 'self' data:`
(`web/src/openui/components/ReplyPicture.svelte`,
`web/src/openui/components/ImageGallery.svelte`,
`web/tests/openui_images.test.ts`). The terminal side is in
[Transcript rendering](tui-markdown-rendering.md#pictures-in-replies).

`TagBlock` colours a status word by meaning: `pushed` is green, `blocker` red,
`needs review` amber. The palette is the same one the terminal uses.

### Data

| Component | Arguments | What it draws |
| --- | --- | --- |
| `Table` / `Col` | `columns` / `label, data, type?` | a results table (200 rows, then a note) |
| `MetricIndicatorInline` | `value, subtext?, trend?` | a headline number, a trend, a caption |
| `MetricIndicatorWithStrikethrough` | `value, subtext?, previousValue?, trend?` | the same with the old number struck through |
| `ListBlock` / `ListItem` | `items, variant?, size?` / `title, subtitle?, image?, actionLabel?, action?` | numbered or image rows; a row with an action is a button |
| `FollowUpBlock` / `FollowUpItem` | `items` / `text` | suggested next messages; a click sends that text |

`value` and `previousValue` are strings the model has already formatted
(`"1,311"`, `"424 KB"`, `"46%"`); the client never re-formats a number the agent
wrote. A trend is `{ direction: "up" | "down", value: 12 }` and means percent.

### Forms

| Component | Arguments | Value stored |
| --- | --- | --- |
| `Form` | `name, buttons, fields?` | the container: 12 fields, 4 buttons |
| `FormControl` | `label, input, hint?` | a labelled field; the label is the summary's name |
| `Input` | `name, placeholder?, type?, rules?, value?` | text; a `password` type is drawn as a plain text field |
| `TextArea` | `name, placeholder?, rows?, rules?, value?` | text (2–12 rows) |
| `Select` / `SelectItem` | `name, items, placeholder?, rules?, value?, size?` / `value, label` | the chosen item's value |
| `CheckBoxGroup` / `CheckBoxItem` | `name, items, rules?, value?` / `label, description, name, defaultChecked?` | a map of item name to checked |
| `RadioGroup` / `RadioItem` | `name, items, defaultValue?, rules?, value?` / `label, description, value` | the chosen item's value |
| `SwitchGroup` / `SwitchItem` | `name, items, variant?, value?` / `label?, description?, name, defaultChecked?` | a map of item name to on |
| `Slider` | `name, variant, min, max, step?, defaultValue?, label?, rules?, value?` | the number(s) the handles sit on |
| `DatePicker` | `name, mode?, rules?, value?` | `YYYY-MM-DD`, or `[start, end]` |
| `Chips` / `ChipItem` | `name, type?, items?, rules?, defaultValue?` / `value, label, icon?, disabled?` | one value, or the chosen values |
| `OptionCards` / `OptionCard` | `name, type?, items?, rules?, defaultValue?` / `value, title, subtitle?, topContent?, disabled?` | one value, or the chosen values |
| `Button` / `Buttons` | `label, action?, variant?` / `buttons, direction?` | the press that sends |

`rules` is the same object everywhere: `{required: true, email: true, min: 8,
maxLength: 100, pattern: "^…"}`. In the web chat the client shows the error when a
form button is pressed ("blocker"); the agent never writes error text. A group
field's `required` means "at least one chosen". `null` in the `rules` place means
no rules.

### Charts

Seven chart components, with the official names and argument order. The web draws
SVG, with the value on hover (tap on a phone). The terminal draws blocks and
braille. Both read the same block, so a chart written for one client works in the
other.

| Component | Arguments | What the terminal draws |
| --- | --- | --- |
| `BarChart` | `labels, series, variant?, xLabel?, yLabel?, height?, stackGroups?` | eighth-block columns over a category axis; at 40 columns or fewer, one row per label |
| `LineChart` | `labels, series, variant?, xLabel?, yLabel?, height?` | a braille polyline over a category axis |
| `AreaChart` | `labels, series, variant?, xLabel?, yLabel?, height?` | the same line, filled down to the baseline |
| `PieChart` | `labels, values, variant?, appearance?` | one labelled percentage bar per slice; the total is in the heading when the chart has one |
| `HorizontalBarChart` | `labels, series, variant?, xLabel?, yLabel?` | one row per label: name, bar, value |
| `RadarChart` | `labels, series` | a table of axes, with a bar per series on each row |
| `ScatterChart` | `datasets, xLabel?, yLabel?` | braille dots over numeric x and y axes |

`PieChart` also still accepts the older payload `PieChart([Slice("a", 1), …])`
where the first argument holds `Slice` components instead of plain labels.

The data components are virtual: they only ever appear inside a chart.

| Component | Arguments |
| --- | --- |
| `Series` | `category, values` |
| `Slice` | `category, value` |
| `ScatterSeries` | `name, points` |
| `Point` | `x, y, z?` |

```openui
requests = BarChart(["Mon","Tue","Wed","Thu","Fri","Sat","Sun"], [Series("requests", [42,58,35,71,64,22,18])], "grouped", "day", "requests")
```

A terminal at 80 columns draws that as:

```
Requests per day · requests                                             BarChart
90┤
  ┤                                    ▁▁▁▁
70┤                                    ████       ▃▃▃▃
  ┤              ▆▆▆▆                  ████       ████
50┤   ▂▂▂▂       ████                  ████       ████
  ┤   ████       ████       ▄▄▄▄       ████       ████
30┤   ████       ████       ████       ████       ████       ▂▂▂▂
  ┤   ████       ████       ████       ████       ████       ████       ▆▆▆▆
10┤   ████       ████       ████       ████       ████       ████       ████
 0┼─────────────────────────────────────────────────────────────────────────────
       Mon        Tue        Wed        Thu        Fri        Sat        Sun
   day
```

and at 40 columns, where seven columns per category is too thin to read, it turns
on its side:

```
Requests per day · requests     BarChart
Mon ████████████████████              42
Tue ███████████████████████████       58
Wed ████████████████                  35
Thu █████████████████████████████████ 71
Fri ██████████████████████████████    64
Sat ██████████                        22
Sun ████████                          18
```

#### How each shape is drawn

* **Bars** use the eighth-block ladder `▁▂▃▄▅▆▇█`, so a 42 and a 44 differ on
  screen. A chart with more than one series groups the bars within a category (or
  stacks them with `variant: "stacked"`); a legend under the plot names each
  series in its own colour — a single-series cartesian chart is named by the
  heading instead. On the web, `stackGroups` (web-only) lets series sharing an id
  share a bar in grouped mode, and negative bars hang below the baseline. Dense
  category labels thin out rather than overlap.
* **Lines and areas** are braille, 2x4 dots per cell: a 70-column plot is 140 dots
  wide, so a slope stays a slope. A `null` value breaks the line instead of
  bridging a gap the data does not have. `variant: "step"` draws axis-aligned
  segments; `natural` is drawn straight in the terminal, because smoothing is
  below what a cell can show. The web (only) draws `natural` as a smooth
  Catmull-Rom curve, and an area closes its path on the zero baseline.
* **A pie** is percentage bars in the terminal, not a ring: a terminal has no
  corner worth drawing a circle in, and a 2% slice still gets a visible mark.
  Percentages come from the values and always add up to 100. The web draws a
  full pie or donut with one arc per slice; its legend sits below the chart, or
  beside the donut above 380 px, and carries the shares. A slice with more than
  the six palette entries cycles the colours.
* **A radar** is a table of axes with a bar per series, scaled to that axis'
  strongest value: it keeps the comparison the radar exists for, which is "which
  series is ahead on which axis". Ten axes are drawn; beyond that the rest are
  named in one note ("10 of 13 shown") and stay out of the table and the CSV too,
  so the picture and the copied data agree. The web draws four rings, one spoke
  per axis and a closed polygon per series.
* **A scatter** is braille dots over numeric axes, with the x range's ends and
  midpoint under the plot. `z` is the bubble size on the web (sized inside a
  bounded range); a cell has no size, so the terminal keeps `z` in the data and
  does not draw it. A point outside its chart shows its own data as text.
* **Colours** in the terminal come from the TUI theme in series order — accent,
  heading, success, warning, error, link, then two syntax colours — so a chart
  inside a quote or a card matches the text around it. On the web, colour follows
  series order in the card — accent, violet, ok, warn, err, accent/ok blend — so
  two charts listing the same series in the same order match. A theme that leaves
  a token unset paints that series in the terminal default.

Web interaction and web-only props: each chart is inline SVG with the value on
hover, on tap, and on `←`/`→` once the chart is focused (one tab stop per chart;
`Esc` closes the tooltip). The tooltip stays inside the card at both edges. A
chart carries a **Data** toggle and **Copy CSV** button, the web faces of the
terminal's `t` and `y`. `height` is honoured on the web and clamped to 120–480 px;
the terminal ignores it. `stackGroups` and smooth `natural` lines are web-only.
The charts add +28.2 kB JS (+9.85 kB gzip) and +5.1 kB CSS (+1.24 kB gzip) and use
no chart library.

#### Reading the numbers: `t` and `y`

In the terminal, press `t` on a chart to see its data as a table, and `y` to copy
it as CSV (`Enter` on a focused chart copies the CSV too). In the web, press the
**Data** toggle and **Copy CSV**. Both are the same rows the drawing used,
including the values the picture could not show: every category, every series,
and a pie's computed percentage.

```
Label,requests
Mon,42
Tue,58
...
```

The CSV is RFC 4180 with CRLF row endings and the same column names in both
clients (`Label`, then one column per series; `Slice,Value,Percent` for a pie;
`Series,x,y` plus `z` when any point carries one, for a scatter), so a file
copied in one client is byte-identical to the other's.

#### Falling back to text

A chart that cannot be drawn at all shows its data as text instead of an empty
box. In the terminal that is a pane narrower than 24 columns, a chart whose
categories cannot each have two columns, a pie whose values add up to zero, a
radar with fewer than three axes, or a chart with no data at all (which prints
`BarChart: no data` and its kind). In the web it is "No data to chart." plus the
values; a pie with no positive value lists "label value (n%)"; a radar with fewer
than three axes lists its data. A data component placed outside its chart shows
its own data as text too.

In the terminal a wide list-shaped chart is cut with a note ("16 of 60 shown"),
and on the web labels over the bound are truncated with a note; the full data is
still in `t`/`y` and in the Data table and Copy CSV.

#### Limits

The limits are the same in both clients: 60 labels, 6 series, 240 values per
series, 6 scatter datasets with 240 points per dataset and 500 points per chart,
24 pie slices, 10 radar axes, and 40 characters (web) or 40 cells (terminal) per
label. The terminal also clamps a plot to between 24 and 200 columns, and the web
clamps `height` to 120–480 px. The web numbers live in `LIMITS` in
`web/src/openui/tier1.ts`; the terminal numbers are the constants in
`internal/tui2/widgets/chart/chart.go` (`MaxLabels`, `MaxSeries`, `MaxValues`,
`MaxDatasets`, `MaxPoints`, `MaxScatterPoints`, `MaxSlices`, `MaxAxes`,
`MaxLabelCells`, `MinWidth`, `MaxWidth`), and `TestContractBounds` pins both
tables to each other.

A label is cleaned before it is drawn, so an escape sequence, a control character
or a bidi override in agent text paints as a replacement character (or is stripped
on the web).

#### Tests that prove the charts

* `internal/tui2/widgets/chart/chart_test.go` — `TestRenderGolden` freezes every
  kind at 80 and 40 columns.
* `internal/tui2/widgets/chart/bounds_test.go` — `TestRenderFitsEveryWidth`,
  `TestTableBounds`, `TestLabelBounds`, `TestContractBounds`,
  `TestAgentStringsAreInert`, `FuzzRender`.
* `internal/tui2/widgets/chart/degenerate_test.go` — `TestAllZeroBars`,
  `TestSinglePointLine`, `TestSinglePointScatter`, `TestNegativeBars`,
  `TestNegativeLine`, `TestMissingValues`, `TestPieZeroTotal`,
  `TestRadarTooFewAxes`, `TestNoData`, `TestTooManyCategoriesFallsBack`.
* `internal/tui2/widgets/chart/braille_test.go` — `TestDotsCellBits`,
  `TestDotsFullCell`, `TestDotsLineHasNoHoles`, `TestDotsFillBelow`,
  `TestDotsOutOfRange`.
* `internal/tui2/widgets/chart/table_test.go` — `TestTableShapes`,
  `TestTableKeepsGaps`, `TestCSV`, `TestCSVPieHasPercent`,
  `TestFallbackIsDataNotNothing`, `TestRadarAxisCap`.
* `internal/tui2/widgets/chart/format_test.go`,
  `internal/tui2/widgets/chart/theme_test.go` — percentages, ticks, cell
  formatting and `TestDefaultThemeResolvesTokens` for the series colours.
* `internal/tui2/widgets/markdown/openui_parity_test.go` —
  `TestChartTableViewCarriesTheValues`; and
  `internal/tui2/widgets/markdown/openui_security_test.go` —
  `TestOpenUIChartIgnoresNonFiniteValues`.
* `web/tests/openui_charts.test.ts` — the chart ceilings read from the shared
  `LIMITS`, over-bound truncation, label sanitising, finite numbers, percentage
  and tick math, tooltip bounds, series/pie/scatter parsing, bar/line/area/pie/
  horizontal/radar/scatter geometry, CSV, and the text fallbacks.
* `web/tests/openui_charts_render.test.ts` — SSR markup, escaping, legend
  placement, height clamping, the tooltip wiring ("the tooltip is wired for
  hover, tap and the arrow keys, and announced"), `Data`/Copy CSV buttons, the
  panel parser against the taught chart programs, and the library pointing at
  the real chart components.

## In the terminal: keys and rendering

The terminal draws every component from the same program the web chat draws. The
full rendering reference — tables, malformed-block recovery, `@ToComposer`, and
row layout at narrow widths — is in `docs/tui-markdown-rendering.md`.

### Working a block with the keyboard

* **`Alt+B` enters the newest block** (`tui.openui.focus`, rebindable — see
  `docs/keybindings.md`); it focuses the block's first control, and a second
  `Alt+B` leaves. `Esc` also leaves the block and hands the keyboard back to the
  composer. A click on any control focuses it the same way.
* **`Tab` and `Shift+Tab`** move between the controls currently on screen, in
  screen order. A control inside a hidden tab panel or a folded accordion section
  is not in the list, because it is not on screen; working a block can change
  what is on screen and the focus follows it.
* **Arrow keys** change the value of a *grouped* control — tabs, a radio group, a
  select, option cards, a slider, and an accordion (where they fold one section
  and open the next). On every other control they move the focus to the previous
  or next control. A slider moves by its `step` and clamps to `min`/`max`; a
  select, radio group and tab strip wrap around their choices.
* **`Space` and `Enter`** run the focused control's own gesture: tick a checkbox,
  flip a switch, choose a chip or a card, open or fold an accordion section,
  press a button, run a follow-up, open an image. In a text field `Space` types a
  space instead, because the field takes typing.
* **Typing** goes into the focused text field, text area or date. A date accepts
  digits and the separators `-`, `/` and `.` only. `Backspace` and `Delete` remove
  the last character; nothing moves a caret inside a field, because the field is
  a value, not a document.
* **`t` and `y`** on a focused chart: `t` switches between the plot and its
  numbers, `y` copies its CSV (`Enter` on a chart copies the CSV too). `y` on a
  focused code block copies its source.
* **Nothing is sent on its own.** A field only holds its answer in the block;
  the button that follows carries the reader's answers (`Label: value`, one per
  answered field) and only a press sends or fills the composer. A follow-up sends
  its own text verbatim; the `{}` caret marker is a button's `@ToComposer` rule
  and means nothing to a follow-up.

Per component: tabs switch with the arrows; an accordion opens and folds with
`Enter`/`Space` and the arrows; steps, callouts, tags and plain lists are display
text with no focusable control; a code block copies its source with `y`,
`Enter`/`Space` or a click; an image opens its larger view with `Enter`/`Space`
while pictures load (its address in the browser while they are off), loads its
site with `Enter`/`Space` or a click when it asks, and opens its address in the
browser with `o` or a click when the address is a web address; a list row with an action, a button and a follow-up all send
or fill on `Enter`/`Space` or click; text fields, text areas and dates take
typing and `Backspace`; selects, radio groups and sliders step with the arrows;
checkboxes, switches, chips and option cards choose with `Space`/`Enter`; and
a chart answers to `Tab`/`Shift+Tab` and the arrows to reach and pass it,
`Space`/`Enter` to copy its CSV, `t` to switch between plot and table, and `y` to
copy its CSV.

The focus and the answers are the entry's own state, keyed by a hash of each
block's source (FNV-1a, `openUIBlockKey`), so a repaint, a resize, a relayout or a
scrolled-away block does not lose them. If a block disappears the focus ends
there instead of eating the next keystroke. Every key belongs to the block while
it is focused, except the quit chord (`Ctrl+D`), which always quits, and the
`app.input.clear` binding (`Esc`), which leaves the block.

### What the terminal draws

At 40 columns a block still shows every value: a tab strip drops its key legend,
a table cell wraps, a step's details move under the step, a form's label column
narrows and a wide label goes on its own row, an image gallery puts one tile per
row (one row of up to three once its pictures load), a bar chart prints one row per label, and every row is measured in cells so a
wide glyph cannot spill. No row is ever clipped: an inset panel — a tab's body, an
accordion's — wraps in the columns it has left after its indent.

A loaded picture is drawn with the terminal's graphics protocol (kitty, iTerm2 or
sixel; at most six per screen) over a half-block preview, or as the half-block
preview alone on other terminals, at most 12 rows tall; the protocol table is in
[Transcript rendering](tui-markdown-rendering.md#pictures-in-replies). Until it
loads, while pictures are off, when it fails, or with `NO_COLOR` set, an image is
a framed tile: its alt text on the rule, two rows of a colour picked from the
image's own address, and every cell linked to the address. Unsafe schemes
(`javascript:`, `file:`, `blob:`, SVG data URLs) never become a link; the alt text
is shown instead.

Charts are drawn by `internal/tui2/widgets/chart`: eighth-block bars, braille
lines and areas, points for a scatter, percentage bars for a pie and a table for
a radar. A value the model wrote as `null` is a gap, never a zero. When the plot
has a heading row (a title or a y-axis caption) its corner tag names the chart.

### What proves the terminal

* `internal/tui2/widgets/markdown/openui_parity_test.go` — every component in
  `web/src/openui/library.ts` has a terminal renderer, one program per component
  renders at 80 and at 40 columns with its text on screen, and each chart's table
  view carries its values.
* `internal/tui2/app/openui_state_test.go` — `TestNoOpenUIValueLeavesWithoutAPress`,
  `TestOpenUITabStripSwitchesWithTheArrowKeys`,
  `TestOpenUIAccordionOpensAndFoldsWithEnter`,
  `TestOpenUIFormSendCarriesTheAnswersOnScreen`,
  `TestOpenUIFormSummaryIsWhatTheScreenShows`, `TestOpenUIFollowUpSendsItsOwnText`,
  `TestOpenUIClickTogglesAControl`,
  `TestOpenUIEscapeLeavesTheBlockAndTheComposerTakesTheKeyboard`,
  `TestOpenUIQuitStillWorksFromAFocusedBlock`,
  `TestOpenUIFocusSurvivesARepaint`.
* `internal/tui2/app/openui_composer_test.go` — `TestOpenUIComposerPrefill`,
  `TestOpenUIComposerClickKeepsTheDraft`,
  `TestOpenUIComposerButtonPrefillsTheDraftAndCaret`.
* `internal/tui2/widgets/markdown/openui_security_test.go` —
  `TestOpenUILabelsCarryNoControlCharacters`,
  `TestOpenUIFollowUpSendsItsTextVerbatim`, `TestOpenUIImagesOnlyLinkSafeSchemes`,
  `TestOpenUIGalleryObjectsKeepUnsafeTilesAsText`,
  `TestOpenUIBlocksStopAtTheirBounds`, `TestOpenUIChartIgnoresNonFiniteValues`.
* `internal/tui2/widgets/markdown/openui_test.go` — parser repair and fallbacks
  (`TestOpenUIMalformedBlocksStillRender`, `TestOpenUIGarbageBlockFallsBackToRaw`,
  `TestOpenUIReferenceExpansionIsBounded`), the bare block
  (`TestOpenUIBareBlock`) and the fill button (`TestOpenUIComposerButtonFillsTheDraft`).

Captures at 80 and 40 columns of one block holding every component were taken
from the renderer; the parity test is the regression net that keeps taking them.

## Bounds

| Thing | Ceiling |
| --- | --- |
| tabs / accordion sections | 12 |
| children of one card or stack | 50 |
| steps | 24 |
| tags | 60 |
| list rows, follow-ups, gallery images, option cards | 50, 12, 24, 24 |
| chips / select options | 40 / 200 |
| table rows / table columns | 200 / 24 |
| fields / buttons in a form | 12 / 4 |
| one authored string / one label | 4000 / 200 characters |
| code block | 20 000 characters, 400 lines |
| summary line / summary lines | 200 characters / 12 lines |
| chart labels | 60 |
| chart series | 6 |
| values per chart series | 240 |
| scatter datasets / points per dataset / points per chart | 6 / 240 / 500 |
| pie slices / radar axes | 24 / 10 |
| chart label | 40 characters (web) / 40 cells (terminal) |
| chart height (web only) | 120–480 px, clamped; ignored in the terminal |
| terminal plot width | 24–200 columns; below 24 the data is drawn as text |

Numeric inputs are `Number.isFinite`-checked, enums fall back to a safe member,
and every string is stripped of control characters and bidi overrides before it
is drawn. A block nested deeper than 24 levels is drawn as text instead of being
parsed, so a pathological program cannot exhaust the client. The web
bounds are the `LIMITS` object in `web/src/openui/tier1.ts`; the terminal chart
bounds are the constants in `internal/tui2/widgets/chart/chart.go`, pinned to the
same numbers by `TestContractBounds`.

## On a phone, and from the keyboard

At 390 px wide the card goes to one column, buttons stack, chips and rows reach
44 px (a long button label, or a list row's action, takes as many lines as it
needs and is never cut), and the gallery is one image per row. Charts shrink to the card width and
thin their axis labels instead of overlapping. Nothing depends on hover: every
hover state has a focus state, and every click target is a real button or a real
form control, so `Tab` reaches it and `Enter`/`Space` activates it.

## Where this lives

* `web/src/openui/library.ts` — the component definitions the agent is taught.
* `web/src/openui/components/` — one Svelte component per name.
* `web/src/openui/components/charts/` — the web chart components, scenes and
  frame.
* `web/src/openui/tier1.ts` — bounds, text rules and the image source rule.
* `web/src/openui/formrules.ts` — validation and the form summary.
* `web/src/openui/action.ts`, `target.ts` — what a button press means.
* `internal/app/openui_prompt.go` — the prompt text, kept in step with the library
  by `TestOpenUIPromptMatchesTheWebLibrary`.
* `internal/tui2/widgets/markdown/openui*.go` — the terminal renderer and its
  control registry.
* `internal/tui2/app/openui_state.go` — the terminal's keyboard and click handler;
  `internal/tui2/widgets/chart/` — the terminal chart drawing, table and CSV.

## Tests that prove it

* `web/tests/openui_tier1.test.ts` — every component renders from a real block;
  bounds, text escaping, the image source rule.
* `web/tests/openui_tier1_interact.test.ts` — no field can send, no `{@html}`,
  focus rings, the 480 px block, classes that exist.
* `web/tests/openui_tier1_partial.test.ts` — half-written blocks never throw.
* `web/tests/openui_tier1_security.test.ts` — the K6 review's findings: a
  follow-up never carries form answers, a summary line cannot forge a second
  line, an object action cannot smuggle parameters, deep nesting falls back,
  every limit reaches the DOM, a hidden payload is shown, duplicate names are
  refused and forms are scoped apart.
* `web/tests/openui_form.test.ts`, `openui_composer.test.ts`,
  `openui_render.test.ts` — validation, the composer fill, the parser entry.
* `web/tests/openui_charts.test.ts`, `openui_charts_render.test.ts` — chart
  bounds, geometry, scales, CSV, fallbacks, SSR markup, escaping, tooltip, and
  the Data/Copy CSV buttons (detailed in "Tests that prove the charts").
* Go: `TestOpenUIPromptMatchesTheWebLibrary` (prompt and library cannot drift);
  `internal/tui2/widgets/chart/` tests and the terminal renderer's own tests
  (detailed in "Tests that prove the charts" and "What proves the terminal").

## Try it without a daemon

`web/src/openui/preview.html` renders the demo block — every component, both
themes — from `demo.ts`:

```sh
cd web && bun run dev --open /src/openui/preview.html
```

Add `?theme=dark` for the dark palette and `?only=refund` for the small refund
form instead of the tier‑1 tour.
