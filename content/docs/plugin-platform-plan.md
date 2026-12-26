# Plugin platform plan

Status: the core local platform is implemented: protocol v2, the Python SDK,
dynamic tools/commands, native and proxy provider plugins, provider
credentials/compaction hooks, declarative TUI and web panels,
config/secrets/unsafe controls, artifacts, audit logging, install/trust/venv
management, local registry/lockfile/signing/update/templates, and daemon
discovery. Hosted registry services, project-local plugin installation, live
a local wheel cache, per-plugin memory caps, and cross-platform performance
hardening remain future work. A reload does swap the plugin generation without
truncating a turn (`docs/plugins.md`, "Current limits").

This document is the design and protocol specification, not the normative
method list. [`plugin-api.json`](plugin-api.json) is authoritative for the
shipped API; method names or conveniences described below that are not present
there are design targets, not availability claims. "Every API" means every
Yazi host capability and model-facing operation, not every internal Go symbol
or every third-party service.

Decision: **Python is the only first-class plugin language.** Python plugins run
out of process over a versioned JSONL protocol. Do not embed CPython in the
daemon. Go `plugin.Open` is rejected; a Go SDK is not in scope. The wire
protocol stays language-neutral so `exec` plugins keep working and a future SDK
would not require a redesign.

## 0. Summary

- **Language:** Python only. No embedded CPython, no Go SDK, no Go `plugin.Open`.
  The wire protocol remains language-neutral for `exec` plugins.
- **Surface:** one `pluginapi` registry over 264 daemon RPC descriptors, 106
  kernel host methods, and 39 custom methods. Eleven daemon/host names collide
  and the host wins, leaving 398 unique descriptors, plus tools, commands,
  providers, events, UI, and state.
  `api.call` makes every plugin-safe method reachable; a coverage test prevents
  drift. Host method scopes are the same descriptors used for runtime checks.
- **Protocol:** v2 adds plugin-to-host calls, events, streaming, cancellation,
  artifacts, and v1 fallback.
- **Authority:** manifest permissions + user grants, process isolation, audit,
  and user-only approval endpoints. `unsafe`/full access is explicit.
- **Delivery:** M0 spine (2w), M1 authoring (3w), M2 full control plane (4w),
  M3 deep extension (4w), M4 packaging/ecosystem (3w).

## 1. Recommendation

| Option | Fit | Why |
|---|---|---|
| Embedded CPython (cgo) | No | GIL, cgo and deployment coupling, interpreter/version mismatch, a plugin segfault kills the daemon, no safe unload, painful cross-compilation. |
| Go `plugin` package (in-process) | No | Linux/macOS only, requires the exact Go toolchain and build flags, cannot unload, a panic kills the daemon, unacceptable authoring cycle for user extensions. |
| **Python subprocess + SDK** | **Chosen** | Best authoring experience for "change anything" plugins, huge ecosystem, no compile step, process isolation, hot reload, already the pattern used by the Python kernel. |
| Go subprocess + SDK | Out of scope | A second SDK doubles the conformance surface and is not needed for the product. The JSONL protocol remains language-neutral, so this can be added later without breaking Python plugins. |

Concretely, a full-access plugin can register or replace tools, add slash
commands, rewrite prompts and tool results, provide models and streaming,
drive sessions and agents, change configuration, schedule work, and render UI.
The only things it cannot do through the API are impersonate the user's
approval or read raw credentials; it can ask the user and use host-mediated
secrets instead.

The existing JSONL subprocess plugin is the right foundation. It needs a richer
protocol, a generated API surface, and real integration into tools, commands,
hooks, events, providers, and UI. The host remains authoritative; plugins are
clients of a capability bus, not packages linked into the daemon.

## 2. What existed before this implementation

The starting point was a useful skeleton, not a plugin platform. The M0/M1
slice now implements protocol v2, the Python SDK, plugin tools/commands/hooks,
UI prompts, and plugin state; the gaps below remain for later milestones.

- `internal/plugin` starts a subprocess and speaks JSON Lines protocol v1:
  host-to-plugin request/response, a manifest with tools/commands/hooks/UI, UI
  notifications, `plugin.call`, state snapshot, and process sandboxing.
- `internal/plugin/runtime` wires hooks, UI forwarding, initialization, state,
  reload, and shutdown.
- `internal/app/hostschema` validates 106 host methods for the Python kernel.
- `internal/app` defines 264 daemon RPC method constants.
- `internal/tool` already has `SourcePlugin` and policy support, but no path
  registers a plugin tool.
- `internal/commands` has `RegisterPlugin`, but production clients build
  `commands.Builtins()` only; plugin commands never reach a user.
- Only `input`, `summary`, `session_start`, and `session_shutdown` hooks are
  actually called. `provider`, `tool`, and `compaction` hooks exist as constants
  without a host pipeline.
- Protocol v1 has no plugin-to-host call channel, no event subscription, no
  streaming, no cancellation, and no artifact transport.
- `plugin.call` is a raw escape hatch, not a typed or discoverable API.

The result: plugins can observe a few lifecycle events, but cannot register a
tool, run a command, call a host API, render UI beyond a one-shot prompt, or
change model/provider behavior.

## 3. Design principles

1. **One protocol, one SDK for now.** Python is the only SDK we build and test.
   The wire contract stays JSONL and language-neutral so `exec` plugins and a
   future SDK can use it without a redesign.
2. **One API schema.** Every callable host operation has one descriptor: name,
   params/result schema, scope, stability, timeout, audit rule, and docs.
   Runtime dispatch, Python types, and documentation are generated from it.
3. **Every host operation is reachable.** A generic `api.call` escape hatch
   guarantees that no method is blocked by a missing wrapper. Typed facades are
   convenience and compile-time safety, not a gate.
4. **Capabilities are explicit.** A plugin declares what it needs; the user
   grants it; the host enforces the intersection. Full-access mode exists but is
   never implicit.
5. **Process isolation by default.** A plugin crash, leak, or deadlock must not
   take down the daemon or another plugin.
6. **Mutation is a first-class hook result.** Plugins can observe, modify,
   replace, or block at defined boundaries, not just read state.
7. **No hidden API surface.** A CI coverage test fails when a daemon method,
   host method, tool, or hook lacks a descriptor or an explicit classification.
8. **User authority stays user authority.** Plugins can request approval and
   show UI; they cannot forge a user approval, read raw credentials, or grant
   themselves permissions.

## 3.1 Non-goals

- Exposing every internal Go symbol or package. That would freeze implementation
  details and make compatibility impossible. The stable facade is the API.
- Linking plugin code into the daemon process. Any language runtime that requires
  that loses crash isolation and safe reload.
- TypeScript extension compatibility in this phase. It needs a separate JS host
  and should be planned explicitly.
- Arbitrary client-side rendering in the cross-client API. Declarative UI keeps
  TUI, web, and ACP clients working from one plugin.

## 4. Architecture

```text
TUI / CLI / web / ACP clients
            |
      daemon RPC (264 methods)
            |
    +-------+---------------------------+
    |            Go daemon              |
    |  session actors, tools, providers |
    |  scheduler, store, MCP, sandbox   |
    |                                   |
    |  pluginapi.Registry  <---+        |
    |  plugin runtime          |        |
    +-----------+--------------|--------+
                |              |
        protocol v2 (JSONL)    | audit / grants / state
                |              |
      +---------+---------+    |
      | Python plugin     |    |
      | (yazi_plugin SDK) |----+
      +-------------------+
      | exec plugin       |
      | (v1 compatibility)|
      +-------------------+
```

### New packages

| Path | Purpose |
|---|---|
| `internal/pluginapi` | Generated method descriptors, registry, validation, scopes, dispatch, schema export, coverage test. |
| `internal/plugin/protocol` | Host-side wire types shared by the process client and the v1/v2 codec. |
| `internal/plugin/host` | Plugin process lifecycle, host-call broker, event pump, stream pump, grants, audit. |
| `sdk/python` | `yazi_plugin` package: runtime, testing fake, generated facades/models/boundaries. There is no `yazi-plugin` CLI — `yazi plugin init/install/status/enable` is the Go command. |
| `examples/plugins` | `away` and `guardrails` reference plugins. |

`internal/app` keeps business logic. The registry is an adapter in front of the
existing `Service.Handle` switch and `handleHostRequest` switch, so the first
milestone does not require rewriting 200 handlers.

