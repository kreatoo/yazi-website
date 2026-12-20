# MCP connections

Yazi talks to HTTP and stdio MCP servers. A connection is configured in the
daemon's `mcp-connections.json` and is available to every session, unless a
session declares its own connection with the same id when it is created. The
Python control plane can discover and call connections on demand
(`mcp.list_connections`, `mcp.list_tools`, `mcp.call_tool`), and the TUI's
`/mcp` and `/plugins` pages manage them. How a connection is exposed inside a
sandbox is covered in the [sandbox contract](sandbox.md#mcp-bindings).

## Servers from config.json

Servers listed under the `mcp` key of the daemon's `config.json` (home-manager
writes them from `programs.yazi-agent.mcps`) are the operator's own
configuration. They load as **read-only** connections: the daemon never writes
`config.json`, so Remove and edit are refused ("this MCP server comes from the
project or config.json and is read-only"), and `/mcp disable` turns one off for
your session instead. Unlike a project's own MCP file, they may start a local
program (a `stdio` server) and their `startupTimeout`/`callTimeout` apply. The
web's Settings > MCP marks them "From config.json" and offers no Remove.
`TestConfigSourcedStdioIsAllowed` (`internal/mcp/settings`) and
`web/tests/mcp_config_source.test.ts` hold this.

## Who may change daemon-wide MCP settings

These verbs write settings that apply to every session, so they are
**client-only** - the client is the user, and a plugin may not call them
whatever grant it holds:

| verb | effect |
|---|---|
| `mcp.add` | registers a connection |
| `mcp.update` | rewrites a connection, a token included |
| `mcp.remove` | deletes a connection |
| `mcp.set_global_server` | saves a global server |
| `mcp.flush_settings` | writes the settings file out |

The daemon refuses every plugin caller (`service_handle.go` for add, update and
remove; `mcp_account_metadata.go` for set_global_server and flush_settings), and
the generated plugin surface carries the same `client-only` exposure
(`CLIENT_EXACT` in `scripts/generate-plugin-api.py`, so `docs/plugin-api.md` and
`docs/plugin-api.json` are regenerated, never hand-edited).
`TestPluginCallerMayNotChangeDaemonWideMCPSettings`
(`internal/app/mcp_daemon_write_gate_test.go`) and
`TestAuthorityBearingMethodsAreNotPluginSafe`
(`internal/pluginapi/exposure_authority_test.go`) hold the refusal and the
surface together. Clients and the user keep the full surface.

Driving an already-registered connection stays plugin-safe: `mcp.connect`,
`mcp.reconnect`, `mcp.disconnect`, `mcp.verify`, `mcp.call_tool`, `mcp.close`
and `mcp.reload`. `mcp.disable` stays reachable to a plugin bound to the session
for a read-only, deployment-managed server - bound meaning the daemon
dispatched session-scoped work to it for that session, not that it named the
session in a subscription (`internal/app/plugin_session_bindings.go`); for a
user-configured connection the daemon refuses a plugin caller (`mcpDisable`,
`internal/app/mcp_runtime.go`).

## A server a session turned off cannot be restarted

A session can turn a server off for itself and its subagents without changing
the shared settings file (`mcp.disable`, or `/mcp disable` for a managed
server). That decision lives in the session's lineage. `mcp.connect`,
`mcp.reconnect` and `mcp.verify` restart the shared client of a global
connection, which would drop and restart a client that other sessions are still
using, so the daemon refuses them for a session whose lineage disabled the
connection:

```
forbidden: mcp: connection <id> is disabled for this session
```

The plugin host path already refused `mcp.reload` for the same reason
(`host_requests.go`); the daemon verbs above apply the predicate now too
(`service_handle.go`, `mcpRuntimeAllows` in `internal/app/mcp_runtime.go`). A
session that kept the server on and a session's own declaration of the same id
are unaffected. A request from a user client that names no session is
unaffected too, but a plugin must name one: `mcp.connect`, `mcp.reconnect`,
`mcp.disconnect` and `mcp.verify` from a plugin without `session_id` are refused
with `forbidden: mcp: <method> from a plugin must name the session_id of the
session it acts for`, so the disabled-connection check cannot be skipped by
leaving the session out. A plugin that called these verbs without a session must
pass the `session_id` of the session it works for.
`TestMCPRestartVerbsRefuseADisabledLineage`
(`internal/app/mcp_runtime_disabled_restart_test.go`) covers all four verbs,
the session-less call and the unaffected session.
