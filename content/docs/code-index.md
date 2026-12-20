# Code index: read less, know more

Reading a large file to find out what is in it is the most common way an agent
spends its context for nothing. `index` answers the structural question instead:
it returns the file's skeleton — imports, types, fields, functions, and the line
range of each — so the model can then read only the ranges that matter.

```
$ yazi index internal/tool/file/read.go
skeleton internal/tool/file/read.go (go, 124 lines)
imports: [4-14]
  context, encoding/json, errors, fmt, os, path/filepath, strings,
    src.krea.to/kreato/yazi/internal/tool
consts:
  DefaultMaxOutput [16]
vars:
  readSchema [32]
types:
  type Config struct [18-21]
    Cwd string
    MaxOutput int
  type Read struct [23]
    config Config
    func (r *Read) Definition() tool.Definition [34-36]
    func (r *Read) Invoke(ctx context.Context, in tool.Invocation, _ tool.UpdateSink) (tool.Result, error) [57-124]
  type readArguments struct [38-42]
    Path string
    StartLine int
    EndLine int
fns:
  func NewRead(config Config) *Read [25-30]
  func resolve(cwd, name string) (string, error) [44-55]
```

## Automatic in `read`

The tool is not the only way in. A `read` with no line range on a supported file
above `DefaultIndexThreshold` (400 lines) returns the outline instead of the
contents, followed by one line that says what happened and what to do next:

```
[read returned an outline: this file is 502 lines, above the 400 line read
threshold. Call read with start_line and end_line for the part you need, or read
with full: true for the whole file.]
```

The rule holds on every backend: the local tool decides from the file it just
read, the sandboxed and remote tools decide from the bytes their endpoint
returned, and all three call the same `file.MaybeOutline`. Three things keep it
honest:

- **An explicit way out.** `full: true` returns the whole file, and any
  `start_line`/`end_line` skips the outline entirely.
- **Only where there is an outline.** Unsupported types (`run.log`, binaries)
  are read normally however long they are, and a file the indexer refuses falls
  back to its contents rather than failing the read.
- **Metadata, not guesswork.** An outlined read reports `outlined: true`,
  `total_lines`, `language`, and `entries`, so a caller or UI can tell the two
  answers apart without parsing the text.

## Where it runs

| Surface | Entry point | Behavior |
|---|---|---|
| Model tool | `internal/tool/file/index.go` | Reads the host file, returns the skeleton; also the shared `MaybeOutline` rule behind `read` |
| Sandbox | `internal/tool/sandboxed/index.go` | Reads the file where the workspace is mounted, returns the skeleton |
| Remote endpoint | `internal/tool/remote/file.go` (`NewIndex`) | Reads over SSH, renders the skeleton locally |
| CLI | `yazi index <file> [--doc] [--json]` | Same renderer, no daemon required |
| TUI | `/preview <file>` | Next UI opens a scrolling panel; the old UI appends the block to the transcript. Both use `internal/preview`, so the answer is identical |

All three tool variants share `file.Outline`, so an answer never depends on the
execution backend. The tool is registered next to `read` and `edit` in
`internal/app/session_runtime.go` (`activateActor` builds the host, sandboxed or
remote variant, and `session_settings.go` rebuilds the set when the sandbox
changes) and goes through the same removal-notice wrapper.

## In the TUI

`/preview <file>` shows the same outline a human would get from `yazi index`,
without asking the model. The next UI opens it in a framed, scrolling panel
(↑/↓, PgUp/PgDn, esc); the old UI appends it to the transcript. A file with no
outline previews its text, so the command never fails for a supported reason
except an unreadable path, a directory, or a file over 4 MiB.

## Output

- The first line names the file, the language, and the total line count.
- Sections appear in a fixed order: `imports`, `consts`, `vars`, `types`,
  `classes`, `impls`, `fns`, `keys`, `sections`. Empty sections are omitted.
- Every entry carries `[start]` or `[start-end]`; children are indented two
  spaces per level. Struct fields, class members, and methods are nested under
  the type or class that owns them.
- `include_doc` / `--doc` adds the first line of a declaration's doc comment (Go
  comments and Rust `///` lines). Attributes and decorators are always shown
  because they change what the declaration means.