## 5. API model

### 5.1 Three planes

- **Control plane:** request/response `api.call`. Used for tools, sessions,
  commands, store, config, and all existing RPC methods. Bounded, cancellable,
  idempotency keys for mutations.
- **Event plane:** `events.subscribe` with topics, session filters, and replay
  cursors. Host pushes `event` envelopes. Reuses `internal/daemon/replay`.
- **Stream plane:** pull-based `provider.open/next/cancel` for model tokens.
  The host pulls batches, so backpressure is natural; tool progress uses
  coalesced notifications and large outputs use artifacts.

### 5.2 Method descriptor

```go
// internal/pluginapi/api.go
type Method struct {
    Name          string          // "session.prompt"
    Transport     Transport       // daemon, host, custom
    Exposure      Exposure        // plugin-safe, user-only, admin, client-only, client-capability, internal
    Scope         string          // "sessions:read", "tools:invoke", ... (one, not a set)
    Params        json.RawMessage // JSON Schema 2020-12
    Result        json.RawMessage // JSON Schema 2020-12
    Summary       string
    Stability     Stability       // stable, experimental, deprecated
    TimeoutMillis int             // host-enforced upper bound
    Audit         *AuditRule      // whether params/results are logged, which keys are redacted
}
```

Idempotence and streaming are properties of a method's *implementation*, not
fields on the descriptor: `command.execute` is idempotent through a receipt, and
`provider.stream.*` streams, without either being declared here.

The canonical machine-readable form is `docs/plugin-api.json`, emitted by
`python3 scripts/generate-plugin-api.py` and returned at runtime by
`api.describe`, and checked into the repository as a golden file. Python facades
and `internal/pluginapi/surface.go` are generated from the same source data;
hand-written wrappers are allowed only for ergonomics, never for reachability.

### 5.3 Coverage

"Every API known to man" is implemented as a measurable contract:

| Surface | Count | Treatment |
|---|---:|---|
| Daemon RPC method descriptors (`internal/app`) | 254 | Every method gets a descriptor and an exposure class. Plugin-safe methods are callable with their scope; admin methods require the explicit `admin` grant; user-only methods require `unsafe`; client-only and internal methods are documented but rejected. |
| Kernel host methods (`hostschema`) | 106 | Folded into the same registry; the old validator becomes generated schema validation. |
| Built-in tools | current registry | `tools.list/invoke/replace` plus registration. |
| Plugin control methods | 11 | `plugins.list/status/installed.list/methods.list/install/remove/enable/disable/grant/revoke` and `plugin.call`. There is no `logs` and no `schema` verb. |
| Events/hooks | new taxonomy | Every pipeline boundary has an event. |
| OS escape hatch | `unsafe.*` | Trusted/full-access plugins can exec, read/write, and use the network. |

That is 254 registered daemon methods, 106 kernel host methods, and 39 custom
methods; 11 daemon/host names are shared and the host wins, producing 388
unique descriptors. The registry, not a hand-maintained list, is the source of
truth. Existing method IDs are preserved; exposed aliases cover the host
(`agent.*`) versus daemon (`agents.*`) difference. This does not mean every
third-party service: plugins reach those through HTTP and MCP. It means every
Yazi capability and model-facing operation exposed by this build.

### 5.4 Method families

| Family | Examples | Notes |
|---|---|---|
| `api.*` | `describe` | Introspection. `api.call` is the SDK's dispatch path over the selected method's schema, not a registry method. |
| `session.*` | `create`, `get`, `list`, `prompt`, `cancel`, `fork`, `clone`, `branch`, `export`, `import`, `search`, `settings`, `status`, `stop`, `suspend`, `connection.*` | Existing daemon IDs are preserved; transcript mutation is audited and requires `sessions:write`. Transcript *editing* lives under `tree.*`, not here. |
| `tree.*` | `all`, `children`, `ancestors`, `labels`, `label.set`, `projection` | Transcript navigation and labels. |
| `tools.*` | `list`, `invoke`, `register`, `replace`, `remove` | Plugin tools live in the same registry as built-ins. Tool allow/deny policy is a setting (`tool_mode`/`tool_allow`/`tool_deny`), not a method. |
| `commands.*` | `list`, `invoke`, `register`, `remove` | Client discovery is added; `/help` and completion use it. |
| `providers.*` | `list`, `describe` | Catalog. Streaming is `provider.stream.open/next/cancel`. |
| `models.*` | `list` | Read-only catalog. |
| `agents.*` / `agent.*` | `spawn`, `list`, `send`, `inbox`, `observe`, `collect`, `stop` | Existing host (`agent.*`) and daemon (`agents.*`) names are preserved with aliases. Child authority follows existing depth rules. |
| `jobs.*`, `goals.*`, `heartbeats.*`, `autonomy.*` | CRUD | Scheduling and long-running work. |
| `spec.*` / `task.*` | CRUD, claim, evidence, episode | Existing names are preserved. User approval remains host-only. |
| `harness.*`, `skills.*`, `prompts.*`, `refine.*` | CRUD, expand, invoke | Continual harness and prompt resources. |
| `mcp.*` | connections, tools, call, reload | Shared MCP runtime. |
| `plugins.*` / `plugin.*` | `list`, `status`, `installed.list`, `methods.list`, `install`, `remove`, `enable`, `disable`, `grant`, `revoke` / `call` | Existing `plugins.list`/`plugin.call` plus admin lifecycle. There is no `plugins.logs` and no `plugins.reload`: a reload is `runtime.reload`. |
| `resources.*` | `list`, `toggle` | Skills, prompts, themes, extensions. |
| `diagnostic.*`, `usage.*`, `traces.*` | speed, prompt, logs, compact, latest, summary, traces control | Observability. |
| `remote.*`, `acp.*` | start/status/stop, agents/models/connect/select/option/permissions | Client and admin surfaces. |
| `auth.*` | list, metadata, set/remove, `mark_stale`, `oauth.providers`, `oauth.begin/complete/cancel`, `device.begin/poll/cancel` | Secrets stay host-side. There is no separate `oauth.*` family: every OAuth verb is `auth.oauth.*`. |
| `sandbox.*` | status, permissions, requests | Grant-aware. |
| `events.*` | `subscribe`, `replay` | Topic/session filters. Emitting is a hook-side grant (`events:publish`), not a method. |
| `store.*` | `get`, `put`, `delete`, `list` | Plugin-namespaced, atomic, revisioned. |
| `ui.*` | `notify`, `select`, `confirm`, `input`, `editor`, `status`, `render`, `entry.append`, `preferences` | Declarative across clients. |
| `config.*` | `get`, `set`, `reload` | `get` is `config:read` and always redacted; `set`/`reload` stay user-only (explicit `unsafe`). |
| `secrets.*` | `list`, `use` | Opaque handles; never raw values. |
| `process.*` | `start`, `status`, `poll`, `output`, `tail`, `wait`, `kill` | Existing kernel methods. |
| `fs.*` | — | **Not implemented.** The `bash`/file tools cover it and the sandbox enforces filesystem access, so no `fs.*` method exists. |
| `unsafe.*` | `exec`, `reload`, `plugin_manage`, `config_write` | Full-access grant only. Raw database access is not exposed; install/remove/grant changes remain host-only. |

The table is a family map, not the method list: where it disagrees with
`plugin-api.json`, the JSON is right. The rows above are corrected against the
shipped registry, and the one family that does not exist at all is `fs.*` — the
`bash`/file tools cover it, and filesystem access is enforced by the sandbox
rather than by a method check. `plugins.*` ships the lifecycle verbs plus
`installed.list` and `methods.list` (`logs` and `reload` do not exist — a reload
is `runtime.reload`); `plugin.*` is `call` only; `tools.*` has no `policy`
method (tool allow/deny is a setting); and `unsafe.*` is `exec`, `reload`,
`plugin_manage` and `config_write`.

### 5.5 Exposure classes

A descriptor is not automatically callable just because it exists:

- `plugin-safe`: callable by a plugin with the matching scope.
- `user-only`: the user's own decisions and authority - approval endpoints
  (`sandbox.requests.resolve`), `sandbox.global_settings`, auth and MCP account
  control, `config.set`/`config.reload`, `harness.put`/`delete`/
  `record_refinement`, `refine.apply`/`rollback`/`undo`, `session.delete` and
  `session.share`, `spec.user`, and `unsafe.*`. Callable only by an explicit
  `unsafe` full-access plugin; a normal plugin asks the user through UI instead.
  `docs/plugin-api.md` carries the per-method reasoning.
