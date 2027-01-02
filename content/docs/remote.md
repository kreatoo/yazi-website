# Yazi remote

`/remote` starts the web chat on TCP port `44174`. The chat is served by a separate process, yazi-web (`yazi web serve`), which the daemon starts and supervises - [The yazi web service](yazi-web.md) has the process model and its files. The browser talks to the daemon through yazi-web over an authenticated WebSocket bridge (`/api`) that forwards a fixed set of methods: session browsing, transcript loading, streaming, prompts and the message queue, approvals, global settings, workspaces, SSH endpoints, and the default model a new conversation would start on. `/remote stop` closes the server and every connected browser, and every browser socket is closed before the listener shuts down, so a stop followed by a start does not resurrect a session you just cut off. A plugin's web page (`/plugin-web/…`) is opened with a token that a stop clears, so reload the page after a restart; the browser stays signed in. A page token is bound to the paired browser that asked for it, expires after 12 hours, and dies with that browser's login, so a signed-out device cannot keep reading a plugin's page. The files are served through `os.Root` under the plugin's own directory, so a symlink that leaves it is refused instead of followed.

Every method the bridge forwards names the params it accepts and refuses any other key by name, so a page that thinks it changed something the bridge dropped hears about it instead of reading a success. `session.list` takes only `limit`, `session.rename` takes `session_id` and `name`, and `session.delete` takes `session_id`.

One of those refusals is worth calling out for a client that does not use this page's composer: in `session.prompt`, the message text goes in the `prompt` field and only images go in `parts`. The bridge refuses a `type:"text"` part by name (`validatePromptParts` in `internal/remoteui/api_image.go`), because the daemon prepends the prompt text to the content parts it stores, so a text part would send and store the draft twice. A third-party client that used to put text in `parts` must move it into `prompt`; images keep the `image` part shape the page sends.

The one exception is `plugin.call`: the bridge forwards its params unchanged, because the daemon's own handler validates them (`plugin` and `method` are required) and the bridge has no schema to narrow. `TestBridgeDispatchTableHasAHandlerForEveryMethod` (`internal/remoteui/api_sandbox_test.go`) fails if a name is ever added to the table without a handler. It is not a hole in the session rule: a paired browser is the user, so the daemon applies the same `authorizePluginCall` check it applies to the TUI's own plugin calls (`internal/tui2/app/root_events.go`).

`yazi --web` starts a session and opens the web chat without the TUI; it stops the server on Ctrl-C. `yazi --web -d` starts it and returns immediately, leaving the chat running in the supervised yazi-web process until `/remote stop`.

## Sending a message

