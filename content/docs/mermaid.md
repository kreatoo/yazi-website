# Mermaid diagrams in the terminal

Yazi can render [Mermaid](https://mermaid.js.org/) flowchart blocks from
markdown as plain-text drawings instead of showing the raw source. The
rendering lives in `internal/tui2/widgets/mermaid`; the public entry point is
`mermaid.Render(src, maxWidth)`, which returns the finished drawing as text
lines measured in terminal cells (so CJK text and emoji are laid out
correctly).

When a diagram cannot be parsed, uses an unsupported Mermaid feature, or does
not fit the available width, the renderer returns an error and the caller
falls back to showing the diagram source. It never prints a broken half
drawing and never emits ANSI escape sequences.

## The agent draws charts as Mermaid

The system prompt tells the agent to answer a chart or diagram request (a
flowchart, a sequence, a state machine, a timeline, a Gantt chart, a pie
chart, an architecture sketch) with a ` ```mermaid ` fence instead of drawing
it by hand with ASCII or box-drawing characters. The web chat renders every
Mermaid diagram type; the terminal draws flowcharts as described below and
shows any other diagram type as its source, which stays readable. The rule
lives in `openuiPromptIntro` (`internal/app/openui_prompt.go`) and is pinned by
`TestSystemPromptCarriesOpenUIForTUISessions`.

## What is supported

- A `flowchart` or `graph` header with direction `TD`/`TB` (top-down),
  `LR` (left-to-right), `BT` (bottom-up) and `RL` (right-to-left). `BT` and
  `RL` flip both the layout order and the arrow direction, so the arrows
  really point up or left.
- Node shapes:

  | Source      | Shape   | Drawn as                            |
  | ----------- | ------- | ----------------------------------- |
  | `A` / `A[x]` | rectangle | `┌─┐` box                      |
  | `A(x)`      | rounded | `╭─╮` box                           |
  | `A([x])`    | stadium | `╭─╮` box with `(` `)` sides        |
  | `A((x))`    | circle  | `.──.` cap with `(` `)` sides       |
  | `A{x}`      | decision | `/\` diamond with `<x>` label      |

- Edge styles `-->` (arrow), `---` (open line, no arrowhead), `-.->` (dotted)
  and `==>` (thick), in both spellings of a label: `A -->|text| B` and
  `A -- text --> B` (also `-. text .->` and `== text ==>`).
- Labels in double quotes with escapes, e.g. `A["say \"hi\""]`, and Unicode
  labels (Turkish characters, emoji, CJK) measured with the same display-width
  rules as the rest of the UI.
- Chains (`A --> B --> C`), fan-out with `&` (`A & B --> C & D`), and edges
  that skip layers.
- Cycles: an edge that closes a loop is laid out in the reversed direction
  with its arrowhead at the original target, so loops draw without arrow ping
 pong.
- `%%` comments, and the styling statements `classDef`, `class`, `style`,
  `linkStyle`, `click`, `accTitle`/`accDescr`, `init` and `direction` are
  ignored gracefully.
- Subgraphs are drawn as labelled boxes around their member nodes
  (`subgraph One ... end`, or `subgraph box1 [Payment]` to give an id and a
  separate title). A node belongs to the innermost open subgraph, and an outer
  subgraph's box encloses the boxes of subgraphs opened inside it.
- Edges between subgraphs: `Infra -.->|then| Core` draws one arrow from
  `Infra`'s last node (the one that points at no other node inside it) to
  `Core`'s first node, crossing both borders, with its label and line style.
  A subgraph id is only read this way when no node of the same name is
  defined. (`resolveSubgraphEndpoints` in `parse.go`;
  `TestEdgeBetweenSubgraphsLinksTheBoxes`.)
- Line breaks: `<br>`, `<br/>` and `<br />` in a node label start a new line
  inside the box, so `A["Apps<br/>anki, umami"]` is a two-line box. In an edge
  label they become a space, and a decision diamond keeps one line. Boxes of
  different heights connect on a row both share, so the wire stays straight.
  A quoted edge label (`A -. "text" .-> B`) loses its quotes.
  (`TestLineBreakInALabelMakesATallerBox`.)

## Example

```
flowchart TD
    Start([Start]) --> Check{Is it ready?}
    Check -->|yes| Ship[Deploy 🚀]
    Check -->|no| Fix[Tweak]
    Fix --> Check
```

renders as a layered drawing: `Start` and the decision diamond on top, two
labelled branches down to `Ship` and `Fix`, and the `Fix --> Check` back edge
drawn with its arrow pointing up into `Check`.

## Layout

Nodes are placed with a layered layout: edges that close a cycle are reversed,
nodes are assigned layers by longest path from the roots, and the order inside
a layer is chosen with a few barycenter sweeps to reduce crossings. Edges are
routed orthogonally through the gaps between rows (columns in `LR` mode).
Each wire cell records only the directions it really runs in, so a turn is a
corner and wires that meet are a junction (`┬ ┴ ├ ┤ ┼`), including where a
wire crosses a subgraph border (`TestFanInJoinsWithJunctions`). A gap between
two subgraphs is widened to hold both borders and their padding, and the wire
turns between the boxes, not inside them. An edge label is placed where every
cell it needs is free; if there is no such place the diagram is refused rather
than drawn with a label cut into stray letters.

A left-to-right (`LR`/`RL`) chart that is wider than the terminal is drawn
top-down instead, so a long chain still shows as a drawing
(`TestWideLeftToRightChartStacksTopDown`). Only a chart that does not fit
either way falls back to its source.

## Turning diagrams off

Mermaid rendering is optional. Three layers decide whether a ` ```mermaid `
fence becomes a drawing or stays source, in this order of precedence:

1. A preference the user saved from `/settings`: the "Mermaid diagrams" row
   is a boolean stored as the `mermaid` UI preference. It wins over
   everything else and follows the user, not the machine.
2. The `mermaid` key in `config.json`:

   ```json
   {
     "mermaid": false
   }
   ```

3. The default, which is on.

The Nix module exposes the same switch as
`programs.yazi-agent.settings.mermaid`; when it is set it writes the `mermaid`
key into the generated `config.json` (see `nix/home-manager.nix`):

```nix
programs.yazi-agent.settings.mermaid = false;
```

To lock the row so no saved preference wins, pin it instead:
`programs.yazi-agent.pinned.mermaid = false;`

The daemon overlays the configured value onto the UI-preference defaults
before any stored preference is applied
(`internal/app/ui_preferences.go`, `TestMermaidConfigOverlayAndStoredPreferenceWins`),
so an explicit `mermaid: false` in `config.json` turns diagrams off only for
users who have not chosen a value in `/settings` themselves.

Turning the setting off is terminal-only: the web UI always renders
diagrams and has no toggle (see
[Mermaid diagrams in the web UI](mermaid-web.md)). In the TUI, changing the
row in `/settings` takes effect immediately for the running session.

## Limits

- Only flowcharts are supported. `sequenceDiagram`, `classDiagram`, `erDiagram`
  and other Mermaid diagram types return an error; the caller shows the source.
- Labels are not wrapped: a long label makes its node wider. A diagram that
  is too wide even top-down is reported as an error rather than truncated.
- Self-loops (`A --> A`) are dropped from the drawing.
- Each top-level subgraph, and the nodes outside all subgraphs, get their own
  lane across the layers they share, so a box never encloses a node that is
  not its member (`placeCross` in `layout.go`; `TestRealDependencyChartRenders`).
  Subgraph boxes that would still overlap without one containing the other
  (nested subgraphs inside one lane can) are refused and the source is shown
  (`checkSubgraphRects` in `draw.go`). A title is only carved into a border
  when it fits; a box too narrow for its title is drawn without it.
- Very large diagrams are capped at 400 nodes, 2000 edges and 1000 subgraphs
  and return an error beyond that. Only flowcharts are parsed; every pass
  after that walks the nodes, the edges or the subgraph list, so each is
  bounded (`maxNodes`, `maxEdges`, `maxSubgraphs` in `parse.go`).
- Control characters in a label — a C0 control, DEL, or a raw C1 byte such as
  `0x9B` — are dropped when the label is read, so a label cannot carry an
  escape sequence into the terminal (`cleanLabel` in `parse.go`).
- Subgraphs nest at most 64 levels deep. A block nested deeper is refused with
  `mermaid: subgraphs nested deeper than 64 levels` and the caller shows the
  source, instead of spending seconds of CPU laying out thousands of borders
  (`maxSubgraphDepth` in `parse.go`;
  `TestDeeplyNestedSubgraphsFailFastWithTheDocumentedError`).
