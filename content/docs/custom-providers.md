# Custom providers

A custom provider is an OpenAI-compatible endpoint (a gateway, a proxy, a local
server such as Ollama or llama.cpp) that yazi talks to with the Chat Completions
wire. There are two ways to add one, and they end in the same place: the provider
shows up in the model picker, sessions can run on it, and its key is kept in the
credential store like any other provider's.

## From the web UI

Settings → Providers → **Custom providers** → *Add*. Fill in:

| Field | Rule |
| --- | --- |
| ID | 2–32 characters of `a-z`, `0-9` and `-`, starting with a letter or digit. It is the provider half of `provider/model` and the credential key. Not a built-in provider (`openai`, `anthropic`, `groq`, …) and not an id set in `config.json`. |
| Name | 1–64 characters, no control characters. What the picker shows. |
| Base URL | An absolute `http://` or `https://` URL such as `https://gateway.example.com/v1` or `http://localhost:11434/v1`. No user name or password, no `?query`, no `#fragment`; a trailing `/` is dropped. |
| API key | Optional. Stored with `auth.set`, never with the provider. A local gateway needs none. |

Saving does four things: it stores the provider, publishes it (so a new session
can pick it at once, even while other sessions are working), asks `GET {base_url}/models` in the background for the model
list, and tells every open model picker to refresh when the list arrives. If `/models` fails the
provider is still saved and the row shows the reason ("model discovery: HTTP 401
Unauthorized", "the connection failed", …) — fix the URL or key and save again.
The error text never contains the URL, a header or a key.

Changing a provider's base URL to **another host** (scheme, host or port) deletes
the key stored for it - the key was given for the old host, and is never sent to a
new one - and the answer says so; add the key again. If you type the new key in
the same save, it is stored for the new host right after the old one is deleted
(both in the terminal's `/login` form and in the web's Providers page). Changing
only the path keeps it. An id that already has a stored key (another provider's, `github`, an
orphaned entry), is a provider the daemon or a plugin already knows, or whose
`<ID>_API_KEY` environment variable is set, cannot be used for a new provider.

Publishing is immediate and never waits for a session: Save and Remove replace
the provider's entry in the live provider set, update the model catalog for that
one id, and tell the pickers; no reload runs. A turn that is already running keeps
the connection it started with and finishes on it (an update that moves the host
does not redirect it, and a removed provider's running turn completes). The *next*
model request of a multi-step turn is built from the new settings: after a host
change it goes to the new host without the old key, after a remove it fails as an
unknown provider, and the history stays. Every new turn, new session and model
picker sees the change at once. A later `/reload`
rebuilds everything from disk and agrees with what Save and Remove published.

*Remove* deletes the provider **and its stored key**. Sessions that were on it
keep their history; a new turn on it fails as "unknown provider".

Providers that come from `config.json` are listed too, marked *config*, read-only.

## From the terminal

`/login` opens the login selector. Its **Providers** tab lists the custom
providers after the built-ins, with the same state the web rows show: the name
and id, whether a key is stored, the model count or the discovery failure, and
the base URL; a provider set in `config.json` is tagged `config` and only takes
a key here.

- **Add:** the **OpenAI Compatible Custom Provider** row — or the
  `app.providers.add` shortcut (Ctrl+P by default, shown in the tab's hint) —
  opens the add form. Adding another provider is the same row again.
- **The form** is one panel with the four fields the web form has — ID, Name,
  Base URL, API key — walked with Tab and Shift+Tab, saved with Enter,
  cancelled with Esc. The key field paints bullets: the key is edited and
  submitted as typed, only never drawn. The caret rides the bullets the
  same way an ordinary field's caret rides its text, so a multi-byte
  glyph before it is never cut in half or shifted. The id rule (2–32 characters of
  `a-z`, `0-9` and `-`) is checked before anything is sent; every other rule
  is the daemon's, and its refusal is shown under the field it names with the
  values kept. Enter saves; the provider is stored first and the key is
  written with `auth.set` only after the save succeeded, so a refused provider
  never has a key sent anywhere. Add only adds: an id that is already listed
  is refused, never overwritten.
- **Change:** Enter on a provider row opens its menu — set or replace the API
  key (masked), edit the name and base URL (the same form prefilled, the id
  fixed), or remove the provider after a confirmation. Removing deletes the
  stored key with it, exactly as the web's Remove does. A config.json provider
  offers only its key.
- **After every change** the login list is rebuilt from fresh reads — the
  terminal has no `models_changed` event on its stream, so the equivalent of
  the web's listener is to re-read what the panel shows the moment a change
  lands — and the provider cache the model picker and completion read is
  refreshed.
- **An older daemon** that predates the `providers.custom.*` methods gets one
  sentence — "update yazi and restart the daemon" — in the list and in the
  form, never a raw "unknown method".

The key goes to `auth.set` only. It is never part of a command line, the
transcript, or the input history, and the field is never drawn with it.

Pinned by `TestLoginListsCustomProvidersWithTheirState`,
`TestLoginRowAndShortcutOpenTheProviderForm`,
`TestProviderAddSavesThenStoresTheKey`, `TestProviderAddRefusesAnExistingID`,
`TestProviderRefusedSaveSendsNoKey`, `TestProviderUpdateSaysWhenTheKeyWasRemoved`,
`TestProviderConfigRowIsKeyOnly`, `TestProviderRemoveAsksFirst`,
`TestProviderOnAnOlderDaemon` and `TestSecretPromptPaintsBullets`
(`internal/tui2/app/commands_provider_test.go`), with the form panel itself
pinned in `internal/tui2/app/panels/form_test.go`.

## From config.json

```json
{
  "providers": {
    "my-gateway": {
      "name": "My Gateway",
      "base_url": "https://gateway.example.com/v1",
      "headers": { "X-Team": "platform" }
    }
  }
}
```

To give the models of such a provider prices, so that yazi can show what they cost, see
[How a request is priced](usage.md#how-a-request-is-priced).

`config.json` entries can also set `headers`, `first_byte_timeout_seconds` and
`idle_timeout_seconds`. Give the key with `/login` (or the web UI's key field). When an id is in both places, `config.json` wins, and the web UI
refuses to create a provider under an id that `config.json` already sets.

## Where it is stored

Web providers live in **`web-providers.json` in the daemon's state directory**
(`$XDG_STATE_HOME/yazi/`, or `YAZI_STATE_DIR`), file mode `0600`, written
atomically. They are deliberately *not* written to `config.json`, which may be
read-only (a Home Manager symlink into the Nix store) and belongs to you. The file
holds ids, names and base URLs only; keys are in `auth.json` as for every
provider. The daemon merges the file into the provider set at start and on every
`/reload`; a hand-edited entry that no longer validates is skipped, a corrupt file
is reported on stderr and ignored (and never overwritten).

## What the daemon contacts, and with which key

The daemon contacts **any host you enter**, localhost and your LAN included, for
`GET {base_url}/models` and for every turn on that provider. A key sent over plain
`http://` to a host that is not on this machine travels in clear: use `https://`
for anything but a local gateway.

A web provider's key is read from yazi's credential store **only**. The
`<ID>_API_KEY` environment variable and the daemon's own `--api-key` are never sent
to it - they belong to the providers they name, and a web provider names its own
host. A redirect to a different scheme, host or port is not followed (the 3xx is
the answer, and the row shows it); redirects inside the same origin are.

A stored entry is skipped, not served, when its id is the provider the daemon is
pinned to (`--provider`, or `provider` in `config.json`), became a built-in or
non-provider credential id in a later release (the trace and share keys, for
instance), or is now a provider a plugin or extension registered. It stays in the
file and Remove drops it **without touching any credential** under that id.

Model lists of web providers are not fetched while the daemon reloads (a host that
hangs would hold the reload); the models already known carry over the reload, and a
background pass asks the ones that came out empty.

Web providers are kept out of `config.Load` on purpose: the daemon merges them
itself and asks them with the stored key, so no other startup path reads their
URL with another credential. At most 32 can be added.

## Limits (v1)

- OpenAI-compatible endpoints only. No Anthropic-style or other wire APIs.
- No custom headers from the web UI (use `config.json` `headers`).
- No per-model overrides: the model list is whatever `GET {base_url}/models`
  returns, with context windows when the response carries them. A gateway without
  `/models` still works — name the model in `/model` — but lists none.
- Discovery is asked with the key if there is one, without it otherwise.

## Tool calls without an id

A tool's result is matched to its call by an id the model sends with the call. Some servers and
models send none (Google's Gemini sends none), or send the same one twice in a reply. yazi then
gives the call an id of its own (`call_yazi_…`). Such a turn used to stop right after its tools
ran, silently or with "Provider context validation failed", and the chat could not go on; chats
left like that continue now, and nothing in them is rewritten. An id of yazi's own is not sent back
to Gemini. Proven by `internal/session/callids_test.go`.

## Daemon methods

`providers.custom.list`, `providers.custom.set` (`id`, `name`, `base_url`) and
`providers.custom.remove` (`id`) are user-only: a plugin cannot call them. The web
bridge forwards exactly these three, with snake_case parameters and no others.
`list` returns `{id, name, base_url, api, source, has_key, models, error}` per
provider — never a header or a key. See [Plugin API](plugin-api.md) for the
generated descriptors.
