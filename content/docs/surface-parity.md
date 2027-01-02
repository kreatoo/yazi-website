# Surface parity

The TUI (`internal/tui2`) and the web chat (`web/`) are two faces of the same
daemon: a user-visible preference or slash command lands in both, behaving the
same way. [`internal/surfaces`](../internal/surfaces/surfaces.go) is the one
table that records, for every interactive preference and every built-in
command, which surface must offer it. The parity tests read that table and
fail on a gap that has no entry, so a decision ("the web must not offer this")
is written down instead of living in a missing handler.

## The table

`internal/surfaces/surfaces.go` holds three maps:

- `Prefs` — one `Entry` per key `uiprefs.Defaults` declares. A new preference
  fails `TestEveryPreferenceIsClassified` until it has an entry here.
- `Commands` — the built-in commands that do **not** need both surfaces, plus
  any command one surface has that is not yet a built-in. A built-in absent
  from this map is required on both surfaces: the TUI must dispatch it and the
  web must run it.
- `NonPrefRows` — settings rows that write something other than a uiprefs key
  (the `sandbox.*` config rows, the web service's `web.*` rows, and the
  built-in search switches, which write through `search.settings.put`),
  listed so the reverse check needs no silent skip.

Each entry has a `Side` for the TUI and one for the web, each with one of four
kinds:

| Kind | Meaning | Note |
| --- | --- | --- |
| `required` | The surface must offer it | — |
| `via` | The surface offers it through another control | The repository path of the file that must reference the key |
| `exempt` | Deliberately absent from that surface | The reason a reviewer reads |
| `state` | Client state, not a setting; no row on either surface (both sides are `state`) | What the state is |

## Settings objects

Some settings are objects, not flat keys: the notification settings object
(`notifications.settings.get`, stored in `internal/notify`), the global
sandbox settings (`config.SandboxSettings`, edited through the
`sandbox.global_settings` answer), the built-in search switches
(`search.settings.get`/`put`, `internal/app/search_settings.go`, whose answer
also carries the managed flags and the current provider), and the automatic
cleanup of the Storage page (`storage.cleanup.set`, `internal/storageapi`). `internal/surfaces/objects.go`
classifies them in `Objects`: the Go type whose JSON shape the object mirrors, a dotted
per-field classification (`outputs.ntfy.token_set`), and an `HM` side for the
object as a whole. The same four kinds apply per field; `exempt` fields carry
the reason (the push tokens are secrets that never land in config.json,
`token_set` is a read-only credential-store indicator, `available_backends` is
read-only display).

`TestEveryObjectFieldIsClassified` reflects over the registered type and holds
both directions of the table to it: a new field in `internal/notify` or
`config.SandboxSettings` is red until it is classified. A `required` field is
also **pinned**: its `Note` names the repo file of the test or component that
offers the field's control (`reqPin`) and the exact tokens that file must
mention (`path#sym+sym`; the gate requires every token, and `+` lets a pin
ask for two, such as the output id and `enabled`, so a generic word alone can
never satisfy it). A token may be the field's config or JSON spelling
(`web/tests/sandboxexclusive.test.ts` carries `sandbox_permissions_exclusive`
for the object's dotted `permissions_exclusive`). Removing a required
control, its pin's tokens, or the pin itself is red instead of a silently
stale "required". Fields that exist only
in the request shape that edits the object (`token`, `clear_token`) are in
`Patch` — the request type lives in `internal/app`, whose in-package parity
tests import this package (an import here would be a cycle), so each patch
entry cites `internal/app/notify_settings.go` and
`TestObjectPatchFieldsStillResolve` greps the file for the json tag.

Some rows of an object are not Go fields at all: the notification matrix has
one row per category in the daemon's catalog (`notify.Categories`), and both
panels draw those rows from the catalog. Reflection cannot see map keys, so the
object's `Rows` table classifies them (`sandbox`, `agent_blocked`, ...,
`spec_review`, `usage_limits`), each pinned like a required field to the TUI
and web tests that render it. `TestEveryObjectRowIsClassified` holds the table
to the catalog in both directions and, for a row with a hint (`usage_limits`:
`90%, 100%, fallback`), requires each pinned file to mention the hint too.

## Endpoint registry fields

`internal/surfaces/endpoints.go` classifies every JSON field of
`internal/endpoints.Endpoint` for the three surfaces that edit the per-machine
endpoint registry (`endpoints.json`): the CLI (`yazi endpoint add/edit`), the
TUI Settings › Endpoints page and the web Settings > Endpoints section. It has
no home-manager side, because `endpoints.json` is a per-machine registry, not
`config.json`. `TestEveryEndpointFieldIsClassified` reflects over the Go type,
so a new registry field (the description and the "keep code local" rule
arrived with E8/E9) is red until each surface's decision is recorded.

## config.json keys

`internal/surfaces/config_keys.go` classifies every config.json top-level key
`config.Config` declares (json tags only; `json:"-"` fields are not config
keys) for the home-manager surface: `typed` when an option of
`nix/home-manager.nix` writes it, `extra` when only the freeform settings block can set
it, `exempt` with a reason (`api_key`: the credential lives in auth.json;
`plugin_installs`: the runtime install ledger). Structured keys carry a `Sub`
table classifying their children (`mcp.<field>`, `acp.handoff.to_agent`,
`providers.<field>`, `integrations.treg.<field>`, ...).

