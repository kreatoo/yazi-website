# Plugin API reference

The plugin API is described by one generated registry:
[`docs/plugin-api.json`](plugin-api.json). The same registry is returned at
runtime by `api.describe()` and is checked by coverage tests, so a plugin can
discover the host surface without matching a documentation release.

The generator currently sees **277 daemon RPC descriptors**, **106 kernel host
methods**, and **39 custom methods**. Eleven daemon/host names collide; the host
descriptor wins, so the checked-in registry contains **411 unique methods**
(`TestGeneratedAPIDocumentMatchesRegistry` keeps this table honest):

| Plane | Registered | Shared with another plane | In the registry |
|---|---:|---:|---:|
| `daemon` | 277 | 11 | 266 |
| `host` | 106 | 0 | 106 |
| `custom` | 39 | 0 | 39 |
| **Total** | **422** | **11** | **411** |

The counts are generated from the current source tree (`python3
scripts/generate-plugin-api.py` prints them). Regenerate and compare the JSON
whenever the API changes; do not edit it by hand.

## Descriptor shape

Each method has:

| Field | Meaning |
|---|---|
| `name` | Stable method ID |
| `transport` | `daemon`, `host`, or `custom` |
| `exposure` | `plugin-safe`, `user-only`, `admin`, `client-only`, `client-capability`, or `internal` |
| `scope` | Required plugin grant, when the method has one |
| `params` | JSON Schema for the request object |
| `result` | JSON Schema for the result value |
| `summary` | Short generated or authored summary |
| `stability` | `stable`, `experimental`, or `deprecated` |
| `timeout_ms` | Host-enforced upper bound |
| `audit` | Whether params/results are logged and which keys are redacted |

The JSON Schema is authoritative for validation. Some results are deliberately
open (`additionalProperties: true` or any-JSON) and therefore appear as `Any` in
the Python facades; use `ctx.api.call` when a typed wrapper is too narrow.

## Planes and exposure

- **Daemon methods** map a daemon RPC onto the plugin host. The host still
  applies the daemon's own validation and scope rules.
- **Host methods** cover the kernel control plane: sessions, agents, tools,
  MCP, specs, tasks, goals, schedules, sandbox state, and observability.
- **Custom methods** are implemented by the plugin host itself: `api.describe`,
  `tools.*`, `commands.*`, `ui.*`, `store.*`, `events.subscribe`,
  `artifacts.*`, `config.*`, `secrets.*`, `unsafe.*`, and provider streaming.

Exposure is enforced before dispatch:

| Exposure | Who can call it |
|---|---|
| `plugin-safe` | Any plugin holding the descriptor's scope (or no scope) |
| `admin` | A plugin with the `admin` grant (or `unsafe`) |
| `user-only` | Only an explicit `unsafe` full-access plugin; normal plugins ask the user via UI |
| `client-only` | Transport plumbing — a cursor, a snapshot chunk, a dialog answer. Never plugins, even under `unsafe` |
| `client-capability` | A client-shaped verb with a legitimate plugin purpose. Requires `unsafe` |
| `internal` | Host-internal methods, never plugins |

`unsafe` bypasses individual plugin-safe and admin scopes, but it does not make
`client-only` or `internal` methods callable. It also does not expose raw
credentials.

Some families are deliberately above `plugin-safe` because their *effect* is
host or user authority, not session authority:

- **`mcp.disable` is `admin`.** Disabling a read-only (deployment-managed)
  server for one session and its subagents is a runtime decision a plugin the
  session is bound to may record; a user-configured connection is refused for a
  plugin caller (see below).
- **`mcp.add`, `mcp.update`, `mcp.remove`, `mcp.set_global_server` and
  `mcp.flush_settings` are `client-only`.** A client is the user, and these
  verbs write daemon-wide MCP settings: registering, rewriting or deleting a
  user-configured connection, saving a global server, flushing the settings
  file. All of them persist a change that applies to every session, so the
  daemon refuses every plugin caller for them (`service_handle.go`,
  `mcp_account_metadata.go`), whatever its grant reads — the surface used to
  advertise them as reachable under `admin` while dispatch refused, which told
  a plugin holding the admin grant a lie. `client-only` says the same thing the
  refusal does: never plugins, not even under `unsafe`; clients and the user
  keep the full surface. Driving an *already-registered* connection
  (`mcp.connect`, `mcp.reconnect`, `mcp.disconnect`, `mcp.verify`,
  `mcp.call_tool`, `mcp.close`, `mcp.reload`) stays `plugin-safe`. Independently
  of the surface, the daemon refuses a stdio connection from any caller that is
  not the user, so a surface regression cannot re-open it.
