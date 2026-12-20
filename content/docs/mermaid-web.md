# Mermaid diagrams in the web UI

When the web UI (the browser interface served by the daemon at `/web`/`/remote`)
renders an assistant reply, a fenced code block tagged `mermaid` is drawn as a
diagram instead of shown as plain code. The diagram is rendered in your browser
by the [mermaid](https://mermaid.js.org) library; nothing is sent anywhere
else. This page is about the web UI — the terminal UI renders the same fences
as text, and that behaviour is described separately.

## What renders

Any assistant fenced block whose info word is `mermaid`, for example:

````markdown
```mermaid
graph TD
    A[Clone repo] --> B{Tests pass?}
    B -- yes --> C[Deploy]
    B -- no  --> D[Fix and retry]
    D --> B
```
````

renders as an SVG flowchart. The other mermaid diagram types (sequence,
class, state, ER, gantt, pie, mindmap, timeline, git graph, and so on) work the
same way — anything mermaid 12 understands.

Each block gets a small toolbar, like any other code block:

- **Copy** copies the diagram source text.
- **Toggle** switches between the rendered diagram and the source.
- **Full screen** opens the diagram on its own over the whole window, for
  charts too large to read in the message column (see below).
- Wide diagrams scroll horizontally instead of being squeezed.

The diagram follows the UI light/dark setting, including `system` following the
operating system; flip the theme and the diagram re-renders in the other
palette. While it re-renders the current diagram stays on screen (and stays
open in the full-screen viewer, if you have one up) — the block never flashes
back to the source mid-flip. If the re-render fails, the previous diagram stays
with a short note underneath; only a diagram that never rendered falls back to
its source.

## Turning diagrams off

Settings › Conversation › **Diagrams** is the daemon's `mermaid` preference
(the same switch the terminal's `/settings` row writes, `internal/uiprefs`).
With it off, a ` ```mermaid ` fence renders as an ordinary code block — source
text with the copy button — instead of a diagram, in the main transcript and
in the side threads alike
(`web/src/ui/conversation/Markdown.svelte`,
`web/src/components/AssistantMessage.svelte`; pinned by
`web/tests/mermaid_setting.test.ts`). The setting is stored daemon-side, so
the choice follows the reader to every browser that is paired with the same
daemon. Until Settings has been opened once, diagrams render: on is the
default.

## Full-screen viewer

The full-screen button in a diagram's toolbar opens it in a window-sized
viewer, fitted to the screen. There you can move around a large chart:

| Do this | To |
| --- | --- |
| Scroll the mouse wheel (or pinch on a trackpad) | Zoom in or out around the pointer |
| Drag with the left or middle button | Pan |
| Double-click | Switch between fit-to-screen and 100% |
| `+` / `-` | Zoom in / out around the centre |
| `0` / `1` | Fit to screen / actual size |
| Arrow keys | Pan |
| `Esc` or the ✕ button | Close |

The diagram in the viewer looks exactly like the inline one, including its
colours and labels: the viewer holds its own copy of the drawing with its own
element ids, so the two copies cannot interfere with each other.

The toolbar shows the current zoom level and has the same zoom, fit and
actual-size buttons. Zoom runs from 10% to 800%. The viewer is a modal
dialog, so the page behind it does not scroll while you zoom. The keys are
listed in the keyboard shortcuts dialog (`?`) and come from `web/src/lib/keys.ts`;
the zoom and pan math is `web/src/lib/panzoom.ts`, pinned by
`web/tests/panzoom.test.ts`.

## While a reply is streaming

While the model is still writing, the block shows the diagram source as an
ordinary code block. The diagram is attempted only once the closing fence has
arrived, so a half-written diagram never flashes an error at you.

## If a diagram cannot be rendered

Mermaid is strict about syntax, and models write invalid diagrams sometimes.
When a diagram fails to parse, the block falls back to the source as a normal
code block, with a short note ("Diagram could not be rendered") underneath.
The rest of the message is unaffected.

## Limits

- Only top-level ` ```mermaid ` fences in assistant replies render. A mermaid
  fence nested inside a list item or blockquote, or one in your own messages,
  shows as an ordinary code block.
- The library is loaded on demand: nothing is downloaded until a reply actually
  contains a mermaid block, and then the browser fetches mermaid's chunks from
  the daemon the same origin the UI itself came from.
- Very large diagrams scroll sideways in the message; use the full-screen
  viewer to zoom and pan.
- A fence left open by an interrupted reply (no closing fence at all) stays as
  source; it is not rendered.

## Security notes

- Diagram source is model output and treated as untrusted. The renderer runs
  with mermaid's `securityLevel: 'strict'` and HTML labels — which would build
  `foreignObject` markup — are disabled for every diagram type via mermaid's
  root-level `htmlLabels: false` (the flag mermaid 12 honours;
  `flowchart.htmlLabels: false` is kept alongside it). In strict mode mermaid
  sanitizes the SVG it returns (DOMPurify strips scripts and event handlers)
  before the page inserts it as is, so a label cannot smuggle in script,
  event-handler or `foreignObject` markup.
- Mermaid also lets diagram source override the renderer's own configuration:
  an `%%{init: {themeCSS: …}}%%` directive, or a front-matter `config:` block,
  is merged into the live config during the render. `themeCSS` is raw CSS that
  mermaid writes into the SVG's own `<style>` element — CSS applies document-
  wide, so it can restyle or overlay the UI. Both channels are removed before
  the renderer sees the source (`sanitizeMermaidSource` in
  `web/src/lib/mermaid.ts`), so a diagram always renders with the page's theme
  and configuration, never the source's. The front-matter match follows
  mermaid's own rules — leading blanks and indentation, blanks after the
  opening fence, CRLF and lone-CR line breaks — so a spelling mermaid would
  read as config is stripped, not left for the renderer.
- The remote UI's Content-Security-Policy is unchanged: mermaid is bundled with
  the app, needs no `unsafe-eval`, makes no external requests, and the inline
  styles it writes into its SVG are covered by the policy's existing
  `style-src 'self' 'unsafe-inline'`.
- Mermaid is MIT-licensed and pinned in `web/package.json`. Its bundled
  dependencies carry their own licenses: most are MIT (cytoscape, khroma,
  katex, `@mermaid-js/parser`), d3 is ISC, dompurify is MPL-2.0 or Apache-2.0,
  and elkjs is EPL-2.0 or GPL-3.0-or-later.
