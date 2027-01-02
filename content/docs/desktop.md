# The desktop app

`yazi-desktop` shows yazi's existing web UI in a frameless native window (Wails
v3, the system web view: WebKit on macOS). It is not a second UI: the window
loads the web server yazi-web already serves, byte for byte the build a
browser gets (`TestTheDesktopModuleShipsNoWebAssets` in
`cmd/yazi-desktop/internal/desktop/assets_test.go`).

macOS is the shipped platform. The Linux window (frameless, yazi-drawn
controls) is built but not shipped yet: Wails' GTK backend has no
document-start hook, so the page bridge is not installed there
(`native_linux.go`).

## Build, run, package

```sh
scripts/desktop/build.sh                 # dev build -> cmd/yazi-desktop/bin/
DEV=1 scripts/desktop/build.sh           # with the web inspector
RELEASE=1 scripts/desktop/build.sh       # production runtime, no devtools
                                        # (RELEASE and DEV together is an error)
scripts/desktop/package.sh              # Yazi.app + .dmg (see below)
```

`build.sh` builds three binaries from this tree into the same output
directory: `yazi-desktop`, and `yazi-runtime` and `yazi` beside it. A dev or
packaged launch therefore starts a daemon of its own version through the
sibling lookup, with no installed yazi and no usable `PATH` needed (a Finder,
Dock or Spotlight launch gets only `/usr/bin:/bin:/usr/sbin:/sbin`).

`cmd/yazi-desktop` is its own Go module
(`src.krea.to/kreato/yazi/cmd/yazi-desktop`, `replace src.krea.to/kreato/yazi =>
../..`) so Wails never enters the daemon's `go.mod` or the flake's `vendorHash`.
The module builds with the command line tools only; the `wails3` CLI is not
needed.

Running needs a `yazi-runtime` (the daemon) and, for the daemon start, the same
runtime the CLI uses. The app finds it: `YAZI_RUNTIME`, then beside the app
binary, then `Yazi.app/Contents/Resources/yazi-runtime` (and `Helpers`)
(`runtimeExecutable` in `daemonexec_unix.go`).

A development build then searches `PATH` and the yazi CLI's own install
directories - `~/go/bin`, `~/.nix-profile/bin`,
`/etc/profiles/per-user/$USER/bin`, `/run/current-system/sw/bin`,
`/opt/homebrew/bin`, `/usr/local/bin` - because a launch from Finder, Dock or
Spotlight has almost no `PATH` and none of a shell's setup. A release build
(`-tags production`, what `package.sh` builds) never does: the environment it
launches from must not choose the daemon binary. Its error says so and how to
fix it (put `yazi-runtime` in `Yazi.app/Contents/MacOS`, which `package.sh`
does, or set `YAZI_RUNTIME`).

## First run: the daemon and pairing

1. The app reads the same config as the CLI (`config.Load`: `YAZI_CONFIG`,
   `YAZI_STATE_DIR`, `YAZI_SOCKET_PATH`, defaults under `~/.config/yazi` and
   `~/.local/state/yazi`).
2. It dials the daemon on that unix socket and does `protocol.handshake` as
   client `yazi-desktop` (`Daemon.dial` in `daemon.go`).
3. If nothing is listening, it starts the daemon detached, exactly as `yazi`
   does: the CLI's own `cli.DaemonServeArgs` argv, `setsid`, output to
   `$YAZI_STATE_DIR/daemon.log`, then retries the dial (`spawnDaemon` in
   `daemonexec_unix.go`; `TestConnectStartsTheDaemonWhenAbsent`,
   `TestConnectReusesARunningDaemon` in `daemon_test.go`).
4. `remote.status` decides whether the web chat is up. If not, the app creates
   (or reuses) a session in `$HOME` and calls `remote.start` bound to
   `127.0.0.1` (`StartWeb`; `TestEnsureWebPairsWithoutUserAction`). The
   pairing link is then pointed at the address the server actually listens on
   (`localWebURL`; `TestLocalWebURLUsesTheListenerAddress`): the daemon
   advertises a LAN address so phones can open it, but this window is on the
   same machine and a loopback-bound server is not reachable there. The session
   is the anchor `remote.start` requires: the web chat scopes its project to it,
   the same session `yazi --web` makes for its launch directory.