- **A plugin cannot change daemon-wide MCP settings, whatever its grant.**
  Registering, rewriting or deleting a user-configured connection
  (`mcp.add`, `mcp.update`, `mcp.remove`), saving a global server
  (`mcp.set_global_server`), flushing the settings file (`mcp.flush_settings`),
  and `/mcp enable|disable|remove` on a user-configured connection all persist a
  change that applies to every session, so the daemon refuses a plugin caller
  for all of them, and the exposure above now matches the refusal. A stdio
  registration was already refused (host code execution); the same refusal
  covers the non-executable writes too. Driving an existing connection
  (`mcp.connect`, `mcp.reload`, `mcp.call_tool`, …) stays open, and disabling a
  read-only (deployment-managed) server for one session and its subagents stays
  open for a plugin the session is bound to. `mcp.list` and `mcp.get` both return a summary —
  name and transport only, never the stored bearer token, environment values,
  args or endpoint (`mcpcontrol.Summary`) — so a `sessions:read` grant cannot
  read another server's credentials. No method returns the stored record — not
  even to a client — so `/mcp get <id>` (and `yazi mcp get`) show the same
  summary a plugin sees.
- **`refine.apply` and `refine.rollback` are `user-only`.** `refine.apply`
  renders its entry into *every* session's system prompt (cross-session prompt
  injection) and `refine.rollback` deletes or creates entries in any scope from a
  caller-supplied change set. `refine.review` stays `plugin-safe` (it only
  reads); `refine.undo` is `user-only` too, because it replays a recorded change
  through the same rollback path. Independently of the surface, a plugin caller
  may apply only local-scope edits, and a rollback must match a change set this
  daemon actually recorded. The answer is `{"changes": [...], "records": [...]}`:
  the change set is what `refine.rollback` replays, and the records are the
  refinement ids this apply wrote, which is what `/refine undo <id>` names.
- **`sandbox.global_settings` and `sandbox.requests.resolve` are `user-only`.**
  The first rewrites `config.json`'s sandbox backend, socket and image for the
  whole daemon — a plugin holding `sessions:read` could switch the sandbox off
  for every session. The second answers a permission prompt, which is the user's
  decision and never a plugin's.
