# Plugin install, trust, and environments

Status: `yazi plugin` implements local and git install, manifest validation,
atomic install/remove, trust and permission grants, enable/disable, status, and
per-plugin Python virtual environments. The daemon exposes the same ledger
through the `plugins.*` RPCs, and the in-session `/plugins` panel drives them.
The running daemon still loads the enabled record set it started with; after a
change, restart it (or use the existing runtime reload) to apply the set.
See [`plugins.md`](plugins.md) for the authoring guide and
[`plugin-api.md`](plugin-api.md) for the generated method registry.

## Commands

```bash
yazi plugin list [--json]
yazi plugin status [id] [--json]

yazi plugin install <path|git-url> [--trust] [--yes] \
  [--grant <scope,...>] [--no-deps] [--no-venv] [--offline] [--force] [--json]

yazi plugin remove <id> [--json]
yazi plugin enable <id>
yazi plugin disable <id>
yazi plugin trust <id> [--grant <scope,...>] [--trust]
yazi plugin trust <id> --revoke
yazi plugin grant <id> <scope[,scope...]>
```

`install` accepts a directory, a manifest file, or a git URL. `git+URL#ref`,
HTTPS, `ssh://`, and `git@host:path` sources are cloned into a staging
directory; the resolved commit is recorded. A URL may point at a tag, branch,
or commit. Mutable refs are allowed because the record pins the resulting
commit; there is no automatic update.

`--trust` removes the OS sandbox and grants the full manifest request. Without
it the plugin runs sandboxed with only the scopes in `grants`. `unsafe` cannot
be granted without `--trust`.

`--yes` accepts prompts non-interactively and grants the full current request,
but does not change the trust level. An update prompts only when the manifest
asks for a scope it did not request before; the prompt shows both added and
dropped scopes.

## Install layout

```text
<config dir>/plugins/<id>/              # manifest, source, and generated launcher
<config dir>/plugins/<id>/.yazi-sdk/    # self-contained Python SDK for this plugin
<state dir>/plugin-venvs/<id>/          # private Python venv
```

