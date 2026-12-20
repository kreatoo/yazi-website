# Plugins

Yazi plugins are out-of-process extensions over a versioned JSON Lines protocol.
They can add tools and slash commands, observe or rewrite hooks, render
declarative UI, expose model providers, and call the host capability surface
through generated Python facades or `api.call`.

Python is the first-class authoring language. The wire protocol is
language-neutral, and existing `exec` plugins still work. This page is the
current user and author guide; the generated method registry is the normative
API reference.

- [Plugin API reference](plugin-api.md)
- [Install, trust, and environments](plugin-install.md)
- [Python SDK](plugin-python-sdk.md)
- [Design and protocol specification](plugin-platform-plan.md)
- [Guardrails example](../examples/plugins/guardrails)

## Quick start

```bash
# Create a minimal Python package with one tool and one test suite.
yazi plugin init hello --dir /tmp/plugins

cd /tmp/plugins/hello
python3.11 -m unittest discover -s tests -v

# Install, inspect, and enable it. The generated plugin requests no scopes.
yazi plugin install . --yes
yazi plugin status hello
yazi plugin enable hello
```

Restart the daemon or use the runtime reload path after changing the installed
set. The in-session `/plugins` panel exposes the same install, enable, grant,
revoke, and remove operations as the CLI and daemon RPCs.

A tree may also carry a picture and ask for the whole viewport:

```python
tree = {
    "kind": "card",
    "title": "Viewport",
    "fullscreen": True,          # root card only; the panel fills the terminal
    "children": [
        {"kind": "image", "image": {"data": base64_png, "rows": 0, "alt": "no picture"}}
    ],
    "actions": [{"id": "redraw", "label": "Redraw"}],
    "buttons": [{"label": "Redraw", "action": "redraw"}],
}
```

`image` is a leaf. `rows` reserves a cell height, or 0 to fill the rest of a
**fullscreen** panel (a centred card must give an explicit height, and the host
rejects `rows: 0` without `fullscreen`). The picture is scaled to fit and
letterboxed, and is drawn as truecolour half blocks so it works on any terminal
the TUI already runs on. Payloads are bounded (base64 PNG, 2 MiB decoded each,
two per tree, 4 M pixels after decoding) and counted apart from the 64 KiB text
budget. This is how a plugin can stream real pixels — a rendered viewport, a
plot, a diagram — without a graphics protocol.

### Managing plugins

Settings → Plugins in the web client (`/plugins`), or `/plugins` in the TUI, installs,
enables, grants and removes. The web client reloads after each change. `/reload` picks
up changes made anywhere else. If a session is working, the reload waits and runs when
it finishes. A plugin that fails to start shows its error in the list and does not
stop the others.

### Clients

The web client and the TUI render the same trees, including images, live frames,
pointer gestures and fullscreen. On the web a form's values reach the handler as `fields`, a drag fires one action
per 8 pixels, and an image's `rows` become about 18 pixels each.

`ui.notify` and `ui.status` with a session land in that session's transcript.
Without a session the web shows them as a short-lived notice.

### Your own pages

A plugin can ship HTML, CSS and JS and show it in the web client. Name the
directory in the manifest, then show a file from it with a `web` node:

```toml
web = "web"
```

```python
await ctx.host.call("ui.render", {"session_id": ctx.session_id, "tree": ui.card("Board", [
    ui.web("index.html", rows=24, data={"cards": cards}, fallback="Open this in the web UI."),
])})
```

```html
<script src="__yazi.js"></script>
<script>
  yazi.onData((data) => draw(data.cards));          // on load and with each live frame
  yazi.action("move", { card: 3, to: "done" });     // your @plugin.ui_action, resolves to its result
  yazi.close();
  yazi.theme;                                       // "light" or "dark"
</script>
```

The handler reads what the page sent as `ctx.fields`. The TUI prints `fallback`.

The page runs in a sandboxed frame with an opaque origin. It cannot read the web
client's storage, reach its socket, or call the daemon, and the only thing it can
do through the host is run actions of its own plugin. Its content security policy
also limits it to files of its own plugin, so bundle your scripts and fetch outside
data in the plugin process. Files in the web directory are readable by anyone
holding the page's URL, so keep secrets out of them.

### Your own components

The ten node kinds above are the ones the host implements. A tree may also use a
kind the host has never heard of, with its parameters in `props`:

```python
{"kind": "card", "title": "Board", "children": [
    {"kind": "sparkline", "title": "Load", "props": {"points": [1, 2, 3], "unit": "ms"}},
]}
```

The host validates the shape and passes it through; it has no opinion about a
kind it does not implement. What still applies is every bound that protects a
client:

