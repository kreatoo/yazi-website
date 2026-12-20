# Current architecture and compatibility contract

This document describes the shipped Go implementation after the legacy terminal
controller was removed. Historical migration and parity reports were removed
with the prototypes they described.

## Production roots

- `cmd/yazi`: lightweight help/version frontend.
- `cmd/yazi-runtime`: daemon entry point, automation modes, updates, and the
  interactive bootstrap.
- `internal/app`: daemon RPC service and durable session orchestration. The
  package is split by seam, not by file size: `service.go` holds the `Method*`
  constants and the request/response types, `service_handle.go` the dispatch
  switch, `session_runtime.go` the actor lifecycle and event forwarding,
  `host_requests.go` the kernel host methods, `sandbox_permissions.go` the
  permission and sandbox RPCs, `compaction_summary.go`, `goal_runtime.go`,
  `service_new.go` (construction), `session_teardown.go`, `mcp_router.go` and
  `agent_host.go`.
- `internal/session`, `internal/store`, `internal/daemon`: execution,
  persistence, transport, replay, and attachments. `internal/session` is
  `session.go` (the actor), `session_run.go` (the turn), `session_provider.go`,
  `turn_persist.go`, `queue.go`, `control.go`, `compaction.go`, `turnloop.go`.
- `internal/tui2`: the native terminal UI. `app` owns composition and the
  terminal loop (`internal/tui2/app/loop.go` - `internal/app` has no terminal
  code), including the pointer routing, `host` is the RPC adapter, and `theme`,
  `render`, `widgets`, and `term` are its rendering layers. `render` is a
  text-only cell grid: the overlay/compose/border/hit-map layer was deleted with
  Y-224, so every exported name in it has a caller. No widget paints a picture:
  a Markdown image renders as its address and a pasted image travels as an
  attachment behind an `[image #N]` placeholder.
- `internal/remoteui`: the `/remote` web chat — the HTTP server, the paired-browser
  device store, and the `/api` WebSocket bridge. `bridge.go` holds the
  `bridgeMethods` table (one entry per method, the entry is the handler) and
  `session.go` the shared session prologues (`sessionCall`, `sessionlessCall`,
  `useSession`); the `api_*.go` files are the individual seats.
- `internal/modelscope`: the minimatch-compatible model-scope resolver. One
  importer (`cmd/yazi-runtime/model_scope.go`); the TUI does not use it.
- `internal/mcpcontrol/services`: MCP service-catalog state machine, kept out of
  the UI because it is control-plane code. One importer (`internal/mcpcontrol`).
- `runtime`: the single embedded Python-kernel and bundled-skill source tree.
  The kernel package is `runtime/python/src/yazi_kernel` (distribution
  `yazi-kernel`); the daemon starts it with `-m yazi_kernel` on a `PYTHONPATH`
  of the materialized `python/src`.
  `runtime/catalog/catalog.json` is the release model catalog it also ships;
  `internal/catalog/loader` embeds a byte copy
  (`internal/catalog/loader/catalog.json` plus the generated
  `internal/catalog/loader/bundled_catalog.go`, both output of
  `go generate ./internal/catalog/loader`) because `go:embed` cannot reach
  outside its own package directory; `loader`'s `init()` installs it into
  `catalog.Builtin`.
- `sdk`: public Go client surface.
- `internal/release` plus `scripts/release/assemble.go`: release assembly. The
  script is `//go:build ignore`, so `deadcode` cannot see that it is what keeps
  `internal/release` reachable (see `docs/dead-code.md`).

## Compatibility boundaries

Preserve:

- The `yazi` executable, current commands, aliases, flags, output formats, exit
  behavior, socket, and state paths.
- Daemon protocol v2, runtime revision negotiation, RPC names and payloads,
  event ordering, replay, leases, and cancellation.
- SQLite migrations and existing session, queue, goal, agent, usage, harness,
  and artifact data.
- Python JSONL protocol v1, host methods, skills, RLM calls, structured MIME,
  snapshot/restore, and cancellation.
- The extracted runtime under `<state>/python/assets`: `Materialize` only adds
  and refreshes files, so a state directory written by an older binary keeps
  working. It also deletes the pre-rename `python/src/prime_agent_kernel`
  directory once the current package is present, because `PYTHONPATH` is
  `python/src` and both packages would otherwise be importable - a cell or a
  skill naming the old one would run stale code instead of failing. The removal
  is skipped when the current package is missing, so a partial extraction never
  loses the only copy. No version bump is involved: `runtimeassets.Version`
  keys the venv manifest, and no venv is built while the lock is empty.
- Provider model identities, capabilities, reasoning levels, request formats,
  stream decoding, usage, pricing, and error handling.
- Interactive key semantics, queues, transcript restoration, fullscreen
  behavior, selectors, agents view, and terminal cleanup.
- Public Go SDK and release-assembly behavior.

Old TypeScript SDK/daemon compatibility, JavaScript extension execution, Node
fallback, JSONL storage identity, and the retired `internal/tui` controller are
not supported contracts.

## Validation gate

Run before every compatibility-sensitive refactor:

```sh
go test ./...
go vet ./...
go test -race ./internal/app ./internal/connection ./internal/tui2/... ./cmd/yazi-runtime
python3 -m unittest discover -s runtime/python/tests -v
go build -o /tmp/yazi-check ./cmd/yazi-runtime
```

## Refactor rule

Observable behavior is the contract. Delete unreachable implementations in
isolated commits. Consolidate active implementations only with characterization
coverage. Keep production and test LOC separate so safety coverage is not
mistaken for product complexity.