`TestEveryConfigKeyIsClassified` reflects over `config.Config` and holds both
directions to the table, requires a `Sub` table for every structured key, and
greps `nix/home-manager.nix` for every typed name (the flake's
`home-manager-module` check proves the module still evaluates and emits the
keys).

## The home-manager surface

Every `Prefs` entry also carries an `HM` side: not "does this surface offer a
row" but "can an installation set this declaratively". Every uiprefs key is
typed today via a `pinned.<key>` option in `nix/home-manager.nix`
(`TestEveryPreferenceHasAnHMAnswer` pins the note to the option), except the
two legacy keys h-hm deliberately left unmanaged (`speed`, `scoped_models` —
nothing reads them, so there is nothing to lock). Built-in commands are exempt
on the home-manager side by construction: commands are runtime behaviour.
Kinds: `typed` (an option exists, Note names it), `extra` (only the freeform
settings block), `none` (no path today), and the reused `exempt` (the
installation must not manage it).

## The tests

| Test | Package | What it pins |
| --- | --- | --- |
| `TestEveryPreferenceIsClassified` | `internal/surfaces` | `uiprefs.Defaults()` keys and `Prefs` keys match in both directions |
| `TestEveryPreferenceHasAnHMAnswer` | `internal/surfaces` | Every `Prefs` entry carries a home-manager side; a typed note names its `pinned.<key>` option |
| `TestEveryObjectFieldIsClassified` | `internal/surfaces` | Every json field of a registered settings object (`Objects`) is classified, both directions; every `required` field is pinned to the test that offers its control |
| `TestObjectPatchFieldsStillResolve` | `internal/surfaces` | Every patch-only field still resolves against the request shape's json tags |
| `TestEveryObjectRowIsClassified` | `internal/surfaces` | Every catalog row of a settings object (`Objects[...].Rows`, the notification categories) is classified, both directions, and each pin mentions the row id and its hint |
| `TestEveryConfigKeyIsClassified` | `internal/surfaces` | `config.Config`'s json keys and `ConfigKeys` match in both directions; structured keys have `Sub` tables; every typed name appears in `nix/home-manager.nix` |
| `TestSurfaceEntriesAreWellFormed` | `internal/surfaces` | `exempt`/`via`/`state` sides carry a non-empty `Note`, `state` is state on both sides, and a `via` Note names an existing repo file that still references the key |
| `TestTerminalOnlyCommandsCarryAReason` | `internal/surfaces` | A built-in classified `commands.WebTerminal` has a web `exempt` entry in `Commands` (and vice versa), and a non-built-in name in `Commands` is TUI-exempt |
| `TestEveryTUIPreferenceHasASettingsRow` | `internal/tui2/app` | Every TUI-required preference has a row in the `/settings` table (`commands_settings.go`); every row names a classified key; a TUI-exempt or state key paints no row |
| `TestEveryTUICommandIsDispatched` | `internal/tui2/app` | Every TUI-required built-in is dispatched by `Commands.Handle` and does not fall to the "is not wired yet" default |
| `TestEveryWebActionHasADaemonHandler` | `internal/app` | Every built-in classified `commands.WebAction` reaches a real case in `runCommand`, not the "has no handler" refusal |
| `surfaces.test.ts` (a) | `web/tests` | Every web-required preference has a `SETTINGS_ROWS` row that writes it (read from the generated copy below) |
| `surfaces.test.ts` (b1) | `web/tests` | A Settings row never writes a key whose web side is exempt or state |
| `surfaces.test.ts` (b2) | `web/tests` | A Settings row writes only keys the table classifies |
| `TestSettingsWritableKeysAreClassified` | `internal/remoteui` | The browser's `settings.set` allowlist (`settingsWritable` in `api_web.go`) holds only keys the web must offer |
| `surfaces.test.ts` (c) | `web/tests` | Every web-required built-in in page mode has a handler in the slash runner, not the "has no control on this page" fallthrough |
| `surfaces.test.ts` (d) | `web/tests` | Every command the web palette ships (`PAGE_COMMANDS`) is a command in the table |

## When a test fails

Every failure message names the file to change. There are exactly two fixes:

1. **Add the missing thing** — the settings row, the settings-table entry, the
   `Handle` case, the `runCommand` case, or the webModes entry the message
   points at.
2. **Record the decision** — add the entry to `internal/surfaces/surfaces.go`
   with a written reason (`exempt`), the referencing file (`via`), or the
   `state` marker, and regenerate the manifest.

Never delete or weaken a failing test to make it pass.

## The generated manifest

`web/tests/surfaces.gen.json` is a generated copy of the table that the web
tests read: the preferences and commands, the settings objects, the config
keys and every home-manager side. Do not edit it by hand; regenerate it after
any change to `internal/surfaces`:

```sh
go test ./internal/surfaces -run TestManifestIsCurrent -update
```

`TestManifestIsCurrent` fails while the copy is stale, so a web test never
passes against yesterday's decisions.