| Bound | Value |
|---|---|
| node kind | a safe identifier (`[A-Za-z][A-Za-z0-9_-]*`, 64 bytes) |
| `props` | a JSON object, 8 KiB per node |
| distinct shipped kinds per tree | 16 |
| nodes / depth / text / tree bytes | 128 / 8 / 16 KiB / 64 KiB |

A client that knows the kind renders it. One that does not shows a bounded
fallback — the kind name, the title, the text, and the props as JSON — so the
panel stays readable and the author can see that this client does not draw the
component. The terminal always shows that fallback; the web client shows it in a
dashed box and can render the kind itself once a release ships a renderer for it.

The same rule applies to a form field's `kind`: an unknown one is accepted and
falls back to a text input.

### Streaming panels

`"live": true` on a root card turns a render into a frame of a running panel:

- A live frame **replaces the panel the same plugin already owns** instead of
  stacking a new modal, so twenty frames a second do not flood the stack.
- A live frame **never opens a panel by itself**. The first render is a normal
  one; if the player closes the panel, later frames are dropped silently.
- **A button press keeps a live panel open** (the next frame repaints it),
  where a one-shot dialog closes first as before.
- When a live panel is dismissed the host calls `ui.action` with the reserved
  id **`ui.closed`**, so a plugin can stop producing frames. Register a handler
  for it: the SDK rejects an action id the plugin never declared, and the host
  swallows that error, so an unregistered `ui.closed` is a silent no-op rather
  than a notification.

```python
@plugin.ui_action("ui.closed")
async def closed(ctx, action_id):
    stop_streaming()
    return {"ok": True}
```

### Pointer

A live panel can take the mouse by declaring a gesture map on the root card:

```json
"pointer": {
  "drag_left": "look.left",
  "drag_right": "look.right",
  "click": "fire",
  "wheel_up": "zoom.in",
  "wheel_down": "zoom.out"
}
```

Every id in the map must also appear in `actions`. Gestures inside the panel
arrive as ordinary actions, so a plugin needs no new host method:

- a horizontal drag emits one action per cell of travel, capped at eight per
  event, so a fast flick cannot queue a whole screen of turns; vertical motion
  is tracked only so a straight-down drag is not mistaken for a click;
- a click that never moved emits `click`, and clicking a footer button presses
  that button;
- a press anywhere on the panel starts the gesture, picture or not;
- the wheel emits `wheel_up` / `wheel_down`.

Without a map — or for a gesture outside the panel — the mouse keeps its old
behaviour: selecting and copying transcript text.

Installed Python plugins are self-contained: the installer writes a launcher,
copies the matching SDK into `<plugin>/.yazi-sdk/`, and provisions a private
venv unless `--no-venv` is used. Dependency installation is the only install
step that runs third-party code or needs the network; `--no-deps` and
`--offline` make that explicit.

## What a plugin can do

| Capability | Surface |
|---|---|
| Model tools | `@plugin.tool(...)`; registered per session and visible to the model |
| Slash commands | `@plugin.command(...)`; discovered through `commands.list` |
| Lifecycle and policy hooks | `@plugin.hook(...)`; `session.*`, `tool.*`, `provider.*`, `compaction.*` |
| Events | `@plugin.on_event(...)` plus `ctx.events.subscribe(...)` |
| Declarative UI | `ui.render` trees: card, stack, text, table, form, input, button, actions, image, web, and any kind you ship |
| Prompts | `ctx.ui.confirm/select/input/editor` |
| Durable state | `ctx.store` (plugin-namespaced, atomic) and `ctx.state` |
| Providers | Native streaming or a host-mediated proxy with opaque credentials |
| Host API | Typed facades generated for daemon, host, and custom methods |
| Artifacts | Bounded single-request or multi-chunk uploads |

Plugins do not import Yazi internals or open the daemon database. They are
clients of a capability bus, and the host validates methods, parameters,
scopes, cancellation, and audit policy.

## Manifest

The installer reads `yazi-plugin.toml`, then `yazi-plugin.json`, then a strict
exec `plugin.json`. A typical Python manifest:

```toml
id = "guardrails"
name = "Guardrails"
version = "0.1.0"
description = "Scan for secrets and gate destructive commands."
runtime = "python"
entrypoint = "guardrails.plugin:plugin"
protocol = 2

permissions = [
  "sessions:read",
  "tools:invoke",
  "ui:prompt",
  "ui:render",
  "store:read",
  "store:write",
]

[python]
requires = ">=3.11"

[limits]
timeout_ms = 30000
shutdown_ms = 2000
```