- `admin`: plugin install/remove, runtime restart, and destructive global
  settings. Callable with the explicit `admin` grant or an `unsafe` grant.
- `client-only`: attachment streaming, protocol handshake, connection
  snapshot/chunk methods that assume a transport peer.
- `client-capability`: a client-shaped verb a plugin legitimately needs
  (`session.history`, `side.threads.*`, `files.suggest`). Needs `unsafe`.
  `commands.run` was moved to `client-only`: its handler refuses every plugin
  caller, so the surface must not advertise it as reachable under a grant.
- `internal`: ping, incident notices, test hooks, and the agent's `curios.*`
  kernel methods (`HOST_INTERNAL_EXACT` in `scripts/generate-plugin-api.py`;
  `TestUnsafeCannotReachCurios` in `internal/app/exposure_test.go`).
- `unsafe`: explicit full access. It satisfies every plugin-safe/admin scope and
  unlocks user-only methods; client-only and internal methods stay unavailable.

The coverage test requires every method constant to appear in one class. This is
how the platform stays honest as the daemon grows.

### 5.6 The raw escape hatch

`api.call(method, params)` is always available to plugin-safe methods, even if a
typed wrapper is missing. It uses the same descriptors, validation, scopes, and
audit as a typed call. `api.describe` returns the full schema so a plugin can
discover new methods at runtime. This guarantees that "every API" is reachable
without shipping a new SDK for every host release.

### 5.7 Events and hooks

A hook is delivered as a request whose result is the hook result; an event
without a result is a notification. Canonical names:

| Area | Events |
|---|---|
| Session | `session_start`, `session_shutdown`, `session.created`, `session.before_prompt`, `session.after_prompt`, `session.before_model`, `session.after_model`, `session.branch`, `session.compacted` |
| Input | `input`, `command.invoked`, `skill.invoked` |
| Tool | `tool.before`, `tool.after`, `tool.error` |
| Provider | `provider.before_request`, `provider.after_response`, `provider.stream_chunk` |
| Compaction | `compaction.before`, `compaction.after`, `summary` |
| Agent | `agent.spawned`, `agent.message`, `agent.finished`, `agent.failed` |
| System | `config.changed`, `plugin.loaded`, `plugin.unloaded`, `mcp.connected`, `sandbox.requested` |

Hook result:

```json
{"action":"allow|block|modify|replace","value":{},"reason":"...","diagnostics":[]}
```

- `allow` continues unchanged.
- `block` aborts the operation with a reason.
- `modify` replaces the JSON value handed to the next stage.
- `replace` hands control to the plugin (provider stream, custom result).

