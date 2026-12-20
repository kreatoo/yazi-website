# Home Manager module

The flake exports `homeManagerModules.default` and `homeManagerModules.yazi-agent`.
The option namespace is `programs.yazi-agent` because Home Manager already uses
`programs.yazi` for the unrelated terminal file manager.

Import the module through one of those attributes. It reads the flake's package
set from a module argument named `yaziFlake`, which the exported modules supply,
so a direct `import ./nix/home-manager.nix` must pass it explicitly:

```nix
imports = [ (import ./nix/home-manager.nix { yaziFlake = yazi; }) ];
```

```nix
{
  inputs.yazi.url = "git+https://src.krea.to/kreato/yazi";
  inputs.yazi.inputs.nixpkgs.follows = "nixpkgs";

  outputs = { home-manager, yazi, ... }: {
    homeConfigurations.me = home-manager.lib.homeManagerConfiguration {
      # ...
      modules = [
        yazi.homeManagerModules.default
        {
          programs.yazi-agent = {
            enable = true;
            package = yazi.packages.${pkgs.system}.default;

            skills = {
              project-helper = ./skills/project-helper;
            };

            providers.my-gateway = {
              baseURL = "https://llm.example.com/v1";
              models.my-model = {
                contextWindow = 200000;
                images = true;
                reasoning = true;
                reasoningLevels = [ "low" "medium" "high" ];
              };
            };

            mcps.github = {
              transport = "http";
              endpoint = "https://mcp.example.com";
              tokenFile = config.sops.secrets.github-mcp-token.path;
            };
            mcps.local = {
              command = "${pkgs.example-mcp}/bin/example-mcp";
              args = [ "serve" ];
              envFiles.API_TOKEN = config.sops.secrets.example-token.path;
            };

            keybindings = {
              "app.exit" = [ "ctrl+x" ];
            };

            settings = {
              configDir = "${config.home.homeDirectory}/.config/yazi-agent";
              provider = {
                id = "my-gateway";
                model = "my-model";
                baseURL = "https://llm.example.com/v1";
              };
              credentialsFile = config.sops.secrets.yazi-auth.path;
              packages = [ "example/package" ];
              agents = {
                maxDepth = 2;
              };
              sandbox = {
                backend = "runc";
                bindings = [
                  {
                    type = "filesystem";
                    source = "${config.home.homeDirectory}/datasets";
                    dest = "/data";
                    access = "ro";
                  }
                  {
                    type = "hostport";
                    source = ":8765";
                    dest = "127.0.0.1:9765";
                  }
                ];
              };
            };
          };
        }
      ];
    };
  };
}
```

## Secrets

Do not put API keys or tokens directly in normal Nix option values. Nix values
and generated derivations are readable from the Nix store.

Use runtime paths supplied by sops-nix, agenix, or another secret manager:

- `settings.credentialsFile` copies a complete Yazi `auth.json` into the state directory
  with mode `0600` during Home Manager activation.
- `mcps.<name>.tokenFile` injects a bearer token into `config.json` during
  activation.
- `mcps.<name>.envFiles.<VARIABLE>` injects a secret environment value
  during activation.

The generated non-secret base configuration can enter the Nix store. Secret
contents do not.

## Turning a managed MCP server off for a session

The `mcps` block is generated into `config.json` during activation, so the file
is owned by NixOS/Home Manager: hand edits are undone on the next activation,
and the daemon treats these servers as read-only. You can still turn one off
for the current daemon run with the TUI command

```
/mcp disable <name>
```

or from a terminal with `yazi mcp disable <name>`. `/mcp enable <name>` turns
it back on, and `/mcp list` and `/mcp get <name>` report the server as
`Disabled` while it is off.

The decision lives in daemon memory only, never in a settings file:

- it applies to the session that ran the command and to that session's
  subagents; a different or newly started top-level session begins with the
  configured state again;
- it is gone when the daemon restarts, so a fresh daemon starts with the
  configured state again, and it is forgotten when the session is deleted;
- a session that declares its own MCP connection under the same id still uses
  its own connection;
- a session the server is turned off for cannot restart it either: `mcp.reload`,
  `mcp.connect`, `mcp.reconnect` and `mcp.verify` are refused for that session
  (`service_handle.go`, `host_requests.go`), because restarting the shared
  client would drop the live connection every other session is still using. A
  session that kept the server on, and a request that names no session, are
  unaffected;
