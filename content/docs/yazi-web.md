# The yazi web service

The web chat is served by its own process: `yazi web serve`, called **yazi-web**
here. It owns the chat page on the web port, the WebSocket bridge the page talks
to, pairing, the device book, plugin pages and the HTTPS certificate. The daemon
(`yazi-runtime`) does not serve the chat. It starts and supervises yazi-web, and
yazi-web talks to the daemon as a client - so the terminal UI and the browser are
two clients of the same daemon, and the web chat has its own process to crash,
restart or upgrade.

```
   TUI / CLI ───── local socket ─────►  yazi-runtime (the daemon)  ◄── web.sock ──  yazi-web
                                        │  sessions, tools, models                  │
                                        └──────────── daemon socket ◄───────────────┤
                                                                                    │
   phone / browser / desktop app ────────── chat port (44174) ◄──────────────────────┘
```

Because the chat is its own process, a daemon restart does not close the page:
yazi-web survives it, re-reads the new daemon's credential and reconnects, and
the browser keeps its login (`Manager.Close` in `internal/webui/runtime/manager.go`
never signals the process; `TestDaemonRestartKeepsTheWebProcess`).

## `yazi web serve`

```
yazi web serve [--state-dir <dir>] [--control-socket <path>]
               [--daemon-socket <path>] [--project-dir <dir>]
               [--port <n>] [--https <off|tailscale|files|local_ca>]
               [--cert-file <file> --key-file <file>]
```

| Flag | Meaning | Default |
| --- | --- | --- |
| `--state-dir` | State directory: device book, control socket, lock, TLS material | `ResolveStateDir()`: `$YAZI_STATE_DIR`, then `state_dir` in `config.json`, then `$XDG_STATE_HOME/yazi`, then `~/.local/state/yazi` |
| `--control-socket` | The control API socket | `<state-dir>/web.sock` |
| `--daemon-socket` | The daemon this process calls | `$YAZI_SOCKET_PATH`, then the configured socket, then `<state-dir>/daemon-v2.sock` |
| `--project-dir` | The daemon's working directory for the pre-session `session.list` scope | the current directory |
| `--port` | The chat port; `0` picks an ephemeral one | `web.port`, else 44174 |
| `--https` | Override `web.https` for this run | the configured mode |
| `--cert-file`, `--key-file` | Override `web.cert_file` and `web.key_file` | the configured paths |

The parsing and help are `internal/cli/web.go`; the process is
`cmd/yazi-runtime/web_serve.go`.

You rarely run it yourself: the daemon starts it, detached, when the web chat is
first needed. To watch it by hand:

```sh
yazi web serve
```