Hooks run in priority order with a per-hook timeout, failure mode, and recursion
depth limit. A hook that calls a tool which triggers the same hook does not see
its own hook again: a nested `tools.invoke` from plugin P runs every plugin's
`tool.before`/`tool.after` hooks except those of the plugins already in the call
chain. Registration is filtered by scope first — every hook needs
`sessions:read`, and a boundary that can block or modify needs `sessions:write`
(see [Scope rules](#scope-rules)).

### 5.8 Tools and commands

- Plugin tools register into the session `tool.Registry` with `SourcePlugin` and
  participate in existing allow/deny policy, `--tools`, and policy diagnostics.
  Providing a tool is `tools:register`: a manifest tool is registered only when
  the owning plugin holds it, so a plugin that asks for `tools:invoke` alone
  advertises nothing.
- `tools.invoke` lets a plugin call any visible tool, including built-ins, with
  the same permissions as the session. It returns content, `is_error`, metadata,
  and parts. It is the caller-side scope, and it needs `sessions:read` plus
  `sessions:write` because it names a session on a surface that changes what the
  session can do.
- `tools.replace` requires `tools:replace`; it can wrap or override a built-in
  only when the user grants it.
- Plugin commands are discovered through `commands.list`, shown by `/help`, and
  executed through `commands.invoke`. They are not parsed in the client only;
  the daemon owns execution and idempotency. Owning a command is
  `commands:register`: the same predicate decides whether a manifest command is
  listed and whether it is invocable, so a menu entry that dispatch refuses is
  not possible.
- Keybindings and themes are resources, not executable client code.

## 6. Protocol v2

Protocol v2 is a bidirectional, multiplexed RPC protocol over UTF-8 JSON Lines.
The host starts the Python process; stdin and stdout carry one JSON object per
line. stdout is protocol-only; stderr is captured as a bounded log tail. The
protocol is language-neutral on purpose, but only the Python SDK is implemented.

### 6.1 Envelope types

| `type` | Direction | Purpose |
|---|---|---|
| `request` | host → plugin | Host calls a plugin method: tool, command, hook, provider, lifecycle. |
| `response` | plugin → host | Result or error for a host request. |
| `host_request` | plugin → host | Plugin calls a Yazi API. |
| `host_reply` | host → plugin | Result or error for a plugin call. |
| `event` | host → plugin | Notification after `events.subscribe`; never expects a response. |
| `emit` | plugin → host | Notification or progress event. Awaited when the queue is full. |
| `cancel` | both | Cancel an in-flight request by ID. |

Host-generated IDs use `h-<counter>`, plugin-generated IDs use `p-<counter>`.
IDs are unique for the life of the process. A response always echoes the
request ID. The protocol version is fixed by the handshake, so envelopes do not
repeat it; including `"v":2` is allowed for logs and ignored by the router.

### 6.2 Handshake

The host sends a normal request:

```json
{"type":"request","id":"h-1","method":"handshake","params":{
  "protocol":2,
  "host":{"name":"yazi","version":"1.4.0"},
  "plugin_id":"guardrails",
  "grants":["sessions:read","tools:invoke","ui:prompt"],
  "limits":{"max_frame":16777216,"max_inline":262144,"max_inflight":32},
  "state_dir":"/home/u/.local/state/yazi/plugins/guardrails"
}}
```

The plugin replies with its manifest:

```json
{"type":"response","id":"h-1","result":{
  "protocol":2,
  "name":"guardrails",
  "version":"0.1.0",
  "python":"3.12.4",
  "capabilities":{
    "tools":[{"name":"scan_secrets","description":"...","input_schema":{}}],
    "commands":[{"name":"secrets","summary":"..."}],
    "hooks":[{"event":"session.before_prompt","priority":20}],
    "providers":[],
    "ui":true
  },
  "permissions":["sessions:read","tools:invoke","ui:prompt"],
  "limits":{"max_inflight":8}
}}
```

The host validates the protocol, tool schemas, name collisions, and the
manifest. **Grants in the handshake are authoritative.** The manifest's
`permissions` are an install-time request; a plugin must inspect `grants` and
disable features it did not receive. A missing required grant is a startup
error with a clear message, not a silent partial load.

If the plugin answers with `protocol: 1`, the host uses the v1 path and does not
send v2 events, host calls, or provider requests.

### 6.3 Host-to-plugin methods

| Method | Params | Result |
|---|---|---|
| `initialize` | `{state, grants, host, session_scope}` | `{ok}` |
| `tool.invoke` | `{session, call:{id,name,arguments}, context}` | `{content,is_error,metadata,parts}` |
| `command.invoke` | `{session, command, args, raw}` | `{kind, text, prompt, effect}` |
| `hook` | `{event, phase, value, context}` | `{action,value,reason,diagnostics}` |
| `provider.open` | `{session, model, request, credential_ref}` | `{stream_id}` |
| `provider.next` | `{stream_id, max_events, timeout_ms}` | `{events, done}` |
| `provider.cancel` | `{stream_id, reason}` | `{ok}` |
| `snapshot` | `{}` | JSON state |
| `shutdown` | `{reason}` | `{ok}` |
| `health` | `{}` | `{ok, inflight}` |

Every non-lifecycle call carries `meta.deadline_ms` and a `context` object:
`session_id`, `cwd`, `agent_id`, `turn_id`, `grant_scopes`. The host derives
these; the plugin cannot invent them. A plugin handler runs concurrently with
other handlers unless the host marks the call serialized (hooks are serialized
per session so ordering is deterministic).

`tool.invoke` returns the same shape as the Go `tool.Result`: `content`,
`is_error`, `metadata`, and optional `parts`. `parts` may contain artifact
references. `hook` returns the v2 hook result (`allow`, `block`, `modify`,
`replace`). `command.invoke` returns a declarative effect; the host decides
whether to send a prompt, show text, or call another API.

### 6.4 Plugin-to-host methods

The plugin sends `host_request` and the host answers with `host_reply`:

```json
{"type":"host_request","id":"p-1","method":"tools.invoke",
 "params":{"session_id":"s","name":"bash","arguments":{"command":"git diff"}},
 "meta":{"deadline_ms":30000,"idempotency_key":"optional"}}
```

```json
{"type":"host_reply","id":"p-1","result":{"content":"...","is_error":false}}
```

Every host request goes through the same descriptor registry, JSON Schema
validation, scope check, session check, and audit rule as a daemon RPC. The
plugin cannot pass a session ID it was not granted; `session_id` is checked
against `sessions:read`/`sessions:write` and the plugin's scope. The host ignores
unknown response fields and rejects unknown request fields.

`api.call(method, params)` is the generic form. It is always available for
plugin-safe methods, even when the SDK has no typed wrapper yet. The typed
facades are generated wrappers over it. Mutations accept an
`idempotency_key`; the host routes them through the existing command receipt
store so a retry after a timeout does not execute twice.

The host does not trust plugin clocks. `meta.deadline_ms` is a relative budget;
the host clamps it to the method's maximum and enforces its own timer.

### 6.5 Events and notifications

The plugin subscribes through a host request:

```json
{"type":"host_request","id":"p-2","method":"events.subscribe",
 "params":{"topics":["session.*","config.changed"],"session_id":"s"}}
```

The host then pushes events:

```json
{"type":"event","event":"session.before_prompt","seq":42,
 "durable":false,"params":{"session_id":"s","turn_id":"t"}}
```

- `durable: true` events are replayable through the daemon replay ring and carry
  a cursor; `durable: false` events are live-only and may be coalesced.
- Hooks are **not** events. A hook is delivered as a `request` because the host
  needs a result. An event never has a response. The same name can be observed
  as an event and handled as a hook; the manifest declares which hooks the
  plugin handles.
- The plugin emits notifications with `emit`:

```json
{"type":"emit","event":"tool.progress","params":{"call_id":"h-7","text":"..."}}
{"type":"emit","event":"ui.notify","params":{"level":"info","message":"..."}}
{"type":"emit","event":"log","params":{"level":"warn","message":"..."}}
```

`emit` is awaited when the outbound queue is full, so a plugin cannot grow
unbounded memory. Progress events may be coalesced by the host; `ui.notify` and
`log` are not silently dropped.

### 6.6 Streaming

Provider streams are **pull-based**. The host opens a stream, then calls
`provider.next` in a loop:

```json
{"type":"request","id":"h-8","method":"provider.next","params":{
  "stream_id":"s-1","max_events":16,"timeout_ms":250}}
```

```json
{"type":"response","id":"h-8","result":{
  "events":[{"kind":"text_delta","text":"Hello"},
            {"kind":"usage","input_tokens":12,"output_tokens":2}],
  "done":false}}
```

The plugin buffers upstream chunks in a bounded queue. `next` waits up to
`timeout_ms` for at least one event, then returns a batch. `done:true` ends the
stream. The host calls `provider.cancel` on context cancellation; the plugin
closes the upstream HTTP/WebSocket request and drops its queue.

Pull-based streaming gives natural backpressure without credit bookkeeping and
maps cleanly to Python `asyncio`. The host controls the pace; a slow renderer
does not grow the plugin's buffer. For token-by-token UIs, `max_events: 1` is
allowed; the pipe round-trip is small compared with provider latency. If a
future workload needs push streaming, a `stream` envelope with credits can be
added without changing the method schemas.

Tool progress is not a stream. It uses `emit` with a `call_id`, so it can be
coalesced and never blocks the tool result. Large tool output uses artifacts.

### 6.7 Cancellation and timeouts

- Every request has a deadline. The host sends `cancel` when the deadline
  expires or the user cancels the turn.
- The Python runtime maps `cancel` to `asyncio.Task.cancel()`. The handler sees
  `asyncio.CancelledError`; the runtime replies with error code `cancelled`.
- A late response after cancellation is ignored by the host.
- When a handler is cancelled, the SDK sends `cancel` envelopes for its
  outstanding `p-*` host-request IDs so the host can stop work and release
  resources.
- Hooks have a shorter cap than tools. A hook that exceeds it is reported as a
  diagnostic; fail-open or fail-closed is configured per hook.
- `shutdown` gets a bounded grace period; after that the process tree is killed.

### 6.8 Errors

Every error is structured:

```json
{"type":"response","id":"h-9","error":{
  "code":"permission_denied",
  "message":"plugin lacks sessions:write",
  "data":{"method":"session.prompt"},
  "retryable":false}}
```

| Code | Meaning |
|---|---|
| `invalid_request` | Bad JSON, unknown field, schema violation. |
| `unknown_method` | Method not in the manifest or host registry. |
| `permission_denied` | Scope or session check failed. |
| `not_found` | Session, tool, command, or resource missing. |
| `conflict` | Revision, idempotency, or state conflict. |
| `timeout` | Deadline expired. |
| `cancelled` | Caller or host cancelled. |
| `overloaded` | Concurrency or queue limit reached; retry later. |
| `plugin_error` | Unhandled Python exception; `data.traceback` is bounded and redacted. |
| `internal` | Host bug or unavailable subsystem. |

The Python SDK maps host errors to `PermissionError`, `TimeoutError`,
`LookupError`, `ConflictError`, and `YaziError` subclasses. A plugin exception
never crashes the runtime; it becomes a `plugin_error` response with a traceback
tail.

### 6.9 Backpressure and limits

- Max frame: 16 MiB by default; max inline string: 256 KiB. Larger values must
  use artifacts or chunking.
- Max JSON depth: 32. Unknown request fields are rejected; unknown response
  fields are ignored for forward compatibility.
- Max in-flight host requests per plugin: 32; max concurrent handlers: 8–16,
  configurable. Excess calls get `overloaded`.
- The writer queue is bounded. Responses and `host_reply` have priority over
  `emit` and events, so a busy UI cannot deadlock RPC.
- The host reads lines with a bounded scanner; a frame over the limit kills the
  plugin with a protocol error, not an unbounded allocation.
- stdout is protocol-only. A stray `print()` corrupts the stream; the SDK
  redirects `sys.stdout` to stderr and exposes `ctx.log` instead.

### 6.10 Artifacts

Large or binary data uses the artifact store, not inline JSON:

- `artifacts.put` with bounded base64 data
- `artifacts.get` with an offset/limit chunk
- `artifacts.begin/chunk/commit` for multi-request uploads. Chunks are bounded
  to 512 KiB decoded, the total is bounded by the store's 20 MiB cap, uploads
  are plugin-bound, at most four may be active per plugin, and abandoned
  uploads expire after ten minutes. `commit` returns the same digest shape as
  `put`; `get` is unchanged.

The chunk encoding is base64 because the transport is JSONL, but chunks are
bounded and never duplicated in logs or provider requests. Tool results and UI
components use `artifact://sha256/<digest>` references. `artifacts.get` returns
metadata and chunks; the SDK exposes `ctx.artifacts.put_bytes/get_bytes` and
hides the chunking.

This covers images, diffs, long tool output, snapshots, and provider payloads
that exceed the inline limit. The existing artifact store's 20 MiB cap applies.

### 6.10.1 Config, secrets, and unsafe escapes

The control-plane slice adds three custom method families. They are declared in
the same registry as every other method, so validation, exposure checks, and
audit metadata are not a second code path.

- `config.get` (`config:read`, plugin-safe) returns a bounded, redacted view of
  `config.json`. The default key set excludes credentials, MCP tokens, provider
  headers, plugin environments, and runtime paths. Requesting a non-default key
  requires the `unsafe` grant. Secret-looking keys are replaced with
  `"<redacted>"` even for `unsafe`; credential values never leave the host.
- `config.set` and `config.reload` are user-only and therefore require the
  explicit `unsafe` grant. `config.set` accepts one allowlisted top-level key,
  preserves the file's other keys (it rewrites the same `map[string]RawMessage`
  it read, so a key this build does not know survives the write), rejects
  credential/plugin/path keys, bounds values, and writes atomically with mode
  0600. `null` removes an optional key. The asymmetry worth knowing: `config.Load`
  itself still rejects an unknown top-level key (Y-035, open), so a key written
  by a newer build keeps the daemon from starting even though `config.set`
  preserves it.
  `config.reload` schedules the existing `runtime.reload` path asynchronously:
  replying first avoids deadlocking the host on the shutdown of the plugin
  process that made the call.
- `secrets.list` (`secrets:use`) returns provider metadata and the caller's
  live opaque handles, never raw credentials. `secrets.use` resolves a provider
  credential inside the daemon and returns a random `sh_...` handle plus a
  host-mediated injection descriptor. Handles are plugin-bound, expire after
  ten minutes, are capped per plugin, and are bound to the plugin and (on first
  use) the session. They are omitted from audit logs and results.
- `provider.stream.open/next/cancel` (`secrets:use` + `providers:invoke`)
  exchange a `secrets.use` handle for a host-mediated provider stream. The host
  resolves the handle with `resolvePluginSecretHandle`, checks expiry, plugin
  ownership, session identity, and the manifest capability's
  `credential_provider`, then builds the outbound client from the existing
  OpenAI/Anthropic/compatible provider implementation. The plugin receives only
  bounded, validated `provider.*` event batches. Streams are capped per plugin
  and globally, expire after ten minutes, support cancellation, and are
  revoked when the plugin is disabled or reloaded. No method returns the raw
  credential, request headers, or upstream endpoint.
- `unsafe.exec`, `unsafe.reload`, and `unsafe.plugin_manage` are user-only and
  explicitly guarded by the `unsafe` grant. `unsafe.exec` takes a command and
  argument vector (no shell), bounds arguments/stdin/output/time, and returns
  base64 stdout/stderr plus `timed_out` and `truncated`. `unsafe.plugin_manage`
  can list, enable, disable, or reload plugins; install/remove/grant changes
  remain host-only. `unsafe.reload` uses the same asynchronous reload hand-off.
- Client-only and internal methods stay unavailable even with `unsafe`; the
  coverage tests assert that these escapes do not turn into a generic client
  surface.

### 6.11 Versioning and compatibility

- `protocol` is the wire version. v2 is negotiated in the handshake; v1 remains
  supported for existing `exec` plugins.
- `api_version` is separate and follows the host API schema. Additive methods
  and fields are minor changes; removals require a deprecation window.
- The manifest may advertise `features` (`host_calls`, `events`, `artifacts`,
  `provider_pull`). The host degrades gracefully when a feature is absent.
- Existing hook names (`input`, `summary`, `session_start`, `session_shutdown`)
  keep their v1 behavior. New events are additive.
- A v2 plugin that fails handshake is disabled with a diagnostic; it is not
  silently downgraded to v1.

## 7. Plugin package and lifecycle

### Package layout

```text
guardrails/
  yazi-plugin.toml
  pyproject.toml          # optional; Python dependencies
  src/guardrails/plugin.py
  README.md
```

Single-file Python plugins are supported with PEP 723 inline metadata:

```python
# /// script
# requires-python = ">=3.11"
# dependencies = ["httpx"]
# ///
```

The host runs them with `uv run --script` when `uv` is available, otherwise in a
host-managed venv.

### Manifest

```toml
id = "guardrails"
name = "Guardrails"
version = "0.1.0"
runtime = "python"           # python | exec
entrypoint = "guardrails.plugin:plugin"
protocol = 2
permissions = ["sessions:read", "tools:invoke", "ui:prompt"]
scope = "global"             # global | session

[python]
requires = ">=3.11"

[limits]
timeout_ms = 30000
shutdown_ms = 2000
max_memory_mb = 512
```

### Discovery and install

- User: `~/.config/yazi/plugins/<id>/`
- Project: `.yazi/plugins/<id>/`
- Explicit: `--extension <id|path|git-url>` and `plugins` in `config.json`
- Install sources: local path, git URL, registry index. Every install writes a
  lock entry with version, source, commit/tag, and content digest.
- `/plugins` and `yazi plugin ...` support search, install, enable/disable,
  update, remove, permissions, logs, and doctor. An API browser reads
  `api.describe` and shows methods, schemas, scopes, and a safe "try it" path.
- No silent auto-update. An update is an explicit user action.

### Lifecycle

1. Discover manifest without executing code.
2. Validate protocol, permissions, and host version.
3. Show a trust prompt if the plugin is new or its permissions changed.
4. Start process lazily on first use (or eagerly for `scope = "session"`).
   The host sets a minimal environment (`PATH`, `HOME`, `TMPDIR`, venv paths,
   `YAZI_*`) and the project CWD; secrets are never placed in the environment.
5. Handshake, initialize with namespaced state, run `ready` hook.
6. Serve calls/events; persist state on snapshot and shutdown.
7. Reload: stage the new process, initialize, atomically swap registries, send
   `session_shutdown` to the old process, then terminate it. If staging fails,
   keep the old generation.
8. Crash: restart with backoff; after repeated crashes disable and report.

### State

`store.*` is namespaced by plugin ID and optional session ID, JSON values only,
with revision/etag for compare-and-swap. The host owns files and atomic writes;
plugins never open the daemon database.

## 8. Python SDK

Distribution: `yazi-plugin`; import: `yazi_plugin`.

```python
from yazi_plugin import Plugin, Context, ToolResult
from yazi_plugin.api import tools, ui

plugin = Plugin(
    id="guardrails",
    version="0.1.0",
    permissions=["sessions:read", "tools:invoke", "ui:prompt"],
)

@plugin.tool(
    "scan_secrets",
    description="Scan the working tree for credential-looking strings.",
)
async def scan_secrets(ctx: Context, args: dict) -> ToolResult:
    result = await tools.invoke(ctx, "bash", {"command": "git grep -nE '(AKIA|sk-)' || true"})
    return ToolResult(content=result.output or "No matches.")

@plugin.hook("session.before_prompt", priority=20)
async def inject_policy(ctx: Context, event):
    event.messages.insert(0, {"role": "system", "content": POLICY})
    return event.modify()

@plugin.command("secrets", summary="Scan for exposed credentials")
async def secrets_command(ctx: Context, args: list[str]):
    result = await tools.invoke(ctx, "scan_secrets", {})
    await ui.notify(ctx, result.content[:2000])
```

### SDK shape

```text
sdk/python/
  pyproject.toml
  src/yazi_plugin/
    __init__.py       # Plugin, Context, ToolResult, decorators
    runtime.py        # stdin/stdout loop, dispatch, cancellation
    protocol.py       # envelope codec, provider batches
    host.py           # typed host client + generic api.call
    api/              # generated facades: sessions, tools, agents, ...
    types.py          # generated TypedDict/dataclasses
    ui.py             # declarative components
    testing.py        # FakeHost, pytest fixture
  tests/
```

- Handlers are async; the runtime runs them concurrently with a bounded
  semaphore and propagates cancellation. The host-call codec can share battle-
  tested pieces with `yazi_kernel`, but the SDK has no kernel dependency.
- `Context` carries `session_id`, `request_id`, `deadline`, `grants`, `logger`,
  and the facades.
- Generated facades are thin wrappers over `ctx.host.call`; `ctx.api.call` is
  always available.
- `yazi plugin init` scaffolds a plugin (the Go command, not an SDK binary);
  `yazi plugin install` builds its private venv, and a test runs handlers against
  `FakeHost` directly. There is no `yazi-plugin test/schema/pack` verb: the host
  API is `docs/plugin-api.json` and `ctx.api.describe()`.
- The SDK is installed into a host-managed, per-plugin venv, not the user's
  global Python. Dependency conflicts between plugins are therefore isolated.

### Testing

`FakeHost` implements the same typed facades in memory, records calls, and lets
tests return fixtures. A conformance plugin in the repository exercises
handshake, calls, events, streams, cancellation, and crash recovery against the
real Go host.

## 9. Language scope

Only Python is implemented. That is deliberate: a second SDK is a second
conformance surface, a second release matrix, and a second set of type
generators for a product that does not need them yet.

The wire protocol remains language-neutral. `exec` plugins from protocol v1 keep
working unchanged, and a future SDK can be added by implementing the same
envelope codec. Nothing in the host API, schemas, or lifecycle depends on
Python. The Python-specific parts are confined to `sdk/python` and the
`runtime = "python"` launcher.

Do not use Go `plugin.Open` to fill that gap. Go plugins require cgo, cannot be
unloaded, and must be built with the exact host toolchain and dependency graph.
A future language SDK should be another subprocess, not another in-process ABI.

## 10. Security and trust

A plugin is code. An unsandboxed plugin can do anything the daemon user can do,
including editing files and calling the network. The API grant system limits
accidental damage and defines intent; it is not a security boundary unless the
OS sandbox enforces it.

### Trust levels

| Level | OS sandbox | API | Use |
|---|---|---|---|
| `sandboxed` (default) | Platform sandbox, allowlisted reads, no network | Scoped read/UI/hook APIs; no process/config/plugin management | Untrusted or first-run plugins. |
| `trusted` | None | Granted scopes, including tools/sessions/agents/process | Normal user-authored plugins. |
| `full` | None | All plugin-safe methods plus `unsafe.*`, config, plugin management | Plugins the user explicitly trusts to change anything. |

The manifest requests scopes; the user grants them at install. A plugin cannot
change its own grants. Permission changes require re-consent.

### Scope taxonomy

Scopes are split by *who uses the authority*, and that split is the whole
taxonomy. An **owner-side** scope gates what a plugin may *provide* to the
system: the tools, commands, methods, seams, and providers it contributes, and
the events it emits. A **caller-side** scope gates what a plugin may *do* through
the host API: which methods it may call, which sessions it may name, and what it
may read or write while doing so. Hooks are caller-side, not owner-side: a hook
does not contribute a surface, it receives one, and it is gated by the session
scopes it needs to see and rewrite that data. The same plugin usually needs both,
and asking for the wrong side is the common manifest mistake — a plugin that owns
a slash command needs `commands:register`, not `commands:invoke`.

| Scope | Side | Grants |
|---|---|---|
| `sessions:read` | caller | Read sessions, transcripts, presence, and any surface that names a session. Every hook needs it: a hook sees session data. |
| `sessions:write` | caller | Prompt, fork, branch, mutate entries, and name a session on a surface that changes what a session can do. A hook on a boundary that can block or modify needs it too. |
| `tools:read` | caller | List and describe tools. *Reserved*: the daemon accepts it but no check reads it — `tools.list` is gated by `sessions:read`. |
| `tools:invoke` | caller | Call a tool through `tools.invoke`. |
| `tools:register` | owner | Provide a tool: manifest tools are registered only with this scope. |
| `tools:replace` | owner | Override a built-in or another plugin's tool. |
| `tools:remove` | owner | Remove a plugin-registered tool. |
| `commands:register` | owner | Own a slash command: a manifest command is listed and invocable only with this scope. |
| `commands:invoke` | caller | Run a command through the daemon. Still accepted as an owner scope for commands installed before the split; new manifests should request `commands:register`. |
| `commands:remove` | owner | Remove a plugin-registered command. |
| `agents:read` | caller | Observe child agents. *Reserved*: `agent.list` is gated by `sessions:read`. |
| `agents:control` | caller | Spawn, message, and stop agents. *Reserved*: `agent.spawn` and friends are gated by `sessions:write`. |
| `events:subscribe` | caller | Subscribe to event topics (`events.subscribe`). |
| `events:publish` | owner | Emit events. An emit without it is dropped and logged once per plugin. |
| `store:read` / `store:write` | caller | Plugin-namespaced state. |
| `ui:prompt` | caller | One-shot prompts: `ui.confirm`, `ui.select`, `ui.input`, `ui.editor`. |
| `ui:render` | caller | Notifications, the status line, declarative trees, and unsolicited `ui` envelopes. |
| `mcp:use` / `mcp:admin` | caller | Call MCP tools; manage connections. *Reserved*: the `mcp.*` methods are gated by `sessions:read` / `sessions:write`. |
| `sandbox:read` / `sandbox:request` | caller | Inspect sandbox status; request access. *Reserved*: gated by `sessions:read` / `sessions:write`. |
| `config:read` | caller | Read a bounded, redacted view of `config.json`. |
| `config:write` | caller | Mutate settings. *Reserved*: `config.set` and `config.reload` are user-only and need `unsafe`. |
| `secrets:use` | caller | Create opaque credential handles and open host-mediated provider streams. |
| `providers:invoke` | owner | Provide a model provider. Every plugin provider is gated by it, in the session's provider list and in the seam registry. |
| `seams:implement` | owner | Replace a daemon behaviour seam: turn loop, compactor, context projector, tool boundary. |
| `methods:register` | owner | Contribute daemon methods under `plugin.<id>.*` that clients call. |
| `artifacts:read` / `artifacts:write` | caller | Read or write content-addressed plugin artifacts. |
| `process:exec` / `fs:read` / `fs:write` | caller | OS-level access. *Reserved*: the daemon accepts them but no host method is gated by them; the OS sandbox is what actually enforces filesystem and process access. |
| `network` | caller | Reach the network. Enforced by the OS sandbox, not by a method check: an untrusted plugin gets outbound network only with this grant. |
| `admin` / `unsafe` | caller | High authority. `admin` is required by every `admin`-exposure method: plugin management, runtime restart, destructive settings. `unsafe` is explicit full access: requested *and* granted, it satisfies any scope check, unlocks user-only and client-capability methods, and enables `unsafe.*`. Neither makes `client-only` or `internal` methods callable, and neither returns raw credentials. |

One rule makes the table honest: **a scope is listed here only if some check
reads it.** "Reserved" marks a scope the manifest validator accepts — so an
existing manifest keeps loading — but that no `HasScope`, `require`, descriptor
`Scope`, or sandbox policy consults yet. Do not request a reserved scope
expecting an effect; do not assume a plugin without it is harmless.

Scopes are intersected with the manifest request and the user grant: the manifest
asks, the user grants, and `HasScope` requires both. A method requiring a scope
the plugin does not hold fails before its handler runs.

### Scope rules

The rules below are enforced centrally, so a new method or surface cannot ship
without them.

- **Session naming (caller).** Any plugin-to-host request carrying a non-empty
  `session_id` requires `sessions:read`; `tools.invoke`, `tools.register`,
  `tools.replace`, `tools.remove`, `commands.register`, and `commands.remove`
  additionally require `sessions:write`. This is checked in
  `dispatchPluginHostRequest` in addition to the method's own scope, and an
  unknown session is an error rather than an empty answer.
- **Contributed methods (owner).** The owner gate for `plugin.<id>.*` is
  `methods:register`. A contributed method's `Scope`/`Mutating` fields are
  metadata for the *client* that calls it — the client is the user — so they no
  longer gate the owning plugin.
- **Hooks (caller).** A manifest hook is registered only if the plugin holds
  `sessions:read`. A hook on a boundary that can block or modify
  (`session.before_prompt`, `tool.before`, `tool.after`, `provider.*`,
  `compaction.*`, `input`, `summary`) also needs `sessions:write`. A dropped hook
  is logged once: `plugin X: hook E needs scope S`.
- **Session binding is provenance (caller).** A plugin is bound to a session
  only when the daemon dispatches session-scoped work to it for that session:
  it invokes a plugin tool registered for the session, runs one of the plugin's
  hooks for it, executes a plugin command in it, or the session's seam/provider
  is served by the plugin. Hooks do bind (`hookDispatchBinds` in
  `internal/plugin/runtime`): a plugin with a global hook such as `session_start`
  becomes bound to every session, and the binding still only authorizes what the
  plugin's scopes already allow. A call the plugin starts itself - its own
  `tools.invoke`, its own command through `command.execute` - does not bind, and
  neither does naming a session in `events.subscribe` (a delivery filter) or
  `tools.register` (a tool registration), nor receiving an event. The
  `session_id` a hook payload carries is host-owned for dispatch: it is captured
  before the first plugin runs and put back before every subsequent hook, and a
  boundary that is not mutable ignores a modify. The hook outcome still carries
  the last plugin's rewrite, because a caller may act on it (the `input` hook can
  move a prompt to another session). The binding is what lets a plugin scope
  session-bearing writes to a session it served (`mcp.disable`'s runtime
  override, `notify.send`, `agent.build_tests`); a reload drops the retired
  generation's bindings and deleting a session drops its own.