An `exec` manifest uses `command` and optional `args` instead of
`entrypoint`. Unknown keys, duplicate or unknown permissions, unsafe IDs, path
traversal, and invalid entrypoints fail before any plugin code runs. See
[plugin-install.md](plugin-install.md) for the full install and environment
contract.

## Permissions and trust

`permissions` is a request; `grants` is the user's decision. The runtime
enforces the intersection:

- **Sandboxed** (default): the plugin runs under the configured OS sandbox and
  can call only methods covered by granted scopes.
- **Trusted** (`--trust`): disables the OS sandbox and grants the full manifest
  request, including `unsafe` if requested.
- **Admin** (`admin`): permits admin-class methods such as global runtime
  changes.
- **Unsafe** (`unsafe`): explicit full access. It bypasses individual
  plugin-safe/admin scopes and unlocks user-only methods. It is never granted by
  `--yes`.

Credential-shaped values are redacted even for full-access plugins. Plugins
receive opaque secret handles rather than raw keys and can ask the user through
UI prompts; they cannot impersonate an approval.

## Python authoring

```python
from yazi_plugin import Plugin, ToolResult

plugin = Plugin(
    id="hello",
    permissions=["tools:invoke", "ui:prompt"],
)

@plugin.tool("hello", description="Say hello")
async def hello(ctx, args):
    await ctx.ui.notify("hello from a plugin")
    return ToolResult(content="hello")
```

Install the SDK for local development and tests:

```bash
python3.11 -m pip install -e sdk/python
```

The installed plugin does not depend on that editable install; it runs against
the SDK copied by the installer. See [plugin-python-sdk.md](plugin-python-sdk.md)
for hooks, providers, artifacts, testing, and the full facade list.

## Providers

A plugin can expose a model provider in either mode:

- **Native** providers implement `provider.open/next/cancel` and stream
  normalized events.
- **Proxy** providers declare a bounded upstream; the host makes the request
  with the user's stored credential, so the plugin never receives a key or
  authorization header.

The host addresses a provider as `plugin:<plugin-id>:<provider-name>` and
enforces the manifest's provider credential metadata, stream limits, and
`providers:invoke` grant. Provider descriptors are currently marked
`experimental` in the API registry.

## Registry and updates

The registry and signing path is local and network-free. An update may fetch a
registered git source or the source recorded at install time:

```bash
yazi plugin search [query] [--registry FILE]
yazi plugin sign [--registry FILE] [--entry NAME] [--generate-key]
yazi plugin verify [id] [--registry FILE] [--key FILE]
yazi plugin update [id|--all] [--check] [--locked] [--rollback]
yazi plugin init NAME [--dir PARENT]
```

`registry.json` is a bounded local index; `lock.json` pins versions, resolved
commits, digests, and signatures. Ed25519 keys live under the state directory by
default. Updates snapshot one previous tree for `--rollback`, and `--locked`
refuses to overwrite local edits. A hosted registry service is not part of this
repository yet.

## Debugging

```bash
yazi plugin list --json
yazi plugin status <id> --json
yazi plugin verify <id>
```

Inside a plugin, `ctx.log.info(...)` writes structured JSON to stderr and
`ctx.api.describe()` returns the live method registry. Tests can use
`yazi_plugin.testing.FakeHost` to invoke tools, run hooks, and assert host calls
without starting a daemon.

## Current limits

- The registry is local only; there is no hosted search or publishing service.
- Project-local `.yazi/plugins` installation is not implemented.
- Installed-set changes are applied by a reload, not a restart. The install
  RPCs report `restart_required` because they only write the ledger; call
  `runtime.reload` (or `/reload`) to publish the new set.
- A reload swaps the plugin generation without waiting for busy sessions. Each
  host-to-plugin call takes a lease on the generation that owns it, and the
  replaced generation is retired in the background once its leases drain
  (bounded at two minutes). Sessions keep working across a reload; they are
  never truncated by one.
- Settings, providers, MCP connections, and the knowledge index still wait for
  active work, because a running turn reads them without a lock. Only the
  plugin half of a reload is ungated.
- The registry/search/sign/update commands are CLI operations, not daemon RPCs.
- A local wheel cache for fully offline dependency installation is still future
  work; `--offline` refuses to fetch rather than silently installing a partial
  environment.
- Per-plugin memory caps are not enforced yet.

## Related documentation

- [Plugin install and trust](plugin-install.md)
- [Python SDK](plugin-python-sdk.md)
- [Generated API registry](plugin-api.md)
- [Design and protocol specification](plugin-platform-plan.md)
- [Current architecture](current-architecture.md)
