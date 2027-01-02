# Curios

A **curio** is a web page the agent publishes for you. The agent writes a static
site in its workspace, or starts a dev server inside its sandbox, and asks yazi
to put it on the network. Yazi serves each curio on **its own port**, so the page
is its own browser origin and is served from `/`: a Vite or Next dev server with
absolute asset paths and HMR websockets works, and so does a folder of HTML
files. You open it in a side panel of the web chat, or from a link the terminal
prints.

Curios are unrelated to yazi's internal content-addressed artifact store
(`internal/artifact`). That store holds images and tool output for the agent; a
curio is a live HTTP endpoint for your browser, and it is gone when the daemon
stops.

## What a curio is

There are two kinds:

- **static** - a directory in the session workspace, served read-only. The entry
  file (`index.html` by default) answers `/`, a directory answers with its own
  entry file, and there are no listings. Files are opened through `os.Root` on
  that directory, so `..` and a symlink out of it are refused rather than
  followed. Only `GET` and `HEAD` are served, and a single file over 512 MiB is
  refused. `http.ServeContent` answers the rest, so `Range` and
  `Last-Modified` work (`staticHandler` in `internal/curio/serve.go`). On an SSH
  endpoint the endpoint's own agent serves the folder with the same handler
  (`staticsite.Handler` in `internal/staticsite`), so the files stay on that
  machine.