- **Nested tool calls (caller).** A `tools.invoke` from plugin P runs the
  `tool.before`/`tool.after` hooks of every plugin *except* those in the call
  chain (P and anything already skipped). That bounds recursion and stops a
  guardrail from being bypassed by re-entering the host API.
- **Events (owner).** `EmitHandler` requires `events:publish`; a refused emit is
  dropped and logged once per plugin. `events.subscribe` additionally requires
  `sessions:read`.
- **UI (caller).** Unsolicited `ui` envelopes are dropped unless the plugin holds
  `ui:render`, with a per-plugin rate limit comparable to the host `ui.render`
  limiter. `Capabilities.UI` stays advisory metadata.
- **Manifest tools and commands (owner).** Manifest tools are registered only
  with `tools:register`; manifest commands are listed *and* invocable only with
  `commands:register` (or legacy `commands:invoke`). One predicate per surface
  serves both list and invoke, so a command cannot be offered and then refused.
- **Providers (owner).** Plugin providers are gated by `providers:invoke`
  everywhere, including the seam registry's provider entries.
- **Revocation (owner).** Contributed methods, seams, and providers are rebuilt
  from the current generation: an entry whose plugin is gone, disabled, or has
  lost the grant is removed, and a provider whose spec changed is replaced. The
  same rebuild runs on an enable/disable that does not go through a reload
  (`resources.toggle`, `unsafe.plugin_manage`), so a disabled plugin's methods,
  seams, providers, tools, and commands stop being listed immediately.