A message that starts a turn shows in the chat at once. While yazi has not taken it yet (a first message waits for
the chat's sandbox and tools to start), the line under it says **Sending**, then **Starting runtime**, with the image
set-up when there is one (see "The first sandbox on Linux" in [sandbox.md](sandbox.md)). The terminal says the same
in its status row.

A slow or lost connection never counts as a refusal: the page asks again under the same request id, which the daemon
runs once, and the chat is kept. Only a real refusal gives the text back to the message box (and removes a chat that
was made for it). Stop works while a message waits.

A new chat is asked for in the same way, under a request id of its own, so a lost connection leaves one chat, not
none and not two.

## Curios in the web chat

A [curio](curios.md) is a page the agent publishes on its own port. When a
session publishes one, the transcript shows a curio card, and the header's
globe (with a count) lists the curios open in the session. Clicking a curio
opens it in the right-hand column beside the transcript, where a curio panel
offers copy link, open in a new tab and close. The column holds one panel at a
time, so a curio shares it with the side threads (`/btw`) and the subagent
panel. `/curios` opens the same list as the globe. The page reaches the
daemon through three bridge entries - `curios.session_list`,
`curios.session_url` and `curios.session_close` - and only those
(`bridgeMethods` in `internal/remoteui/bridge.go`, handlers in
`internal/remoteui/curios.go`). Each goes through `invokeSession`, so the call
names the session the browser is attached to, and `curios.session_url` has the
bridge inject the requesting browser's device id: the token it mints is bound to
that browser and dies when the browser is signed out (`RevokeDevice` in
`internal/remoteui/devices.go`). The page's side is in
`web/src/ui/header/CuriosButton.svelte` and `web/src/ui/panels/CuriosPane.svelte`.

**Curio ports follow this server's settings.** Curio listeners bind the same
interface as `remote_interface` and allow the same client ranges as
`remote_cidr`, even when `/remote` is not running, because both read the same UI
preferences (`curioConfig` in `internal/app/curio_host.go`). Loopback is always
allowed. So a curio is reachable from exactly the networks you already allow the
web chat from, and widening `remote_cidr` to `0.0.0.0/0` widens curios too. A
changed `remote_cidr` reaches curios that are already open, because every request
reads one policy snapshot; `/remote` itself still needs a restart. The port range
is separate (`curio_ports`, default `44175-44199`) and may not contain 44174, so
a curio never takes the web chat's port. `curio_ports` and the TLS pair have no
row in `/settings` or in this page's Settings panel; see
[Curios](curios.md#settings) for how to set them.

The web chat's own Content-Security-Policy gains `frame-src` for the curio
origins - the host this page was loaded from, on any port, over `http` and
`https` - and nothing else, so only a curio on this machine can be framed in the
panel (`curioFrameSources` in `internal/remoteui/curios.go`,
`TestServedChatPageCarriesTheCurioFrameSources`). A curio's own responses carry
`frame-ancestors` naming the web chat's ports on this host; a proxy **replaces**
whatever `frame-ancestors` the dev server sent, so an upstream
`frame-ancestors 'none'` cannot lock the panel out and an upstream
`frame-ancestors *` cannot widen who may embed it. The upstream's
`X-Frame-Options` is dropped for the same reason
(`mergeFrameAncestors` in `internal/curio/serve.go`). The Origin check on `/api`
and `/auth/pair` is unchanged: a page on another port of this host is still
refused, which is what keeps a curio from calling the bridge with your login
(`sameOrigin`, `TestAnotherPortOfTheSameHostCannotReachTheChat`).

The default interface is `0.0.0.0` and the default allowed client range is `10.0.0.0/8,172.16.0.0/12,192.168.0.0/16,100.64.0.0/10,127.0.0.0/8` - RFC1918 private networks, the CGNAT range Tailscale hands out, and loopback (`uiprefs.DefaultRemoteCIDR`, read by `remoteui.Start`). A client is allowed when its address is in **any** entry, so the default reaches a home or office LAN, a tailnet and this machine, and refuses a public address. **Remote CIDR** in `/settings` takes that comma-separated list; change it and **Remote interface** there, and restart `/remote` to apply changes. Every entry must be the interface's own address family (an IPv4 listener needs IPv4 ranges), and an entry that does not parse is refused by name rather than skipped. A single range still works, and `0.0.0.0/0` is how you ask for the old behaviour of allowing any IPv4 address: widening is a decision, not a default. The range limits source addresses, not listening interfaces, so binding `127.0.0.1` is still the narrowest choice.

`/remote pair` and `yazi --web` print a one-time link and a QR code, starting the server if needed; plain `/remote` only starts it and shows its address. A link works once, for 5 minutes.

After the code the link names up to three more addresses of this computer (`&at=…`) and the fingerprint of yazi's [app certificate](web-https.md#the-app-certificate) (`&key=…`). yazi Lite tries all of them and takes the one where the right computer answers, so the same code works at home and over Tailscale. A browser opens the first address and ignores the rest, and so do older versions of the app. Only IPv4 addresses the server listens on and `remote_cidr` allows are named: the Tailscale name and address first, then the address of your network. Those of containers and virtual machines are left out.

A phone that is already connected learns the addresses the next time it connects; it need not be paired again.

In the terminal the code is about 27 lines high. If it does not fit, make the window larger, or scan it under **Settings → Devices** in the web chat.

The link's **host** is picked by what another device can open, in this order: the address the SSH client actually reached the machine on, when there is one (see the next section); else the machine's own detected address (a globally-usable, non-loopback address of this machine, `firstReachableIP` in `internal/remoteui/remote.go`); else the listen address `/settings` pinned (`remote_interface`, `TestPinnedInterfaceIsTheLastResortLinkHost`). The bind never follows this choice: the daemon listens on `remote_interface` whatever the link says, so a pinned `127.0.0.1` with a routable machine address prints a link naming the routable address - right for a phone on your LAN, wrong until you widen the interface for it to answer. Its code sits in the URL fragment, so it never appears in a request line or a Referer; the page exchanges it at `/auth/pair` and removes it from the address bar. `yazi --web` opens your browser with one link and prints a second for another device.

## Pairing from an SSH session (VPN)

Say you are away from home and you SSH into this machine over a VPN (Tailscale, say) to start the web chat for the laptop in front of you. The old link named the machine's LAN address - when the interface is `0.0.0.0`, the default, the daemon picked one from its interfaces, `192.168.x.x` - which your laptop cannot reach, because it is not on that network. The link was correct as a *server* address and useless as a *destination*.

Now the link names the address you actually used. `sshd` records it in `$SSH_CONNECTION` (`client-ip client-port server-ip server-port`, the real OpenSSH field order), and `/remote start`, `/remote pair` and `yazi --web` read the server address - over Tailscale, your machine's VPN IP - and send it with the start request as the request's `advertise` value. The daemon puts that host in the link instead of its own pick, so a session like

```console
$ ssh taha@100.101.102.103
taha$ yazi
/remote pair
Sign in a browser with this link. It works once, for 5 minutes: http://100.101.102.103:44174/#pair=…
```

hands your laptop a link it can open. `yazi --web` prints one line saying so, `Link address from your SSH connection: <ip>`, right under the link. Over HTTPS with a certificate that does not cover that address, the link can name the certificate's name instead ([HTTPS](web-https.md)).

Only the link's **host** changes. The daemon still binds `remote_interface` exactly as before, and the allowed client ranges in `remote_cidr` are untouched, so the same addresses may attempt a pairing as before - the default list already includes `100.64.0.0/10`, the CGNAT range Tailscale hands out, alongside the private networks and loopback, so a laptop on the tailnet can both reach and pair. The one-time code, the QR code and the 5-minute life are unchanged; the extra `at` and `key` parts are described above.

The limits are where the address can come from:

- The daemon is long-lived and never sees `$SSH_CONNECTION`: sshd sets it only in the shell it started, so it is the TUI or `yazi --web` process that reads it (`remoteui.SSHAdvertiseHost`, called from the `/remote` Do effect in `internal/tui2/app/commands_misc.go` and from `webStartRequest` in `cmd/yazi-runtime/web.go`). That process no longer has to be the shell sshd started, and it no longer has to carry the variable itself. Whatever VPN or network the client came over, it asks these sources in order and takes the first that answers. Outside tmux, where the shell's own copy is sshd's and fresh:
  1. `$SSH_CONNECTION`, exactly as sshd left it in this shell.
  2. On Linux, the sshd process serving the command's own terminal, found by reading `/proc` only - nothing is executed. The scan matches the per-session sshd by its process title - `sshd-session: user@pts/N` on OpenSSH 9.8 and newer, `sshd: user@pts/N` on older builds - and reads the SSH connection variable out of the environment sshd built for that session (on stock OpenSSH it lives in the login shell that sshd forked, so the scan reads the session's children as well).

Inside tmux, where a pane's own copy may predate this login, the never-stale sources answer before it (`TestSSHAdvertiseHostScanBeatsAStalePaneEnv`):
  1. The same Linux sshd scan, over the terminal the *attached client* runs on: tmux names it (`tmux display-message -p '#{client_tty}'`, falling back to the first line of `tmux list-clients -F '#{client_tty}'` when that answers nothing). The sshd serving that client is the one attached right now, so its answer can never be another session's or an older login's.
  2. The tmux session environment (`tmux show-environment`, then the global one): `update-environment` refreshes `SSH_CONNECTION` there on every attach, so it names the client that attached last.
  3. The pane's own `$SSH_CONNECTION`, last: a pane created inside this login carries the current address; a pane whose environment predates the login leaves the older value in it, which is why both sources above run first.

  This is what fixes the common case: you SSH in over the VPN, `tmux attach` a session whose server was started by an earlier login, and run `/remote pair` or `yazi --web` in a pane. The pane has no `$SSH_CONNECTION` at all, so the link used to fall back to the machine's LAN address; now source 2 or 3 answers with the VPN address. Where no source exists - the daemon's own console, a cron job - the link still falls back to the daemon's own address, and a second SSH session's `/remote pair` carries that session's address and re-points the links, which is what the last bullet describes.
- A local forward - `ssh -L` or a ProxyJump that lands on `127.0.0.1` - is ignored, because a loopback address is nothing to hand another device; the link keeps the daemon's own host.
- `remote_cidr` still decides which browser may open the link. Advertising the VPN address does not widen who can connect; if your browser's address is outside the allowed ranges, pairing is refused exactly as before.
- The daemon still binds `remote_interface`. If you pinned it to `127.0.0.1` or one LAN address, the advertised link names the right destination but nothing is listening there yet - widen the interface (the `/settings` row, or the `remote_interface` preference) and the same link opens.
- An already-running remote keeps the link host it was started with; only a start or pair request carrying an explicit `advertise` changes it, so re-run `/remote pair` from the SSH session (or `yazi --web` there) after changing anything.

`TestRemotePairAdvertisesSSHAddress` and `TestRemotePairWithoutSSHAdvertiseOmitted` (`internal/tui2/app/commands_test.go`) prove the TUI sends the SSH server address as `Advertise` and omits it on a loopback forward, `TestWebStartRequestCarriesSSHAdvertise` / `TestWebStartRequestOmitsAdvertiseOnLoopback` (`cmd/yazi-runtime/web_test.go`) prove the same for the `yazi --web` request map, and `TestSSHAdvertiseHostInTmuxPaneViaClientTTY`, `TestSSHAdvertiseHostTmuxFallsBackToShowEnvironment` and their neighbours (`internal/remoteui/advertise_test.go`, against a fake `/proc` and a faked tmux runner) prove the layered sources - a tmux pane reaches the client's sshd session through tmux's own answer, the session environment answers when no client can be named, loopback is refused from every source, and `$SSH_CONNECTION` still wins when it is present - and on the daemon side `TestAdvertiseIPChangesLinkHostNotBind`, `TestAdvertiseIPv6IsBracketed`, `TestInvalidAdvertiseFailsBeforeBind` and `TestSecondStartRepointsAdvertisedHost` (`internal/remoteui/advertise_test.go`) prove the link moves while the bind stays, a hostname is refused, and a later start re-points an already-running remote.

Pairing gives the browser its own login, in an `HttpOnly`, `SameSite=Strict` cookie. It survives reloads and daemon restarts, and ends after 90 days without use. The web service keeps only a hash of it, in `web-devices.json` in the state directory ([The yazi web service](yazi-web.md)). The `/api` socket refuses a connection without a login, or from another site's page.

The login cookie is what stops a hostile page, not the Origin check. The cookie carries no `Domain` attribute, so it is host-only and a browser never sends it to another host name; `SameSite=Strict` keeps it off a cross-site request, and `/auth/pair` additionally needs a one-time code. A DNS-rebinding page therefore reaches the socket with no cookie and is refused, which is why the bridge does not keep a host allowlist: a hostname, a tunnel and `localhost` all have to work, and the cookie answers the same question without naming hosts.

A paired browser has your authority, not a plugin's: it can turn the sandbox off, approve permission requests, and add MCP servers, including a local program (stdio) that runs on this machine. Its `sandbox.requests.resolve` seat is scoped, not a passthrough: the call must name the session the browser is attached to, and the bridge refuses a request id that is not pending for that session (`internal/remoteui/api.go`, `pendingRequestIn`). Treat a pairing link and a signed-in browser like a shell login, and keep **Remote CIDR** to the networks you actually use when the server listens beyond localhost: the default already refuses public addresses, but `0.0.0.0/0` does not, and any entry you add is an address that may attempt to pair.

**Settings → Devices** lists the signed-in browsers (the Android app shows as "yazi Lite"), signs any of them out, and makes a link and QR code for a new one. In the TUI, `/remote devices` lists them and `/remote revoke <device id>` signs one out. A revoked browser is disconnected at once.

The web UI never downloads or installs updates. A new chat can run in any folder of the computer yazi runs on, as in the terminal: also on another disk, or a Windows drive such as `/mnt/d` under WSL. The exception is a credential store and anything inside it, which is refused: a session started there could read your keys through the ordinary file tools. The list is one place, `internal/secretpaths` (`Dirs`), and the same check guards every path that accepts a working directory: the web bridge, and the daemon's `session.create`, which is what the TUI, the CLI and `--cwd` all go through - so `yazi --cwd ~/.ssh` is refused for the same reason. It covers keys and keyrings (`~/.ssh`, `~/.gnupg`, `~/.local/share/gnupg`, `~/.local/share/keyrings`, `~/.password-store`), cloud and cluster tokens (`~/.aws`, `~/.config/aws`, `~/.azure`, `~/.config/azure`, `~/.kube`, `~/.config/gcloud`, `~/.config/doctl`, `~/.config/helm`), container registries (`~/.docker`, `~/.config/containers`, `~/.terraform.d`), forge, package-manager and database logins (`~/.config/gh`, `~/.config/git`, `~/.git-credentials`, `~/.npmrc`, `~/.pypirc`, `~/.config/pip`, `~/.pgpass`, `~/.my.cnf`, `~/.netrc`) and password-manager vaults (`~/.config/op`, `~/.config/1password`, `~/.1password`, `~/.op`, `~/.vault-token`, `~/.config/rclone`).

Yazi's own stores count too: the state directory (`$YAZI_STATE_DIR`, `$XDG_STATE_HOME/yazi` or `~/.local/state/yazi`, which holds `auth.json`, the transcript database and `web-devices.json`; `$YAZI_DB_PATH`'s directory counts too), the config directory (`$YAZI_CONFIG`'s directory, `$XDG_CONFIG_HOME/yazi` or `~/.config/yazi`), and the agent stores `~/.codex` and `~/.claude`. The comparison is by identity, not spelling, so `~/.SSH` is refused as well on a case-insensitive filesystem.

A directory that *contains* one of these is refused too (`~/.config`, `~/.local/share`), because a session rooted there reads `.config/gh/hosts.yml` and `.config/gcloud` with no prompt. `$HOME` itself stays allowed, and so does a directory whose name merely starts like an entry (`~/.ssh-notes`). The point is that a session is never *rooted* in a credential store, not that `$HOME` is unreadable: a session started in `$HOME` can still read all of them with the file tools, and an unsandboxed session's file tools are not confined to its working directory - the sandbox is the boundary, not this check. New endpoints are SSH endpoints validated by the same rules as `yazi endpoint add`.

The transcript's detail mode — the `Collapsed` / `Details` / `Expanded` control in the usage bar (and the shortcut in `/help`) — belongs to each client by default (**`chat_detail_per_client`**, a boolean ui preference whose default is `true`): the browser keeps its mode in its own `localStorage`, writes every change there, restores it on load, and neither adopts nor writes the daemon's shared `chat_detail` — so collapsing here no longer collapses the terminal, and each client resumes exactly where it was left. An answer that omits the key counts as `true` (the schema's default), so an older bridge cannot force the shared mode back on. Turning the switch off — `settings.set {"values": {"chat_detail_per_client": false}}` — opts every client back into the shared behaviour: the browser reads the mode through `settings.get`, writes it through `settings.set`, and a change here again reaches the terminal too. The decision is read in one place, `web/src/lib/detail.svelte.ts` `load()`, the only reader of `settings.get` on that path. The terminal's counterpart of the per-client mode is the `tui_chat_detail` preference, written by the terminal's own mode changes (`Ctrl+O` and its `/settings` Chat detail row) and applied at its next launch — see [harness-notices.md](harness-notices.md).

The transcript scrolls with `j`/`k` and the arrow keys, and `Home`/`End` jump to the oldest entry and back to the latest. Those keys belong to the transcript only while nothing is layered over it: with a dialog, a model/sandbox picker or a plugin panel open they go to that surface instead, so a modal is never scrolled out from under the reader and `Home` cannot arm the "load earlier history" paging behind it.

The composer runs slash commands. `/new` (start a new conversation), `/revert` (retract the last turn and put its text back in the draft) and `/help` (keyboard shortcuts) are the page's own. Every prompt template the daemon discovered — `$STATE/prompts`, a project's `.yazi/prompts` (or its pre-rename `.prime/prompts`), and packaged templates — appears in the same menu and is expanded by the daemon (`prompts.expand`) before the message is stored, so `/review src/app.ts` sends the template's text with its arguments substituted. A template that declares `parameters:` is expanded only when the typed arguments cover them, one positional argument per declared parameter (`/review src/app.ts` fills `focus`); with none, the composer names the missing parameter and leaves the line in the draft instead of sending a refusal to the daemon. Skills are not offered: invoking one runs host-side work, which the bridge does not expose.

`/new --name <name> -- <prompt>` creates the conversation with that name and sends the prompt as its first message; `/resume <id>` opens that conversation directly and, with no argument, opens the sidebar. `/model` and `/acp` both open the model seat — while an ACP agent runs the conversation that seat is the agent's own model list, and `/acp` lands on its agent pane. `/endpoint` opens the endpoint picker (which machine the conversation's tools run on), not the new-endpoint form, which lives in Settings. A command alias runs the command it names: `/clear` is `/new`, `/summarize` is `/compact`.

`/fork` copies the conversation up to just before the message you picked and opens the copy; `/clone` duplicates the whole conversation at its current position and opens that. `/name <name>` renames the open conversation and the header follows. `/export` downloads the conversation as one HTML file; the bridge refuses a document over 8 MiB rather than truncating it, and `/export` in the terminal writes the full one.

## Profile (`profile_name`, `profile_picture`)

The name and avatar the web chat shows at the foot of its sidebar are two UI preferences stored on the daemon, so every browser signed in to it shows the same profile. `settings.get` always carries both as snake_case strings (`""` when unset) and `settings.set` takes them in `values` like any other key, validated by `uiprefs.Validate` (`internal/uiprefs/schema.go`) before anything is written; one bad key refuses the whole batch.

- `profile_name`: at most 64 characters once surrounding whitespace is trimmed, with at least one visible character unless empty. Refused: control characters (newline, tab, DEL, C1), format characters (bidi overrides and isolates, zero-width characters including the joiner, the BOM, tag characters), line and paragraph separators, and private-use characters. The web trims before it writes; the validator refuses and never trims.
- `profile_picture`: `""` or a `data:image/png;base64,…`, `data:image/jpeg;base64,…` or `data:image/webp;base64,…` URL whose payload is strict padded base64 decoding to at most 48 KiB (49152 bytes) that begins with that format's magic number (`\x89PNG`, `\xFF\xD8\xFF`, `RIFF….WEBP`). The header is parsed too: the picture may declare at most 1024×1024 pixels, a truncated header is refused, and so is an animated image (APNG, animated WebP). SVG, `http(s)` URLs and any other media type or parameter are refused.

A daemon that predates the keys omits them from `settings.get` and refuses them in `settings.set` ("cannot be changed from the web chat"); the page then keeps the profile in this browser only, without an error. The terminal's `/settings` has no row for either key and ignores them (its table is the fixed `settingOrder` in `internal/tui2/app/commands_settings.go`, and `loadPrefs` reads named keys only), so the 48 KiB picture never appears there. The audit log records a plugin's `profile_picture` write as `[image N bytes]` (`internal/plugin/audit`, `TestLoggerReplacesProfilePicture`). Pinned by `TestProfileNameValidation` and `TestProfilePictureValidation` (`internal/uiprefs/profile_test.go`) and `TestAPIBridgeSettingsGetCarriesProfile`, `TestAPIBridgeSettingsSetWritesProfile` and `TestAPIBridgeSettingsSetRefusesBadProfile` (`internal/remoteui/api_web_profile_test.go`).

## Slash commands in the web chat

The composer runs a built-in command only when the daemon classifies it for the web; the classification itself, one row per built-in, is documented in [Web commands](web-commands.md). This section is what the page does with each kind.

The page runs these itself, with no daemon call: `/new`, `/revert`, `/help`, `/curios`, `/model`, `/acp`, `/sandbox`, `/endpoint`, `/settings`, `/theme`, `/mcp`, `/plugins`, `/login`, `/logout`, `/remote`, `/copy`, `/fork`, `/tree`, `/export`, `/btw`, `/scoped-models`, `/resume`, `/agents.md`, and `/speed`. `/speed [toggle|on|off]` toggles the usage bar's output tok/s reading — a browser-local preference stored beside the background and text size in `web/src/lib/appearance.ts`, on by default (the terminal's default) and flipped by a bare `/speed` or `/speed toggle`. It is a page command even against a daemon that still calls it terminal. `/agents.md` (formerly `/workspace-context`, which still works as an alias) opens the dialog that shows the instruction files — the project's `AGENTS.md` first among them — exactly as the model receives them; the daemon's method names do not change with the command's spelling.