- **`harness.put`, `harness.delete` and `harness.record_refinement` are
  `user-only`.** They write the harness entries that render into every session's
  system prompt, so a plugin holding `sessions:write` could plant or erase
  global memory. `harness.get`, `harness.list` and `harness.digest` stay
  `plugin-safe` and answer with the current state. The text in a session's
  system prompt can be older: it is frozen, and the model hears of a change by
  a notice ([refinement.md](refinement.md#how-the-agent-learns-about-a-change)).
  `harness.put` requires `name` (an entry with no name is not addressable in the
  digest) and accepts `description`; `harness.list` accepts `kind` and `scope`
  filters; `harness.delete` requires `revision`, because deleting without one
  used to answer a misleading "revision conflict" rather than naming the missing
  field. A `local` entry belongs to the calling session: the host takes the
  session from the request context, never from `params`, so a caller cannot
  write into another conversation's local scope.

  The gate is on the *plugin*, not on the effect. The agent that owns a session
  writes and deletes `global` entries through the same methods with its own
  authority — cross-session memory is a deliberate agent feature, and a `global`
  entry reaches every session's system prompt. That is why the plugin surface is
  the narrow one: a plugin must not gain, through a `sessions:write` grant, the
  ability to plant an instruction in every other conversation's prompt. If you
  are deciding whether agent global writes should also need an approval, that is
  an open product question, not something this document settles.

- **`session.delete` is `user-only`.** Deleting a conversation destroys the
  transcript the user is reading and every subagent below it. A plugin holds
  `sessions:write` for the work it was asked to do; erasing a session is the
  user's decision, and a plugin that wants one gone asks the user through a UI
  prompt. `session.stop`, `session.cancel`, `session.rename` and the branch and
  fork verbs stay `plugin-safe` with `sessions:write`.
- **`session.subagent.abort` and `session.subagent.verify` are `client-only`.** They
  are the web's stop control and its check that a child is the parent's subagent.
  A plugin cannot stop or steer a subagent, as it cannot stop a connection attempt.
- **`agents.view.detail` is `client-only`.** It reads one subagent's first prompt,
  latest tool calls and output rate for the web's subagent panel, named through its
  parent like the two above. `agents.view.list` carries none of those fields: the
  roster lists every session and does not read message payloads.
- **`endpoint.default.set` is `user-only`.** It changes which machine new sessions
  run on, which is the user's decision about their own machines. It has no scope;
  the web bridge reaches it because the paired browser is the user.
- **`endpoint.cancel` is `user-only`.** It stops a connect or activation the user
  started - an ssh, a runtime upload, a daemon start - so a plugin holding
  `sessions:write` must not be able to end it; a plugin that wants a connection
  attempt stopped asks the user. The two reads beside it are `client-capability`
  with `sessions:read`: `endpoints.workspaces` is the endpoint tree a rail draws,
  and `endpoint.status` is the latest connect status per endpoint. The web bridge
  reaches `endpoint.cancel` because the paired browser is the user, the same
  reason it reaches `session.delete`.
- **Curios are `internal`, and their user methods refuse a plugin outright.**
  A curio publishes a live HTTP endpoint on a public port, and a link to it
  carries a bearer token. `curios.ports`, `curios.create`, `curios.expose`,
  `curios.check`, `curios.list` and `curios.close` are therefore `internal` in
  the generated registry: no plugin reaches them at any grant level, `unsafe`
  included. The three daemon methods a user calls -
  `curios.session_list`, `curios.session_url` and `curios.session_close` - are
  `user-only` in the table *and* refuse a plugin caller in the handler
  (`refusePluginCurioCaller`, `internal/app/curio_host.go`), because `user-only`
  alone is satisfied by the `unsafe` grant, and Curios are not reachable from a
  plugin, so a plugin gets no curio access whatsoever. The web bridge reaches all three because the paired browser
  is the user. `TestUnsafeCannotReachCurios` (`internal/app/exposure_test.go`)
  drives both doors with `unsafe` held.
- **`daemon.timings` and `daemon.profile` are `user-only`.** They report the
  daemon's own internals: the startup phase table with its offsets and
  durations, and a runtime profile collected inside the process. A profile also
  stops the daemon for up to five minutes while it runs, which is not something
  a plugin's scope should be able to do. Both are answered over the daemon
  socket; there is no `/debug/pprof` HTTP endpoint, so `cmdline` and `env` are
  never served to a browser, and the web bridge has no entry for either.
- **`image.fetch` is `user-only`, and its parameters are never logged.** It
  makes the daemon download an address a reply chose, and in ask mode it can
  add a site to the user's allowed image sites, so a plugin must not drive it;
  the audit entry carries no parameters because an image address can carry a
  signed token (`SENSITIVE_EXACT` in `scripts/generate-plugin-api.py`,
  `TestImageFetchIsUserOnlyAndUnlogged` in `internal/app/image_fetch_test.go`).
  The web bridge reaches it through one explicit entry
  (`internal/remoteui/api_imagefetch.go`). See
  [Pictures in replies](reply-pictures.md).
- **The rest of the user's own authority is `user-only` too**: `auth.*` (every
  sign-in, sign-out and metadata read), `mcp.account.*` (the whole account
  control plane), `config.set`/`config.reload`, `session.share`, `spec.user`,
  and `unsafe.*`. `config.get` stays `plugin-safe` with `config:read` because it
  is redacted and read-only.
- **`admin` is the host's own configuration**: plugin install/enable/grant/
  revoke/remove, `runtime.reload`/`prepare_restart`/`cancel_restart`, `remote.*`,
  `acp.*`, `sandbox.permissions.*`, `mcp.global_settings`/`builtins`,
  `resources.toggle`, `traces.control` and
  `ui.preferences`. The registry is the list; these are the shapes a reader is
  most likely to assume are plugin-safe.

`command.execute` is `plugin-safe` because a client uses it to run a mutating
method idempotently through a receipt. It re-enters the daemon with the caller's
context, so for a plugin it is a proxy onto the daemon surface — and the host
applies the same exposure rule there that it applies to a direct host call
(`authorizeCommandExecute`, `internal/app/seams.go`): a plugin may name only a
`plugin-safe` method whose scope it holds (or any method its `admin`/`unsafe`
grant covers), never a `user-only`, `client-only`, `client-capability` or
`internal` one, and never a `host`-transport method at all — `command.execute`
cannot dispatch those, so allowing one would claim a command id and then fail
with `method_not_found`. A client is the user and is unrestricted.

The `client-only` / `client-capability` split is the one worth understanding. A
`client-only` method exists to be *one socket's voice*: `session.connection.flush`
flushes a cursor, `extension.ui.respond` answers a dialog that client was shown,
`attachment.chunk` reads a snapshot that client owns. A plugin calling one would
be impersonating a client, so the grant cannot buy it.

A `client-capability` method has a client-shaped *effect* but a purpose a plugin
legitimately has: `session.history` reads the transcript, `side.threads.ask`
opens a side conversation, `files.suggest` ranks project files. These require
`unsafe`, and each declares the scope its handler actually needs —
`sessions:write` for the ones that mutate, `sessions:read` for the ones that
only read. `commands.run` used to be listed here; it runs a slash command with
user authority and its handler refuses every plugin caller
(`runCommand`, `internal/app/command_run.go`), so it is `client-only`: an entry
a plugin was told it could call and then was refused on call is a bug.

## Host authority is the session's authority

A host method runs in the daemon, not in the plugin's process, and it runs with
the authority of the session it names — the same authority the agent that owns
that session has. Two consequences are worth stating, because both are easy to
assume the other way round:

- **A skill runs as the agent that invoked it.** `skills.invoke` builds a Python
  kernel with that session's host handler, working directory, sandbox state and
  tool registry, so a skill's host calls are the session's own calls: a skill
  invoked by a sandboxed session stays inside that session's sandbox, and one
  invoked by an unsandboxed session has the daemon user's file access. The
  kernel is per session (a daemon-wide one kept the first session's handler and
  crossed the sandbox boundary for every later session) and is closed when the
  session is torn down. A skill is not a sandbox of its own, and installing one
  is not a way to narrow what a session may do.
- **The plugin surface is narrower than the agent's.** A gate on a host method
  restricts the *plugin caller*; the agent still holds the effect through its own
  path. `harness.put` with `scope: "global"` is the clearest case: a plugin is
  refused, and the agent writes it deliberately.

## Calling methods

The generic escape hatch is always available:

```python
schema = await ctx.api.describe()
result = await ctx.api.call("session.get", {"id": "s-1"})
```

Generated facades are convenience wrappers over the same descriptors:

```python
session = await ctx.session.get(id="s-1")
models = await ctx.models.list()
await ctx.session.prompt(prompt="Continue")
```

Facades add `session_id` automatically when the method accepts it. If a method
is missing from a facade, or its schema is still open, call it through
`ctx.api.call`. `api.call` is not itself a registry method; it is the SDK
dispatch path that reuses the selected method's schema and scope.

### Sending a prompt exactly once

`session.prompt` takes an optional `request_id`. Pass one when you may retry
the call, for example after a timeout, and the prompt is queued at most once:

```python
import uuid

key = str(uuid.uuid4())
reply = await ctx.session.prompt(prompt="Summarize the diff", request_id=key)
# reply == {"accepted": True, "admission_id": "..."}
# If the reply was lost, retrying with the same key returns the same
# admission_id and queues nothing new.
reply = await ctx.session.prompt(prompt="Summarize the diff", request_id=key)
```

The rules:

- The key is scoped to the caller and the session. A plugin's keys live under
  its own identity, so they can never collide with a key the TUI or the web
  chat used. A plugin may not pass `client_id`; that field is set by the client
  transport and a plugin that sends one is refused.
- Reusing a key with a different prompt, mode or images is an error, and
  nothing is queued.
- A keyed prompt is never merged with a neighbouring queued prompt, so one key
  is always one queued message.
- The answer records that the prompt was accepted, not what happened to it
  later: a retry after the prompt already ran still returns the same
  `admission_id`.
- Keys are remembered for seven days (`DefaultReceiptRetention` in
  `internal/store/maintenance.go`). Older receipts are deleted when new prompts
  are admitted and by `yazi db prune`, whose report counts them as "prompt
  receipts". A retry after a key's receipt is gone queues the prompt again.
- `request_id` is at most 256 bytes. Use a UUID.

Without `request_id` the call behaves as it always has and the reply is
`{"accepted": true}`. The store side is `AdmitQueuedPrompt` in
`internal/store/prompt_admissions.go`, and the replay and conflict cases are
tested in `internal/store/prompt_admissions_test.go` and
`internal/app/prompt_admission_test.go`.

## Scopes

The manifest may request these recognized scopes:

```text
sessions:read          sessions:write
tools:read             tools:invoke            tools:register
tools:replace          tools:remove
commands:register      commands:invoke         commands:remove
agents:read            agents:control
events:subscribe       events:publish
store:read             store:write
ui:prompt              ui:render
mcp:use                mcp:admin
sandbox:read           sandbox:request
config:read            config:write
secrets:use            providers:invoke
seams:implement        methods:register
artifacts:read         artifacts:write
process:exec           fs:read                 fs:write
network                admin                   unsafe
```

Scopes are declarations, not implicit capabilities: the user grants them at
install time, and a method is callable only when its descriptor's scope is
granted. The registry's `scope` field is the authoritative mapping; a recognized
scope may not be used by every method.

Each scope is on one side of the API, and a manifest usually needs both:

- **Owner-side** scopes gate what a plugin *provides*: `tools:register`,
  `tools:replace`, `tools:remove`, `commands:register`, `commands:remove`,
  `methods:register`, `seams:implement`, `providers:invoke`, `events:publish`.
  A plugin that owns a slash command needs `commands:register`; `commands:invoke`
  is the caller-side scope for running commands and is still accepted for
  commands installed before the split.
- **Caller-side** scopes gate what a plugin *does* through the host API: every
  `sessions:*`, `tools:invoke`, `events:subscribe`, `store:*`, `ui:*`,
  `secrets:use`, `artifacts:*`, and the OS-level grants.

The rules that follow from that, all enforced centrally:

- Any request carrying a non-empty `session_id` needs `sessions:read`;
  `tools.invoke`, `tools.register`, `tools.replace`, `tools.remove`,
  `commands.register`, and `commands.remove` also need `sessions:write`. An
  unknown session is an error.
- Every `session.*` call about one session is refused when it names none, or one
  that does not exist.
- In the Python SDK the session argument is always `session_id`
  (`await ctx.session.stop()` stops the calling session,
  `await ctx.session.stop(session_id=other)` another). A call you build yourself
  uses the name in the method's generated parameters: `id` for `session.stop`,
  `suspend`, `delete`, `cancel`, `resume`, `info`, `status`, `export`, `share`,
  `goal.pause`, `goal.resume` and `tree.all`, `labels`, `projection`. The scope
  rule for a named session applies under either name. The scopes do not tell the
  plugin's own session from another: with `sessions:write` it may stop or
  suspend any, and `delete` needs the `unsafe` grant.
- Several other calls declared parameters the daemon did not read, so their SDK
  methods could not work. They now are: `ctx.session.export(scope=...)`,
  `ctx.session.import_(document)`,
  `ctx.agents.send(message, to)` (sent from the calling session unless
  `from_` says otherwise), `ctx.jobs.cancel(id)`, `pause(id)`, `resume(id)`,
  `ctx.plugins.install(source, trust=True)` and `ctx.plugins.status(id)`,
  `enable(id)`, `disable(id)`, `remove(id)`, `revoke(id)`, `grant(id)`.
- A hook is registered only with `sessions:read`, and a hook on a boundary that
  can block or modify also needs `sessions:write`. A dropped hook is logged.
- `events.subscribe` needs `events:subscribe` and `sessions:read`; emitting an
  event needs `events:publish`, and a refused emit is dropped and logged.
- A **session binding** is provenance, not a declaration: a plugin may act for
  a session only after the daemon dispatched session-scoped work to it for that
  session (a tool call, a hook, a plugin command, a seam or the provider
  serving it). `events.subscribe` with a `session_id` filters delivery and
  `tools.register` registers a tool; neither binds the plugin, and receiving an
  event does not either. The binding gates the runtime MCP override behind
  `mcp.disable`, `notify.send`, and `agent.build_tests`.
- Unsolicited `ui` envelopes need `ui:render`.
- Manifest tools need `tools:register`; manifest commands need
  `commands:register` to be listed and to be invocable.
- A plugin provider needs `providers:invoke` everywhere it is exposed.
- A plugin that calls another plugin's contributed method through `plugin.call`
  must name a method the target actually contributes, and must hold that
  method's `Scope` (`sessions:read`, or `sessions:write` when it is mutating).
  A client is exempt: it is the user.
- A nested `tools.invoke` chain is bounded: the host refuses past eight
  in-flight plugin tool calls for one session, so two plugins whose hooks invoke
  each other's tools terminate instead of recursing.
- Disabling a plugin revokes every grant it holds until a client or the host
  re-enables it. A disabled plugin holds no scope at all, `unsafe` included.
- A **protocol 1** plugin fails closed on all of the rules above. `HasScope`
  keeps its legacy behaviour for a host method's *own* scope, so an old plugin's
  existing calls keep working, but hook registration, unsolicited `ui`, emits,
  the session rule, the caller-side method-scope check, and the owner predicates
  all require protocol 2. Move the manifest to `protocol = 2` to use them.

`admin` and `unsafe` are special high-authority grants. `unsafe` satisfies any
scope check and unlocks user-only and client-capability methods, but it never
makes `client-only` or `internal` methods callable and never returns raw
credentials.

Some recognized scopes are **reserved**: the manifest validator accepts them, so
existing manifests keep loading, but no check reads them. `tools:read`,
`agents:read`, `agents:control`, `mcp:use`, `mcp:admin`, `sandbox:read`,
`sandbox:request`, `config:write`, `process:exec`, `fs:read`, and `fs:write` are
reserved, and so is `network`. Filesystem and process access are enforced by the
OS sandbox, not by a method check, and `network` is likewise the sandbox's. Do
not request a reserved scope expecting an effect, and do not assume a plugin
without one is harmless.

The scopes the registry actually assigns are a short list: `sessions:read`,
`sessions:write`, `tools:invoke`, `tools:register`, `tools:replace`,
`tools:remove`, `commands:register`, `commands:remove`, `events:subscribe`,
`store:read`, `store:write`, `ui:prompt`, `ui:render`, `artifacts:read`,
`artifacts:write`, `secrets:use` and `config:read`, plus the `admin`/`unsafe`
grants. Everything else in the list above is a declaration the validator
accepts and no descriptor requires. The owner-side scopes are the exception that
proves the rule: `providers:invoke`, `seams:implement`, `methods:register` and
`events:publish` are enforced by the pipeline that owns them (the provider
registry, the seam table, the method table, the emit path), not by a
descriptor's `scope` field, which is why no method lists them.

## Validation, timeouts, and audit

The host validates:

- required fields, primitive types, arrays/items, `maxLength`, additional
  properties, trailing JSON, and nesting depth for host params;
- the same shape rules for host results before they reach the plugin;
- plugin tool/hook/command payloads through their existing decoders (no separate
  result schema is enforced yet).

Each descriptor carries a timeout; the host cap wins over a plugin or manifest
request. Calls are cancellable. Audit entries record lifecycle and host calls,
with credential-shaped parameter names redacted. Audit failure does not make
the operation fail.

## Header methods: `session.meta` and `agents.view.totals`

A client header needs a session's name, cwd, model and sub-agent counts, and the
daemon-wide totals, not a transcript or the full roster. `session.get` ships every
entry on the branch (62 MB for 12,000 entries) and `agents.view.list` derives a
preview per session. `session.meta` (`{id}`) returns `SessionMeta`: name, cwd, state,
provider, model, message count, execution endpoint (`""` is local) and the session's
nested sub-agents by running/idle/inactive, with no entries. `agents.view.totals`
returns `AgentsViewTotals`: sessions by state, distinct and active endpoints, running
processes, attached clients and total cost in micros. Both classify through the same
`rosterLive.status` as `agents.view.list`, are plugin-safe reads, and are proven equal to
the heavy methods by `internal/app/session_meta_test.go`.

## Stability and generation

- Additive methods remain minor-version changes.
- Removals require deprecation first.
- `experimental` methods may change; `deprecated` methods remain callable until
  removal.
- The generated JSON is a golden file: review diffs like a public API change.

Regenerate the registry, Go tables, Python facades, and result models from the
repository root:

```bash
python3 scripts/generate-plugin-api.py
```

This writes:

```text
docs/plugin-api.json
internal/pluginapi/surface.go
sdk/python/src/yazi_plugin/facades.py
sdk/python/src/yazi_plugin/models.py
```

The coverage tests fail when a daemon or host method is missing a descriptor.
There is no `yazi plugin schema` command; use the checked-in JSON, the generator,
or `ctx.api.describe()` at runtime.

## Exploring the registry

```bash
# Count methods by transport and exposure
python3 - <<'PY'
import collections, json
methods = json.load(open("docs/plugin-api.json"))["methods"]
print(collections.Counter(m["transport"] for m in methods))
print(collections.Counter(m["exposure"] for m in methods))
PY

# Show one descriptor, including JSON Schema
python3 - <<'PY'
import json
methods = json.load(open("docs/plugin-api.json"))["methods"]
print(json.dumps(next(m for m in methods if m["name"] == "session.get"), indent=2))
PY
```

See [plugins.md](plugins.md) for the authoring guide and
[plugin-python-sdk.md](plugin-python-sdk.md) for the SDK.