- **Disabling revokes everything.** Disabling a plugin revokes every grant it
  holds until a client or the host re-enables it. A disabled plugin holds no
  scope under either predicate, so it cannot answer a host call, run a hook,
  receive an event, or re-enable itself — `unsafe` included. Enabling is a
  client action (`resources.toggle`) or a host action (`unsafe.plugin_manage`,
  which itself needs a live `unsafe` grant on an enabled plugin).
- **Legacy plugins fail closed on the new gates.** `HasScope` keeps its
  historical behaviour for a protocol-1 plugin — such a plugin is trusted to
  hold every scope but `unsafe` — so a host method's *own* scope keeps working
  for a plugin written against it. Every gate introduced with this policy uses
  the strict predicate instead (`Runtime.Granted`/`Allowed`: protocol 2 or
  later, requested, and granted, or an explicit `unsafe`). A protocol-1 plugin
  therefore fails closed on hook registration, unsolicited `ui`, emits, the
  session rule, the caller-side method-scope check, and every owner predicate
  (tools, commands, methods, seams, providers). **Protocol 1 plugins must move
  to protocol 2 to use any of them.**
- **Nested tool calls are bounded by the host.** The skip chain above stops a
  hook from re-entering itself inside one process, but it does not travel with
  the plugin's next host request, so two plugins whose `tool.before` hooks
  invoke each other's tools would recurse forever. The host counts in-flight
  plugin `tools.invoke` calls per session and refuses past eight with
  `tools.invoke nesting limit reached for session <id>`.