`YAZI_PLUGIN_DIR` overrides the plugin root. `config.json` is resolved with the
usual `YAZI_CONFIG` / `XDG_CONFIG_HOME` precedence, and the venv uses the
effective state directory. A plugin ID must match
`^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$`, must not contain `..`, and is rejected if
it could name a path segment (`/`, `\`, whitespace). The destination is checked
with `filepath.Rel` before anything is written.

Install is a transaction:

1. Copy/clone into `plugins/.stage-*`; reject symlinks, special files, and
   oversized trees (5000 files / 64 MiB).
2. Parse the manifest without executing plugin code and validate the ID,
   runtime, entrypoint, permissions, dependencies, and import paths.
3. Write the Python launcher, copy the embedded SDK, and compute a content
   digest. The launcher, SDK, install marker, and cache directories are excluded
   from the digest so it describes plugin content.
4. Build the venv in `plugin-venvs/.stage-*` when the runtime is Python.
5. Move an existing plugin directory aside, publish the staged directory, swap
   the venv, and write the config ledger.
6. On any failure, restore the previous directory and venv. Remove uses the
   same move-aside/restore sequence.

An existing destination that is not in the install ledger is never overwritten
without `--force`.

## Manifest

Sources are read in this order:

1. `yazi-plugin.toml` (the small TOML subset: strings, integers, booleans,
   scalar arrays, and `[table]` headers)
2. `yazi-plugin.json` (same fields as `plugin.Manifest`)
3. `plugin.json` (the strict exec `plugin.Config` descriptor; no permission
   request)

```toml
id = "guardrails"
name = "Guardrails"
version = "0.1.0"
runtime = "python"             # python | exec
entrypoint = "guardrails.plugin:plugin"
protocol = 2
permissions = ["sessions:read", "tools:invoke", "ui:prompt"]
dependencies = ["httpx>=0.27"] # optional; pyproject [project] fallback
python_path = ["src"]          # optional; src/ is detected automatically

[python]
requires = ">=3.11"

[limits]
timeout_ms = 30000
shutdown_ms = 2000
```

Unknown manifest keys, unknown permissions, duplicate permissions, duplicate
JSON keys, unsafe entrypoints, and path-like IDs are errors. The runtime still
intersects manifest permissions with user grants; a manifest can never widen a
grant.

## Python environments

For `runtime = "python"` the installer first verifies that `<python>` is Python
3.11 or newer, then creates an isolated venv with `<python> -m venv`. Dependencies come from the manifest's `dependencies` or, if
absent, `[project] dependencies` in a neighboring `pyproject.toml`. Pip runs as
`<venv>/bin/python -m pip install --disable-pip-version-check --no-input ...`.
The venv path and interpreter are stored in
the install record; the launcher imports the entrypoint module directly, so the
plugin package does not need to be installed into the venv.

The installer also copies the matching `yazi_plugin` SDK into
`<plugin>/.yazi-sdk/` and adds that directory to the plugin's import path. An
installed plugin is therefore self-contained and does not depend on an editable
SDK checkout or a host `PYTHONPATH`.

Because the SDK is bundled, a requirement on it is dropped before pip runs: a
`yazi-plugin>=0.1` entry in `dependencies` or `[project] dependencies` is
accepted and ignored (the import name `yazi_plugin` matches too). Nothing
publishes that distribution, so honouring it would make every plugin that
declares the SDK for typing fail to install.

`--no-deps` creates the venv but skips pip. `--no-venv` uses the configured host
interpreter and records no venv path. `--offline` refuses dependency installs
because a cold venv cannot fetch packages; it does not silently install a
partial environment.

Dependency installation is implemented as a bounded, explicit hook. It is the
only install step that executes third-party code and needs network access. There
is no local wheel cache yet, so `--offline` refuses to fetch dependencies rather
than silently creating a partial environment.

```bash
# Local Python plugin without network access
yazi plugin install ./my-plugin --trust --no-deps
# Use the host interpreter instead of a venv
yazi plugin install ./my-plugin --trust --no-venv
```

## Config shape

`config.json` gains one additive key; existing files without it load unchanged:

```json
{
  "plugins": [],
  "plugin_installs": [
    {
      "id": "guardrails",
      "path": "/home/u/.config/yazi/plugins/guardrails",
      "runtime": "python",
      "entrypoint": "guardrails.plugin:plugin",
      "python_path": ["src"],
      "venv_path": "/home/u/.local/state/yazi/plugin-venvs/guardrails",
      "python": "python3.11",
      "permissions": ["sessions:read", "tools:invoke"],
      "grants": ["sessions:read", "tools:invoke"],
      "trusted": true,
      "enabled": true,
      "digest": "..."
    }
  ]
}
```

`config.Load` merges enabled records into `plugins` as `plugin.Config` values.
An explicit entry in `plugins` with the same ID wins, so a hand-written
override remains possible. Disabled records are not loaded. Per-record path,
ID, runtime, and permission validation runs with the rest of `Config.Validate`.

Writes are read-modify-write over a generic JSON document, under the existing
config file mutex, with a temp-file + fsync + rename. Unknown keys in
`config.json` and unrelated blocks are preserved. `config.Load` still rejects
unknown top-level keys by design; the ledger does not change that contract.

## Daemon RPCs

The daemon manages the same ledger and directories as the CLI. Every call
builds an `install.Installer` with `config.PluginRoot()`,
`config.PluginVenvRoot(StateDir)`, and `config.PluginStore`; there is no second
copy of the install, grant, or rollback rules.

| Method | Request | Result |
| --- | --- | --- |
| `plugins.installed.list` | none | `[]install.Status` (paths and venv checked, digests not hashed) |
| `plugins.status` | `{id, verify?}` | `install.Status`; `verify` hashes the installed tree |
| `plugins.install` | `{source, grants?, trust?, yes?, force?, no_deps?, no_venv?, offline?}` | `PluginMutation` |
| `plugins.remove` | `{id, confirm}` | `PluginMutation` |
| `plugins.enable` / `plugins.disable` | `{id}` | `PluginMutation` |
| `plugins.grant` | `{id, scopes?, trust?, confirm}` | `PluginMutation` |
| `plugins.revoke` | `{id, confirm}` | `PluginMutation` |

Consent and validation are part of the wire contract:

- `plugins.install` without `trust=true` or `yes=true` fails with
  `consent_required` before the source is staged. `trust=true` installs without
  the OS sandbox; `yes=true` accepts the requested non-unsafe grants.
- `plugins.remove`, `plugins.revoke`, and `plugins.grant` require
  `confirm=true`, and fail with `confirmation_required` otherwise. A grant
  needs at least one scope or `trust=true`; with `trust=true` and no scopes it
  grants the full manifest request, like `yazi plugin trust <id>`.
- IDs are checked with `install.ValidID` (the installer's own rule), so
  traversal-looking IDs fail as `bad_request` / `install.ErrUnsafeID` instead of
  becoming an empty record lookup. Source paths, manifest IDs, scopes, and
  symlinked trees are validated by the installer on the usual path.
- `unsafe` is never granted automatically: `yes=true` filters it out, and
  `grant` rejects it unless the call also sets `trust=true`.
- `PluginMutation.restart_required` tells the caller that the running daemon
  keeps its current plugin set until the next start or reload. Grants,
  enabled state, missing grants, and venv presence are all returned in the
  record/status so a caller can display the change.

The handlers live in `internal/app/plugin_install.go`; `Service.Handle`
registers the methods. This change adds no generated `pluginapi` descriptor:
the methods are daemon admin RPCs, not plugin-call surface. The generated
descriptor table must be extended only if they are later exposed to plugin
host calls.

## TUI `/plugins`

`/plugins` lists installed plugins with enabled/trusted state, runtime, venv
presence, missing files, and missing/stale grants. Enter opens an action menu:

- Install plugin… prompts for a local directory, manifest file, or git URL and
  then asks for the trust decision: install with the requested non-unsafe
  grants, install with no grants, or install trusted (no OS sandbox, includes
  `unsafe`). The choice is sent as `yes` or `trust`; the daemon refuses an
  install with neither.
- Enable/disable writes `enabled` to the ledger.
- Grant permissions… lists manifest scopes that are still missing; selecting
  one opens a confirmation, then calls `plugins.grant` with `confirm=true`.
  "Trust and grant every requested permission" is a separate, confirmed
  choice.
- Revoke every grant and Remove plugin both require a confirmation panel.
- Show status prints files, venv, digest, grants, and permission gaps.

Install runs as a bounded effect (`5m`, `install` copy/clone, venv, pip), so
the owner loop keeps painting and the result arrives as a notice/error. Other
mutations are bounded at `30s`; panel reads at `15s`. Grant, revoke, install,
and removal are never performed from `OnSelect` without the confirmation step.

## Current limits

- The install family is exposed as admin daemon RPCs and as the `/plugins`
  panel. Registry search, signing, verification, update, and template creation
  are local CLI operations.
- The daemon applies a changed plugin set on reload, and the reload no longer
  waits for busy sessions: the new generation is published immediately and the
  old one drains behind the calls still using it. `restart_required` remains
  true on the mutation result because the install RPC itself does not reload;
  the client must call `runtime.reload`.
- Project-local plugins (`.yazi/plugins`) are not implemented.
- There is no hosted registry, wheel cache, or per-plugin memory cap yet.

## Tests

```bash
go test ./internal/plugin/install ./internal/config ./internal/cli
go test ./cmd/yazi-runtime -run TestPlugin
go test ./internal/app -run TestPlugin
go test ./internal/tui2/app -run TestPlugins
```

The `internal/plugin/install` tests cover manifest validation, transactional
install/update/remove, venv creation, bundled SDK/digest stability, registry
signing, lockfiles, and rollback. The `internal/app` tests cover consent
refusal, unsafe IDs, install/remove rollback on a failed ledger write,
enable/disable, grant/revoke/trust, and status. The `internal/tui2/app` tests
cover list rendering and the panel routes for install, grant, revoke, remove,
and enable/disable.

## Registry, lockfile, signing, and updates

`yazi plugin` also implements a local, network-free ecosystem vertical. All
state stays beside the managed plugin root, so one `YAZI_PLUGIN_DIR` moves the
whole set:

```text
<plugin root>/registry.json   local signed index
<plugin root>/lock.json       pinned versions, commits, digests, signatures
<plugin root>/.rollback/<id>/ one bounded snapshot for update --rollback
<state dir>/plugin-signing.key  Ed25519 user key (created by --generate-key)
```

`registry.json` is bounded to 1 MiB and 256 entries. Every entry has `name`,
`version`, `source`, optional `digest` (`sha256:<64 hex>`), optional base64
`signature`, and `signer`. Unknown fields, duplicate names, unsafe sources, and
bad digests fail the whole file. A signature covers a deterministic canonical
form of `name`, `version`, `source`, and `digest`; description and permissions
are presentation/request metadata and are not signed. Ed25519 is the only
algorithm; a public-only key file can verify but cannot sign.

```json
{
  "schema": 1,
  "name": "local",
  "plugins": [
    {
      "name": "demo",
      "version": "1.0.0",
      "description": "Example plugin",
      "source": "git+https://example.test/demo.git#v1.0.0",
      "digest": "sha256:...",
      "signature": "...",
      "signer": "sha256:...",
      "permissions": ["sessions:read"]
    }
  ]
}
```

`lock.json` pins what is installed: version, source, resolved git commit,
content digest, registry signature/signer, path, and one `previous` pin. It is a
pin cache, not a second ledger: `config.json` remains authoritative for grants,
trust, enabled state, and the install record. The installer writes both inside
the same transaction and restores the old pin if the ledger write fails.

```bash
yazi plugin search [query] [--registry FILE] [--json]
yazi plugin sign [--registry FILE] [--entry NAME] [--key FILE] [--generate-key]
yazi plugin verify [id] [--registry FILE] [--key FILE] [--json]
yazi plugin update [id] [--all] [--check] [--locked] [--rollback] \
  [--registry FILE] [--key FILE] [--yes] [--trust] [--no-deps] [--no-venv] [--offline]
yazi plugin init NAME [--dir PARENT] [--force]
```

`update` resolves the plugin's registry entry (or its recorded source), verifies
the registry signature when `--key` is supplied, and enforces the entry digest
before publishing. `--check` reports a local source's new version/digest without
installing. `--locked` refuses to replace a tree that no longer matches its pin,
so local edits are never silently overwritten. Before replacing a plugin,
`update` snapshots its tree and install record; `update <id> --rollback`
content-checks the snapshot, restores the files and ledger record, and consumes
the snapshot.

`init` writes five small files (`yazi-plugin.toml`, `src/<module>/plugin.py`,
`src/<module>/__init__.py`, `tests/test_plugin.py`, `README.md`). It validates
the ID, refuses symlinked destinations, and without `--force` refuses a
non-empty destination. Processes, network access, and dependency installs are
never part of template generation.

## Daemon discovery

On every config load (startup and runtime reload), the daemon merges plugins in
this order:

1. explicit `plugins` entries in `config.json`;
2. enabled records from the `plugin_installs` ledger;
3. enabled install markers found by a bounded scan of the managed plugin root.

Later sources never overwrite an earlier ID. The scan reads
`<plugin dir>/.yazi-install.json` plus the static manifest, caps at 512
directories and 64 KiB per marker, ignores symlinks and unmarked directories,
and supplies no grants and no trust. It never starts a plugin, imports plugin
Python, or installs dependencies. A marker records identity, version, source,
resolved commit, digest, and enabled state; it is excluded from the content
digest so the digest describes plugin code rather than install metadata. A
disabled ledger record blocks discovery for that ID, so a stale marker cannot
resurrect a plugin the user turned off.

This makes a CLI or RPC install visible after a reload even if the ledger is
missing or stale. The daemon install RPC and the CLI share the same
`install.Installer`, including `lock.json`, so there is still one ledger and one
set of rollback rules.

## Daemon boundary

The daemon exposes the install ledger through eight admin methods:
`plugins.installed.list`, `plugins.status`, `plugins.install`,
`plugins.remove`, `plugins.enable`, `plugins.disable`, `plugins.grant`, and
`plugins.revoke`. They are present in the generated `pluginapi` registry with
`exposure: "admin"` and require the `admin` grant (or `unsafe`). The existing
plugin-call surface (`plugins.list`, `plugins.status`, `plugin.call`) is
separate and remains plugin-safe.

Registry search, signing, verification, update, and `init` are intentionally
local CLI commands. They have no daemon RPC and no `pluginapi` descriptor. If
they are later exposed on the wire, the generated registry must add matching
admin methods and scopes; until then the eight methods above are the complete
management surface.
