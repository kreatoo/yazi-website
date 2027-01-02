# Home Manager module

The yazi flake ships a Home Manager module that turns `programs.yazi-agent` into
a complete, declarative installation of the durable coding-agent runtime: it
installs the wrapper package, writes `config.json` (and `models.json`, the
`AGENTS.md` context file, skills, themes and keybindings), injects secrets at
activation time, and optionally locks the `/settings` rows it pins. The option
namespace is `programs.yazi-agent` because Home Manager already uses
`programs.yazi` for the unrelated terminal file manager.

## TL;DR

```nix
{
  inputs.yazi.url = "git+https://src.krea.to/kreato/yazi";
  inputs.home-manager.url = "github:nix-community/home-manager";
  inputs.home-manager.inputs.nixpkgs.follows = "nixpkgs";

  outputs = { self, nixpkgs, home-manager, yazi, ... }: {
    homeManagerModules.default = yazi.homeManagerModules.default;
    homeConfigurations.me = home-manager.lib.homeManagerConfiguration {
      pkgs = nixpkgs.legacyPackages.x86_64-linux;
      modules = [
        yazi.homeManagerModules.default
        { programs.yazi-agent.enable = true; }
      ];
    };
  };
}
```

Everything runs on the module defaults: the package wrapper, `config.json`
written from the daemon's own defaults, packaged `python3`, and the local
store. The rest of this document describes what each block does.

## Introduction

At `home-manager switch` the module installs and writes:

| File | Path | Written by |
| --- | --- | --- |
| The wrapper executables (`yazi` or `yazi-agent`, plus `yazi-runtime`) | a `home.packages` entry | the module's package (a `symlinkJoin` around `package` with the environment wrapper) |
| `config.json` | `<configDir>/config.json`, mode `0600` | the `yaziAgentConfig` activation |
| `models.json` | `<configDir>/models.json`, mode `0600` | the same activation, only when `agent.providers` is set |
| MCP bearer tokens and secret environment values | injected into `config.json` | the same activation, from `agent.mcp.servers.<name>.tokenFile` / `.envFiles` |
| The `AGENTS.md` context file | `<configDir>/AGENTS.md` | a `home.file` link from `agent.context` |
| Skills | `<configDir>/skills/<name>` | the `yaziAgentRuntimeFiles` activation (symlinks, tracked by `.home-manager-skills`) |
| Themes | `<configDir>/themes/<name>.json` | the `yaziAgentThemes` activation (tracked by `.home-manager-themes`) |
| Keybindings | `<state_dir>/keybindings.json`, mode `0600` | the `yaziAgentRuntimeFiles` activation |
| `auth.json` | `<state_dir>/auth.json`, mode `0600` | the `yaziAgentCredentials` activation, copied atomically from `secrets.auth` |
| Push-token credential store | `<state_dir>/notifications-credentials.json`, mode `0600` | the `yaziAgentConfig` activation, merged from `secrets.notifications` |