5. `remote.devices.pair` mints a one-time link and the window loads it
   (`EnsureWeb`). The link's code signs this window in as a normal paired
   device: it appears in Settings > Devices and can be revoked there. The code
   is never logged (`RedactPairURL` in `urls.go`).
6. There is no user action and no dialog: the pairing code travels over the
   local unix socket, which only the same user can open (0600 in a 0700
   directory). The daemon checks peer credentials for the web role only: a
   process that presents the web credential must also be the one holding the
   web lock (`Credential.AuthenticateRole` in
   `internal/webui/runtime/credential.go`). This app is an ordinary local client
   of `remote.devices.pair`, an admin method, exactly like the TUI - and the
   role only narrows authority, it never widens it beyond the user's.

Quitting the app leaves the daemon and its sessions running: the app only ever
closes its own connection (`TestClosingTheAppClientLeavesTheDaemonRunning`).

When the daemon restarts, the page shows the web UI's own reconnecting state
and recovers by itself; the app's supervisor restarts the web chat if the
restart lost it, without a relaunch (`Supervise`; `TestSuperviseRestartsTheWebChatAfterADaemonRestart`).

## The window and its controls

- Frameless: no native title bar is drawn. On macOS the window is a
  full-size-content window with a transparent, hidden title bar
  (`MacTitleBarHidden` in `app.go`).
