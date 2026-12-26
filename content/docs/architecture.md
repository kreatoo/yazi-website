# Architecture

Yazi is a clean implementation of the coding-agent capabilities described by Prime Agent. It does not preserve the TypeScript SDK, daemon protocol, extension API, or JSONL storage contract.

## Principles

- Preserve custom product behavior, not implementation compatibility.
- Use one execution path for interactive, headless, scheduled, and delegated work.
- Run one local daemon. Each active session is an actor owned by one goroutine.
- Use SQLite as the source of truth and files for large immutable artifacts.
- Keep Python as a lazy subprocess runtime.
- Normalize model streams at a small set of protocol-family adapters
  (`internal/provider/{openai,anthropic,google,bedrock,compat,codex}`), with one
  shared retry/timeout policy in front of them (`internal/provider/resilience`).
- Expose extensibility through MCP, configuration, skills, and language-neutral subprocess plugins.

## Process model

```text
TUI / CLI clients                    browsers (web chat / installed app)
       |                                     |
 local framed protocol              HTTP + WebSocket on the web port
       |                                     v
       |                            yazi-web (`yazi web serve`, separate process)
       |                              |-- chat page, bridge, pairing
       |                              |-- device book, TLS certificate
       |                              `-- control API on web.sock
       |                                     |
       |                            daemon socket (the web role)
       v                                     v
Go daemon  <---------------------------------+
  |-- session actors
  |-- provider clients
  |-- scheduler
  |-- SQLite writer + readers (agent.db)
  |-- bash processes
  `-- lazy Python kernels
       |
       | HTTP: a unix socket, or HTTPS to a central store
       v
yazi-store (separate process, own SQLite file)
  `-- projects, specs, tasks, evidence, keys
```

The web chat is its own process, yazi-web, not part of the daemon: the daemon
starts it on demand, adopts it after a daemon restart and never stops it on
shutdown, and yazi-web reaches the daemon as a narrowed client. Its files,
identity and restart behaviour are in [The yazi web service](yazi-web.md).

The daemon is the normal database writer. A session actor serializes commands for one session. Database transactions never span provider, tool, plugin, or user interaction.

## Persistence

Conversation entries are immutable and form a tree through `parent_id`. The `sessions` table stores current projections such as the active leaf, display name, state, model, and activity time. Both are updated in one transaction.

There are two SQLite databases. `agent.db` holds the conversation side (sessions, entries, transcript search, notifications, the task execution journal); `store.db` belongs to the yazi-store process and holds projects, specs, requirements, tasks, evidence, attachments, seen marks and keys. The daemon reaches the store over HTTP - a unix socket by default, HTTPS with a bearer token for a shared central store - and keeps only a routing index, the change-feed cursor, an offline cache and an outbox in `agent.db`. [The yazi-store](yazi-store.md) is the user-facing page; `.yazi/yazi-store/CONTRACT.md` is the frozen interface.

SQLite uses WAL, foreign keys, full synchronization, and incremental auto-vacuum. Reads go through a small pool of connections; every write goes through one dedicated writer connection. The store is split by job — `internal/store/open.go` (open, pragmas, migrations), `append.go` (one `appendInTx`, the fenced append paths), `branch.go`, `preview.go` — with the rest per feature (`specs.go`, `goals.go`, `schedule.go`, `usage.go`, …). Large artifacts are written atomically outside the database and referenced by metadata rows.

JSONL is an explicit import/export format for testing and user portability, not a live storage backend: `session.import` (and `yazi --resume <file.jsonl>`) reads it, and `/export <file>.jsonl` writes it. `internal/export` picks the format from the extension and `internal/importer` reads the same records back, so a round trip preserves kind, role, parent, and payload. The session header carries the native session under `yaziSession`; a file written before the rename to Yazi carries it as `primeGoSession`, and the reader accepts both while the writer emits only the current name.

## Trust boundary

Built-in bash, file, Python, MCP, and plugin tools execute with the same operating-system permissions as the daemon. `cwd` is path resolution context, not a security sandbox. Project confinement, when desired, must be provided by an explicit sandbox backend rather than misleading lexical path checks.