- **A plugin may not reach another plugin's verbs.** `plugin.call` is
  unrestricted for a client (it is the user, and it is how the web and TUI reach
  `ui.action`). A plugin caller must name a method the target actually
  contributes and must hold the owner predicate for that target.
- **Calling a contributed method costs the caller its scope.** When a plugin
  re-enters the daemon — through `plugin.call`, or `command.execute` reaching
  back into `Handle` — it must hold the method's declared `Scope`
  (`sessions:read`, or `sessions:write` when `Mutating`). A client is exempt.
- **Session parameters that are not `session_id`.** `agent.send`, `agent.status`,
  `agent.stop`, and `agent.observe*` name a `receiver_id`/`target`/`targets` and
  are scoped by the caller's **agent family**, not by the session rule: a target
  outside the caller's own family is refused. `spec_id` and `entry_id` are
  scoped by the session they belong to — an `entry_id` from another session is
  an error, not a silent no-op. This is deliberate: the family is the right
  boundary for an agent verb, and the session is the right boundary for an
  entry.
- **Every session-naming host surface is classified.** A host method whose
  params carry a `session_id` must appear in exactly one of
  `pluginHostWriteMethods` (it changes what the session can do) or
  `sessionReadOnlyHostMethods` (it reads, or only renders to the user, with the
  reason stated). The `ui.*` family is deliberately read-only: it is already
  gated by `ui:render`/`ui:prompt`, and `ui.notify`'s entry is a UI entry rather
  than model context, so requiring `sessions:write` would refuse every
  notification-only plugin. A test walks the table and fails on an
  unclassified surface.
- **`AlsoScopes` apply to every dispatch path.** They are resolved by method
  name before either branch of the dispatcher, so a method that reaches the
  daemon or descriptor path gets the same additional scopes a table row would.
- **UI rate limits differ by surface.** The host `ui.render` limiter is per
  plugin *and* session, because a render names the session it draws into. The
  unsolicited-`ui`-envelope limiter is per plugin only: an envelope carries no
  session, so there is nothing finer to key it by.
- **Subscriptions belong to the process that made them.** A reload starts new
  plugin processes; they re-subscribe from their own `initialize` (or lazily)
  rather than inheriting the previous generation's subscriptions.

### Invariants

- Session identity and grants come from the host, never from plugin-supplied
  fields. A target session must be covered by a `sessions:*` grant.
- User approvals (`spec.user`, permission resolution, `extension.ui.respond`)
  are never plugin-callable. A plugin asks the user through
  `ui.confirm`/`ui.select`; the answer is a user action. Admin operations
  (plugin install/remove, runtime restart, destructive settings) require the
  explicit `admin` or `unsafe` grant.
- Raw credentials are never returned. `secrets.use` returns an opaque handle;
  the host injects it into an approved HTTP request. `auth.list` returns status,
  not tokens.
- Every mutating call is audited with plugin ID, method, session, redacted
  params, result status, and duration.
- Untrusted plugins cannot spawn processes, write outside their state directory,
  or open arbitrary network connections.
- Plugins cannot call themselves recursively through a tool/hook: a nested
  `tools.invoke` skips the hooks of the plugins already in the call chain, so a
  guardrail cannot be re-entered and cannot be bypassed by going through the
  host API.
- A global kill switch (`--no-extensions`, `plugin.disable`) always wins.
- The API boundary protects approvals and secrets from API-only plugins. A
  full-access plugin with process or filesystem access can bypass the API at the
  OS level; that is why full access is an explicit, warned trust decision.

### Supply chain

Lockfile digests, optional signatures, no silent updates, and a visible diff of
requested permissions on update. Install from a git URL or path is code
execution and must say so.

## 11. UI and clients

Plugins need UI that works in the TUI, web remote, and ACP. Arbitrary in-process
rendering is not portable, so the contract is declarative components:

- text, markdown, code, diff, table, list, tree, progress, image
- form fields: input, select, confirm, editor
- buttons whose actions return `ui.action` events to the plugin
- notifications, status line, title, editor text/selection

`ui.select/confirm/input/editor` maps to the existing extension UI request
protocol. Widgets and custom entries use the same component tree so every client
can render them natively with a text fallback.

Themes and keybindings are resources. A plugin can ship a theme JSON and
keybinding entries that map to its commands; it cannot replace the client's
render loop. If custom rendering is ever needed, it belongs in a client-side
extension with a separate portability warning, not in the cross-client API.

## 12. Providers and streaming

Two provider modes:

1. **Proxy provider (simple, implemented).** The plugin declares
   `proxy.base_url`, optional `proxy.headers`, `proxy.protocol`
   (`openai`/`anthropic`/`compatible`), and the model list/default. The host
   resolves the declared `credential_provider` with `auth.Resolve` and serves
   the stream through the existing OpenAI, Anthropic, or compatible client, so
   the plugin never receives the credential. `base_url` must be an absolute
   HTTP(S) URL without userinfo; credential and hop-by-hop headers are
   rejected. Discovery is exposed to plugins as `providers.list` and
   `providers.describe` (metadata only). Manifest registration is the stable
   contract; there is no dynamic register/unregister call.
2. **Native provider (full).** The plugin implements `provider.open`,
   `provider.next`, and `provider.cancel`. The host pulls batches through
   `provider.next`, adapts them to `provider.Stream`, and normalizes
   usage/finish events.

A provider capability may also declare `credential_provider` (or the
`auth_provider` alias), `protocol` (`openai`, `anthropic`, `compatible`, or
`google`), and a `default_model`. The host forwards the effective credential
provider in `provider.open` so the plugin knows which `secrets.use` provider to
request.