- The controls are the **system traffic lights**, repositioned to the top left
  (12px inset, 8px apart, centred in the 46px bar; `nativePlaceTrafficLights` in
  `native_darwin.go`). Their frames are 14pt wide on macOS 27.3, so the box the
  page reserves is 78px from the window's left edge: 12 + 3×14 + 2×8 + the
  mockup's 8px before the logo. The row that holds the reservation has its own
  12px inset, so `DesktopControls.svelte` pulls the slot back to x=0 rather than
  counting the inset twice. Why the system buttons instead of yazi-drawn ones: hover
  symbols, Option-click, the zoom button's long-press tiling menu, the
  unfocused grey, the macOS 26 style and the accessibility labels all come for
  free and stay correct across OS versions; a drawn copy would have to
  reimplement each. Linux draws its own (the mockup's 18x26 buttons) because
  GTK's controls cannot be restyled into yazi's.
- Full screen hides the controls (AppKit does it), and they come back when the
  pointer reaches the top edge. The page keeps their space reserved, so the
  header does not shift (`data-desktop-fullscreen` and
  `--desktop-controls-width` below).
- The sidebar keeps its 264px minimum; that is the web UI's layout (the web
  writer's side), and the window never forces a narrower sidebar.

### The page bridge

The app installs `window.yaziDesktop` at document start, before any page
script runs, with a native `WKUserScript`
(`nativeInjectDocumentStart` in `native_darwin.go`). This is needed because
Wails injects its own runtime only after the page finished loading, which is
too late for a UI that checks the bridge at startup. The script is
`BridgeJS` in `bridgejs.go` and exposes exactly the contract's surface
(`TestBridgeSurfaceMatchesTheContract`).

```ts
interface YaziDesktop {
  platform: 'darwin' | 'linux';
  version: string;
  window(action: 'close' | 'minimise' | 'zoom' | 'fullscreen' | 'exit-fullscreen'): Promise<void>;
  windowState(): Promise<{ focused: boolean; fullscreen: boolean; maximised: boolean }>;
  notify(n: { title: string; body: string; session_id?: string; id?: string }): Promise<void>;
  setBadge(count: number): Promise<void>;
  openExternal(url: string): Promise<void>;
  pickFiles(opts: { multiple?: boolean; directories?: boolean }): Promise<string[]>;
  on(event: 'window' | 'command' | 'open-session' | 'notification-click', cb: (payload: any) => void): () => void;
}
```

It also sets on `<html>`: `data-desktop="darwin|linux"`,
`data-desktop-fullscreen="true|false"`, `data-desktop-focused="true|false"`,
`--desktop-controls-width` (78px on macOS, 54px on Linux) and
`--desktop-controls-height` (46px).

The page declares what it can lay out, and the app does not assume it: see
"Version skew" below.

Page to app messages are plain JSON strings the app validates: origin (present
and exactly the daemon's), main frame, size limit, method whitelist, typed
arguments
(`bridge.go`; `TestBridgeRefusesOtherOriginsAndChildFrames`,
`TestBridgeOpenExternalValidatesBeforeTheHost`, `TestBridgeNotify`,
`TestBridgeSetBadge`, `TestBridgePickFilesRefusesRelativePaths`).

The app to page direction is `window.yaziDesktop.__event(name, payload)`,
delivered through the window's webview directly (`evalJS` in `app.go`).

## Version skew: an older daemon's web UI

The window loads whatever web UI the daemon's web service serves, and a daemon can be older
than the app. The page therefore declares the desktop layout it implements
(`DESKTOP_UI_VERSION` in `web/src/lib/desktop.ts` writes
`<html data-desktop-ui="N">` as soon as the bridge is seen), and the app
requires a version (`desktopUIRequired` in `desktopui.go`; both sides are
bumped together when the bridge or chrome contract changes).

After **every** page load - not once per launch, because the daemon may be
upgraded or restarted while the app runs - the app evaluates a probe in the
page and decides:

- **Declared and new enough**: the frameless window stays, with the traffic
  lights in the page's reserved box.
- **Missing or older**: a page from before the desktop web work has no
  `DesktopControls`, so it reserves nothing and the lights would sit on the
  yazi logo. The app restores a standard title bar instead: the content moves
  below it and the lights go back to their system place. The page is also
  told to reserve no controls box (`data-desktop-ui-fallback`), and the
  window's own controls are not used.
- The user is told once, passively, in the window **subtitle** ("Older yazi
  daemon: update yazi for the frameless window"): unlike a dialog it never
  interrupts, it sits where the mismatch is visible, and it disappears when a
  newer daemon's page is loaded. There is no notification.

The probe retries for up to five seconds while the document is still loading
(`readyState` is `interactive` when the webview reports the navigation
finished, so the page's own modules may not have run yet); a declaration seen
late is still honoured, and a page that never declares falls back when it is
complete. A result from an older load is dropped by a generation counter.

## Shortcuts

| Shortcut | Command event | Action |
|---|---|---|
| ⌘N | `new-chat` | New chat |
| ⌘F | `search` | Search |
| ⌘K | `palette` | Command palette |
| ⌘B | `toggle-sidebar` | Toggle sidebar |
| ⌘, | `settings` | Settings |
| ⌘+ / ⌘- / ⌘0 | `zoom-in` / `zoom-out` / `zoom-reset` | Web view zoom (applied natively, and announced) |

The Edit menu is the standard macOS one, so undo, cut, copy, paste, delete and
select all go to the web view; the Window menu has minimise, zoom and bring all
to front; the Help menu opens the docs site in the default browser
(`buildMenu` in `app.go`). Menu items push `command` events with the names above
(`Commands` in `commands.go`).

## Notifications, badge, links, files

- The page's notifications go to `notify()` and become macOS notifications
  (`notifications` service, `Notify` in `app.go`). Clicking one emits
  `notification-click` and `open-session` for its `session_id`.
- `setBadge(count)` sets the dock badge (`dock` service); 0 removes it
  (`SetBadge`).
- `openExternal` accepts `http`, `https` and `mailto` only, with no embedded
  credentials; everything else is refused (`ValidateExternalURL`;
  `TestValidateExternalURL`). Links in the page are guarded both by the
  injected script and by that check.
- `pickFiles` opens the native open panel and returns absolute, user-chosen
  paths only (`PickFiles`; relative paths are refused in
  `TestBridgePickFilesRefusesRelativePaths`).

## What differs from the browser

- The window has the desktop controls and the drag region; the browser and the
  phone UI have neither (`data-desktop` is absent there).
- External links open in the default browser instead of navigating the window
  (`ClassifyLink`; `TestClassifyLink`). In-page navigation is locked to the
  daemon's origin.
- Notifications are native, the dock badge replaces the page's badge, and file
  picking uses the native panel.
- Devtools are off in release builds (`devToolsEnabled` in
  `devtools_release.go`; the View menu's inspector entry is compiled in only
  with the `dev` tag, `devtools_dev.go`).

## Security boundary

The window is a browser for exactly one site: the daemon's own web UI. The
boundary is enforced in Go or natively, never only by the page's JavaScript.

- **Origin lock.** The macOS webview gets a `WKNavigationDelegate` policy
  (`native_darwin.go`) that wraps Wails' own delegate, so Wails' navigation
  callbacks keep running. For every main-frame navigation it compares scheme,
  host and port with the daemon origin (`NavigationDecisionFor` in
  `navigation.go`; `TestNavigationDecisionFor`): the daemon's origin is
  allowed, `http`, `https` and `mailto` anywhere else are cancelled and handed
  to the default browser, and every other scheme (`about:`, `data:`, `file:`,
  `javascript:`, `yazi:`) is cancelled. Child frames are left to WebKit (the
  bridge is main-frame only), and a new window is never created: a
  `target=_blank` link, same origin included, goes to the browser. The
  injected click/submit hooks stay as defence in depth. A second line checks
  the webview's URL when a navigation finishes (`onDaemonPage` in `app.go`):
  off the daemon's origin, the bridge is kept not-ready and the window is sent
  back.
- **Bridge origin.** A page message is accepted only when Wails reports a
  non-empty origin exactly equal to the daemon's
  (`Bridge.HandleRawMessage`). A nil origin, and the empty origin of
  `about:blank`, `data:` and `file:` documents, is refused; there is no
  empty-origin grace, because the bridge is installed only once the daemon URL
  is known (`TestBridgeRefusesOtherOriginsAndChildFrames`).
- **Single instance.** Wails' second-instance channel is encrypted with a
  random 32-byte key created once per user and stored 0600 in the state dir
  (`loadSingleInstanceKey` in `state.go`), so a local process cannot forge a
  launch that focuses the window and injects a `yazi://` argument
  (`TestSingleInstanceKeyIsStableAndPrivate`).
- **Runtime lookup.** A release build never takes `yazi-runtime` from `PATH`
  (`TestRuntimeExecutablePrefersTheBundleAndReleaseRefusesPath`).
- **Pairing code.** It travels only in the window URL fragment and is redacted
  from every error and log (`RedactPairURL`; `TestPairErrorRedactsThePairURL`).

## Performance

`scripts/desktop/measure.sh` measures the app on the yazi rig (the same
isolated, seeded daemon and session as the spike): cold start is the time from
process start to the chat painted, reported by a token-guarded poller
(`measure.go`) the app injects only when `YAZI_DESKTOP_MEASURE_FILE` is set;
RSS and footprint are summed for the app, its descendants and the WebKit
processes that appeared after launch.

Measured on macOS 27.3, Apple Silicon, 281-session seeded rig:

| Measure | Result | Target |
|---|---|---|
| Cold start, landing page painted | 0.614-0.693 s (`RUN cold_start_ms`) | ≤ 1.0 s |
| Cold start, seeded session painted | 0.661-0.699 s warm; 23.9 s on the first cold WebKit launch | ≤ 1.0 s |
| RSS, app + WebKit, session open | 290.4-292.6 MB | ≤ 300 MB (spike: 266 MB) |
| RSS, landing page | 278.8-283.3 MB | - |
| Footprint, session open | 258.8-278.1 MB | - |
| Typing latency | not measured | no slower than Safari |

The navigation-policy change was re-measured on the rig (one
`scripts/desktop/measure.sh` run, 3 landing runs + the session): cold start
614/669/673 ms landing and 699 ms session, session RSS 292.6 MB, landing RSS
278.8-283.3 MB. No regression against the targets.

The cold-start target is met once WebKit's own caches are warm; the first launch
after a boot or rebuild paid 3.6 s for WebKit's first process start, which the
app cannot influence. The session number is dominated by the web UI loading the
seeded 25-agent session, not by the shell.

## Troubleshooting

- The window shows "yazi could not start" with the error, the app and daemon
  log paths, and Retry: the socket from `YAZI_SOCKET_PATH` /
  `~/.local/state/yazi/daemon-v2.sock` is not answering and `yazi-runtime` was
  not found or failed. Install yazi, set `YAZI_RUNTIME`, or press Retry after
  fixing it. The same failure is in `$YAZI_STATE_DIR/desktop.log` and the
  daemon's output in `$YAZI_STATE_DIR/daemon.log`.
- The window shows the browser UI without the desktop controls: the bridge was
  not installed (no cgo, or Linux). Check the build uses cgo on macOS.
- The window has a normal title bar and the subtitle "Older yazi daemon": the
  daemon's web UI does not declare the desktop layout (it predates it, or the
  daemon was built from an older tree). Update yazi; the frameless window
  returns on the next page load.
- Notifications do nothing: they need the `.app` bundle and a signature macOS
  accepts; a bare binary logs "notifications need the .app bundle" and the
  bridge reports them as unavailable.
- A stale window position: delete `$YAZI_STATE_DIR/desktop-window.json`; a
  window whose display is gone is already reopened on the main display
  (`RestoreWindow`).

## Packaging and signing

`scripts/desktop/package.sh` builds `Yazi.app` (Info.plist with the `yazi://`
URL scheme, bundle id `to.krea.yazi.desktop`) and a `.dmg`. `build.sh` puts
`yazi-desktop`, `yazi-runtime` and `yazi` from this tree into
`Contents/MacOS`, so the packaged app is self-contained: no installed yazi and
no `PATH` is needed to start its daemon.

Every nested Mach-O (`Contents/MacOS/yazi-runtime`, `Contents/MacOS/yazi`)
is signed first with the same identity, `--options runtime` and `--timestamp`,
then the app, then the dmg: notarisation rejects an unsigned nested executable.
With `CODESIGN_IDENTITY` the identity is a Developer ID; without it the build is
ad-hoc. Notarisation runs only when `NOTARY_PROFILE` (or `APPLE_ID` +
`APPLE_TEAM_ID` + `APPLE_PASSWORD`) is set.

A release with no Developer ID identity or no notary profile is refused unless
`ALLOW_UNSIGNED=1` is set:

```sh
ALLOW_UNSIGNED=1 scripts/desktop/package.sh   # local, ad-hoc, unnotarised
```

`ALLOW_UNSIGNED=1` is for local testing only: an ad-hoc `.dmg` runs on the
machine that built it and nowhere else.

## The manual checklist (what needs a window)

Run against the rig (`/private/tmp/yazi-rig`, macOS 27.3). Screenshots are in
`/tmp/desktop-shots/`.

- [x] The window loads the daemon's web UI and signs in with the pair link.
      Observed: `connected` in `run-*.jsonl` of a measure run; `04-main-focused.png`.
- [x] Frameless window; traffic lights at the top left, coloured when focused,
      grey when not. `04-main-focused.png` (coloured, at x=17/38/61pt) and
      `01-main-window.png` (unfocused, grey).
- [x] Full screen from the View menu hides the controls; toggling back restores
      the window (1512x949 -> 1000x700). `03-fullscreen.png`.
- [x] Single instance: a second launch exited in 0.42 s and the first instance
      received its `yazi://` argument (`second-instance` and `open-session`
      marks; see "Run it" above).
- [x] `yazi://` link opens a session: `open -a Yazi.app
      yazi://session/<id>` reached the running app (`open-session` mark).
- [x] Menu command reaches the page: Chat > New Chat produced a `command`
      event with `new-chat`.
- [x] Window state: normal restore, maximised restore (normal frame kept),
      fullscreen restore, and the off-screen/display-gone fallback (a saved
      -3000,-3000 frame on display "gone-display" reopened centred at 256,157).
- [ ] Dock badge: the page called `setBadge(1)` and the app called the dock
      service without error, but the badge was not visually confirmed.
- [ ] Native notification and its click: refused in the ad-hoc dev bundle
      ("Notifications are not allowed for this application"); needs a signed
      app.
- [ ] Edit menu reaching the composer: the menu is present with the standard
      roles; select-all + copy did not put page text on the clipboard in this
      session.
- [ ] Drag by the top bar and double-click zoom: both are Wails' runtime
      behaviour on the web side's `--wails-draggable: drag` region; not
      exercised (no pointer automation here).
- [ ] File dialog: not exercised.

Version skew and the sidebar (real window, 1440x900, macOS 27.3):

- [x] New daemon (this tree), sidebar open and collapsed, dark and light,
      focused and unfocused: `new-{dark,light}-{focused,unfocused}-
      {open,collapsed}.png` in `/tmp/desktop-shots-2/`.
- [x] Old daemon (`649bc321`, a worktree rigged with `YAZI_REPO`): its page
      declares no desktop layout, so the app restores the standard title bar
      and the subtitle, and the lights are in their system place above the
      content: `old-dark-focused-open.png`, `old-light-focused-open.png`.
- [x] Measured: the light frames are 14pt wide on macOS 27.3 and sit at
      x=12, 34, 56, so the page reserves 78px. The logo starts at x=80 in
      the sidebar (78px slot + the row's 2px gap) and x=84 in the main header
      (4px gap + the mark's 2px margin); no light overlaps the logo, the
      wordmark or a button in any crop.

### Launch with a GUI's environment (Finder, Dock, Spotlight)

Isolated state dir, `env -i PATH=/usr/bin:/bin HOME=...`, no daemon running,
`YAZI_STATE_DIR` / `YAZI_SOCKET_PATH` / `YAZI_CONFIG` pointed at a scratch
directory. Shots in `/tmp/desktop-shots-3/`.

- [x] Dev build with `yazi-runtime` beside it: the daemon starts from the
      sibling runtime and the UI loads (`live-a-minimal-path.png`; the measure
      log has `page-loaded` and `connection: open`).
- [x] Nothing findable (no sibling, empty home, minimal PATH): the window shows
      the error page with the failure, both log paths and Retry
      (`live-b-error.png`).
- [x] Then `yazi-runtime` is put in `$HOME/go/bin` - an install directory the
      minimal PATH does not contain - and Retry starts the daemon and loads the
      UI (`live-b-retry-loaded.png`).

Security boundary (probed on the rig):

- [x] Origin lock: from the daemon page, `location.href` to a foreign http
      origin, a meta refresh, `form.submit()`, a history entry and
      `about:blank` were all tried; the window stayed on the daemon origin
      (`/tmp/desktop-go-fix/probe-measure.jsonl`: `location-after`,
      `meta-after`, `form-after`, `history-after`, `blank-after` each report
      the daemon URL, and there is a single `page-loaded`, so the native policy
      cancelled them before the second line was needed). The http attempt
      opened in the default browser, not in the window.
- [x] Same-origin `target=_blank` link: the window stayed on the daemon
      (`blank-link-after`); the link went to the browser.
- [x] Bridge origin: in a /tmp probe copy with the native lock disabled, both
      the foreign page and the `about:blank` document it opened got no reply
      (`windowState()` stayed pending; `/tmp/desktop-go-fix/evil.log`). The
      earlier review probe had the `about:blank` document receive the real
      window state, which the flipped bridge test now pins.
- [x] Packaging: without `ALLOW_UNSIGNED` an ad-hoc build is refused; with it,
      both nested binaries carry `flags=0x10002(adhoc,runtime)` and the dmg is
      signed. A Developer ID + notarised run needs credentials this host does
      not have.
- [ ] Second-instance forgery: needs a second process and a signed bundle to
      check end to end; the key file (0600, stable) is covered by
      `TestSingleInstanceKeyIsStableAndPrivate`.

## Layout

| Path | What |
|---|---|
| `cmd/yazi-desktop/main.go` | the entry point |
| `cmd/yazi-desktop/internal/desktop/app.go` | Wails app, window, menus, services, events |
| `.../bridge.go`, `bridgejs.go` | the page boundary and the injected script |
| `.../daemon.go`, `daemonexec_unix.go` | the daemon client, start and supervisor |
| `.../state.go` | window state file and restore maths |
| `.../urls.go` | link classification and validation |
| `.../measure.go` | the measurement poller (off unless asked) |
| `.../desktopui.go` | the page's desktop-layout declaration check and the title-bar fallback |
| `.../native_darwin.go` | document-start injection, traffic lights, screens (cgo) |
| `scripts/desktop/build.sh`, `package.sh`, `measure.sh` | build, package, measure |