It prints `yazi-web: listening on <state-dir>/web.sock (pid N)` and stays in the
foreground; Ctrl-C stops it. A second serve on the same state directory is not an
error - it prints `yazi-web: already running (pid N)` and exits 0 (`ClaimWebLock`
in `internal/webui/runtime/lock.go`; `TestWebServeSecondInstanceExitsZero`). With
no daemon and no open page it exits by itself after ten minutes (see
[Restarts](#restarts)).

## How the daemon starts and supervises it

The daemon runs yazi-web as `web serve --state-dir ... --control-socket ...
--daemon-socket ... --project-dir ... --port ...` (`ServeSpec.Args` in
`internal/webui/runtime/supervisor.go`; `TestServeSpecArgs`).

- **On demand, never at boot.** The process starts when something first needs
  the web: `remote.start` (the TUI's `/remote start`, `yazi --web`, the desktop
  app), or a `remote.devices.*` write that needs the book's owner
  (`Supervisor.Ensure`; `TestManagerStartsTheWebOnDemandOnly`,
  `TestSupervisorStartsNothingAtBoot`).
- **Adoption at daemon boot.** The daemon probes `web.sock` for at most one
  second and adopts a healthy process that speaks the same API version and
  version string. It never blocks daemon start on the probe (`bootProbe`;
  `TestSupervisorProbeDoesNotBlockDaemonStart`, `TestAdoptsARunningWeb`).
- **Readiness.** After a start, the daemon retries `GET /v1/health` on
  `web.sock` for up to ten seconds. A version mismatch replaces the running
  process: SIGTERM, three seconds, SIGKILL, two seconds, then start this
  binary's (`waitReady`, `stopRunningProcess`; `TestVersionMismatchReplacesOldWeb`).
- **Restarts.** An unexpected exit is restarted with a backoff from 100 ms
  doubling to 30 s. Ten failed attempts within ten minutes mark the supervisor
  `degraded`, and it stops until a user action retries (`afterFailure`;
  `TestSupervisorDegradesAfterACrashLoop`).
- **Shutdown.** Stopping the daemon never stops yazi-web. `Manager.Close` stops
  the probe loop and closes the control client only
  (`TestDaemonShutdownLeavesTheWebProcess`).
- **Status.** `remote.status` reports the supervisor's answer in
  `service.state` (`running`, `degraded`, `stopped` or `unreachable`), with its
  pid, restart count and last error (`serviceStatusOf` in
  `internal/webui/runtime/status.go`; `ServiceStatus` in
  `internal/webui/api/types.go`).

The daemon and yazi-web talk over `web.sock` with HTTP and JSON
(`internal/webui/server` and `internal/webui/client`); yazi-web talks to the
daemon over the daemon's own socket. A daemon serving a remote endpoint over TCP,
or an invocation-scoped private daemon, has no web service at all: `remote.*`
then answers that it is not running (`cmd/yazi-runtime/main.go`).

## Files in the state directory

All of these live under the state directory (0700, owned by you):

| Path | Mode | Written by | What it is |
| --- | --- | --- | --- |
| `web.sock` | 0600 | yazi-web | The control API socket (HTTP and JSON) |
| `web.sock.lock` | 0600 | yazi-web | The singleton lock plus a pid line |
| `web.log` | 0600 | the daemon's supervisor | yazi-web's output, appended |
| `web.cred` | 0600 | **the daemon only** | The web role's credential for this daemon process |
| `web-devices.json` | 0600 | yazi-web | The device book: browser logins as SHA-256 hashes |
| `web-devices.json.lock` | 0600 | yazi-web | The lock around every load-merge-save of the book |
| `web-listener.json` | 0600 | yazi-web | The chat listener's last start (interface, allowed networks, session); a restarted or replaced yazi-web reopens the chat port from it, and `remote.stop` removes it (`internal/remoteui/listener.go`, `TestRestartRestoresTheListener`, `TestExplicitStopForgetsTheListener`) |
| `web-tls/` | 0700 | yazi-web | Certificate material (see [HTTPS](web-https.md)) |
| `web-tls/ca.crt` | 0644 | yazi-web | The public local CA certificate, the file you install on devices |
| `web-tls/ca.key` | 0600 | yazi-web | The local CA's private key |
| `web-tls/server.crt`, `web-tls/server.key` | 0644, 0600 | yazi-web | The local-CA-issued server certificate |
| `web-tls/tailscale.crt`, `web-tls/tailscale.key` | 0644, 0600 | yazi-web | The cached Tailscale certificate |
| `web-tls/state.json` | 0600 | yazi-web | The mode, expiry, fingerprint, last error and fetch time, and the served pair's paths (`serving`, `cert_file`, `key_file`) for the daemon's curios - never key material |
| `web-tls/app.key` | 0600 | yazi-web | The key of the certificate that only yazi Lite is shown (`app.yazi.internal`); its fingerprint is the `key=` part of a pairing link |

The socket is 0600 inside a 0700 directory (`TestListenCreatesAPrivateSocket` in
`internal/webui/server/server_test.go`). The device book is locked on its sidecar
file, not on itself, because it is replaced by rename and a lock on the old
inode would protect nothing (`internal/webui/api/devices.go`). `web.cred` has one
writer - the daemon, before its socket listens - and yazi-web opens it read-only
(`internal/webui/runtime/credential.go`).

`config.json` and its `web` block are not here: they live in the config
directory, because they hold paths (`cert_file`, `key_file`) and never key
material (`internal/config/web.go`).

## Logs

The daemon starts yazi-web with its stdout and stderr appended to `web.log`
(`StartExec` in `internal/webui/runtime/supervisor.go`). The file holds the
process's own lines - the listening notice, TLS failures, the orphan exit - and
one access line per control-API request: method, path, status and duration, never
a header or a body (`server.WithAccessLog` in
`internal/webui/server/server.go`, wired in `cmd/yazi-runtime/web_serve.go`;
`TestAccessLogIsOneLinePerRequestWithoutTheBody`).

```sh
tail -f "${YAZI_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/yazi}/web.log"
```

yazi does not rotate the file: it grows for the life of the installation.
Truncate or delete it while no yazi-web is running; the next start recreates it.

## The web identity, and its honest limit

yazi-web does not connect to the daemon as an ordinary client. At every local
daemon process start the daemon writes a random secret to `web.cred`
(`Credential.Rotate`), and yazi-web presents it in the handshake
(`webDaemonProbe.probe` in `cmd/yazi-runtime/web_serve.go`). The daemon grants the
`"web"` role only when the secret matches and the connection comes from the
process that holds `web.sock.lock` (`Credential.AuthenticateRole`;
`TestWebRoleIsGrantedOnlyToTheLockHolder`). A presented but wrong secret is
refused, never silently downgraded to an ordinary client (`TestAuthenticateRole`).
The role is attached to the connection from its handshake, never from the client
id a process writes about itself (`internal/daemon/roles.go`;
`TestRoleReachesHandshakeAndLaterRequests`).

**What the role does:** it narrows. A connection with the web role may call only
the daemon methods in `webapi.DaemonMethods` (`refuseWebMethod` in
`internal/app/web_manage.go`; the list is in `internal/webui/api/methods.go`;
`TestWebDaemonMethodsMatchTheBridge`). Anything else is answered `forbidden`, not
`method not found`, so a probe cannot enumerate the daemon's surface.

**What it does not do:** it does not protect you from other processes running as
you. The daemon's unix socket is 0600 in a 0700 directory, so any process with
your user id can already connect as a full user client and call every user
method. Claiming the web role would only *narrow* that process's authority, so
the credential and the pid check are not a boundary against a same-uid attacker:
they stop accidental claims (another yazi component, a plugin-spawned child, a
test binary, the old in-process web server) and, later, a remote connector
trying to become the web identity. A process that deliberately reads `web.cred`
is already inside your trust boundary, and it still cannot get the role unless
it runs inside the process holding the lock. On a transport that cannot report
the peer process - another platform, or TCP - the web role is refused
(`peerPID` returns 0).

## Restarts

| Event | Web process | Daemon | Page | Devices, pair codes, tokens |
| --- | --- | --- | --- | --- |
| Daemon restart (crash, upgrade, `yazi shutdown`) | Keeps running. Its daemon connections die; it re-reads `web.cred` and reconnects. | New process rotates `web.cred`, probes and adopts the surviving web. | Stays open, shows its reconnecting state, resyncs when the socket reopens. | Devices survive (file). Pair codes survive (web process). Plugin tokens survive. |
| Web restart (crash or version replacement) | New process; the chat listener rebinds the web port; the device book reloads from disk. | The supervisor restarts it with backoff; `remote.status` shows the gap. Sessions are untouched. | The socket closes, the page reconnects, the cookie signs the browser back in. | Devices survive. Pair codes are spent (memory). Plugin tokens and leases are lost. |
| `remote.stop` (`/remote stop`, `yazi --web` Ctrl-C) | Keeps running; the chat listener and every bridge close. | - | Cannot reconnect until a new start; shows stopped. | Pair codes stay. Devices stay. |
| `remote.start` | Ensured (started or adopted), then the listener starts or reconfigures. | - | Reconnects; a fresh one-time link is printed. | A new pair link. |
| Upgrade with an old yazi-web running | The new daemon's first `Ensure` replaces it on the version mismatch. | Adopts or replaces. | Brief reconnect; the new build loads on reload. | Devices survive. Pair codes spent. |
| Orphan: no daemon and no open page for ten minutes | Exits cleanly. | - | Nothing is served. | Devices stay on disk. |

The page's reconnect loop is `ApiClient` in `web/src/lib/client.ts` (500 ms
doubling to 5 s, `web/tests/client.test.ts`). The orphan rule is `Orphaned` in
`internal/remoteui/remote.go`: ten minutes since the last daemon answer, counted
from process start when there never was one, and no open browser bridge
(`TestOrphanRule`; the process-level exit is `TestWebServeExitsWhenOrphaned` with
shortened clocks). `webOrphanIdle` in `cmd/yazi-runtime/web_serve.go` is the ten
minutes.

## Upgrading from the in-process web chat

Before this split the daemon served the chat itself. After it, the chat is
yazi-web, and the daemon is only its supervisor and API.

- **First start after the upgrade.** There is no `web.sock` yet, so the daemon
  adopts nothing. The next `remote.start` (or `yazi --web`, or the desktop app)
  starts yazi-web, which reads the existing `web-devices.json`: the book's format
  did not change (`LoadDevices` in `internal/webui/api/devices.go`, the same
  SHA-256 token hashes `authenticate` checks in `internal/remoteui/devices.go`),
  so paired browsers keep their cookie and their row. Pair codes were in memory and are
  spent by the restart; a new link is printed.
- **An old daemon still running.** yazi-web refuses to share the book and the
  port with a daemon that still serves the chat itself. It exits 1 with `yazi-web:
  the yazi daemon serves the web chat itself (older yazi); stop it before starting
  yazi-web` (`ErrDaemonServesWebChat` in `internal/remoteui/bridge.go`;
  `TestWebServeRefusesADaemonThatServesTheChatItself`). Upgrade yazi and restart
  the daemon; both binaries come from one installation.
- **systemd / launchd units that run `yazi --web -d`.** They keep working: the
  command still creates or reuses the launch session, starts the chat and prints
  the link, then returns. What changed is who owns the chat process - the daemon
  now does - so check what the unit was for:
  - If it exists only to keep the web chat up, you can delete it: the daemon
    starts yazi-web on demand and keeps it across daemon restarts.
  - `-d` returns immediately, so a `Type=simple` unit looks exited and a
    `Restart=always` policy relaunches it in a loop. Use `Type=oneshot` with
    `RemainAfterExit=yes`, or run `yazi --web` in the foreground: it holds until
    stopped and calls `remote.stop` on the way out (`runWeb` in
    `cmd/yazi-runtime/web.go`).
  - The unit no longer owns the chat process, but with systemd's default
    `KillMode=control-group`, stopping the unit kills every process left in its
    cgroup - including yazi-web if the daemon that started it ran in that unit.
    A session (`setsid`) is not a cgroup. A plain daemon shutdown does not stop
    yazi-web.
  - launchd has no cgroup: a `KeepAlive` job around `yazi --web -d` relaunches a
    command that exits at once. Use `RunAtLoad` without `KeepAlive`, or run the
    foreground command.
