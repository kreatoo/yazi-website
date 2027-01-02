# Update installed

When you install a new version of yazi, the old one keeps running in the background until it is
restarted. yazi tells you when that is the case.

- **Web:** *Update installed* stands at the bottom left, where it otherwise says *Connected*. On a
  phone the menu button has a dot too. Press it for **Restart** and an **×**.
- **Terminal:** *Update installed · /restart ×* stands above the input while nothing runs. `/restart`,
  or a click on it, asks **Restart yazi** or **Not now**. A click on the × is *Not now*.

*Not now* hides the hint in every window until another version is installed.

## What Restart does

yazi starts the new version once to see that it works. If it does not, the old one keeps running and
says so. Otherwise the old one stops, as with `yazi shutdown`, and starts the new one. Chats that are
working stop; the question says how many there are, and asks again if more have started since.

The web page you pressed it on loads the new page by itself, after anything you were typing is sent.
Other open pages show the new version after a reload. A terminal goes on with its chat, but is itself
still the old version: open yazi again to update that window.

`/restart` works without an update too.

## Limits

- yazi looks every 15 seconds, at the files it was started from and at the `yazi` on your `PATH` if that
  is the one that runs. A second yazi elsewhere is not an update.
- Installing the same version again is not an update.
- The web hint needs a running yazi that already knows it. A new terminal also shows it for an older one.
- On Nix, `yazi shutdown` with an old terminal still open can start the old version again. `/restart`
  starts the new one.

Code: `internal/updatewatch`, `internal/app/update.go`, `cmd/yazi-runtime/restart.go`,
`internal/tui2/app/update_hint.go`, `web/src/lib/update.svelte.ts`. Tests:
`TestUpdateHintIsDismissedPerBuildAndRestartsIntoTheNewOne`, `TestAMovedLinkIsAnUpdate`,
`TestRestartAsksAgainWhenMoreChatsWork`, `web/tests/ui_update.test.ts`.