- **proxy** - a reverse proxy to a port the agent's own server listens on inside
  the sandbox, websockets included. This is how a framework dev server is
  published (`proxyHandler` in `internal/curio/serve.go`). With no sandbox on an
  SSH endpoint, the port is on the endpoint's own loopback instead (see
  [Curios over an endpoint](endpoints.md#curios-over-an-endpoint)).

Each one gets a public port out of a configured range (default
`44175-44199`), and its own URL such as `http://192.168.1.5:44180/`. The host in
that URL follows `remote_interface`: with the default `0.0.0.0` it is this
machine's first non-loopback IPv4 address (or `127.0.0.1` when there is none),
and with one specific address it is exactly that address, so a listener bound to
`127.0.0.1` never advertises a LAN name nothing listens on
(`curioConfig` in `internal/app/curio_host.go`,
`TestCurioLinkHostFollowsABoundInterface`).

The port is the origin, so a curio's JavaScript and its `localStorage` /
IndexedDB are its own: one curio cannot read another's, and neither can read the
web chat's page. Cookies are the exception, because the browser scopes them by
host and not by port: every cookie for this machine is sent to every curio's
port. That is why the daemon's own cookies are stripped on both paths - see
[Security model](#security-model).

A curio is **not durable**. Curios live in daemon memory only: there is no store
table and no migration, so restarting the daemon kills every curio. The session
transcript keeps the history - a `curio` session event is published whenever a
curio opens, closes or dies, and it goes through the normal replay path - but the
listener is gone.

## Opening one

### In the web chat

When a session publishes a curio, the web chat shows a card for it in the
transcript, and the header's globe lists it. Clicking a curio opens it in a
**side panel** in the right-hand column, beside the transcript: an iframe on the
curio's own origin. The panel's header carries three buttons - copy the link,
open it in a new tab, and close the panel. Escape closes the panel too, as long
as the keystroke reaches the chat page: a key typed while the iframe has focus
belongs to the framed site, not to the chat. Closing the panel does not close
the curio; the globe menu's **Close** does, and it tells the agent.

The panel opens by itself only when no other curio panel is already open: a
second curio published while you are looking at the first joins the list, and
the globe menu is where you switch to it (`note` in
`web/src/lib/curios.svelte.ts`). The panel, the `/btw` side threads and the
subagent panel share the right-hand column, and opening one closes the others.

Every link the page uses - the panel's iframe, "copy link" and "open in new tab" -
gets one adjustment on the way in: when the chat itself was opened as `localhost`
or as an IP literal, the link's host is moved onto that same host (`frameURL` in
`web/src/lib/curio.ts`, called from `linkFor`). That is what makes the panel work
when the daemon advertised a LAN address but you are reading the chat on
`127.0.0.1`.

Over HTTPS a DNS name is moved too: the chat and the curio serve the same
certificate, so the name you opened the page on is one the certificate carries
and the curio's Host check accepts. That is what makes the panel work with
Tailscale, where the certificate is for the `*.ts.net` name and the daemon may
advertise a LAN address. On plain HTTP a DNS name is left alone, because there
is no certificate to accept it: opening an HTTP chat by a DNS name leaves the
panel unable to frame the curio. Use `localhost`, an IP address, or turn HTTPS
on. With an explicit `curio_tls_cert`, make sure its names include the one you
open the chat on, or the moved link fails the certificate check.

If you open the chat by an address the certificate does not cover - an IP
address while the chat's certificate is the Tailscale `*.ts.net` one - the chat
page itself loads only after a certificate warning, and the panel cannot work:
the link is moved onto that address (an address host always is), and the
browser then refuses the frame's certificate. "Open in new tab" fails the same
way, because it gets the same adjusted link. A link the daemon minted still
works where the panel is not involved: the terminal's `/curios` link (Enter)
opens the curio, because the daemon named a host the certificate covers. Open
the chat by a name the certificate covers instead - the tailnet name,
`localhost`, or an address the certificate carries (the local CA covers every
interface address) - or install a certificate that includes the address.

When the page is HTTPS and the curio is still HTTP - one created before HTTPS
was turned on - the browser refuses to frame it as mixed content. The panel then
says so in one sentence and offers **Open it in a new tab** instead of showing an
empty frame. Reopen the curio (from `/curios` or the globe) to get an HTTPS
listener.

The iframe is sandboxed with `allow-scripts allow-same-origin allow-forms
allow-popups allow-modals`. That combination is safe here only because the frame
is a *different* origin: it keeps its own storage and scripts and still cannot
touch the chat page. The web UI's Content-Security-Policy admits frames from the
host the page was served from, on any port, and nothing else, so a curio on
another machine cannot be framed (`curioFrameSources` in
`internal/remoteui/curios.go`).

`/curios` (alias `/curio`) opens the list from the header's globe button, the
same list the globe shows (`web/src/ui/header/CuriosButton.svelte`). A row shows
the title, what backs it and its port. Clicking a row opens it in the panel; its
trailing controls open it in a new tab, copy its link, and close it. Closing from the web
chat is a user close: the agent is told, and the listener stops.

### In the terminal

`/curios` in the TUI opens a picker over the same list. **Enter** prints the
curio's link in the transcript, **Ctrl+X** closes the selected curio, and
**Escape** cancels (`internal/tui2/app/commands_curios.go`; the keys are the
resolved `tui.select.confirm`, `app.agents.delete` and `tui.select.cancel`
bindings, so a rebind renames them in the panel's hint). The terminal never opens
a browser for you: copy the link, or click it in your terminal.

A curio that opens while you are watching also prints a line in the transcript
with its link, and one that closes prints a line naming the reason
(`curioEvent` in `internal/tui2/app/root_events.go`). A daemon that predates
curios answers "unknown method", and every terminal surface then says the daemon
does not serve curios instead of showing an error.

## The link

The link is a **token link**: it carries a random 32-byte secret in the query
string. The curio exchanges it for a cookie on its own origin and redirects
(`303`) to the same path without the token, so the secret leaves the address bar
and the history entry (`authorized` in `internal/curio/serve.go`).

- The token is valid for **12 hours** (`curio.LinkTTL`). It is not single-use:
  every use before it expires sets the cookie again.
- A paired browser keeps up to **two** live links, and asking again while the
  newest one has more than half its life left returns that same link
  (`linkReuseWindow`). "Copy link", or the same curio opened in a second tab,
  therefore never kills the link the panel is showing; only a third link, added
  when the first two are old, drops the oldest (`mintToken` and
  `evictTokensLocked` in `internal/curio/entry.go`). A terminal link is not
  bound to a browser, so the TUI keeps up to **8** of them and drops the oldest
  (`maxUnboundTokens`).
- A token dies at its expiry, when the curio closes, when the daemon shuts down,
  and when the browser it was minted for is signed out of the web chat
  (`RevokeDevice` in `internal/remoteui/devices.go`). The cookie it set stops
  working at the same moment, because the cookie's value *is* the token: the
  curio checks it against its live token map on every request, so a cookie whose
  token was revoked is a `401`, not a cached page.
- Opening the bare URL without a token or cookie answers `401` with a small page
  telling you to open the curio from `/curios`.

## How the agent publishes

The agent reaches curios through the Python kernel, like every other harness
capability:

```python
curios.ports(limit=None)                                           # free ports in the range
curios.create(path, title=None, entry=None, public_port=None)      # a static directory
curios.expose(port, title=None, open_path=None, public_port=None)  # a sandboxed port
curios.check(id, path=None, method=None, max_bytes=None)           # fetch one page back
curios.list()                                                      # this session's open curios
curios.close(id)                                                   # close one
```

`create`, `expose` and `close` answer with one curio record (`id`, `session_id`,
`kind`, `title`, `public_port`, `url`, `open_path`, `target_port`, `root`,
`state`, `closed_by`, `created_at`); `ports` answers `{ports, min, max}`, `list`
answers `{curios: [...]}`, and `check` answers `{url, status, headers, body,
truncated, elapsed_ms}`. A record never carries a token: a token is minted per
browser, by the daemon, when you ask for a link. An id looks like `c-mfrggzdf`.

The same six are host methods (`curios.ports`, `curios.create`, `curios.expose`,
`curios.check`, `curios.list`, `curios.close`), with the session taken from the
caller and never from the params. Their params are strict snake_case and an
unknown key is refused (`internal/app/hostschema/schema.go`).

`curios.check` fetches one page through the same handler a browser uses, with
only the token check bypassed and the peer reported as loopback - so it sees the
Host rule, the cookie stripping, the proxy rewrites and the static confinement
exactly as a browser would. The client-address rule is the one thing it cannot
test, because the check is the daemon talking to itself. It returns the status,
the response headers, an excerpt of the body (16 KiB by default, 256 KiB at
most, with `truncated` set when there was more) and how long it took, and it
gives up after 30 seconds. Use it instead of guessing why a page looks wrong -
but read it as "the page renders", not as "the user's link works": the one thing
it skips is the token, so a `200` here says nothing about whether a browser's
link or cookie is valid.

### A dev server, end to end

The interesting case is a dev server, because on macOS the sandbox has to allow
the listening socket first. On Seatbelt the grant is compiled into the profile
when it is approved, and applying it replaces the session's runtime - which kills
whatever the agent already started. So the order matters: **ask first, then
start the server, then expose it.** On `runc` no grant is needed (see
[Limits](#limits)), so skip step 1.

```python
# 1. Seatbelt only: ask for the listening socket. The resource is a loopback
#    address and port, never another machine's host:port.
await request_access(
    permission="network.listen",
    resource="127.0.0.1:5173",
    reason="serve the preview site for the user",
)

# 2. Start the server inside the sandbox. It must bind loopback: the proxy dials
#    127.0.0.1 inside the sandbox, not a LAN address.
handle = await bash("python3 -m http.server 5173 --bind 127.0.0.1", background=True)

# 3. Publish it. The port is the sandbox port; the public port is chosen for
#    you, or you can ask for one from the range.
curio = await curios.expose(port=5173, title="Preview")
print(curio["url"], curio["public_port"])

# 4. Look at what a browser would get, without a browser.
page = await curios.check(curio["id"], path="/")
print(page["status"], page["truncated"], page["body"][:400])
```

`curios.expose` refuses a port on a Seatbelt session that has no active
`network.listen` grant for exactly that port, and its error says to ask before
starting the server - the grant cannot be applied after the fact without killing
the server you just started (`RequireListenGrant` in
`internal/sandbox/network_listen.go`). Only a standing grant counts: a one-time
approval is recorded and enforces nothing, so it is refused with that reason.

`open_path` is the first path the panel and the link open, default `/`. Publishing
a server whose app lives at `/app` with `open_path="/app"` makes both the panel
and the printed link land there.

### A static site

For files the agent wrote, no permission is involved: the directory is inside the
session workspace, which the sandbox already allows.

```python
site = await curios.create(path="site", title="Report")
print(site["url"])
```

`path` is workspace-relative and must be a directory that resolves inside the
workspace - an absolute path, a file, or a link that leaves the project is
refused with the reason (`curioStaticRoot` in `internal/app/curio_host.go`).
`entry` picks the file served at `/` (`index.html` by default).

### Choosing a public port

`curios.ports(limit=5)` lists free ports in the range, with the range's bounds.
`limit` is optional: 5 ports by default, never more than 64 (the Python facade
accepts 1-64 and refuses anything else before the call leaves the kernel).

A `public_port` you ask for must be inside the range and free; otherwise the call
fails with up to five free ports listed, so the agent can retry with one of them
instead of guessing (`bindPort`/`freePorts` in `internal/curio/manager.go`,
`TestPortBusyReturnsPortErrorWithFreeAlternatives`). When the range is exhausted
the error says so and lists nothing.

The port the daemon chooses is not reserved until the listener is bound, so two
curios created at the same moment cannot pick the same port: probing and binding
are serialised.

### Closing

`curios.close(id)` closes one curio and reports `closed_by: "agent"`. Curios also
close on their own:

| Reason | When | Agent told |
| --- | --- | --- |
| `user` | you closed it from `/curios` in the web chat or the TUI | yes |
| `session_end` | the session was stopped or deleted | no - the session is gone |
| `upstream_exit` | a proxy's server stopped answering (ten seconds of failed dials) | yes |
| `endpoint_lost` | an SSH endpoint's machine stayed unreachable for ten minutes (`ErrMachineLost` in `internal/curio/curio.go`) | yes |
| `runtime_rebuild` | the session's runtime was replaced, so its proxy targets are gone | yes |
| `daemon_stop` | the daemon is shutting down | no - nothing survives the restart |

A close the agent did not ask for and that leaves a session to tell is delivered
as a follow-up notice naming the curio and the reason, so the agent does not keep
pointing you at a page that is no longer there (`publishCurioChange` and
`curioClosedNotice` in `internal/app/curio_host.go`). A notice for a session with
no live runtime is parked and delivered when it next runs. `daemon_stop` is
deliberately silent: a follow-up queued then would be recovered as a turn on the
next start, waking every session about a curio from a daemon that no longer
exists (`TestDaemonStopDoesNotQueueACurioNotice`).

Only proxy curios close on a runtime rebuild: a static curio serves files from
the workspace, not from the runtime, so it survives one.

## Settings

| Key | Default | What it does |
| --- | --- | --- |
| `curio_ports` | `44175-44199` | the public port range, as `min-max` |
| `curio_tls_cert` | empty | certificate file; with the key set it wins over the web chat's certificate |
| `curio_tls_key` | empty | key file; the pair is what turns HTTPS on for every curio |
| `remote_interface` | `0.0.0.0` | the interface curio listeners bind to |
| `remote_cidr` | private networks + loopback | which client addresses may reach a curio |

The listener policy **follows the web chat's settings**, even when the web chat is
not running: `remote_interface` is the bind address and `remote_cidr` is the list
of allowed client ranges (`curioConfig` in `internal/app/curio_host.go`). Loopback
is always allowed. So a curio is reachable from exactly the networks you already
allow the web chat from - a home LAN, a tailnet or this machine by default - and a
public address is refused.

`remote_interface`, `remote_cidr`, `curio_ports` and the TLS pair are rows in
the terminal's `/settings` panel. The **Curio ports** row takes the same
`min-max` text the preference stores and refuses a value the daemon would
refuse, with the rule named and nothing written. The **Curio TLS pair** row asks
for the certificate and then the key, prefilled with what is stored, and writes
both paths in one `ui.preferences` batch: leaving one of the two empty refuses
the whole write, so the row cannot strand a half pair the way writing the two
keys apart could. Clearing both paths is how you go back to plain HTTP. The
rows live in the terminal's settings table (`internal/tui2/app/commands_settings.go`,
pinned by `TestCurioPortsRowWritesAndRefuses`,
`TestCurioTLSPairRowWritesBothPathsTogether` and
`TestEveryTUIPreferenceHasASettingsRow`).

The web chat's Settings panel has no row for any of the curio keys by decision:
a browser token must not change which public ports or certificate files the
daemon serves curios with (`internal/surfaces/surfaces.go`, the `curioReason`
note). Set them from the terminal rows, or through the daemon's own
`ui.preferences` method - one JSON-RPC line does it:

```sh
echo '{"jsonrpc":"2.0","id":1,"method":"ui.preferences","params":{"name":"curio_ports","value":"45000-45010"}}' \
  | yazi --mode rpc
```

`yazi --mode rpc` reads one JSON-RPC request per line and forwards each to the
daemon over its socket, starting it if it is not running (`runRPC` in
`cmd/yazi-runtime/automation.go`, `connect` in `cmd/yazi-runtime/main.go`). The
reply's `result` is the merged preference document, and a value the daemon
refuses writes nothing and comes back as an `error` that names the rule - the
same handler the terminal's `/settings` rows write through
(`handleUIPreferences` in `internal/app/ui_preferences.go`).

`curio_ports` must be `MIN-MAX`, both ports 1024-65535, at most 1024 ports wide,
and must not contain `44174` - the web chat's own port, whose login cookie is not
scoped by port (`ParsePortRange` in `internal/uiprefs/schema.go`,
`TestCurioRangeMayNotContainTheWebUIPort`). Each TLS path must be absolute
(`Validate`). Storing one half of the pair is allowed - you have to be able to
set the second one - but the listener policy refuses to build from half a pair,
so curios keep the policy they already had instead of silently serving plain
HTTP after you asked for HTTPS (`TLSPair`, `TestCurioTLSHalfPairIsRefused`).

A change reaches the curios that already exist where it can: the allowed client
ranges and the framing origins apply to live curios at once, because every
request reads one policy snapshot. A renewed certificate is picked up by open
curios too: each handshake asks the certificate source for the current pair. A
change between HTTP and HTTPS applies to curios created afterwards - an open one
already has its listener, so reopen it (`SetConfig` in `internal/curio/curio.go`).

TLS follows the web chat: with neither `curio_tls_cert` nor `curio_tls_key` set,
a curio is HTTPS exactly when the chat is, and serves the chat's certificate.
The web process records what it serves in `web-tls/state.json`; the daemon reads
that file and the named pair directly, as the same user, so the private key
never crosses a socket or an RPC answer. All three chat modes are followed -
files, the local CA and Tailscale - and a renewal is picked up without a restart.
If the chat is HTTP, curios are HTTP. If the chat is HTTPS but its certificate
cannot be had, the curio is HTTP and the panel says so (see above).

An explicit pair wins: with both `curio_tls_cert` and `curio_tls_key` set, every
curio listener serves that pair instead, at TLS 1.2 or above, the link is an
`https://` URL and the cookie is `Secure`. The DNS names in the certificate are
also what the Host check below accepts, so a certificate for `dev.example.lan`
lets you reach a curio as `https://dev.example.lan:44180/`. When the certificate
does not cover the advertised host, the link uses the certificate's first DNS
name instead - the listener still binds `remote_interface`, so keep that at
`0.0.0.0` (the default) or on an address the certificate covers, or the name
will not reach it. A certificate that does not load fails the create with the
reason rather than falling back to HTTP (`newEntry` in
`internal/curio/manager.go`, `TestBadTLSCertificateFailsTheCreate`).

## Security model

A curio is a page the agent wrote, served to your browser from a port on this
machine. The rules that keep that from becoming a hole:

- **One port per curio.** Each curio is its own origin, so a curio's JavaScript
  cannot reach another curio's DOM or storage, and it cannot read the web chat's
  page. The daemon's `/api` and `/auth/pair` refuse a request whose `Origin` is
  another port of this host (`sameOrigin` in `internal/remoteui/devices.go`,
  `TestAnotherPortOfTheSameHostCannotReachTheChat`), so a curio page cannot drive
  the bridge with your login even though the browser does send the cookie
  (cookies are not scoped by port).
- **The daemon's cookies never reach a curio's server.** Because cookies are not
  scoped by port, a browser sends every cookie for this host to every curio. The
  proxy therefore strips every request cookie named `yazi_*` - other curios'
  cookies and the web chat's login included - and drops upstream `Set-Cookie`
  headers with that prefix, so a dev server is never handed the daemon's
  credentials and cannot plant one in your browser. Both directions use one
  predicate, which lowercases the name first, and the request side filters the
  raw header so a malformed pair a lenient upstream would still parse is removed
  too (`isYaziCookie`, `stripCurioCookies`, `dropCurioSetCookies` in
  `internal/curio/serve.go`; `TestYaziCookieFiltersAgreeOnCase`,
  `TestStripCurioCookiesRawHeader`).
- **A token, then a cookie.** The link carries a random token bound to one
  browser (or to no browser, for a terminal link). The curio sets
  `yazi_curio_<id>`: `HttpOnly`, `SameSite=Lax`, `Path=/`, `Secure` under TLS.
  The token dies at 12 hours, on close, on shutdown, and when the browser that
  owns it is signed out of the web chat.
  Lax rather than Strict because the token link is followed from another
  origin, and Strict withholds the cookie on the `303` back to the curio, so a
  freshly exchanged link answered "This curio is private". Lax sends the cookie
  on that top-level `GET` and nothing else: a cross-site `POST`, frame,
  websocket or subresource request still carries none, and a foreign page
  cannot read the response (the curio is another origin). The one thing a
  foreign site gains is the ability to navigate you to an authenticated `GET`
  on the curio - the same thing clicking a link to it does - so a curio's
  backing server must keep `GET` free of side effects, as HTTP says it should.
- **No cookie, no page.** A request without a valid token or cookie gets a small
  `401` page. There is no directory index and no file listing to walk.
- **Host header must be a name we expect.** The `Host` must be an IP literal,
  `localhost`, or a DNS name from the configured TLS certificate. A page that
  resolves its own hostname to this machine - DNS rebinding - is refused
  (`hostAllowed` in `internal/curio/serve.go`,
  `TestHostHeaderRebindingRefused`). This is also why a curio is reachable by a
  DNS name only under a certificate that names it.
- **Client address must be allowed.** The client IP must be loopback or inside
  `remote_cidr` (`clientAllowed`, `TestClientCIDRGuard`).
- **The proxy is narrow.** It rewrites `Host` and a websocket `Origin` to
  `localhost:<target_port>`, strips hop-by-hop headers and any `X-Forwarded-*` a
  client sent (then sets its own), and never follows a redirect on the server
  side. It drops the upstream's `X-Frame-Options`, and it **replaces** the
  upstream's `frame-ancestors` directive with the web chat's origins on this
  host - an upstream `frame-ancestors *` cannot widen who may frame the page, and
  an upstream `frame-ancestors 'none'` cannot lock the panel out. Every other
  directive the upstream set is kept (`mergeFrameAncestors`,
  `TestMergeFrameAncestorsReplacesUpstream`).
- **Static files stay inside the directory.** They are opened through `os.Root`
  on the curio's directory, and the directory itself is opened through the
  workspace, so a component swapped for a symlink between the check and the open
  is refused rather than followed (`openStaticRoot` in
  `internal/curio/manager.go`, `TestStaticRootSymlinkSwapIsRefused`).
- **Plugins have no access.** The agent's `curios.*` methods are `internal` on
  the plugin surface, so no grant reaches them, and the user methods
  (`curios.session_list`, `curios.session_url`, `curios.session_close`) are
  user-only *and* refuse a plugin caller in the handler, whatever grant it holds
  (`refusePluginCurioCaller` in `internal/app/curio_host.go`,
  `TestCuriosAreRefusedAtThePluginBoundary`, `TestUnsafeCannotReachCurios`). A
  curio record never contains a token, so the event stream and the transcript
  cannot leak one either.
- **The daemon's own ports are never published.** See below.

## Reserved ports

Some loopback ports belong to the daemon, and nothing may proxy them or grant the
sandbox reach to them:

- the web chat's port (44174, plus whatever port a running chat actually bound),
- the whole `curio_ports` range,
- the session's sandbox network broker, which spends the session's network
  grants and is handed to the worker as its proxy.

The set is one predicate, `curioReservedPorts` in `internal/app/curio_host.go`.
Every door that could publish one or grant the sandbox reach to one refuses it,
and the sandbox start skips it:

- **Publishing.** `curios.expose` refuses one, naming the port and what it is
  (`refuseCurioOwnPort`). This holds on an SSH endpoint too: the port is refused
  before anything is dialled there.
- **Asking.** `request_access(permission="network.listen", ...)` refuses it before
  you are asked, because the grant compiles "bind and reach this port" into the
  profile (`rejectProtectedPermissionRequest` in
  `internal/app/sandbox_permissions.go`).
- **Answering.** A hand-built approval for one is refused at the resolve step, so
  an answer cannot store what the request path would not raise
  (`sandbox.requests.resolve` in `internal/app/service_handle.go`;
  `TestNetworkListenGrantRefusesDaemonPorts`).
- **Writing the store.** `sandbox.permissions.put` and
  `sandbox.permissions.replace_global` refuse it too, so an admin-scoped caller
  (a plugin holding `admin` included) cannot store what the dialog refuses
  (`refuseReservedListenGrant`, `refuseReservedListenResource`,
  `TestReservedListenPortsAreRefusedOnEveryStoreWrite`). The same two doors
  refuse a pattern that is not exactly one loopback port - `127.0.0.1:44*`, `*`,
  `0.0.0.0:8080` - because every stored listen grant is read back through
  `sandbox.NormalizeListenAddress`, and one it cannot parse would fail every
  later activation of every session the grant applies to
  (`TestUnparseableListenGrantIsNeverStored`).
- **Sandbox start skips it, rather than refusing.** On Seatbelt - the only
  backend that compiles a listen grant into a profile - a grant already in the
  store for such a port is skipped, not fatal: the profile does not carry it, the
  daemon logs the grant id and the port, and it records a
  `sandbox-grant-refused` incident so an approval that does nothing can be found
  (`filterListenCandidates` in `internal/sandbox/network_listen.go`,
  `recordRefusedSandboxGrants` in `internal/app/sandbox_permissions.go`,
  `TestSeatbeltStoredListenPortsSkipsReservedPorts`,
  `TestSkippedListenGrantIsRecorded`). Skipping rather than failing is deliberate:
  failing would make one stored grant brick every later activation of that
  session. The filter runs twice - when the grant set is compiled and again just
  before the profile is applied - because the reserved set can grow in between.

A consequence worth knowing: a `network.listen` grant for a port inside
`curio_ports` is refused, so a dev server the agent wants to publish must listen
on a port outside the range (5173, 3000, 8080 - anything but 44175-44199).

## Limits

- **Where a curio can be published.** Every kind of session works, each by its
  own path:
  - **Local, no sandbox.** Any loopback port the agent's server listens on can
    be proxied. The daemon's own ports are refused.
  - **Seatbelt** (macOS). A proxy needs the standing `network.listen` grant for
    its port (see above).
  - **runc**, local or on an SSH endpoint. `curios.expose` reaches the
    container's own loopback through a small relay started with the sandbox's
    kernel. No grant is needed (see [Curios on runc](sandbox.md#curios-on-runc)).
  - **SSH endpoint, no sandbox.** `curios.create` is served by the endpoint's own
    agent, so the files stay there. `curios.expose` reaches a port on the
    endpoint's loopback (`127.0.0.1`, then `::1`) through the agent's `net.dial`
    method. Nothing else on that machine is reachable: a host name is never taken
    from the caller (see [Curios over an endpoint](endpoints.md#curios-over-an-endpoint)).
  Reserved ports are refused on every kind, endpoints included.
- **`network.listen` is enforced on macOS, recorded on Linux.** On Seatbelt an
  approved grant compiles into the profile: the sandbox may bind and accept
  inbound connections on `localhost:PORT`, and may connect out to the same port
  (so the agent can curl its own server). The grant rebuilds the runtime, which
  kills running processes - ask before you start the server. On `runc` the
  container has unrestricted egress and no broker, so the approval is recorded
  and enforces nothing. A curio on `runc` needs no grant: its relay reaches the
  container's loopback (see [Curios on runc](sandbox.md#curios-on-runc)).
- **Unsandboxed sessions skip the grant check.** With no sandbox there is no
  profile to compile, so any loopback port the agent's server listens on is
  reachable, and `request_access(permission="network.listen", ...)` answers that
  the session already runs on the host instead of asking you. The daemon's own
  ports are still refused, whatever the session.
- **Everything dies with the daemon.** No persistence, by design.
- **A proxy curio outlives its server by about ten seconds.** On a local session
  yazi connects to the server every two seconds while the curio is open, whether
  or not anyone is viewing it; after roughly ten seconds of failed connections the curio is
  marked dead with `upstream_exit` and the agent is told (`watchUpstream` and
  `probeLoop` in `internal/curio/entry.go`, `TestProxyLivenessMarksDead`). A
  request that arrives while the upstream is down answers `502` with a short
  message rather than hanging (`TestProxyUpstreamDownIsBadGateway`).
- **A curio on an SSH endpoint survives a dropped connection.** It keeps its link
  and its page while the connection is down. Requests during the drop answer
  `502` with one sentence. If the machine stays unreachable for ten minutes, the
  curio closes with `endpoint_lost` and the agent is told. A server that refuses
  the port closes the curio with `upstream_exit` after about ten seconds, as on a
  local session. An idle endpoint curio keeps no ssh connection up: the next
  request reconnects. A folder the agent refuses (missing, or a link out of it)
  is a `404` or a failed create, never a lost machine: only a failed connect or a
  lost transport counts as `ErrMachineLost` (`TestCurioStaticAgentErrorIsNotMachineLost`).
  Proof: `TestMachineLostKeepsCurioOpenUntilTheWindowPasses`,
  `TestRefusedDialClosesWithUpstreamExit`, `TestWatchWhileIdleDecidesWhoDials`,
  `TestCurioEndpointDialErrorsClassifyTheMachine`.
- **The port range is finite.** With the default 25 ports, the 26th open curio
  fails with "no free curio port in range". Widen `curio_ports` if you publish
  many at once. The range may be at most 1024 ports wide, because a create probes
  it.
- **A static curio is read-only and bounded.** One file over 512 MiB is refused,
  and only `GET`/`HEAD` are served. A proxy curio has no body cap of its own: it
  streams what the dev server sends, which is the point of HMR and SSE.
- **A websocket does not leak per connection.** A hijacked connection leaves the
  curio's books when it ends, so a dev server that reconnects its HMR socket for
  hours does not grow one entry and one watcher goroutine per reconnect
  (`trackedConn` in `internal/curio/entry.go`,
  `TestEndedWebsocketLeavesTheCurioBooks`).

## What proves it

The listener, the tokens and the request chain are `internal/curio`
(`manager.go`, `entry.go`, `serve.go`, `cert.go`). The agent's host methods, the
user's client methods and the lifecycle hooks are `internal/app`
(`curio_host.go`, `service.go`, `service_new.go`, `session_teardown.go`,
`session_runtime.go`). The listen grant is `internal/sandbox`
(`network_listen.go`, `seatbelt_policy.go`, `enforcement.go`). The web chat's
seats and framing policy are `internal/remoteui` (`curios.go`, `remote.go`,
`devices.go`) and `web/src` (`lib/curios.svelte.ts`,
`ui/panels/CuriosPane.svelte`, `ui/header/CuriosButton.svelte`). The terminal
surfaces are `internal/tui2/app` (`commands_curios.go`, `curios.go`,
`root_events.go`). On an SSH endpoint the path is `internal/endpointconn`
(`DialNet`, `CurioStatic`) with the agent side in `internal/endpointagent`; the
runc relay is `OpenPortRelay` in `internal/sandbox/curio_relay.go`. The tests
that hold the endpoint claims: `internal/app/curio_endpoint_test.go`
(`TestCurioEndpointExposeServesHTTPThroughNetDial`,
`TestCurioEndpointSandboxNeverDialsNet`, `TestCurioRelayDialerNeverUsesNetDial`,
`TestCurioEndpointDialErrorsClassifyTheMachine`),
`internal/curio/endpoint_liveness_test.go`
(`TestMachineLostKeepsCurioOpenUntilTheWindowPasses`,
`TestRefusedDialClosesWithUpstreamExit`, `TestWatchWhileIdleDecidesWhoDials`,
`TestRemoteStaticServesGetHeadRangeAndErrors`), and
`internal/endpointagent/netdial_test.go` (`TestNetDialClosedPortIsRefused`).

The tests that hold the claims above: `internal/curio/serve_test.go`
(`TestTokenExchangeSetsCookieAndRedirects`, `TestRequestWithoutCookieIs401`,
`TestHostHeaderRebindingRefused`, `TestClientCIDRGuard`,
`TestStaticServingAndTraversal`), `internal/curio/proxy_test.go`
(`TestProxyForwardsAndHygienicHeaders`, `TestProxyRedirectsAreNotFollowed`,
`TestProxyWebsocketUpgrade`, `TestProxyLivenessMarksDead`),
`internal/curio/security_test.go` (`TestTokenMapIsBounded`,
`TestLinkUsesTheOpenPath`, `TestYaziCookieFiltersAgreeOnCase`),
`internal/curio/lifecycle_test.go`
(`TestPortBusyReturnsPortErrorWithFreeAlternatives`,
`TestFreePortsAndExhaustion`), `internal/curio/tls_test.go`
(`TestTLSServesHTTPSWithSecureCookie`), `internal/curio/webtls_test.go`
(`TestCurioFollowsTheWebChatCertificate`,
`TestTLSCurioServesAReNewedCertificate`,
`TestCurioStaysHTTPWhenTheChatDoesNotServeTLS`,
`TestExplicitCurioPairWinsOverTheWebChat`,
`TestFrameAncestorsAdmitTheCertificateName`),
`internal/webui/tls/state_test.go` (`TestStateFileNamesTheServedPair`,
`TestStateFileFollowsTheFilesPair`), `internal/sandbox/network_listen_test.go`
(`TestNormalizeListenAddress`, `TestRequireListenGrant`),
`internal/sandbox/network_listen_reserved_test.go`
(`TestSeatbeltStoredListenPortsSkipsReservedPorts`,
`TestReservedListenGrantDoesNotFailActivation`),
`internal/app/curio_host_test.go` (`TestCurioExposeRequiresTheListenGrant`,
`TestCurioExposeRefusesDaemonOwnPorts`, `TestCurioClosedNoticeReachesTheAgent`,
`TestCurioConfigFollowsTheWebChatSettings`), `internal/app/curio_wiring_test.go`
(`TestCuriosAreRefusedAtThePluginBoundary`, `TestSkippedListenGrantIsRecorded`,
`TestReservedListenPortsAreRefusedOnEveryStoreWrite`),
`internal/app/curio_reload_test.go` (`TestCurioCreateRefusesEndpointSessions`,
`TestUnparseableListenGrantIsNeverStored`,
`TestCurioLinkHostFollowsABoundInterface`,
`TestDaemonStopDoesNotQueueACurioNotice`),
`internal/remoteui/curios_test.go`
(`TestBridgeCurioURLBindsTheRequestingDevice`,
`TestAnotherPortOfTheSameHostCannotReachTheChat`,
`TestServedChatPageCarriesTheCurioFrameSources`), and
`internal/tui2/app/commands_curios_test.go`
(`TestCuriosEnterPrintsTheTokenLink`, `TestCuriosCloseKeyClosesTheSelectedCurio`).