- `/mcp remove <name>` stays refused for managed servers, because removing one
  would have to write the read-only file.

`yazi mcp disable <name>` without `--session <id>` is refused, because a
terminal command has no session for the decision to apply to; pass
`yazi mcp disable --session <session-id> <name>` to scope it.

This is a behaviour change from earlier releases, which turned a managed
server off for every session when no session was named. The refusal is now
explicit: the command fails with the JSON-RPC error code `bad_request` and the
message "this connection's settings are read-only; enable and disable apply to
one session and its subagents, so the request must carry the session_id to
scope it to" (see `mcp.disable` in `internal/app/mcp_runtime.go`,
`requireMCPRuntimeSession`). To turn a managed server off daemon-wide, remove
it from the NixOS/Home Manager `mcps` block instead.

Three rules apply to plugins. A plugin that records this runtime-only decision
(through `mcp.disable`, which needs the `admin` grant) may only scope it to a
session it is bound to - and a plugin is bound to a session only when the
daemon dispatched session-scoped work to it for that session: a tool call, a
hook, a plugin command, or a seam/provider serving it
(`internal/app/plugin_session_bindings.go`). Naming a session in
`events.subscribe` filters which events it receives and does not bind it, and
neither does registering a tool for it. `/mcp enable` and `/mcp disable` apply
the same rule. A plugin cannot disable a user-configured connection (one
that comes from the daemon's settings file) at all through `mcp.disable`:
that change is daemon-wide and persists in the settings file, so it is a
client or admin act. And the disable of a managed server is a routing decision
only: the shared connection stays connected, because other sessions still use
it.

## Managed settings

Three blocks of the configuration are **managed** settings: values the daemon
always answers with and refuses to let a user change at runtime. They exist so
one home-manager configuration can pin how yazi behaves on every machine it is
deployed to, while a user keeps everything you did not pin:

- `settings.preferences` - one typed option per `/settings` preference (the
  keys `ui.preferences` stores, `internal/uiprefs`), plus `preferences.notifications`
  for the whole notification settings object;
- `settings.sandbox.permissions` and `settings.sandbox.permissionsExclusive` -
  sandbox permission rules.

### What "managed" means

A preference key you set here is written into config.json's `preferences`
object. From then on:

- reads (`ui.preferences`, the settings bridge, the notification settings) always
  answer with the configuration value, even if the user saved a different value
  from `/settings` or the web earlier;
- a write to a managed key is refused: `preference "traces" is managed by
  config.json (home-manager); change it there and reload`. The user's own saved
  value is **not** deleted - it stays in the daemon's store untouched. The
  same sentence answers every door a managed key can be written through, not
  just the settings panel: a single `/settings` write or a batch
  (`ui.preferences`), and `/traces on|off|manual` when `traces` is managed
  (`internal/app/traces_live.go`). One door only half-refuses: a model pick's
  saved-default batch (`session.settings`) is skipped while the default
  model pair is managed, but the session's own model still switches, and the
  answer carries a `note` field: *the session model changed, but the saved
  default pair (default_provider, default_model) is managed by config.json
  (home-manager) and was not updated; change it there and reload*
  (`internal/app/session_settings.go`, `managedDefaultNote`);
- the default model pair is all-or-nothing. `default_provider` and
  `default_model` are stored and removed atomically
  (`uiprefs.DefaultModelPair`, `internal/uiprefs/schema.go`), so a
  configuration that manages exactly one of them fails the daemon's load with
  `default_provider and default_model must be managed together: <set key> is
  managed but <missing key> is not` (`config.validateManagedPreferences`,
  `internal/config/config.go`) - and the module refuses a half-set pair at
  evaluation, before anything is written (`nix/home-manager.nix`
  `assertions`, pinned by the red cases in the `flake.nix`
  `home-manager-module` check). Without the rule, a managed model half would
  merge with a provider half the user still had stored, and new sessions
  would start on a pair nobody chose;
- removing the key from home-manager and switching again hands the row back: the
  daemon answers with the user's saved value again, or the built-in default when
  they never saved one.

Keys you do not set are ordinary user settings, exactly as before.

The same works for the notification settings object: while
`preferences.notifications` is set, `notifications.settings.put` is refused as a
whole and the panel shows the configuration's values. Its `matrix` is keyed by
category id (`sandbox`, `agent_blocked`, `agent_input`, `agent_done`,
`turn_finished`, `turn_failed`, `spec_review`, `usage_limits`; the list is
`notifyCategories` in `nix/home-manager.nix`) and output id (`browser`,
`terminal`, `ntfy`, `gotify`); the example above turns on `usage_limits`, the
plan-limit notification described in [usage.md](usage.md#the-usage-limits-notification),
which is off by default (`TestUsageLimitsCategoryIsOffByDefault`,
`TestValidateSettingsJSONAcceptsTheUsageLimitsRow` in
`internal/notify/usage_limits_test.go`). And for sandbox
permissions: managed rules are loaded read-only, are listed with a `managed`
flag, and can be neither edited nor revoked from a prompt dialog or a settings
panel. They join the store with the same precedence as any other global rule -
**a session-scoped grant still beats a managed global rule**, and a deny still
beats an allow - so a managed rule is not a superpower, just a rule you wrote.
A destination rule is read the way one you approve from the UI is stored: it is
canonicalized into the broker's `host:port` form, and a destination the daemon
cannot enforce (a `network.private` address without a port, for example)
refuses the daemon start or the reload and names the rule, instead of sitting
in the store inert. The rules live in the daemon's memory only and are never
written into `sandbox-permissions.json`, so removing one from your
configuration and switching again removes it for good, including after a
restart (`canonicalizeManagedGrants` and `refuseUnsafeManagedGrants` in
`internal/app/sandbox_permissions.go`, `Store.ReplaceSnapshot` in
`internal/permission/permission.go`).
With `sandbox.permissionsExclusive = true` the daemon also refuses *new*
global-scope grants from the UI (session and project scope still work), so
global permissions cannot drift from your configuration.

### Automatic compaction threshold

`settings.preferences.compaction_threshold_percent` pins the share of the
model's context window at which a background compaction starts: an integer from
`10` to `95`, `75` by default. The daemon computes the trigger as
`max(min(window * percent / 100, hard - 1), 1)` so the configured share never
reaches the blocking hard budget (`proactiveCompactionThreshold` in
`internal/app/compaction_summary.go`). A session can still override the global
value through `session.settings` (`compaction_threshold_percent`; resolved in
`internal/app/runtime_settings.go:runtimePreferences`), and the setting is
ignored for a model whose context window is unknown, exactly like the rest of
automatic compaction. While home-manager manages the key, the **Auto-compact
at** row in both clients is locked read-only until the key is removed and the
daemon reloads.

### Session cost

`settings.preferences.cost_display` pins how both clients word a session's
cost (the Appearance **Session cost** row, [usage.md](usage.md#session-cost)):
`"plan"` words it `plan` on a subscription and `$X + plan` for a session with
some billed calls, `"cost"` shows the money alone (the plan calls priced at
API prices) and `"cost_plan"` shows that money with ` (plan)` after it. The
daemon's default is `"plan"`; `null` leaves the row to the user.

```nix
programs.yazi-agent.settings.preferences.cost_display = "cost";
```

The module writes the value into config.json's `preferences` object
(`nix/home-manager.nix` `preferenceDefs`; the option is a `nullOr` enum that
follows `uiprefs.Validate`), and while it is set both clients lock the row
until the key is removed and the daemon reloads (the managed list reaches the
web through `settings.get`, `TestAPIBridgeSettingsGetCarriesManagedList` in
`internal/remoteui/api_web_test.go`; the web row's managed state is pinned in
`web/tests/cost_display.test.ts`). The daemon refuses a runtime write with the
ordinary managed sentence: `managedPreferenceRefusal`
(`internal/app/ui_preferences.go`), pinned by
`TestManagedPreferenceWinsLocksAndReleases`
(`internal/app/managed_preferences_test.go`).

### A runnable example

```nix
programs.yazi-agent = {
  enable = true;
  settings = {
    provider = {
      id = "my-gateway";
      model = "my-model";
    };
    preferences = {
      compaction_enabled = true;
      compaction_threshold_percent = 80;
      steering_mode = "one-at-a-time";
      default_provider = "my-gateway";
      default_model = "my-model";
      notifications = {
        outputs.ntfy = {
          enabled = true;
          server = "https://ntfy.example";
          topic = "yazi-private-topic";
          titlesOnly = true;
        };
        matrix.turn_finished.ntfy = true;
        # opt in to the 90% / 100% plan-limit notification (off by default)
        matrix.usage_limits = { browser = true; ntfy = true; };
        awayOnly = true;
        quietHours = {
          enabled = true;
          start = "23:00";
          end = "08:00";
          tz = "Europe/Berlin";
        };
        agentRatePerHour = 12;
      };
    };
    sandbox = {
      permissions = [
        {
          permission = "filesystem.read";
          resource = "/data/**";
          decision = "deny";
          comment = "no dataset reads";
        }
      ];
      permissionsExclusive = true;
    };
    notifications.tokenFiles.ntfy = config.sops.secrets.ntfy-token.path;
  };
};
```

### Where the value lives and when it applies

home-manager writes config.json **at `home-manager switch`**. The daemon reads
config.json **at start and on `/reload`**; there is no watcher and no reload
hook. A switch therefore never restarts your running daemon: the changed values
take effect when the user runs `/reload`, or at the next daemon restart. Until then the old configuration still applies.

### Managed vs overlapping plain options

Several settings already have a plain option that writes a *default* into
config.json. Those stay. The precedence is the same in every case: managed
preference > value the user saved from /settings > plain config key > built-in
default.

| Managed preference | Plain option writing the config key | Notes |
| --- | --- | --- |
| `default_provider` + `default_model` | `settings.provider.id` / `settings.provider.model` | Set the pair as one (both keys or neither); the pair is stored/removed atomically. A batch clearing both halves means "unset": new sessions fall back to `settings.provider`. A half-set pair fails the daemon load and the module evaluation. A `settings.provider.model` without `settings.provider.id` is refused at evaluation too (the module assertion); a provider without a model is a legitimate pin the daemon resolves from that provider. |
| `rlm_idle_timeout` | `settings.agents.idleTimeout` | The config key is the base the /settings row paints; the managed preference overrides it and the row locks. |
| `rlm_max_depth` | `settings.agents.maxDepth` | Same shape. |
| `mermaid` | `settings.mermaid` | Use one, not both: the managed preference beats the config key, which beats the built-in `true`. |

`settings.speed` is not lockable: it is a footer default and the readout is
per-session.

### Pictures in replies

Two preferences decide whether an OpenUI `Image` or `ImageGallery` in a reply
shows its real picture ([Pictures in replies](reply-pictures.md)):

- `settings.preferences.load_images_in_replies`: `"ask"`, `"on"` or `"off"`.
  Unset, the daemon's default `ask` applies: a site's pictures load after the
  user allows that site.
- `settings.preferences.image_hosts`: a list of sites whose pictures load
  without asking. Each entry is a lowercase host (punycode for international
  names) or an IP address (IPv6 in brackets), with `:port` only for a port that
  is not the default; at most 200. The module joins the list with `,` into the
  one string the daemon stores.

```nix
programs.yazi-agent.settings.preferences = {
  load_images_in_replies = "ask";
  image_hosts = [ "upload.wikimedia.org" "www.gstatic.com" ];
};
```

The options are typed in `nix/home-manager.nix` (`load_images_in_replies` is an
enum, `image_hosts` a `listOf` matching `[]a-z0-9_.:[-]+`, joined in
`preferencesJSON`); the daemon validates the joined string the same way the
settings rows do (`ValidateImageHosts` in `internal/uiprefs/image_hosts.go`,
`TestImageHostsPreferenceValidates`), and `internal/surfaces/surfaces.go` lists
both keys as typed home-manager options. While `image_hosts` is managed, the
user cannot add a site from a reply: the daemon answers "the allowed image
sites are managed" (`TestImageFetchManagedHosts` in
`internal/app/image_fetch_test.go`), and both clients drop the **Load from**
button. Listing a site here never lets the daemon fetch from a private or
loopback address; that check has no exception.

### Push tokens

Notification push tokens (ntfy, Gotify) are secrets and are **never** part of
`preferences.notifications` or config.json. Set them with
`settings.notifications.tokenFiles.<output> = <file>`; each file is read at
activation and merged into the state directory's notifications credential file
(`notifications-credentials.json`, mode `0600`) under that file's own
cross-process lock, so the merge is safe while a daemon is running and the token
never enters the Nix store. While the notification settings object is managed,
this is the only way to set a token, because the panel cannot write tokens
either.

### Why pin at all (the multi-machine case)

The point of managed settings is deployment: the same home-manager
configuration on a laptop, a desktop and a server can pin the compaction
switch, the steering mode, the default model pair and a deny rule for
`/data/**`, and every machine starts with those values and keeps them across
`/reload` and restarts. A user on one machine can still tune every key you did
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
  every option of the module to a valid, non-default value.
- `nix/hm-contract/default.nix` evaluates it and **runs the module's
  activation for real** in a scratch home directory (the secret injection
  into config.json, the push-token merge, the keybindings, theme and
  credential installs), then collects the files it wrote with every
  `/nix/store` hash replaced by `HASH`. It needs no yazi build.
- The result is committed as `internal/surfaces/testdata/hm-contract`
  (`config.json`, `models.json`, `keybindings.json`, the generated theme, the
  two credential stores, the links and the file modes).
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
- The flake check `checks.<linux system>.home-manager-contract` regenerates the
  same output and diffs it against the committed golden, so the golden cannot
  go stale when the module changes. It also evaluates the configurations in
  `nix/hm-contract/refused.nix` (an unknown notification category, a plugin
  sandbox key the daemon does not know, an `https` profile picture, half a
  curio TLS pair, an MCP server with both tool filters, and others) and fails
  if the module accepts any of them.

After changing the module, regenerate the golden from the repository root (on
Linux, or with a Linux builder) and run the Go test on it:

```sh
rm -rf internal/surfaces/testdata/hm-contract && cp -r --no-preserve=mode "$(nix build --no-link --print-out-paths 'path:.#legacyPackages.x86_64-linux.yazi-hm-contract')" internal/surfaces/testdata/hm-contract
go test ./internal/surfaces/ -run TestHMContract
```

A new option goes into `nix/hm-contract/fixture.nix` too:
`TestHMContractCoversEveryTypedKey` fails while a key the classification table
calls typed is missing from the golden.

What the contract found and the module now does:

- config.json stays `0600` after `mcps.<name>.tokenFile` and `envFiles` are
  injected. Before, the injection rewrote it with the default umask (`0644`),
  so the file holding the MCP secrets was world-readable. The notifications
  credential lock file is created `0600` as well, like the daemon creates it.
- `settings.preferences.profile_picture` must be a
  `data:image/png`, `data:image/jpeg` or `data:image/webp` base64 URL (at
  most 48 KiB decoded and 1024x1024 pixels). An `https` URL was accepted by
  the module and refused by the daemon at load.
- `settings.preferences.notifications.matrix` takes only the daemon's
  categories (`sandbox`, `agent_blocked`, `agent_input`, `agent_done`,
  `turn_finished`, `turn_failed`, `spec_review`) and outputs (`browser`,
  `terminal`, `ntfy`, `gotify`); `spec_review` was missing.
- The string preferences with a fixed shape are typed by that shape:
  `rlm_idle_timeout` (a Go duration, `"0"` or `"off"`), `curio_ports`
  (`MIN-MAX`) and `curio_tls_cert`/`curio_tls_key` (absolute paths, set
  together). `mcps.<name>.startupTimeout` and `callTimeout` must be positive
  durations.
- MCP server names, custom provider IDs and ACP agent IDs must have the shape
  the daemon accepts, an MCP server cannot set both `allowTools` and
  `denyTools`, and a `stdio` server needs `command` (an `http` or `sse` one
  needs `endpoint`).

## Themes

`themes` accepts either a ready JSON file or a palette written in Nix. The
module expands the twelve semantic colours below to every TUI token and writes
`<name>.json` into `settings.themeDir` (or `settings.configDir/themes` when that
option is unset):

```nix
programs.yazi-agent = {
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
    # Optional overrides after the palette is expanded:
    colors.mdHeading = "#cba6f7";
    vars.toolDiffAddedBg = "#12351f";
  };
  settings.theme = "work";
};
```

`vars` names reusable variables, `colors` names token colours, and `export`
adds background tokens for consumers outside the TUI. A `themes.<name>` path
still works for a complete JSON file you manage elsewhere.

## Main options

- `skills`: named skill directories installed into Yazi’s global skill directory.
- `themes`: named themes linked into `settings.themeDir`, or
  `settings.configDir/themes` when that option is unset. Each entry is a JSON
  path or a `palette` written in Nix; see [Themes](#themes).
- `settings.theme`: initial interface theme. A `/theme` choice stored in the
  database wins over it.
- `settings.themeDir`: directory of custom theme JSON files, exported as
  `YAZI_THEME_DIR`. It defaults to `settings.configDir/themes`.
- `keybindings`: native action-to-key-list mappings written as `keybindings.json`;
  see [Keybindings](keybindings.md) for the syntax, the replace-a-default
  semantics, and the full default table. Listing an action replaces all of its
  default keys, so `keybindings = { "app.exit" = [ "ctrl+x" ]; }` moves exit to
  `Ctrl+X` and retires `Ctrl+D`/`Ctrl+Q`.
- `settings.provider`: selected provider ID, model ID, and compatible API base URL.
  `id` and `model` default to empty, the daemon's own default: a new session
  then starts from the provider and model the newest session used, and from
  `openai` when there is none. Earlier versions of the module wrote
  `openai`/`gpt-4o-mini` here even when you set nothing, which pinned every
  new session to that pair; set them explicitly if you relied on it.
- `providers`: local provider/model catalog metadata.
- `mcps`: stdio, HTTP, or SSE MCP declarations. `transport` defaults to the
  daemon's own choice: `stdio` when `command` is set, `http` otherwise (the
  module used to write `stdio` for every server, so an endpoint-only server
  became a stdio server without a command and the daemon did not start). Set `mcps.<name>.bindToSandbox = true`
  for a loopback HTTP(S) endpoint that sandboxed processes must reach directly.
- `settings.plugins`: subprocess plugins and sandbox requirements. A plugin's
  `sandbox` takes exactly `filesystem` and `network` (booleans); any other
  name is refused at evaluation, because the daemon refuses it when it loads
  config.json.
- `settings.packages`: Yazi capability packages.
- `settings.python`, `settings.tools`, and `settings.sandbox`: runtime settings. `settings.tools.mode` is one of `""` (all tools), `all`, `custom` or `disabled`, and `settings.sandbox.backend` one of `runc`, `seatbelt` or `""` (no sandbox); other values are refused at evaluation, since every session would fail on them. `settings.python.executable` defaults to the packaged `python3`, because a host-mode session runs its kernel with a host interpreter and NixOS keeps none on `PATH`; set it only to override, and leave it empty for that default rather than writing `python3`.
- `settings.sandbox.bindings`: local Linux `runc` bindings. `filesystem` maps an
  absolute host path to an absolute sandbox path (`access` is `ro` or `rw`);
  `hostport` maps `localhost`/`127.0.0.1` ports and generates the relay path
  automatically. `bindToSandbox` MCP ports are added to the same relay.
- `settings.sandbox.sshKeys`: opt-in sharing of private SSH keys with local
  sandboxed sessions. See [SSH access from the sandbox](#ssh-access-from-the-sandbox).
- `settings.sandbox.extraDNS`: Docker-like DNS server IP list for local `runc`
  sandboxes; when set, these replace the default sandbox resolver in the
  generated `/etc/resolv.conf`.
- `settings.rememberLastSelection`: start a new session from the provider, model, and effort the previous session settled on, instead of `settings.provider`. It is the `remember_last_selection` key in `config.json` and defaults to on. Disable it to always follow configuration.
- `settings.provider.effort`: default reasoning effort for new sessions (`low`, `medium`, `high`, and any level the model advertises). A level the selected model does not advertise falls back to `low`, and a model without reasoning keeps no level instead of failing the session. It is the `default_effort` key in `config.json` and the `--thinking` flag overrides it.
- `settings.startOnFirstPrompt`: keep the session runtime cold until the first submitted prompt. Opening the TUI then builds no Python kernel and unpacks no sandbox image; those start with the first message. While a launch session holds no message it is also left out of session listings. Explicit targets (`--continue`, `--resume`, `session new`) still start their runtime as usual.
- `settings.speed`: show the footer output tok/s readout by default. It writes the `speed` key in `config.json` and defaults to on. `/speed` toggles the readout for the current session without changing the configured default.
- `settings.mermaid`: render ` ```mermaid ` fences as drawings in the terminal UI (see [Mermaid diagrams](mermaid.md)). It writes the `mermaid` key in `config.json` and defaults to on. A value the user saved from the "Mermaid diagrams" row in `/settings` overrides it for that user. The web UI always renders diagrams and ignores this option ([Mermaid diagrams in the web UI](mermaid-web.md)).
- `settings.agents.maxDepth`: recursive-agent depth limit. Public depth is root `0`, child `1`, and grandchild `2`; the default is maximum depth `2`. Live fan-out is intentionally unbounded and has no settings option.
- `settings.agents.idleTimeout`: how long an idle subagent may sit before the daemon suspends its runtime — the actor, kernel and sandbox are released while the identity and history stay, and a message or parent wake revives it. It applies to every subagent the daemon owns, defaults to `30m`, and writes the `agents.idle_timeout` key in `config.json`; `"0"` or `"off"` disables the sweep. A value the user saved from the "Subagent idle" row in `/settings` overrides it.
- Context files: an `AGENTS.md`, `CLAUDE.md`, or `GEMINI.md` in the configuration directory applies to every session and is part of the system prompt. Place it next to the generated `config.json` (`settings.configDir`, or `~/.config/yazi` by default); no option is needed. Project files are read from the filesystem root down to the session directory and arrive as the first append-only user notice of the session, outside the cached system prompt, so a changed project file is re-sent rather than rewriting the prefix. Each file enters the prompt under a `## <path>` heading and the files are concatenated rather than merged, so a rule can be attributed to its source. A directory contributes one file, in the order `AGENTS.md`, `AGENTS.MD`, `CLAUDE.md`, `CLAUDE.MD`, `GEMINI.md`; the first name present wins, the same precedence Prime Agent uses. `--no-context-files` disables both kinds.
- `settings.extra`: escape hatch for config fields not yet typed by the module.
- `settings.configDir`: directory containing the generated `config.json` and optional `models.json`. The module exports `YAZI_CONFIG` for this path.
- `settings.stateDir`, `settings.databasePath`, and `settings.socketPath`: persistent runtime locations. Unless separately overridden, the database and socket follow `settings.stateDir`; `auth.json`, `skills/`, `.home-manager-skills`, and `keybindings.json` are also managed beneath it.

## SSH access from the sandbox

A local sandboxed session can reach the host's SSH setup only when the session
holds an SSH permission grant, and what it receives depends on the host:

- If an SSH agent is running on the host, the session shares the agent socket
  only. Private key files are never copied, no matter how this option is set.
- If the host runs no agent and `settings.sandbox.sshKeys` is `false` (the
  default), the sandbox receives no private key material. The session is told
  that no agent is present and that `settings.sandbox.sshKeys` can be enabled,
  or that a one-off command can run on the host instead.
- If the host runs no agent and `settings.sandbox.sshKeys` is `true`, the
  daemon copies the private key files the user's `~/.ssh/config` points at via
  `IdentityFile`, plus the default key names (`id_ed25519`, `id_ecdsa`,
  `id_rsa`, and their hardware-token variants) into the session's sandbox SSH
  directory with mode `0600`. Only regular files inside `~/.ssh` are eligible,
  files above 1 MiB are skipped, and public `.pub` files are shared regardless
  of this option. The copied keys are removed when the SSH grant is revoked or
  the sandbox is rebuilt without it.

Passphrase-protected keys cannot be unlocked inside the sandbox: an encrypted
key is reported as such rather than silently failing at use time. Every share
or refusal records an audit entry with the key file names only — never key
contents. Set the option with:

```nix
programs.yazi-agent.settings.sandbox.sshKeys = true;
```

It writes the `sandbox_ssh_keys` key in `config.json` and is read on every
configuration reload. The enforcement lives in the daemon's SSH grant
handling (internal/app); the Home Manager module only writes the setting.

The former flat names (`customProviders`, `mcpServers`, `defaultConfigDir`,
`provider`, and the other runtime-setting options) remain compatibility aliases.
Home Manager emits rename warnings so configurations can migrate gradually.