`/btw` is keyboard-reachable end to end. Typing `/btw` opens the side threads panel; in the panel's list, **ArrowRight** and **ArrowLeft** move the selection between the session's side threads (clamped at the ends, no wrap) and **Enter** opens the selected one — the selection is the tab stop, so Tab reaches the list and every step after it stays on the keyboard. Opening the panel puts the caret on the list when threads exist (Enter opens the selected one) and in the question box when the list is empty; typing `/btw <question>` goes straight to the box, so asking, reading the answer and starting a follow-up all work without a pointer.

The composer recalls your own messages with **ArrowUp** and **ArrowDown**, the way a terminal line editor does: with the caret at the very start of an empty-or-typed draft, ArrowUp drops the previous sent message into the textbox and keeps walking back through the session's earlier messages; ArrowDown walks forward again, and past the newest hands the draft you started from back. Anywhere else — mid-text, a multi-line draft, a selection, or with a `@`/`/` palette open — the arrow keys keep their caret and menu meanings, and sending a message or editing the text ends the walk.

The right-hand column's width (side threads, curio or subagent panel) is the reader's: drag its left border, or focus it like a window splitter and use the arrow keys (Shift for a coarse step, `Home`/`End` for the range ends). The chosen width is stored in this browser (`localStorage`) and capped at half the viewport, so the conversation always keeps the other half; below the 1100px breakpoint the panel overlays the conversation instead and the drag handle stands down there.