3. **Host-mediated authentication (credential-safe).** The plugin calls
   `secrets.use` for its declared `credential_provider`, then
   `provider.stream.open` with that opaque `sh_...` handle, the capability name,
   the request, and the session ID. The host validates ownership, expiry,
   provider match, and session binding, then performs the upstream HTTP/SSE
   request itself and returns normalized events through
   `provider.stream.next`. The plugin never receives a key, authorization
   header, or endpoint. Cancellation, bounded batches, stream TTLs, and provider
   error projection are host-owned. This is the recommended path for native
   provider plugins that need the user's configured credential.

Provider plugins declare models in the manifest so the catalog and model picker
work before the first request. ACP/native agents keep their own provider path;
plugins do not intercept them unless granted.

## 13. Performance and concurrency

- One process per plugin, shared across sessions, lazy-started. Session-scoped
  state is passed in each call, not stored globally. A manifest may request
  `scope = "session"` when it needs process-local session state; that starts one
  worker per session at the cost of memory.
- Hooks are coarse-grained. No per-token hook by default; provider streaming is
  the exception and uses batched chunks.
- Default timeouts: 30s per call, 5s per hook, 2s shutdown. Configurable per
  manifest; the host cap wins.
- Bounded concurrency, bounded queues, and pull-based provider batches prevent a
  slow plugin from blocking the daemon.
- JSONL overhead is acceptable for tool calls and events. Large/binary payloads
  use artifacts. If profiling shows streaming overhead, add a length-prefixed
  binary frame without changing the method schema.
- Plugin calls never hold a database transaction or a session actor lock.

## 14. Delivery plan

Assumes one to two engineers. Estimates are for the platform work, not for a
plugin ecosystem.

| Milestone | Scope | Exit criteria | Estimate |
|---|---|---|---|
| **M0: spine** | `internal/pluginapi` descriptors; protocol v2 envelope + host calls; Python SDK skeleton; `api.describe`; coverage inventory with a checked-in baseline; `hello` example. | A Python plugin registers one tool, one command, and one hook; host calls and plugin host-calls work end-to-end; v1 plugin still works. | 2 weeks |
| **M1: authoring** | Tools/commands/hooks/UI/state fully wired; manifest and package discovery; `yazi plugin init/run/test`; `/plugins` minimal; docs. | `guardrails` example blocks a tool call, adds a slash command, and shows a confirm dialog. | 3 weeks |
| **M2: full control plane** | Generated facades for all current daemon, host, and custom descriptors; event subscription/replay; sessions, agents, jobs, goals, specs, tasks, MCP, sandbox; scopes/audit. | Baseline is empty: every method has an exposure class; a plugin can call every plugin-safe method through typed facades or `api.call`; user-only methods return a clear error unless `unsafe` is explicitly granted. | 4 weeks |
| **M3: deep extension** | Provider plugins (proxy + native streaming); declarative UI components; config/store/secrets; hot reload; crash policy; performance benchmarks. | A provider plugin streams a real model response; UI form round-trips; reload swaps generations without dropping a session. | 4 weeks |
| **M4: packaging + ecosystem** | Packaging registry/lockfile/signing; templates; cross-platform CI; migration guide; performance pass. | Install/update/remove works on macOS and Linux; the Python conformance suite passes; a packaged plugin installs from a clean state. | 3 weeks |

Total: roughly 16 engineer-weeks for the full platform. A useful Python-only
MVP through M2 is about 9 weeks.

### First PR sequence

1. `internal/pluginapi`: descriptor types, registry, validation, coverage test.
2. `internal/plugin/protocol`: v2 envelopes, host request/reply, v1 fallback.
3. `internal/plugin/host`: host-call broker, grants, audit, event pump.
4. `sdk/python`: runtime loop, `Plugin`, `Context`, `api.call`, `FakeHost`.
5. `internal/app`: register plugin tools/commands; call `tool.before/after`,
   `session.before_prompt`, and provider hooks.
6. `sdk/python`: generated facades and the `guardrails` example.
7. `docs/plugins.md`, `docs/plugin-api.md`, and the generated API JSON.

## 15. Testing

- **Unit:** descriptor validation, scope enforcement, envelope codec, provider
  batches, v1 fallback, audit redaction.
- **Coverage:** AST scan of `Service.Handle` cases and `hostschema.methods`;
  fail if a method lacks a descriptor or exposure class.
- **Conformance:** the Python SDK plugin exercises handshake, calls, events,
  streams, cancellation, malformed frames, timeout, crash, and restart; a v1
  `exec` plugin checks backward compatibility.
- **Integration:** real session with a plugin tool, slash command, prompt hook,
  tool hook, provider plugin, and UI form.
- **Security:** scope escalation, forged session ID, raw secret request,
  approval endpoint, sandbox escape attempts, recursion.
- **Golden:** `docs/plugin-api.json` diff is reviewed like a public API change.
- **Cross-platform:** macOS, Linux; process/sandbox differences.
- **Load:** 1k tool calls, 10k events, slow consumer, plugin memory cap.

## 16. Migration and compatibility

- Keep v1 plugins working indefinitely; v2 is negotiated.
- Keep current hook names and behavior; add new events alongside them.
- Keep `plugin.call` as an alias for `api.call` for existing integrations.
- Descriptors remain valid; `runtime: "exec"` is the default.
- Additive API changes are minor versions; removals require deprecation for at
  least one release and a schema diff.
- TypeScript extension compatibility is out of scope. It needs a separate JS
  host and should be planned explicitly, not implied by this platform.

## 17. Risks and open decisions

| Risk / decision | Default |
|---|---|
| Plugin can read all files in the current sandbox | Fix the sandbox allowlist before calling it "sandboxed": runtime, plugin dir, project CWD, state dir only. |
| Full-access plugins can do anything as the user | Accept and warn; the API boundary protects user approvals and secrets, not the OS. |
| Process-per-plugin memory cost | Lazy start, idle shutdown, measure before adding pooling. |
| Provider streaming complexity | Ship proxy provider first; native streaming in M3. |
| Custom UI rendering | Declarative components only; defer client-side renderers. |
| Registry vs git/local install | Local + git in M1; registry in M4. |
| Plugin API stability | Stable methods get SemVer; experimental methods are marked and may change. |
| Existing TypeScript extensions | Separate compatibility project; do not block Python. |

## Appendix A: original gaps (closed)

The ten gaps identified at the start of the implementation are now covered:

1. Plugin tools register into the session tool registry with `SourcePlugin`
   and participate in the existing allow/deny policy.
2. Plugin commands are surfaced through `commands.list` and invoked through
   `commands.invoke`; the TUI discovers them through the daemon.
3. `tool.before/after`, `session.before_prompt`, provider, and compaction
   hooks are called by the host pipeline.
4. Protocol v2 provides plugin-to-host calls, events, streaming,
   cancellation, artifacts, and v1 fallback.
5. Host params/results are validated through generated schemas before dispatch
   or delivery; coverage tests keep the registry aligned with the handler
   switches.
6. `api.describe`, `ctx.api.call`, and generated Python facades make the full
   surface reachable.
7. `sdk/python` provides the runtime, generated facades/models, test harness,
   and the guardrails example.
8. Install, trust, grants, enable/disable, restart policy, audit, and
   crash/restart behavior are implemented.
9. Native and proxy providers plus bounded declarative UI are implemented.
10. Coverage tests fail when a daemon or host method lacks a descriptor.

Remaining work is ecosystem and operational hardening, not the original gap
list: hosted registry/signing services, project-local installs, a wheel cache,
memory caps, and cross-platform CI/performance coverage. Live plugin hot-swap is
done: a reload publishes the new generation immediately and retires the old one
behind the sessions still using it.

## Appendix B: example descriptor

```json
{
  "id": "guardrails",
  "runtime": "python",
  "entrypoint": "guardrails.plugin:plugin",
  "permissions": ["sessions:read", "tools:invoke", "ui:prompt"],
  "grants": ["sessions:read", "tools:invoke", "ui:prompt"],
  "timeout_ms": 30000,
  "shutdown_ms": 2000,
  "sandbox": {"filesystem": true}
}
```

`runtime: "python"` is a convenience over `command: "uv", args: ["run",
"--script", "plugin.py"]`; the strict descriptor remains the low-level form.