## Languages

| Language | Method | Fidelity |
|---|---|---|
| Go | `go/parser` + `go/ast` | Exact: real syntax tree, receivers, fields, tags. A method whose receiver type is declared in another file of the same package is listed as a top-level function, because a one-file outline cannot see that type |
| Python | Indentation and signature balancing | Class/def nesting, decorators, module constants |
| TypeScript, JavaScript, Svelte | Brace depth plus keyword rules | Classes, interfaces, type aliases, exports, class members |
| Rust | Brace depth plus keyword rules | Structs, enums, traits, `impl` and `mod` blocks, methods, attributes, `macro_rules!` |
| C# | Brace depth plus a shape test | Namespaces, classes, records, interfaces, methods, properties, fields |
| C | Brace depth plus declaration shapes | `#include` and `#define`, tagged types with their members, function definitions and prototypes |
| Shell | Brace depth plus keyword rules | Functions with their ranges, top-level assignments, `source`/`.` imports; heredocs are skipped |
| Terraform / HCL | Brace depth plus block keywords | `resource`/`variable`/`module`/… blocks with their attributes and nested blocks |
| Nix | Bindings by range | Attribute assignments with the range of the value they bind, `let` bindings, indented strings skipped |
| HTML | Tag scan with a stack | Document skeleton, elements with an id or class, headings with their text, embedded `<script>`/`<style>` outlined in their own language |
| CSS | Brace depth plus selector buffering | Rules with their ranges, `@media`/`@keyframes` children, one-line rules, `@import` |
| YAML | Indentation scan | Keys with their blocks, one level of children, list items |
| Markdown | Heading scan (fences ignored) | Nested heading tree with section ranges |
| JSON | Top-level key scan | Keys of a pretty-printed object |

Anything else is refused with a hint to read the file. Nothing is guessed: a Go
file with a syntax error still returns what parsed, prefixed with a `note:` line,
and minified JSON says why it has no keys.

## Limits

- Input is capped at 1 MiB (`codeindex.DefaultMaxBytes`); a larger file is an
  error, not a partial answer.
- Output is capped at 64 KiB (`codeindex.DefaultMaxOutput`); a truncated
  skeleton ends with `[skeleton truncated: N lines omitted]`.
- A file the process cannot read is an error from `read`/`stat`, never an empty
  skeleton.

## Why not tree-sitter

Release artifacts are built with `CGO_ENABLED=0` for Linux and macOS
(see `.goreleaser.yaml` and `docs/platforms.md`), and every maintained Go
tree-sitter binding is cgo. A cgo grammar set would also add megabytes of
vendored C per language and split the Linux artifact into glibc and musl builds.

The trade is explicit: Go gets a real parser because the standard library ships
one, and the other languages get a structural scanner that is cheap, portable,
and honest about its limits. Adding a language means adding a rule table in
`internal/codeindex/braces.go` (TypeScript, Rust, C#), a scanner in
`markup.go` or `yaml.go` (HTML, CSS, YAML), or a parser file next to `golang.go`
when the standard library or a pure-Go parser exists.

## Tests

- `internal/codeindex/codeindex_test.go` pins whole skeletons for Go, Rust, C,
  C#, Shell, Terraform, Nix, HTML, CSS, and YAML, the nesting rules for Python
  and TypeScript,
  Markdown and JSON output, member nesting, truncation, size limits, partial
  parses, and an untouched real file.
- `internal/tool/file/index_test.go` covers the tool contract: outline instead of
  contents, opt-in doc lines, and refusals.
- `internal/tool/file/file_test.go` pins the `read` rule: outline above the
  threshold, `full` and ranges as the way out, a raised threshold, and the
  unsupported-file fallback.
- `internal/tool/sandboxed/index_test.go` pins the split between reading in the
  sandbox and rendering locally.
- `cmd/yazi-runtime/index_test.go` covers the CLI output, `--json`, and refusals.
- `internal/preview/preview_test.go`, `internal/tui2/app/panels/preview_test.go`,
  and `internal/tui2/app/preview_test.go` cover the TUI preview: outline versus
  text, scrolling and paging, the bounded page, and the `/preview` command
  opening and closing its panel.