The daemon runs these through `commands.run` and the page shows the result above the composer: every built-in the daemon classifies `action`, which includes `/refresh [provider]`, `/spec [list|show <id>|...]`, `/refine`, and `/preview <path>`. A long text answer (a file preview, `spec show`) renders in a scrollable monospace block; a short answer renders as one line. `/preview` resolves its path against the session's working directory and refuses one whose resolved real path leaves that project, so a paired browser token cannot read arbitrary files on the daemon's host; regular files only, size-capped, binary refused. The daemon-side subcommands and limits are in [Web commands](web-commands.md).

Anything the daemon classifies `terminal` stays terminal-only and the page says so instead of running it: `/share`, `/traces`, `/update`, `/nightly`, `/import`, `/quit`, `/exit`, `/back`, `/fullscreen`, and whichever `/spec` subcommand needs a terminal confirmation, if one does. The reasons are credentials, an external upload, a daemon update, or a surface only the TUI has; the page prints `/<name> is only available in the terminal` and leaves the draft in place.

Dropping files on the composer uploads them into the conversation's project, under `.yazi/uploads/`, and inserts their `@` reference into the draft. The browser never learns a dropped file's path, so the bridge writes the bytes itself: only the base name survives, an existing file is never overwritten, and one upload sends at most 10 MiB ([file sizes](#file-sizes)). The project is the destination because that is the tree the agent's sandboxed tools can read. Uploads are written on the daemon's own filesystem. A session running on an SSH endpoint has a remote working directory, so the bridge refuses its uploads with a clear error rather than writing the file on the wrong machine. The endpoint check fails closed: if the daemon cannot report the session's execution endpoint, the upload is refused rather than assumed local.

On the start screen there is no chat yet, so the page holds the dropped file and puts the reference it will have into the draft. Sending makes the chat, uploads into the folder the chat starts in, and then sends the message; a reference you deleted from the draft uploads nothing. If an upload fails nothing is sent, the text stays, and sending again writes only what is missing. The files are held by the open page: leaving the start screen or reloading drops them with the draft. With an SSH endpoint picked the drop is refused. The code is `web/src/lib/heldfiles.ts`; `web/tests/landingfiles_browser.test.ts` holds the order of the calls.

Pasting an image into the composer attaches it, the same way the terminal does. Press Ctrl+V (Cmd+V on a Mac) with a screenshot or a copied image file on the clipboard, or drag an image file onto the composer: the image appears as a thumbnail chip above the draft and an `[image #N]` placeholder lands where the cursor was, exactly like a TUI paste (see [Pasting images](pasting-images.md)). Send the message as usual: the images still referenced by the draft travel with the prompt to the model, through the same call the TUI uses, and the placeholder text is stored in the transcript so you can see where each image stood.

In the draft the `[image #N]` placeholder behaves as one attachment, not as text, exactly like the terminal's. The draft's own text is still the literal `[image #N]` - that is what is copied and sent - but you see it as a highlighted pill reading `Image 1`, `Image 2` and so on, with a small picture icon, so it is clear it is an attachment and not something you typed. Clicking that pill opens the picture full size, as does clicking its thumbnail chip above the draft; Esc, the ✕ or a click outside closes it, and focus returns to the draft.

The caret cannot land inside a token: moving with the arrow keys or clicking snaps across the whole token, and a selection that part-covers one grows to cover it whole. Backspace or Delete removes the token as one unit, and the ✕ on the chip removes its tokens the same way - but neither discards the image. The image becomes detached: it stays in the composer's memory, its chip hides, and it is not sent, yet an undo (Ctrl+Z, and redo) that brings the token text back binds the same image again and its chip reappears. Typing or pasting the literal `[image #N]` for a detached image re-attaches it too; a token with no remembered image stays plain text. A number is never handed to a different image while the old one is detached, so a re-attached token always shows the image it originally carried.

Only when the message is sent does the composer forget its images for good: the ones the sent text referenced went out with the message, and every detached one is discarded - after that, retyping `[image #N]` for them stays plain text and the image must be pasted again. The same discard applies to any detached image still remembered when the composer is cleared after a send. Moving a token to another place in the draft is done by cutting and pasting it (a textarea's own drag moves the raw text selection, so the token is kept whole by cut and paste instead).

Only PNG, JPEG, GIF and WebP images attach; anything else - including SVG - is refused with the reason. One image travels at most 10 MiB, and all images on one message together at most 14 MiB as they travel (they go out base64-encoded, so that is about 10.5 MiB of image files). A picture over that is made smaller in the browser instead of refused: its longest edge becomes 2000 px, which is what the daemon keeps of it for the model anyway (`DefaultLimits` in `internal/imageroute/resize.go`), and when the images of a message are too many bytes together, the largest are made smaller first. The file on your disk is not touched. An animated picture is never redrawn, and a picture that cannot be made to fit is left off with a notice; the draft and the other chips stay as they are (`fitPictures` and `shrinkPicture` in `web/src/lib/fitimages.ts`, `MAX_IMAGE_BYTES` and `MAX_MESSAGE_IMAGE_BYTES` in `web/src/lib/composerimages.ts`). A prompt and its images are one websocket frame, and the bridge reads at most 16 MiB per frame. At send the composer measures the whole frame - the image base64 plus the prompt text and the JSON around them - and refuses a message that would not fit with a notice (`promptFrameBytes` and `messageFrameRefusal` in `composerimages.ts`, called from `ui/composer/Composer.svelte`'s `submit`), so nothing the page can build overflows the limit. If a frame is over the limit anyway (an older or buggy page), the bridge answers it with an error frame naming the request - "the request is too large for one frame; remove an image or shorten the draft" - and keeps the connection, so the draft and the session survive. It closes the socket only when more than 32 MiB would be left unread after the 16 MiB it has already read - a frame that large cannot be resynchronised. A frame with 32 MiB or less left after the head is drained in full, so the connection survives it. The daemon's own image limit is 20 MiB, but no frame can carry that much. The terminal has no upload step, as it works on your files where they are; it does not yet make a large picture smaller, so it attaches up to the daemon's 20 MiB and refuses above that. If the conversation's model cannot accept images, the daemon routes the turn to its configured image-capable fallback model, or refuses the prompt with a clear error naming the model - the same rules the terminal lives under.

The placeholder numbers are shared with the terminal: a pasted image is stored in the conversation's own image cache on the daemon, and a token cut out of the terminal's draft - or typed by hand - shows its picture here too, and the other way round. A number the conversation's cache cannot answer (never put there, or discarded or evicted) stays plain text, and this conversation does not ask for it again - the daemon never reuses a number, so that answer is final. A failure that may clear, such as a timeout or a dropped link, is not treated that way: the composer asks again on the next edit, and a reconnect resets the small limit it keeps, so a failing link cannot turn into a request loop. The picture bookkeeping is per conversation: a number one conversation answered "not found" for is asked for again in the next one. A token whose number is implausibly long (more than nine digits) is treated as the text it is - the daemon's numbers never reach that size. How that cache works, what it keeps and for how long, is described in [The session image cache](image-cache.md).

Dropping files on the composer still uploads the non-image files into the conversation's project, under `.yazi/uploads/`, and inserts their `@` reference into the draft (on the start screen they are uploaded when you send, as above). The browser never learns a dropped file's path, so the bridge writes the bytes itself: only the base name survives, an existing file is never overwritten, and one upload sends at most 10 MiB ([file sizes](#file-sizes)). The project is the destination because that is the tree the agent's sandboxed tools can read. Uploads are written on the daemon's own filesystem. A session running on an SSH endpoint has a remote working directory, so the bridge refuses its uploads with a clear error rather than writing the file on the wrong machine. The endpoint check fails closed: if the daemon cannot report the session's execution endpoint, the upload is refused rather than assumed local.

Your own images are shown too. A prompt that carried images - pasted in the web or in the terminal - renders a small thumbnail where each `[image #N]` placeholder stands in your message bubble; click it to open the picture at full size, Esc or ✕ closes it. The image bytes are part of the transcript the page already receives, so no extra request is made, and a placeholder whose image is unavailable (an old transcript, or a stripped payload) falls back to showing the placeholder text. Copying a selection that crosses a thumbnail puts the placeholder text `[image #N]` on the clipboard for it, so the copied message still carries the image when it is pasted back into the composer or the terminal, and a thumbnail can be dragged out as the image file. A token that has no stored image to show (an old transcript, or a stripped payload) renders as the same `Image N` label; copying it still yields `[image #N]`.

A model can put an image in a reply. The page never loads a remote picture itself: its Content-Security-Policy allows images only from the page and from `data:` addresses (`img-src 'self' data:`, set in `internal/remoteui/remote.go` and pinned by `the CSP stays strict` in `web/tests/openui_images.test.ts`). A Markdown image `![alt](https://…)` is emitted as an `<img>` (`renderImage` in `web/src/lib/markdownimage.ts`), the policy blocks the request, and its error handler puts the alt text in its place; a `data:image/…` one is drawn from its own bytes. Only `http(s)` and `data:image/…` sources are considered at all - anything else degrades to its alt text.

An OpenUI `Image` or `ImageGallery` shows its real picture through the daemon instead: the page calls `image.fetch` through the bridge (`internal/remoteui/api_imagefetch.go`, the only bridge entry for it), the daemon downloads and checks the picture and answers a PNG, and the page draws that as a `data:` address, so the policy stays strict. The daemon, not the browser, connects to the picture's host, and that host still learns that the conversation was opened, when, and from the daemon's network address; an address the model wrote can also carry conversation data in its query string. That is why the **Load images in replies** setting asks before the first picture from each site loads. The settings, the limits and the tests are in [Pictures in replies](reply-pictures.md).

### File sizes

One upload sends at most 10 MiB. A file over that is gzipped by the page, where the browser can do it, and sent if the result fits. It may be at most 50 MiB unpacked, and it lands as it was, under its own name, with no `.gz`. The daemon unpacks it while writing it. A gzip stream that is broken, cut short, followed by other bytes, or unpacks to more than 50 MiB is refused and leaves no file, for example `upload: x.log is larger than 50 MiB unpacked`.

For another client of the bridge (a phone app), `files.upload` takes `session_id`, `name`, `data` (the bytes in base64) and, optionally, `encoding`:

```json
{"id":7,"method":"files.upload","params":{"session_id":"…","name":"x.log","encoding":"gzip","data":"H4sIAAAA…"}}
```

With `"encoding":"gzip"`, `data` is a gzip stream of the file; without the param it is the file itself; any other value is an error. The answer is `path`, `reference` (what to put in the message) and `size`, the size of the file as written.

The first frame on the socket, `bridge.hello`, carries the sizes in bytes: `"limits":{"frame":16777216,"upload":10485760,"upload_unpacked":52428800}`. A daemon that sends no `limits` is older: 8 MiB a frame, 4 MiB a file, and no `encoding`.

Four things to know when writing a client:

- Send a large request on a connection of its own. A browser or an app sends a message as one piece, so everything sent after it on the same connection, the reads that keep a live answer coming included, waits until it has arrived whole. The web page opens one for each `files.upload` and for pictures over 256 KiB (`ApiClient.alone` in `web/src/lib/client.ts`; `web/tests/client_alone.test.ts`, `web/tests/fitimages_browser.test.ts`). A client that does this must hold a Stop until a message going up on the other connection has arrived, unless that message is queued behind a running turn: a Stop that gets there first finds no turn to stop.
- Send large files one after another. A connection holds at most 48 MiB of requests that are over 256 KiB and not answered yet; one more is refused at once with the code `runtime_busy`, and can be sent again after an earlier answer arrives. Smaller requests are never refused for this, and the connection stays open.
- Do not escape `/` as `\/` in JSON if your writer lets you choose. It is accepted, but base64 can be mostly slashes (a white area of an uncompressed picture is), which would nearly double the frame.
- A large frame may take as long as your uplink needs: the connection stays open while its bytes keep arriving.

The code is `internal/remoteui/api_upload.go` and `holdFrame` in `bridge.go`; `TestAPIBridgeUploadTakesTenMiB`, `TestAPIBridgeUploadUnpacksGzip`, `TestAPIBridgeUploadLeavesNoFileForABadPayload`, `TestBridgeBoundsTheLargeRequestsItHolds` and `TestBridgeKeepsASocketWhoseMessageIsStillArriving` hold these rules.

## Background processes on an SSH endpoint

A session whose execution endpoint is an SSH host runs its background commands
through `remote.Manager` (`internal/process/remote`), one manager per session. It
is one of the five implementations of the shared process contract
(`internal/process/contract.go`) and passes the same conformance suite, so the
answers below are the contract's, not this backend's opinion.

- **The record lives on the endpoint**, under
  `<RemoteStateDir>/execution/<session>/`: `<id>.json` is the record and `<id>.log`
  the output. `process.output` and `process.tail` read the log over ssh, bounded
  by `MaxOutputBytes`, so `process.tail` cannot pull a whole log into the
  daemon's memory. `Status.OutputBytes` is the bytes the command produced, not
  the size of the window.
- **The shell is resolved on the endpoint, and only ever an absolute one.**
  `/bin/bash` first, then the first `bash` in an absolute `PATH` entry; a
  relative entry (an empty one, or `.`) is skipped, so a file named `bash` in the
  command's working directory is never run as a shell. With neither, or when the
  exec fails anyway (a dangling shebang, a directory), the launcher records exit
  127 with the reason instead of dying and leaving the record `running`. See
  [How yazi finds bash](shell-resolution.md).
- **A command's real exit code comes back.** The endpoint writes it once the
  command exits, so `process.status`, `process.wait` and the remote `bash` tool
  report the code the command actually returned rather than the ssh client's.
- **A kill that did not happen says so.** `process.kill` answers `killed: true`
  only when the process was observed gone. A kill it could not prove answers
  `process.ErrNotKilled`, and the remote `bash` tool's result carries
  `killed: false` with `kill_error` naming what went wrong - never `killed: true`
  for a process that may still be running (`TestRemoteBashReportsAFailedKill`).
- **The base directory is the endpoint's own.** A remote manager runs commands in
  its own working directory, so a request that names a path from this host is
  refused with an error naming both directories rather than run in the wrong one
  (`Manager.checkStartOptions` in `internal/process/remote/manager.go`). `processRequestCWD`
  (`internal/app/host_requests.go`) is what passes the endpoint's directory at
  every call site, including the interactive `!!` start.
- **An id is validated before it becomes a path.** The id reaches the manager from
  a host request, so it is caller-controlled; anything that is not 32 lowercase
  hex is answered `process.ErrUnknownProcess` without an ssh call
  (`validID` in `internal/process/remote/manager.go`). Without that, `"../<other-session>/<id>"` let one
  session read another's record and kill another's process.
- **A transient outage does not orphan a command.** The watcher that reports a
  terminal state retries `process.ErrUnavailable` at `RetryInterval` and ends only
  on a terminal result, an unknown id, or `Close`. An unknown id is reported as a
  [lost process](subagents.md#when-a-background-process-is-lost), never as an exit.
  After 30 minutes of silence it asks only every five minutes. The remote `bash` tool retries a
  dropped poll a bounded number of times and, when it gives up, stops the command
  it started and reports its `process_id` (`TestRemoteBashNeverAbandonsAStartedCommand`).
- **A transport failure is projected, not forwarded.** Every non-sentinel failure
  carries `process.ErrUnavailable` and a sentence about the endpoint; ssh's own
  stderr - host, port, banner - and any Python traceback from the endpoint program
  are replaced by one line (`Manager.run` in `internal/process/remote/manager.go`).
- **A start that fails does not leave a launcher waiting.** The command itself
  runs in a detached launcher on the endpoint, which waits for the record the
  start side publishes before it runs anything. That wait is bounded: if the
  record never appears - the start failed, its connection was cut, or the
  record's directory was removed - the launcher gives up after 30 seconds and
  exits without running the command, instead of waiting for ever. A start this
  side knows failed also writes `<id>.abort` on the endpoint, so the launcher
  stops at once rather than at the end of the bound; a start whose record *did*
  arrive is left alone, because the command is then running and stopping it is
  `process.kill`'s job. The bound is a bound, not a timeout on the command: a
  record that arrives after it (30 seconds, when the start side is that far
  behind) means the command does not run at all, and the start reports the
  failure it already had. Before this, a failed start left a launcher polling ten
  times a second for ever, with nothing left to address it
  (`TestLauncherGivesUpWhenItsRecordNeverAppears`,
  `TestRemoteFailedStartLeavesNoLauncher`).
- **One slow call is not a timeout.** A call that outlives `CallTimeout` carries
  `errCallTimeout`, deliberately not `context.DeadlineExceeded`, so
  `process.wait` cannot read a wedged ssh as "the command is still running and was
  left running" (`TestWaitDoesNotReportATimeoutForAWedgedBackend`, `internal/app/process_request_review_test.go`).

The endpoint switch (`session_settings.go`, `swapEndpointProcesses`) installs a
new manager only after everything that can fail has succeeded, and closes the old
one after the swap. A switch that fails therefore leaves the session on a working
manager rather than a closed one, and it holds the session's process gate
exclusively so no start can land between its `RunningCount` check and that close.

The chat serves HTTPS itself when you turn it on - a Tailscale certificate, your own certificate files, or yazi's local CA - and that is also what makes it installable as an app: [HTTPS and installing the web chat as an app](web-https.md). Over plain HTTP anyone able to watch the network can read the traffic and take over a login, so use HTTPS, a trusted LAN or a VPN. A TLS reverse proxy in front of it must pass `X-Forwarded-Proto: https` for the cookie to be marked `Secure` (`setDeviceCookie` in `internal/remoteui/devices.go`). Do not expose it directly to the public internet.