`<configDir>` defaults to `${config.xdg.configHome}/yazi` and `<state_dir>` to
`${config.xdg.stateHome}/yazi`, also when the Yazi file manager is installed
(see [The Yazi file manager](#the-yazi-file-manager)). The daemon reads
`config.json` at start and on `/reload` — a switch never restarts a running
daemon, so changed values apply after `/reload` or the next restart.

## Installing

Add the yazi flake as an input and import one of the module attributes
(`homeManagerModules.default` or its alias `homeManagerModules.yazi-agent`).
The module reads the flake's package set from a module argument named
`yaziFlake`, which the exported modules supply; a direct
`import ./nix/home-manager.nix` must pass it explicitly:

```nix
imports = [ (import ./nix/home-manager.nix { yaziFlake = yazi; }) ];
```

A complete flake-based setup is the [TL;DR](#tldr) plus any of the option
blocks below. Inside a NixOS configuration the module can also be imported
per-user through `home-manager.users.<name>.imports`; the module then sees the
host through `osConfig` and detects a file-manager package installed
system-wide.

### Uninstalling

Setting `programs.yazi-agent.enable = false` turns the module off: the wrapper
leaves `home.packages` and the activation fragments stop running. Files from
earlier switches are not erased by the module itself — the generated
`config.json`, the skills and themes links, `keybindings.json` and the copied
credential files stay on disk. The skills and themes manifests under
`<configDir>` track what the module last installed, so re-enabling cleans those
links up; anything else is yours to delete.

## Parameters

### Global parameters

| Name | Description | Value |
| --- | --- | --- |
| `enable` | Whether to install the runtime and manage its files. | `false` |
| `package` | The yazi runtime package to wrap. | the flake's `packages.<system>.default` |
| `packageName` | Name of the executable this module installs (and of its `-runtime` companion). `null` (the default) means `"yazi"`. The resolved name must not be `yazi` when the Yazi file manager is present (see [the conflict check](#the-yazi-file-manager)). | `null` (means `"yazi"`) |
| `configDir` | Directory where Home Manager writes `config.json`, `models.json`, the skills and themes directories and the `AGENTS.md` context file. Shared with the Yazi file manager when both are installed; `plugins/` is shared too, but the agent only loads plugin directories with its install marker and the file manager only loads `<name>.yazi` directories, so each ignores the other's plugins. | `"${config.xdg.configHome}/yazi"` |
| `mutableSettings` | Merge the declared config over the existing `config.json` instead of replacing it (see [mutableSettings](#configuration-and-installation-details)). | `false` |
| `enableMcpIntegration` | Also map Home Manager's `programs.mcp.servers` into `agent.mcp.servers` (see [MCP](#mcp)). | `false` |

### Pinned preferences

`pinned.<key>` writes `config.json`'s `preferences` object. A key set here is
**locked**: the daemon always answers reads with it and refuses writes from
`/settings` or the web until you remove it here and reload. Unset keys stay
ordinary user settings. Every key defaults to `null` (not managed) unless the
Value column says otherwise.

| Name | Description | Value |
| --- | --- | --- |
| `pinned.chat_detail` | Shared transcript detail mode for clients that opt out of per-client modes. | `null`, one of `"details"`, `"overview"`, `"all"` |
| `pinned.chat_detail_per_client` | Keep the transcript detail mode per client instead of the shared value. | `null`, boolean |
| `pinned.live_thinking` | Show a thought in full while it is being written. | `null`, boolean |
| `pinned.tui_chat_detail` | The terminal's own last transcript detail mode (client state). | `null`, one of `"details"`, `"overview"`, `"all"` |
| `pinned.autocomplete_max_visible` | Height of the terminal completion menu. | `null`, integer 3–20 |
| `pinned.compaction_enabled` | Automatic compaction of long sessions. | `null`, boolean |
| `pinned.compaction_threshold_percent` | Share of the context window at which automatic compaction triggers. | `null`, integer 10–95 |
| `pinned.model_compaction` | Per-model compaction, keyed `<provider>/<model>`: `threshold_percent` (10–95) and `summary_model` (`<provider>/<model>`, `null` uses the chat's own model). A field set in `settings.models` wins over it. | `null`, attribute set |
| `pinned.theme` | Terminal colour theme name. The web keeps its own browser-local theme. | `null`, string matching `[A-Za-z0-9]([A-Za-z0-9._-]{0,63})` |
| `pinned.mermaid` | Render ` ```mermaid ` fences as diagrams in the terminal UI. | `null`, boolean |
| `pinned.load_images_in_replies` | Show real pictures for images in replies. | `null`, one of `"ask"`, `"on"`, `"off"` |
| `pinned.cost_display` | How both clients word a session's cost. | `null`, one of `"plan"`, `"cost"`, `"cost_plan"` |
| `pinned.image_hosts` | Sites whose pictures load without asking; at most 200, joined with `,` for the daemon. | `null`, list of hosts |
| `pinned.tree_filter_mode` | Terminal tree panel filter. | `null`, one of `"default"`, `"no-tools"`, `"user-only"`, `"labeled-only"`, `"all"` |
| `pinned.history_mode` | What Escape opens on an empty terminal prompt. | `null`, one of `"tree"`, `"standard"` |
| `pinned.queue_behavior` | What Enter and the send button do with a message typed while a turn runs: send it after the turn, or into it. | `null`, one of `"queue"`, `"steer"` |
| `pinned.steering_mode` | How queued steering prompts are delivered. | `null`, one of `"all"`, `"one-at-a-time"` |
| `pinned.follow_up_mode` | How queued follow-up prompts are delivered. | `null`, one of `"all"`, `"one-at-a-time"` |
| `pinned.transport` | Session transport; the daemon currently serves SSE only. | `null`, one of `"auto"`, `"sse"`, `"websocket"`, `"websocket-cached"` |
| `pinned.request_retries` | Retries per model request. | `null`, integer 0–10 |
| `pinned.fullscreen` | Terminal alternate-screen mode. | `null`, boolean |
| `pinned.traces` | Trace preview and upload mode. | `null`, one of `"off"`, `"manual"`, `"automatic"` |
| `pinned.channel` | Release channel the updater installs. | `null`, one of `"stable"`, `"nightly"` |
| `pinned.default_provider` | Provider a new session starts from; set together with `default_model`. | `null`, string |
| `pinned.default_model` | Model a new session starts from; set together with `default_provider`. | `null`, string |
| `pinned.quota_fallback_mode` | What happens when the session's model reaches its plan limit. | `null`, one of `"off"`, `"ask"`, `"auto"` |
| `pinned.quota_fallback_provider` | Provider of the quota fallback model; set together with `quota_fallback_model` (both a model or both `""`). | `null`, string |
| `pinned.quota_fallback_model` | Model a turn continues on at the plan limit; set together with `quota_fallback_provider`. | `null`, string |
| `pinned.rlm_max_depth` | Subagent fan-out depth. | `null`, integer 0–64 |
| `pinned.rlm_idle_timeout` | Idle subagent suspend timeout: a Go duration (for example `30m` or `500µs`), `"0"` or `"off"`; `""` is not accepted, leave it `null` to keep the row unlocked. | `null`, duration string |
| `pinned.profile_name` | The web sidebar's profile name. | `null`, string |
| `pinned.profile_picture` | The web sidebar's profile picture: a base64 `data:image/png`, `jpeg` or `webp` URL, at most 48 KiB decoded and 1024x1024 pixels. | `null`, data URL |
| `pinned.remote_interface` | Address the web remote listens on. | `null`, string |
| `pinned.remote_cidr` | Comma-separated CIDR list the web remote accepts clients from. | `null`, string |
| `pinned.curio_ports` | Public port range `MIN-MAX` curios listen on. | `null`, string |
| `pinned.curio_tls_cert` | Absolute path to the curio TLS certificate; set together with `curio_tls_key`. | `null`, absolute path |
| `pinned.curio_tls_key` | Absolute path to the curio TLS key; set together with `curio_tls_cert`. | `null`, absolute path |
| `pinned.favorite_models` | The starred models at the top of the model picker. | `null`, list of strings |
| `pinned.recent_models` | The model picker's recent list (client state). | `null`, list of strings |
| `pinned.model_efforts` | Per-model reasoning effort memory. | `null`, attribute set of strings |
| `pinned.onboarding_shown` | Whether the first-run hint was shown (client state). | `null`, boolean |
| `pinned.notifications` | The notification settings object, managed as a whole while it is set (outputs, the category × output matrix, `awayOnly`, `quietHours`, `agentRatePerHour`). | `{}` |
| `pinned.storage_cleanup` | The automatic cleanup of Settings, Storage: `on`, `subagents_days`, `sandboxes_days` and `chats_days`, all four required; days are 7, 30 or 90 without use, 0 is never. The first run comes a day later, because nobody is asked. | `null`, attribute set |
| `pinned.sandbox_permissions` | Managed sandbox permission rules (see [sandbox.md](sandbox.md)); each carries `permission`, `resource_pattern`, `decision` and an optional `comment`. | `[]` |
| `pinned.sandbox_permissions_exclusive` | Refuse *new* global-scope grants from the UI while managed rules exist. | `false` |

### Settings

`settings` mirrors `config.json` with the daemon's own key names. It is a
freeform block checked at evaluation against the key list in
`nix/config-keys.json`: an unknown top-level key fails evaluation, because the
daemon decodes `config.json` with `DisallowUnknownFields` and would refuse the
whole file at load. Only keys you set are written — except `state_dir`,
`db_path`, `socket_path` and `python`, which the module always writes because
its defaults differ from the daemon's own.

| Name | Description | Value |
| --- | --- | --- |
| `settings.state_dir` | The state directory; the module reads it for `keybindings.json`, `auth.json` and the skills migration, and always writes it (with `db_path` and `socket_path` derived from it). Shared with the Yazi file manager when both are installed. | `"${config.xdg.stateHome}/yazi"` |
| `settings.db_path` | The session database path. | `"${settings.state_dir}/agent.db"` |
| `settings.socket_path` | The daemon socket path. | `"${settings.state_dir}/daemon-v2.sock"` |
| `settings.provider` | Provider a new session falls back to when no default pair is stored; empty lets the daemon pick. | `null`, string |
| `settings.model` | Model a new session falls back to. | `null`, string |
| `settings.base_url` | OpenAI-compatible API base URL; unset uses the daemon's default (`https://api.openai.com/v1`, replaced by the selected provider's endpoint for nanogpt and mistral). | `null`, string |
| `settings.default_effort` | Default reasoning effort for new sessions, for example `"medium"` or `"high"`. | `null`, string |
| `settings.python` | Python 3.11+ interpreter for host-mode sessions; unset, the module writes the packaged `python3`. | `null`, string |
| `settings.uv` | Path to `uv`. | `null`, string |
| `settings.python_verify` | Verify the packaged Python. | `null`, boolean |
| `settings.tool_mode` | Tool policy mode; empty means all tools. | `null`, one of `""`, `"all"`, `"custom"`, `"disabled"` |
| `settings.tool_allow` | Tools allowed in `custom` mode. | `null`, list of strings |
| `settings.tool_deny` | Tools denied. | `null`, list of strings |
| `settings.plugins` | Plugins, keyed by plugin id; the attribute name is the id and the module converts the attrset to the list `config.json` carries. Fields: `command`, `args` (`[]`), `env` (`{}`), `dir` (`null`), `timeout_ms` (`30000`), `shutdown_ms` (`2000`), `env_allowlist` (`[]`), `trusted` (`false`), `sandbox.filesystem`/`sandbox.network` (`false`; no other key is accepted). | `null`, attribute set |
| `settings.packages` | Yazi capability packages. | `null`, list of strings |
| `settings.speed` | Show the footer tok/s readout by default; `/speed` toggles it per session. | `null`, boolean |
| `settings.mermaid` | Render mermaid fences as diagrams in the terminal UI. | `null`, boolean |
| `settings.remember_last_selection` | Start a new session from the provider, model and effort the previous session settled on. | `null`, boolean |
| `settings.start_on_first_prompt` | Keep the session runtime cold until the first prompt is submitted. | `null`, boolean |
| `settings.context_window` | Overrides the model catalog when the active model is not in it. | `null`, positive integer |
| `settings.azure_deployment` | Azure OpenAI deployment name. | `null`, string |
| `settings.azure_api_version` | Azure OpenAI API version. | `null`, string |
| `settings.agents` | Subagent policy: `max_depth` (0–64) and `idle_timeout` (a Go duration such as `30m` or `500µs`, `"0"`, `"off"` or `""` for "not set here"). | `null`, attribute set |
| `settings.sandbox_backend` | Sandbox backend; unset uses the daemon's default (seatbelt on darwin, runc on linux), `""` is the explicit opt-out. | `null`, one of `""`, `"seatbelt"`, `"runc"` |
| `settings.sandbox_socket` | Sandbox daemon socket. | `null`, string |
| `settings.sandbox_image` | Sandbox image; unset uses the daemon's default `ghcr.io/kreatoo/yazi-docker:latest`. | `null`, string |
| `settings.sandbox_bindings` | Filesystem and hostport bindings for local Linux runc sandboxes. | `null`, list of `{ type, source, dest, access }` |
| `settings.sandbox_ssh_keys` | Opt-in sharing of private SSH keys with local sandboxed sessions. | `null`, boolean |
| `settings.extra_dns` | Extra DNS server IP list for local runc sandboxes. | `null`, list of strings |
| `settings.store` | The yazi-store block: `mode` (`"local"` or `"central"`), `url`, `token_file`. | `null`, attribute set |
| `settings.web` | The web chat block: `port` (default 44174), `https` (`"off"`, `"tailscale"`, `"files"`, `"local_ca"`), `cert_file`, `key_file`. | `null`, attribute set |
| `settings.integrations` | Search and scrape settings: `default_search` (`exa`, `serper`, `searxng`, `treg` or `builtin`), `searxng_url`, `builtin_search` and `builtin_search_fallback` (both on when unset; see [Web search](web-search.md)), `treg` (`endpoint`, `enabled`, `components`, `deny`, `session_cap_usd`, `confirm_over_usd`). | `null`, attribute set |
| `settings.refinement` | The automatic review policy: `interval`, `max_edits`, `max_content_bytes`. | `null`, attribute set |
| `settings.models` | Per-model settings keyed `<provider>/<model>`; today only `compaction` (`threshold_percent`, `summary_model`). See [Per-model compaction](#per-model-compaction). | `null`, attribute set |
| `settings.accounts` | API-key accounts: `provider`, `name` (unique per provider) and `key_file`, the runtime path of the key, never the key. See [Accounts](#accounts). | `[]` |
| `settings.account_defaults` | Default account per provider, by a name declared in `settings.accounts`. | `{}` |

Any other key from `nix/config-keys.json` passes through unchanged, so the
module never blocks a daemon key it has no typed option for. One freeform key
is checked: `settings.sandbox_port_relay` must be an absolute path when you
set it yourself — a relative path fails evaluation, because the daemon's
loader refuses one at start.

Keys that are refused under `settings` (each error names its owner):

| Refused key | Where it belongs |
| --- | --- |
| `preferences` | `pinned` (the config.json key stays `preferences`) |
| `sandbox_permissions`, `sandbox_permissions_exclusive` | `pinned` |
| `mcp` | `agent.mcp.servers` |
| `acp` | `agent.acp` |
| `providers`, `custom_catalog` | `agent.providers` |
| `api_key` | a credential must not be in config.json or the Nix store; `secrets.auth` |
| `configDir`, `themeDir`, `stateDir`, `databasePath`, `socketPath`, `credentialsFile`, `notifications`, `extra`, `theme`, `rememberLastSelection`, `startOnFirstPrompt`, `contextWindow`, `azureDeployment`, `azureAPIVersion`, and the old camelCase names of the keys above | see [Upgrading](#upgrading) |

### Agent parameters

`agent` is what the agent itself is given.

| Name | Description | Value |
| --- | --- | --- |
| `agent.context` | The `AGENTS.md` context file, written to `<configDir>/AGENTS.md` through `home.file`; inline text or a path to a file. `""` leaves the file unmanaged. | `""` |
| `agent.skills` | Skills installed as `skills/<name>` under `<configDir>`; see [Skills](#skills). | `{}` |
| `agent.providers` | Named OpenAI-compatible providers and model metadata: the generated `models.json` catalog, plus `config.json`'s `providers` entries and `custom_catalog`. | `{}` |
| `agent.mcp.servers.<name>.*` | Declarative MCP servers; see [MCP](#mcp). | `{}` |
| `agent.acp.idleTimeout` | Go duration after which an idle agent process stops, for example `15m` or `500µs`; `"0"` disables it. `null` or `""` keeps the daemon default of 15m. | `null` |
| `agent.acp.permissionTimeout` | Go duration a permission prompt waits before rejection, for example `5m` or `500µs`; `"0"` waits forever. `null` or `""` keeps the daemon default of 10m. | `null` |
| `agent.acp.handoff.toAgent` | What an ACP agent receives when a session switches to it. | `null`, one of `"summary"`, `"none"` |
| `agent.acp.handoff.toYazi` | What yazi's model receives when a session switches back. | `null`, one of `"transcript"`, `"summary"` |
| `agent.acp.agents.<id>.*` | ACP agents, keyed by agent ID; see [ACP agents](#acp-agents). | `{}` |

`agent.providers.<name>` accepts: `name` (defaults to the attribute name),
`baseURL` (default `"https://api.openai.com/v1"`), `headers`,
`firstByteTimeoutSeconds`, `idleTimeoutSeconds`, and `models.<id>` with `name`,
`tools` (`true`), `images` (`false`), `reasoning` (`false`), `streaming`
(`true`), `contextWindow`, `maxOutput` and `reasoningLevels`.

`agent.mcp.servers.<name>` accepts:

| Name | Description | Value |
| --- | --- | --- |
| `transport` | `null` lets the daemon choose `stdio` when `command` is set and `http` otherwise. | `null`, one of `"stdio"`, `"http"`, `"sse"` |
| `endpoint` | HTTP(S) endpoint; required unless it is a stdio server. | `null`, string |
| `command` | Executable for a stdio server. | `null`, string |
| `args` | Arguments for the command. | `[]` |
| `env` | Non-secret environment variables. | `{}` |
| `envFiles` | Environment variable names mapped to runtime secret files, injected at activation. | `{}` |
| `tokenFile` | Runtime file containing an HTTP bearer token, injected at activation. | `null`, string |
| `directory` | Working directory for the server process. | `null`, string |
| `startupTimeout` | Positive Go duration bounding server start-up, for example `30s` or `500µs`. | `null`, duration |
| `callTimeout` | Positive Go duration bounding one tool call, for example `2m` or `500µs`. | `null`, duration |
| `enabled` | Whether the server is enabled. | `true` |
| `allowTools` / `denyTools` | Tool filters; mutually exclusive, names must match `[A-Za-z][A-Za-z0-9_-]{0,63}` and repeat no tool. | `[]` |
| `bindToSandbox` | Expose this loopback HTTP(S) endpoint inside the local runc sandbox. | `false` |

### ACP agents

`agent.acp.agents.<id>` enables an external agent driven over the Agent Client
Protocol. A non-built-in id with `enable = false` is omitted.

The built-ins (`claude`, `codex`, `opencode`) follow these rules:

- With nothing enabled and `opencode` not declared off, `config.json` gets
  `default_agent = "opencode"` and `opencode` stays enabled; `claude` and
  `codex` are still written `{"disabled": true}`. This fallback installs no
  opencode package: a bare `/acp on` runs `opencode acp` from `PATH`, so install
  it yourself (for example `home.packages = [ pkgs.opencode ]`) or set
  `agent.acp.agents.opencode.enable = true`, which installs its nixpkgs package
  and writes its command path.
- With exactly one agent enabled, `config.json` gets `default_agent = "<id>"`
  for that agent.
- With two or more agents enabled, one must set `default = true` (the agent a
  bare `/acp on` selects); otherwise evaluation fails. At most one agent may
  set `default = true`, and it must also be enabled.
- With nothing enabled and `opencode` declared `enable = false`,
  `default_agent` is not written and `opencode` is written disabled with the
  other built-ins, so a bare `/acp on` has no agent until you enable one.
- Any other built-in that is not enabled is written `{"disabled": true}` into
  `config.json`, so a user cannot start one your configuration does not want.

| Name | Description | Value |
| --- | --- | --- |
| `enable` | Run this agent. | `false` |
| `package` | The agent CLI. Required for a generic (non-built-in) agent; the built-ins default to their nixpkgs package. `null` makes the daemon look the CLI up on PATH. Any derivation works. | `pkgs.claude-code`, `pkgs.codex`, `pkgs.opencode` for the built-ins, else `null` |
| `adapterPackage` | Package providing the ACP adapter. Only claude and codex accept one. `null` makes the daemon use the adapter on PATH or install its pinned npm adapter, which needs Node.js. | `pkgs.claude-agent-acp` for claude, `pkgs.codex-acp` for codex, else `null` |
| `command` | Raw agent argv, for an agent that is not packaged (on PATH or an npx-style launcher). Setting it clears the package defaults; an explicit `package` with it is refused, and `adapterPackage` and `args` do not apply to it. | `[]` |
| `args` | Extra argv appended to the agent command (opencode and generic agents only). | `[]` |
| `default` | Select this agent for a bare `/acp on`. At most one; must also be enabled. | `false` |
| `profile` | Agent profile; defaults to the profile named like the agent, else `generic`. Must match `[a-z][a-z0-9_-]{0,31}`. | `null` |
| `name` | Display name. | `null` |
| `env` | Non-secret environment variables; names must be non-empty and carry no `=`. For claude the module adds `CLAUDE_CODE_EXECUTABLE` from `package`. | `{}` |
| `model` | Model the agent starts with. | `null` |
| `permissionMode` | Permission mode; support depends on the agent (opencode has no `auto`). | `null`, one of `"manual"`, `"auto"`, `"full"` |
| `modes.manual` / `.auto` / `.full` | Agent-native mode value applied for that permission mode (generic agents); must name a native mode. | `null` |
| `tools` | Extra yazi tools exposed to the agent beyond ipython; must match `[a-z_][a-z0-9_]*`. | `[]` |
| `options` | Profile-specific options, passed through as JSON; for codex the module adds `codex_path` from `package`. | `{}` |

### UI parameters

| Name | Description | Value |
| --- | --- | --- |
| `ui.theme` | Initial interface theme, written as the wrapper's `--set-default YAZI_THEME`. A stored `/theme` choice overrides it; `pinned.theme` locks the value. | `null`, theme name |
| `ui.themes` | Named themes linked into `<configDir>/themes`; each is a path to a ready JSON file or a `palette` written in Nix (twelve semantic colours expanded to every TUI token), plus optional `vars`, `colors` and `export` overrides. | `{}` |
| `ui.keybindings` | Native action-to-key-list mappings written to `<state_dir>/keybindings.json`; see [keybindings.md](keybindings.md). | `{}` |

### Secrets parameters

Secrets are paths to runtime files, never values.

| Name | Description | Value |
| --- | --- | --- |
| `secrets.auth` | Runtime path to an `auth.json` source, such as an sops-nix or agenix secret. Copied atomically with mode `0600` during activation to `<state_dir>/auth.json`. | `null`, string |
| `secrets.notifications.ntfy` | Runtime file holding the ntfy access token, merged into the notifications credential store at activation. | `null`, string |
| `secrets.notifications.gotify` | Runtime file holding the Gotify application token. | `null`, string |

## Configuration and installation details

### What locked means

`pinned` and `settings` write the same file but mean different things. A
`settings` key is a value the daemon reads and any user can change at runtime;
a `pinned` key is **managed**: the daemon always answers reads with it and a
write is refused with `preference "<key>" is managed by config.json
(home-manager); change it there and reload`. The user's own saved value is not
deleted — it stays in the daemon's store untouched, and removing the key from
`pinned` (and running `/reload`) hands the row back to the user. The default
model pair and the quota fallback pair are all-or-nothing: a half-set pair
fails the module evaluation and the daemon load, so the module refuses it
before anything is written.

home-manager writes `config.json` **at `home-manager switch`**. The daemon
reads it **at start and on `/reload`**; there is no watcher and no reload hook,
and a switch never restarts a running daemon — the changed values apply when
the user runs `/reload` or at the next daemon restart.

### mutableSettings

`mutableSettings = false` (the default) rewrites `config.json` wholesale on
every activation: the file is exactly what your configuration declares.
`mutableSettings = true` instead deep-merges the declared config over the
existing file: declared keys win, undeclared keys the UI wrote (saved web
settings, store configuration, integration rows, global sandbox settings, the
plugin install ledger) are kept, and removing a declaration does not remove
the key. An existing `config.json` that is empty or contains only whitespace
counts as `{}` for the merge, so the switch does not fail on a file a previous
run may have left truncated. The Nix-owned blocks — `preferences`,
`sandbox_permissions`, `sandbox_permissions_exclusive`, `mcp`, `acp`,
`providers`, `custom_catalog`, `accounts`, `account_defaults` and `models` —
are always replaced exactly: their presence follows your declaration, never
the old file, so renaming or removing an account or a `models` entry removes
it from `config.json`. Either way the write stays `0600` and atomic, and
secrets are injected after the merge.

### The Yazi file manager

Both this agent and the Yazi file manager install a `yazi` command. The agent
keeps `config.json`, `models.json`, `skills/`, `themes/` and `AGENTS.md` in
`~/.config/yazi` and its database in `~/.local/state/yazi`, next to the file
manager's own `yazi.toml` and state. The `plugins/` directory under
`~/.config/yazi` is shared: that is the agent's plugin root (`<configDir>/plugins`,
or `YAZI_PLUGIN_DIR` when set). The two do not interfere, because each side
ignores the other's plugins: the agent loads only directories carrying its own
install marker (`.yazi-install.json`), and the file manager loads only
`<name>.yazi` directories. So `configDir` and `settings.state_dir` keep their
defaults, and your chats and sign-ins stay where they are when you add the file
manager.

Only the command name has to change. When the module sees the file manager
(`programs.yazi.enable`, a package named `yazi` in `home.packages`, or one in
the host's `environment.systemPackages`) and `packageName` is `null` or still
`yazi`, the switch fails:

```text
error:
Failed assertions:
- programs.yazi-agent: the Yazi file manager is also installed (programs.yazi.enable), and both would install the "yazi" command.
Give the agent its own command name, for example:
  programs.yazi-agent.packageName = "yazi-agent";
Its configuration and state stay in /home/you/.config/yazi and /home/you/.local/state/yazi.
```

```nix
programs.yazi.enable = true;
programs.yazi-agent = {
  enable = true;
  packageName = "yazi-agent";   # run the agent as `yazi-agent`
};
```

The check only sees the file manager when it is installed in one of those three
ways; if you install it some other way, set `packageName` yourself. A `null`
`packageName` resolves to `"yazi"` and takes part in the same check. The wrapper
package is always named `yazi-agent-wrapper`; only its command names follow
`packageName`. The contract check proves the rule
(`nix/hm-contract/refused.nix`, `proofs`).

### Skills

`agent.skills` follows the shape `programs.claude-code`, `programs.codex` and
`programs.opencode` use: an attribute set of skills, or one directory whose
subdirectories each become a skill.

```nix
programs.yazi-agent.agent.skills = {
  deploy-runbook = ./skills/deploy-runbook;            # a directory
  inline-skill = ''
    ---
    name: inline-skill
    description: Written by the module
    ---

    The SKILL.md body.
  '';
  snippet-file = ./skills/snippet/SKILL.md;            # a file
};
```

To install every subdirectory of one directory instead, assign the directory:

```nix
programs.yazi-agent.agent.skills = ./skills;
```

Each skill is installed as a symlink `skills/<name>` under `<configDir>`
(a directory links as itself, a file becomes `skills/<name>/SKILL.md` inside a
store directory, inline text is written into the store) and tracked by a
manifest for clean removal. Inline text must already start with YAML
frontmatter — the daemon skips a skill without it. Skills that an older
release installed under the state directory are migrated: the module reads the
old manifest, removes those links, and deletes the old manifest.

### MCP

`agent.mcp.servers` is generated into `config.json`'s `mcp` block at
activation, so the file is owned by Nix: hand edits are undone on the next
switch, and the daemon treats these servers as read-only. Bearer tokens
(`tokenFile`) and secret environment values (`envFiles.<VARIABLE>`) are
injected into `config.json` at activation from runtime files — the token
never enters the Nix store — and `config.json` is kept at mode `0600` while
they are injected.

With `enableMcpIntegration = true` the module also maps Home Manager's
`programs.mcp.servers` into the same block: `command`, `args`, `env` (literal
values into `env`, `{ file = ...; }` values into `envFiles`), `url` into
`endpoint`, and `enabled`. Your `agent.mcp.servers` win a name clash. A
programs.mcp server that uses `headers` is skipped with a warning naming it —
yazi's mcp block has no headers field — so declare such a server in
`agent.mcp.servers` instead, or drop the headers.

The module validates at evaluation what the daemon checks at start: a stdio
server needs `command` (an http or sse one needs `endpoint`),
`startupTimeout`/`callTimeout` are positive durations, `allowTools` and
`denyTools` are mutually exclusive with well-formed names, environment names
match `[A-Za-z_][A-Za-z0-9_]*`, and server IDs must not collide
case-insensitively.

#### Turning a managed MCP server off for a session

You can turn one off for the current daemon run with the TUI command
`/mcp disable <name>`, or from a terminal with
`yazi mcp disable --session <session-id> <name>` (a terminal command has no
session for the decision to apply to, so the bare form is refused).
`/mcp enable <name>` turns it back on, and `/mcp list` and `/mcp get <name>`
report the server as `Disabled` while it is off.

The decision lives in daemon memory only, never in a settings file: it applies
to the session that ran the command and to that session's subagents; a
different or newly started top-level session begins with the configured state
again; it is gone when the daemon restarts; and a session that declares its
own MCP connection under the same id still uses its own connection. A session
the server is turned off for cannot restart it either (`mcp.reload`,
`mcp.connect`, `mcp.reconnect` and `mcp.verify` are refused for that session),
because restarting the shared client would drop the live connection every
other session is still using. `/mcp remove <name>` stays refused for managed
servers, because removing one would have to write the read-only file.

### ACP agents

The built-in agents are `claude`, `codex` and `opencode`. An entry with
`enable = true` overrides the built-in profile of the same id or declares a
generic agent. `opencode` is the fallback default only when no agent is
enabled: as soon as you enable another agent without setting
`opencode.enable = true`, `opencode` is written disabled like `claude` and
`codex`. Every built-in left off is written `{"disabled": true}` into
`config.json`, so a user cannot start one that your configuration does not
want, with one exception: when nothing is enabled and `opencode` is not
declared off, `opencode` stays enabled and `default_agent = "opencode"` is
written; `claude` and `codex` are still disabled in that case. That fallback
installs no opencode package: a bare `/acp on` runs `opencode acp` from
`PATH`, so it only works when opencode is installed some other way (for
example `home.packages = [ pkgs.opencode ]`). Set
`agent.acp.agents.opencode.enable = true` to have the module install its
nixpkgs package and write its command path instead. One enabled agent becomes
`default_agent`. Two or more enabled agents and none marked
`agent.acp.agents.<id>.default = true` fails evaluation: mark the agent a bare
`/acp on` should select (at most one may be marked, and it must be enabled).
If you declare `opencode.enable = false` and enable nothing else,
`default_agent` is left out and `opencode` is disabled too, so `/acp on` needs
an enabled agent first.

The agent argv is derived, never user-set where a package can supply it:
opencode and generic agents get their package's executable plus `args` (a
generic agent needs `package` or `command`), claude and codex get their
`adapterPackage` as the command and
their CLI through `CLAUDE_CODE_EXECUTABLE` and `options.codex_path`, and an
explicit `command` is the escape hatch for an agent that is not packaged.

The built-ins default to their nixpkgs packages (`claude-code` with
`claude-agent-acp`, `codex` with `codex-acp`, `opencode`), so enabling an agent
is enough. When you enable more than one, mark the one a bare `/acp on` should
select with `default = true`:

```nix
programs.yazi-agent.agent.acp.agents = {
  claude.enable = true;    # claude-code is unfree: allow it in nixpkgs.config
  claude.default = true;   # what a bare `/acp on` selects
  opencode.enable = true;
};
```

Without these packages the daemon would look the CLI up on `PATH` and install
its pinned npm adapter, which needs Node.js and npm there; a NixOS user has
none of them. Set `package = null` (and `adapterPackage = null` for claude and
codex) to get that lookup back, for example when the CLI comes from npm or
Homebrew. Setting `command` clears the defaults.

Permission modes a user changes at runtime are written to `config.json` and
are replaced by your values on the next activation. Agent IDs must match
`[a-z][a-z0-9_-]{0,31}` and must not be one of the reserved ids (`yazi`,
`off`, `on`, `model`, `permissions`, `option`, `status`, `restart`, `new`,
`connect`, `disconnect`), which shadow `/acp` subcommands or yazi's own
model.

### Secrets

Do not put API keys or tokens directly in Nix option values: Nix values and
generated derivations are readable from the world-readable Nix store. Use
runtime paths supplied by sops-nix, agenix, or another secret manager:

```nix
secrets = {
  auth = config.sops.secrets.yazi-auth.path;
  notifications.ntfy = config.sops.secrets.ntfy-token.path;
};
agent.mcp.servers.github.tokenFile = config.sops.secrets.github-mcp-token.path;
```

`secrets.auth` is copied atomically (mode `0600`) to
`<state_dir>/auth.json`; the push tokens are merged into
`<state_dir>/notifications-credentials.json` under that file's own
cross-process lock, so the merge is safe while a daemon is running.

Only the file-based options keep a secret out of the Nix store. A value written
literally in a Nix option is part of the base configuration the module generates
(`yazi-config.json`, a store path that activation copies to `config.json`), so
do not put a token in `agent.providers.<name>.headers`,
`agent.mcp.servers.<name>.env`, `agent.acp.agents.<id>.env` or
`settings.plugins.<id>.env`. Where a file-based option exists, use it:
`agent.mcp.servers.<name>.tokenFile` and `.envFiles` (read at activation and
injected into `config.json`), `settings.store.token_file`,
`settings.web.key_file` and `settings.accounts.*.key_file`. Provider headers,
ACP agent environments and plugin environments have no file-based option:
providers and agents usually read their own credentials from their own config
or key file, and a plugin can be given the runtime path of a secret in `env`
and read the file itself.

### Accounts

`settings.accounts` declares API-key accounts, several per provider if you
like, and `settings.account_defaults` picks the one each provider starts on.
`key_file` is a runtime path from sops-nix, agenix or another secret manager;
the daemon reads the key when it uses the account and never copies it into
`auth.json`:

```nix
programs.yazi-agent.settings = {
  accounts = [
    { provider = "openai"; name = "work"; key_file = config.sops.secrets.openai-work.path; }
    { provider = "openai"; name = "home"; key_file = config.sops.secrets.openai-home.path; }
  ];
  account_defaults.openai = "work";
};
```

An `account_defaults` entry that names no declared account of its provider
fails evaluation (the daemon would refuse it at load, `config.validateAccounts`).

### Per-model compaction

`settings.models.<provider>/<model>.compaction` writes config.json's `models`
map, the managed form of the per-model compaction setting:

```nix
programs.yazi-agent.settings.models."anthropic/claude-sonnet-4-6".compaction = {
  threshold_percent = 70;
  summary_model = "anthropic/claude-haiku-4-5";
};
```

A field set there wins over the `model_compaction` preference (which
`pinned.model_compaction` can also lock) and both clients show it managed.
`threshold_percent` is 10–95; `summary_model` is `<provider>/<model>`, and
`null` uses the chat's own model. The daemon validates the block with the same
schema as the preference (`config.validateModels`,
`uiprefs.ValidateModelCompaction`), and the contract test holds the module's
output to it (`internal/surfaces/hm_contract_test.go`).

### The store

`settings.store` decides which yazi-store the daemon uses
([yazi-store.md](yazi-store.md)): `mode` (`"local"` or `"central"`), `url`,
and `token_file` — the runtime path of the central-store bearer token, never
the token itself. The file must be mode `0600` (or stricter): the daemon
refuses one other users can read, and a central-mode daemon needs it (or
`YAZI_STORE_TOKEN`) at start.

```nix
sops.secrets."yazi-store" = { };
programs.yazi-agent.settings.store = {
  mode = "central";
  url = "https://store.acme.dev";
  token_file = config.sops.secrets."yazi-store".path;
};
```

### The web chat

`settings.web` configures the web chat service (`yazi web serve`): `port`
(`null` keeps the default 44174), `https` (`null` automatic, `"off"`,
`"tailscale"`, `"files"`, `"local_ca"`), and `cert_file` / `key_file` for
`files` mode — paths only, never key material; the key must be `0600` (or
stricter) and the daemon refuses one other users can read. Automatic HTTPS
uses a Tailscale certificate when the machine has a tailnet DNS name with
HTTPS enabled, plain HTTP otherwise; an explicit value always wins.

```nix
sops.secrets."yazi-web-key" = { };
programs.yazi-agent.settings.web = {
  https = "files";
  cert_file = "/run/secrets/yazi-web.crt";
  key_file = config.sops.secrets."yazi-web-key".path;
};
```

### Themes

`ui.themes` accepts either a ready JSON file or a palette written in Nix. The
module expands the twelve semantic colours (`background`, `surface`,
`overlay`, `foreground`, `muted`, `dim`, `border`, `accent`, `success`,
`warning`, `error`, `info`) to every TUI token and writes `<name>.json` into
`<configDir>/themes`:

```nix
programs.yazi-agent = {
  ui = {
    themes.work = {
      palette = {
        background = "#1e1e2e"; # transcript background
        surface = "#181825";    # panels, tool boxes
        overlay = "#313244";    # selection, user-message background
        foreground = "#cdd6f4";
        muted = "#a6adc8";
        dim = "#6c7086";
        border = "#45475a";
        accent = "#89b4fa";
        success = "#a6e3a1";
        warning = "#f9e2af";
        error = "#f38ba8";
        info = "#89dceb";
      };
      colors.mdHeading = "#cba6f7";   # optional token override
      vars.toolDiffAddedBg = "#12351f";
    };
    theme = "work";
  };
};
```

`ui.theme` writes the wrapper's `YAZI_THEME` default; a `/theme` choice stored
by the user wins over it. `pinned.theme` beats both — the locked variant.

### SSH access from the sandbox

A local sandboxed session can reach the host's SSH setup only when the session
holds an SSH permission grant, and what it receives depends on the host:

- If an SSH agent is running on the host, the session shares the agent socket
  only. Private key files are never copied, no matter how this option is set.
- If the host runs no agent and `settings.sandbox_ssh_keys` is unset or
  `false`, the sandbox receives no private key material. The session is told
  that no agent is present and that the option can be enabled, or that a
  one-off command can run on the host instead.
- If the host runs no agent and `settings.sandbox_ssh_keys = true`, the daemon
  copies the private key files the user's `~/.ssh/config` points at via
  `IdentityFile`, plus the default key names (`id_ed25519`, `id_ecdsa`,
  `id_rsa`, and their hardware-token variants) into the session's sandbox SSH
  directory with mode `0600`. Only regular files inside `~/.ssh` are eligible,
  files above 1 MiB are skipped, and public `.pub` files are shared regardless
  of this option. The copied keys are removed when the SSH grant is revoked or
  the sandbox is rebuilt without it.

Passphrase-protected keys cannot be unlocked inside the sandbox: an encrypted
key is reported as such rather than silently failing at use time. The
enforcement lives in the daemon's SSH grant handling; the module only writes
the `sandbox_ssh_keys` key in `config.json`.

### Push tokens

Notification push tokens (ntfy, Gotify) are secrets and are **never** part of
`pinned.notifications` or `config.json`. Set them with
`secrets.notifications.<output> = <file>`; each file is read at activation and
merged into the state directory's notifications credential file
(`notifications-credentials.json`, mode `0600`) under that file's own
cross-process lock, so the merge is safe while a daemon is running and the
token never enters the Nix store. While `pinned.notifications` is set, this is
the only way to set a token, because the settings panel cannot write tokens
either.

### Why pin at all (the multi-machine case)

The point of managed settings is deployment: the same home-manager
configuration on a laptop, a desktop and a server can pin the compaction
switch, the steering mode, the default model pair and a deny rule for
`/data/**`, and every machine starts with those values and keeps them across
`/reload` and restart. A user on one machine can still tune every key you did
not pin, and un-pinning a key restores their own saved value on all of them.

## The config.json contract

Everything this module writes is read by the daemon's own loader, which
refuses a file it does not understand: config.json is decoded strictly (an
unknown key fails the load), every managed preference and the notification
settings object are validated at load, and MCP servers, managed sandbox rules,
the model catalog and the tool policy are checked when the daemon starts. A
module that writes a shape the daemon refuses leaves you with no running
daemon, so the module and the daemon are held together by tests on both
sides:

- `nix/hm-contract/fixture.nix` is a home-manager configuration that sets
  every option of the module to a valid, non-default value (with
  `mutableSettings = true`).
- `nix/hm-contract/default.nix` evaluates it and **runs the module's
  activation for real** in a scratch home directory (the mutableSettings merge
  over a pre-seeded `config.json`, the secret injection into config.json, the
  push-token merge, the keybindings, theme and credential installs), then
  collects the files it wrote with every `/nix/store` hash replaced by `HASH`.
  It needs no yazi build.
- The result is committed as `internal/surfaces/testdata/hm-contract`
  (`config.json`, `models.json`, `keybindings.json`, `AGENTS.md`, the
  generated theme, the two credential stores, the links and the file modes).
- `go test ./internal/surfaces/ -run TestHMContract` loads that golden through
  `config.Load` with an isolated home and state directory, then runs the
  checks the daemon runs at start (`mcpcontrol.New`, the managed-rule
  canonicalization and `permission.Store.SetManaged`, the tool policy,
  `serviceconfig.New` on `models.json`, `uiprefs.TLSPair`), parses the
  keybindings and the theme with the TUI's own loaders, and requires every
  file holding configuration or a secret to be mode `0600`. It also holds the
  key tables in `internal/surfaces` to the golden: every key the module
  writes must be one the daemon declares, and every key classified as typed
  for home-manager must actually be in the golden.
- `nix/config-keys.json` is the list of top-level `config.json` keys the
  settings block accepts; the drift test in `internal/surfaces`
  (`TestConfigKeysListMatchesConfigConfig`) holds it equal to
  `config.Config`'s json tags, so a new daemon field is red until the list is
  regenerated.
- The flake check `checks.<linux system>.home-manager-contract` regenerates the
  same output and diffs it against the committed golden, so the golden cannot
  go stale when the module changes. It also evaluates the configurations in
  `nix/hm-contract/refused.nix` (an unknown notification category, an
  `api_key` under settings, a server ID collision, reserved agent and MCP ids,
  an old option path, and many others) and fails if the module accepts any of
  them.

After changing the module, regenerate the golden from the repository root (on
Linux, or with a Linux builder) and run the Go test on it:

```sh
rm -rf internal/surfaces/testdata/hm-contract && cp -r --no-preserve=mode "$(nix build --no-link --print-out-paths 'path:.#legacyPackages.x86_64-linux.yazi-hm-contract')" internal/surfaces/testdata/hm-contract
go test ./internal/surfaces/ -run TestHMContract
```

A new option goes into `nix/hm-contract/fixture.nix` too:
`TestHMContractCoversEveryTypedKey` fails while a key the classification table
calls typed is missing from the golden.

## Upgrading

Every option that existed before the redesign fails evaluation with a message
naming its new home. Rename them:

| Old option | New option |
| --- | --- |
| `skills.<name>` | `agent.skills.<name>` |
| `themes.<name>` | `ui.themes.<name>` |
| `providers.<name>` | `agent.providers.<name>` |
| `mcps.<name>` | `agent.mcp.servers.<name>` |
| `keybindings` | `ui.keybindings` |
| `customProviders` | `agent.providers` |
| `mcpServers` (top-level alias) | `agent.mcp.servers` |
| `defaultConfigDir` | `configDir` |
| `stateDir` | `settings.state_dir` |
| `databasePath` | `settings.db_path` |
| `socketPath` | `settings.socket_path` |
| `credentialsFile` | `secrets.auth` |
| `provider` (the `{ id, model }` attrset) | `settings.provider` / `settings.model` / `settings.base_url` / `settings.default_effort` |
| `plugins` (the attrset, camelCase fields) | `settings.plugins` (named attrset, `config.json` field names) |
| `packages` | `settings.packages` |
| `python` (the `{ executable, uv, verify }` attrset) | `settings.python` / `settings.uv` / `settings.python_verify` |
| `tools` | `settings.tool_mode` / `settings.tool_allow` / `settings.tool_deny` |
| `sandbox.backend` / `.socket` / `.image` / `.bindings` / `.sshKeys` / `.extraDNS` | `settings.sandbox_backend` / `sandbox_socket` / `sandbox_image` / `sandbox_bindings` / `sandbox_ssh_keys` / `extra_dns` |
| `extraSettings` | `settings` directly (the config.json key names) |
| `settings.configDir` | `configDir` |
| `settings.themeDir` | removed: themes live in `<configDir>/themes` (`ui.themes`) |
| `settings.stateDir` / `databasePath` / `socketPath` | `settings.state_dir` / `db_path` / `socket_path` |
| `settings.credentialsFile` | `secrets.auth` |
| `settings.notifications.tokenFiles` | `secrets.notifications` (and the settings object is `pinned.notifications`) |
| `settings.preferences.<key>` | `pinned.<key>` |
| `settings.extra` | removed: write the keys directly under `settings` (config.json key names) |
| `settings.acp.agents.<id>` | `agent.acp.agents.<id>` |
| `settings.acp.agents.<id>.disabled` | `agent.acp.agents.<id>.enable` (the meaning is inverted: `disabled = true` becomes `enable = false`) |
| `settings.acp.defaultAgent` | `agent.acp.agents.<id>.default` |
| `settings.theme` | `ui.theme` (or `pinned.theme` to lock it) |
| `settings.rememberLastSelection` | `settings.remember_last_selection` |
| `settings.startOnFirstPrompt` | `settings.start_on_first_prompt` |
| `settings.contextWindow` | `settings.context_window` |
| `settings.azureDeployment` | `settings.azure_deployment` |
| `settings.azureAPIVersion` | `settings.azure_api_version` |
| `settings.accounts.*.keyFile` | `settings.accounts.*.key_file` |
| `settings.accountDefaults` | `settings.account_defaults` |
| `settings.models.<name>.compaction.{thresholdPercent,summaryModel}` | `settings.models.<name>.compaction.{threshold_percent,summary_model}` |
| `settings.provider.{id,model,baseURL,effort}` | `settings.provider` / `model` / `base_url` / `default_effort` |
| `settings.python.{executable,uv,verify}` | `settings.python` / `uv` / `python_verify` |
| `settings.tools.{mode,allow,deny}` | `settings.tool_mode` / `tool_allow` / `tool_deny` |
| `settings.agents.{maxDepth,idleTimeout}` | `settings.agents.max_depth` / `idle_timeout` (or `pinned.rlm_max_depth` / `rlm_idle_timeout` to lock) |
| `settings.sandbox.{backend,socket,image,bindings,sshKeys,extraDNS}` | `settings.sandbox_backend` / `sandbox_socket` / `sandbox_image` / `sandbox_bindings` / `sandbox_ssh_keys` / `extra_dns` |
| `settings.sandbox.permissions` / `permissionsExclusive` | `pinned.sandbox_permissions` / `sandbox_permissions_exclusive` |
| `settings.sandbox.permissions.*.resource` | `pinned.sandbox_permissions.*.resource_pattern` |
| `settings.web.{port,https,certFile,keyFile}` | `settings.web.{port,https,cert_file,key_file}` |
| `settings.store.{mode,url,tokenFile}` | `settings.store.{mode,url,token_file}` |
| `settings.integrations.*` / `refinement.*` (camelCase fields) | the same keys with the config.json snake_case field names |
| `settings.preferences.<key>` values (`compaction_threshold_percent`, `cost_display`, `profile_picture`, the notifications object, ...) | `pinned.<key>` with the same value |

Two behaviour changes come with the new tree:

- The built-in ACP agents are written explicitly: every built-in (`claude`,
  `codex`, `opencode`) that your configuration does not enable appears in
  `config.json` as `{"disabled": true}`, so a user cannot start an agent the
  installation does not want. The exception is `opencode` when nothing is
  enabled and you did not set `opencode.enable = false`: it stays enabled and
  `default_agent = "opencode"` is written. The module installs no opencode
  package in that case, so a bare `/acp on` needs `opencode` on `PATH`
  (`home.packages = [ pkgs.opencode ]`); setting
  `agent.acp.agents.opencode.enable = true` installs it instead.
  Otherwise an `agent.acp.agents.<id>.default = true` names the agent a bare
  `/acp on` selects, replacing `settings.acp.defaultAgent`; two or more
  enabled agents need one marked `default = true`.
- ACP permission modes a user changed at runtime are written to `config.json`
  and are replaced by your `permissionMode` values on the first switch after
  the redesign, exactly as every activation replaces them.

Also note two smaller changes: `mermaid` and the agents keys are written into
`config.json` only when you set them (previously the module always wrote its
defaults, `true`, `max_depth = 2` and `idle_timeout = "30m"`), and
`settings.plugins` entries now carry the daemon's `config.json` field names
(`timeout_ms`, `env_allowlist`, ...) with the plugin id taken from the
attribute name.
