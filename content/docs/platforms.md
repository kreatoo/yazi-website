# Platforms and release builds

This page describes the release targets that this repository can build. It is
not a promise that every target has been exercised on real hardware. Run the
release smoke tests on each operating system before publishing artifacts.

## Supported binary targets

| Operating system | Architectures | Release notes |
| --- | --- | --- |
| Linux | `amd64`, `arm64` | The normal release is built with `CGO_ENABLED=0`. It has no glibc dependency and can run on glibc- or musl-based distributions, subject to the kernel and Go runtime requirements. Test both families before claiming them as verified. |
| macOS | `amd64`, `arm64` | Build each architecture separately. Signing, notarization, quarantine behavior, and the minimum macOS version are packaging/runtime checks, not proved by cross-compilation. The effective minimum version is constrained by the Go toolchain used for the release. |

`./scripts/release/verify-targets.sh` compiles these four pure-Go targets. This
only verifies compilation. It does not execute them, validate OS compatibility,
or sign packages.

### glibc and musl

The `CGO_ENABLED=0` Linux artifact is the shared release artifact for glibc and
musl systems. There is no meaningful libc-specific link step for that artifact.
If a future feature enables cgo, glibc and musl become separate build products:
build the musl product with an appropriate target-specific musl C compiler
(for example, set `CC` for the target and use `CGO_ENABLED=1`) and test it on a
musl system. The verification script deliberately does **not** label a cgo or
host-linked binary as musl-compatible.

### Older CPUs

Release builds use conservative Go architecture levels: `GOAMD64=v1` and
`GOARM64=v8.0`. Do not add host-specific `GOAMD64`, `GOARM64`, `-march=native`,
or equivalent compiler flags. These settings widen CPU compatibility; they do
not guarantee support for every old CPU, kernel, hypervisor, or operating
system. Run artifacts on the oldest supported machines before publishing a
minimum-CPU claim.

## Installation and paths

A release archive is relocatable. Put `yazi` in a
user-selected directory on `PATH`; the application does not require a fixed
installation prefix.

Configuration defaults to
`$XDG_CONFIG_HOME/yazi/config.json`, or
`~/.config/yazi/config.json`. State defaults to
`$XDG_STATE_HOME/yazi`, or `~/.local/state/yazi`. Override these
with:

- `YAZI_CONFIG` (configuration file)
- `YAZI_STATE_DIR` (state root)
- `YAZI_DB_PATH` (database)
- `YAZI_SOCKET_PATH` (Unix socket path)
- `YAZI_PYTHON` and `YAZI_UV` (runtime executables)
- `YAZI_PYTHON_VERIFY=1` (verify the configured Python runtime without
  provisioning it)

Environment values override JSON values. If an explicit `YAZI_CONFIG` does
not exist, Yazi creates its parent directory with mode `0700` and an empty JSON
object with mode `0600`. Existing files must contain valid JSON. Keep state on
a local, owner-controlled filesystem.

## Network, offline use, and release origin

There is currently no global offline switch, automatic version check, release
channel selector, or configurable binary download origin in the CLI. Do not
state that setting `YAZI_PYTHON_VERIFY=1` makes the entire agent offline;
it only changes Python runtime provisioning. Provider calls, MCP services, and
other configured integrations can still use the network.

Install release archives from the project's documented release origin. Verify
published checksums before activation. The repository contains secure download
and update primitives, but the executable update/download flow is not yet
wired; no environment variable currently redirects a release download origin.
For an offline installation, transfer a verified archive and pre-provision all
required runtimes, credentials, models, and integrations. Normal model use is
not offline unless its selected provider is local.

## Terminal notes

- `tmux` can filter terminal capabilities and escape sequences. Image protocols,
  extended keyboard reporting, clipboard integration, and true color depend on
  both tmux and the outer terminal. Test without tmux when diagnosing display or
  key problems, then update tmux/terminal settings rather than assuming support.
- Inline images are terminal-specific (for example Kitty graphics, iTerm2
  images, or Sixel). Cross-compiling the binary does not validate any protocol.
  Unsupported terminals should be treated as text-only.
- Keyboard behavior varies by terminal, layout, IME, shell, multiplexer, and
  remote connection. Some modified keys are indistinguishable in legacy input
  modes. Do not rely on a specific enhanced keyboard protocol being available.
- Text from agents, tool output and file names cannot execute terminal escape
  sequences. Control characters (ESC, BEL, C1 and friends) that reach the
  screen inside a name, a file path or tool output are shown as the visible
  replacement character (U+FFFD) instead of being interpreted by the terminal,
  so a file named `evil\x1b[2J` cannot clear the screen or rewrite the
  clipboard. Ordinary text, emoji, wide glyphs and accents render exactly as
  before. Proved by `TestDrawReplacesControlCharacters`,
  `TestEncoderReplacesEscapeTextInCells` and
  `TestHeaderLineReplacesControlCharacters` (internal/tui2).
- A terminal that stops reading output - paused with Ctrl-S (XOFF), a stalled
  ssh connection, a suspended terminal emulator - no longer freezes yazi. A
  frame the terminal does not accept within a short bound is not counted as
  shown: yazi keeps running and repaints the whole screen once the terminal
  drains again, so nothing is left half-drawn after you resume with Ctrl-Q.
- A picture is one long escape sequence, not a series of small writes: an iTerm2
  inline image is a single sequence that carries the whole PNG as text, about
  72 KB of it. If the terminal stops reading in the middle of one, yazi does not
  leave half a picture on the screen. The next frame writes the whole picture
  again instead of assuming the half-written one arrived, and the box the mark
  sits in is never left blank while that happens. For example, on iTerm2 press
  Ctrl-S while an answer is streaming in, wait a second, then press Ctrl-Q: the
  mark comes back along with the rest of the screen. Proved by
  `TestAStalledFrameResendsThePicture` and
  `TestAStalledPictureFrameDoesNotLeaveABlankBox`
  (internal/tui2/app/logo_stall_test.go).
- A terminal that reads slowly costs yazi a wait, not a busy loop. When the
  terminal's buffer is full, yazi waits for it to make room instead of retrying
  the write; on macOS that wait uses `select(2)`, because `poll(2)` does not
  support the terminal device and answers immediately without waiting. Nothing
  to configure: a slow terminal (a busy emulator, a slow ssh link, a large
  answer streaming in) uses less CPU and the same bytes reach the screen.
  Proved by `TestWriteThroughTheControllingTerminalDoesNotSpin` and
  `TestWriteToAStalledTerminalDoesNotSpin` (internal/tui2/term).
- `SIGTERM` and `SIGHUP` (closing the terminal window, logging out, `timeout`,
  a system shutdown) end the TUI within about a second even when the terminal
  has stopped reading: yazi restores the terminal (leaves the alternate screen,
  shows the cursor) with a bounded write and exits. The daemon keeps running;
  `yazi --resume <id>` returns to the session. Proved by
  `TestRunReturnsWhenTheScreenStopsDraining` and `TestSignalWatchdogEndsAStuckLoop`
  (internal/tui2/app/loop_stall_test.go) and
  `TestWriteReportsAStallInsteadOfBlocking` (internal/tui2/term). A picture is
  the one write that gets a longer bound than a frame (see the bullet above), and
  a signal still wins: the watchdog does not wait for that write, and a write
  waiting it out gives up the moment the terminal is closed
  (`TestCloseCutsThePayloadBudgetShort`, internal/tui2/term).

### The header brand mark

The TUI header draws the Yazi logo. Which form it takes is decided at startup by
one capability probe (`internal/tui2/app/probe.go`, `internal/tui2/term/image.go`):

| Terminal | Mark |
| --- | --- |
| Kitty graphics, iTerm2 inline images, or Sixel | the PNG artwork, written once per placement that reaches the terminal, over a 20x7 cell box |
| Colour but no pixel protocol | the artwork as truecolor half blocks (`▀`, two pixels per cell) |
| No 24-bit colour (`COLORTERM`), or `NO_COLOR` set | the ASCII butterfly |

- The probe writes `term.QueryFor` (a kitty graphics query, XTVERSION, DA1, the
  cell-size reports, and OSC 1337 `ReportCellSize` on iTerm2) and reads the answers for at most 150 ms. A terminal
  that answers nothing costs that timeout once, before the first frame; input
  and painting never wait for it. Capability answers are swallowed by the input
  decoder (`term.Decoder`), so they can never arrive as keystrokes.
- `YAZI_IMAGE_PROTOCOL` forces a protocol — `kitty`, `sixel`, `iterm2` or
  `none`/`off`/`text` — and skips the capability probe. Two things are still
  asked: a forced `sixel` asks for the cell size (`CSI 16 t`/`CSI 14 t`, the
  picture is drawn in pixels; skipped when `YAZI_SIXEL_CELL` states it), and a
  forced `sixel` inside tmux runs the whole
  probe, because whether it is wrapped depends on what tmux says about itself
  (below). The older `TUI2_IMAGE_PROTOCOL` name is still read; the `YAZI_` one
  wins.
- Inside `tmux` the rule depends on which protocol, because they are not equally
  reachable. `Detect` (`internal/tui2/term/image.go`) decides, and the three cases
  are proven by `TestDetectTmuxNativeSixel`, `TestDetectTmuxKittyNeedsPassthrough`
  and the retained `TestDetectTmux`:
  - **sixel, native**: tmux 3.4 and later built with sixel support draw sixel
    themselves. A plain (unwrapped) answer to the probe that lists DA1 attribute
    4, or an XTVERSION naming tmux 3.4 or later, is tmux's own capability report,
    so the sixel stream goes to tmux **unwrapped**. This is the case that used to
    fall back to half blocks — the blurry mark a foot terminal behind tmux showed.
  - **kitty and iTerm2 inline images**: neither is native to tmux, so they need a
    forwarded answer (a `DCS tmux;` wrapper) or `YAZI_TMUX_PASSTHROUGH=1`. Every
    sequence is then wrapped for passthrough. This does not read
    `allow-passthrough` from tmux: the setting has to be on for the wrapper to be
    honoured, and the failure mode is a mark that does not appear, never a
    corrupted screen. tmux forwards a passthrough at the outer terminal's
    cursor, not the pane's, so a placement carries its own cursor move inside
    the wrapper, in outer terminal coordinates: the pane's offset, which the
    TUI asks tmux for (`tmux display-message -p '#{pane_top} #{pane_left} …'`,
    at startup and after every settled resize, adding a status line drawn at
    the top), plus the cell in the frame (`placeAt` in
    `internal/tui2/app/logo_place.go`, `internal/tui2/app/tmux_pane.go`).
    Until tmux has answered, when it cannot be asked, and in the inline
    (non-fullscreen) mode, whose rows on the outer terminal are unknown, the
    mark and reply pictures are half blocks
    (`TestTmuxPassthroughPlacementMovesInsideTheWrapper`,
    `TestTmuxPassthroughWithoutAPaneOffsetPlacesNoPixels`,
    `TestTmuxPaneOffsetIsAskedAtStartAndAfterAResize`). A pane that moves
    without changing size (`swap-pane`) is noticed at the next resize.
    tmux silently drops a passthrough while a redraw of the pane is deferred
    (it is still flushing output to a slow client) and never replays it, so
    a kitty mark is sent whole with every placement: transmit and placement
    in one passthrough, and the mark's half-block cells stay painted under
    it, so a dropped one leaves the half blocks until the next placement.
  - **anything else**: half blocks, because an image sequence tmux does not
    understand is swallowed.
  - **forced sixel inside tmux** follows the same rule as detection
    (`TestForcedSixelInsideTmux`, `TestForcedSixelInTmuxIsUnwrappedWhenTmuxDrawsSixel`,
    `TestForcedSixelInTmuxIsWrappedOnlyWhenPassthroughIsSet`): unwrapped when
    tmux's own DA1/XTVERSION says it draws sixel, wrapped only when a forwarded
    reply proved passthrough or `YAZI_TMUX_PASSTHROUGH` is set. It used to assume
    the wrapper, which tmux 3.4 with `allow-passthrough off` drops. A forced
    `kitty` or `iterm2` still assumes the wrapper: it is their only way through.
- **The sixel raster is never larger than the 20x7 box, and a sixel of unknown
  size is never drawn.** The size is `Caps.Measure(gridCols, gridRows)`
  (`internal/tui2/term/image.go`), against the TERMINAL grid, in this order:
  1. `YAZI_SIXEL_CELL=WxH` (for example `16x32`), when set. It wins over every answer
     and is never replaced by one.
  2. **iTerm2** (`TERM_PROGRAM=iTerm.app`, `LC_TERMINAL=iTerm2`, `ITERM_SESSION_ID`
     or an XTVERSION naming it): OSC 1337 `ReportCellSize` — cell height and width
     in points and the backing scale — times the scale. iTerm2 answers `CSI 14 t`
     and `CSI 16 t` in *points* (and the window report includes the margins), so
     on Retina they are half the pixels; they are not used. Without a
     `ReportCellSize` answer the size is unknown. This assumes the default
     "Show inline images at Retina resolution" (one sixel pixel is one device
     pixel); with it off, state the points with `YAZI_SIXEL_CELL`.
  3. **tmux** (`TMUX` set): `CSI 16 t` only, never the window size — the text area
     divided by a pane grid smaller than the outer window over-estimates the cell
     by the pane ratio. A wrapped (`DCS tmux;`) answer is the real terminal's and
     beats tmux's own. When the stream is sent through the passthrough, tmux's own
     `16x32` (its `DEFAULT_XPIXEL/YPIXEL` when its client reported no pixel size)
     is rejected: that is tmux's idea, not the outer terminal's. For tmux's native
     sixel (the stream is unwrapped) tmux's own answer is the right one, because
     tmux rescales the image by that same cell.
  4. `CSI 16 t`.
  5. `CSI 14 t` over the grid, only when the division is exact. A remainder is
     padding or borders in the report, and the quotient is then too large. (The
     first version divided the window by the *box* — 20x7 — which made the cell
     several times too large: the oversized, cropped logo.)

  The result must be inside the sanity bounds (4..64 px wide, 8..128 px tall, at
  least as tall as wide); outside them it is a unit mismatch and counts as unknown.
  **Unknown means half blocks**: `Root.refreshLogoMode` (`internal/tui2/app/logo.go`)
  switches the mark to the half-block rendering until a trusted size arrives, and
  `sixelGraphics` returns nothing for an untrusted size as a second defence — there
  is no 10x20 default any more. Pixel units per terminal: foot (`csi.c` answers
  `term->cell_width/height`, sixel pixels are device pixels, no scale factor
  applies), WezTerm, xterm, contour and kitty report device pixels and draw sixel in
  device pixels; iTerm2 is the exception above. The palette ceiling is 256
  registers, capped by the count XTSMGRAPHICS reports (`ParseSixelColors`).
- **The raster is the box, in whole bands.** The width is `20 x cellW`; the height
  is `7 x cellH` rounded *down* to a multiple of six (`SixelBox`), because a
  terminal draws whole six-row bands and rounds an image up to whole cells (foot
  does both): a partial last band, or a `-` after the last band, costs a cell row,
  scrolls the screen or paints over the line under the header. The raster
  attributes `"1;1;W;H` declare exactly the pixels encoded, and the last band has no
  trailing `-`. The header never touches the last row (below), so the picture
  cannot scroll the screen, and `placeAt` places the cursor on the box's top-left
  cell before the stream. Proven by `TestSixelSizeMatrix` and `TestSixelHardClamp`
  (`internal/tui2/term/sixelsize_test.go`: foot at scale 1 and 2, foot in tmux with
  tmux's own and with wrapped outer answers, WezTerm, xterm vt340, a `CSI 14 t` with
  padding, iTerm2 Retina, a missing size, out-of-bounds sizes, the user's override)
  and, through the Loop into the `vt_test.go` model with the terminal's real cell
  size, `TestSixelOccupiesExactlyTheBox` and `TestUnknownCellSizeDrawsHalfBlocks`
  (`internal/tui2/app/logo_size_test.go`), `TestITerm2RetinaSixelUsesTheReportedScale`.
- **Diagnosing a wrong-sized picture: `YAZI_IMAGE_DEBUG=<file>`.** It appends (never
  truncates) the raw probe query and replies (`%q`-quoted), the parsed capabilities
  (protocol, `CellW/H`, `WinW/H`, passthrough, tmux, terminal, `SixelColors`, iTerm2
  points and scale), the terminal grid, the cell size with its source (or why it was
  not trusted), the box in pixels and the raster in pixels, and the raster
  attributes and band count of each sixel written. It records the terminal's own
  answers and the names `TERM`, `TERM_PROGRAM`, `COLORTERM`, `LC_TERMINAL`, whether
  `TMUX` is set, and `YAZI_SIXEL_CELL`; no screen content, session data or
  credential. Example (send the file when the logo is the wrong size):

  ```sh
  YAZI_IMAGE_DEBUG=/tmp/yazi-image.log YAZI_IMAGE_PROTOCOL=sixel yazi   # then quit
  cat /tmp/yazi-image.log
  ```

  Proven by `TestImageDebugFile` and `TestITerm2RetinaSixelUsesTheReportedScale`.
- Light or dark artwork follows the active theme's `pageBg`, then the terminal's
  own background from the OSC 11 reply, then a dark assumption. The same colour
  is the one sixel composites over (see below), so the artwork choice and the
  page it is drawn on cannot disagree.
- **Sixel and iTerm2 are written once per placement that reaches the terminal,
  not once per frame.** A frame the terminal did not accept is not a placement:
  it left the picture cut in half or missing, so the next frame writes the whole
  picture again (`TestAStalledFrameResendsThePicture`). A terminal that takes its
  frames still gets one write per placement
  (`TestSixelIsWrittenOncePerPlacement`, `TestThePictureIsSentOnceWhenNothingStalls`).
  `Loop.logoPlan` (`internal/tui2/app/logo_place.go`) decides per frame whether
  the picture has to be written (it appeared, its box moved, the artwork, page
  colour, protocol or screen changed, or the terminal lost it) and, for the two
  cell-grid protocols, which cells the frame must leave alone. The frame skips
  those cells (`term.Options.Hole`, `frameTextHole` in `internal/tui2/term/encode.go`)
  because **any write to a cell under a sixel or iTerm2 picture, a blank space
  included, erases it**: the cursor steps over the hole with `CSI n C` and writes
  nothing there, and a row that ends inside the hole ends with that move instead
  of `CSI K`. (Writing page-coloured spaces into the hole was the bug behind "the
  logo goes away when I move the cursor": every keystroke, caret move or mouse
  motion paints a frame.) Kitty is placed by id and is likewise not re-placed on
  an idle frame; it needs no hole, because its image lives on its own layer.
  Proven at the Loop level against a terminal emulator that tracks which cells
  hold a picture (`vt_test.go`): `TestCursorAndMouseMovesKeepTheCellPicture`,
  `TestWheelScrollMovesTheCellPictureOnce`, plus `TestSixelIsWrittenOncePerPlacement`,
  `TestKittyIsNotReplacedOnIdleFrames`, `TestThemePageColourChangeRewritesThePicture`
  and `TestFrameHoleLeavesThePictureCellsAlone`.
- **Inside tmux (native sixel) the picture must be exactly the box in tmux's own
  cells, or the first repaint frees it.** tmux 3.4 keeps its own copy of every sixel
  image, sized `ceil(width/xpixel) x ceil(height/ypixel)` cells from its own cell size
  (`image_store`, `sixel_size_in_cells`), and `image_check_area` frees the whole image
  when a plain character write lands on any of those cells
  (`screen_write_collect_end`, `image.c`). A raster built for another cell size than
  tmux's — the old 10x20 default under a real 8x16 — is 25x9 tmux cells, so the header
  text written beside the 20x7 box (columns 21-24) hit it on the first keystroke, caret
  move or mouse move, and tmux redrew the pane without it: "the logo disappears when I
  move the cursor". The cell size therefore comes from tmux's own `CSI 16 t` answer
  (rule 3 above), which is the same number tmux sizes the image by. Observed against a
  real tmux 3.4 (client window 100x30; the byte streams the Loop writes replayed into
  a pane, and `refresh-client` used as the oracle — a live image is re-emitted to the
  outer terminal, a freed one is not): a raster for 10x20 on 10x20 cells survives
  repaints, one for 8x16 on 8x16 survives, one for 10x20 on tmux's 8x16 is gone after
  the first repaint. Cursor moves, `CSI n C`, DECSC/DECRC and cursor visibility touch
  nothing. Line erases are checked by line, not area (`image_check_line` in
  `screen_write_clearendofline`/`_clearline`/`_clearendofscreen`, ...), but
  `CSI K` returns early when the cursor is already past the cells written on the row,
  which is why a full-width row ending in `CSI K` is harmless. A row that is shorter
  than the cells tmux already holds is not, so `frameTextHole`
  (`internal/tui2/term/encode.go`) fills a row under the picture with blanks to the
  frame width instead of ending it with `CSI K`. Erases that remain are deliberate:
  the wipe after a settled resize (`CSI 2 J` / `CSI J`), after which the picture is
  written again once. Proven by `TestFrameHoleRowsNeverUseALineErase`,
  `TestTmuxKeepsTheSixelAcrossCursorAndMouseMoves` and
  `TestTmuxFreesAPictureLargerThanItsBox` (a `vt_test.go` terminal that follows
  tmux's image rules, `vtTerm.tmux`).
- **A resize paints nothing until it settles, then repaints and re-places once.**
  While a burst is in flight the terminal is at a size the loop has not committed,
  so a frame painted then is laid out for the wrong grid: its rows wrap, its line
  feeds scroll the screen, and a kitty placement or an iTerm2 image (both move with
  the text) is carried somewhere the settled frame does not know about — "the logo
  goes to random places or disappears". `Loop.render` returns without painting
  while `bursting()`; `settleResize` commits the size, and the settled frame
  (1) wipes the screen (`term.Options.Wipe`: `CSI 2 J` on the alternate screen,
  `CSI J` from the frame top inline), (2) paints every cell, and (3) writes the
  picture again at the new box: kitty deletes the placement (`a=d,d=i`),
  retransmits and places it with a placement id and `C=1` (so a missed delete
  cannot stack two and the cursor does not move); sixel and iTerm2 are drawn
  into the wiped cells. A burst that ends at the size it started at still repaints,
  because a cropped alternate screen comes back blank. Sixel also asks for the cell
  size again after every settled resize (a font change is a window resize and
  changes the pixel size of the box). Proven by `TestResizeLeavesExactlyOneLogoAtTheBox`
  (shrink, grow, width-only, height-only, rapid burst, burst back to the start,
  header leaving and re-entering, for sixel, iTerm2 and kitty),
  `TestSixelFollowsTheCellSizeAcrossAResize` and `TestWipeClearsTheScreenBeforeTheFrame`.
  Inline (non-fullscreen) mode cannot be made exact for a width *shrink*: the
  terminal rewraps the old frame's rows above the new one, and a sixel or iTerm2
  picture in those rows stays with them. Fullscreen (the default) is exact.
- **Every picture write is wrapped in cursor hide / save / restore** and sits
  inside the frame's synchronized update. A sixel stream leaves the cursor
  wherever the terminal decides (the end of the last band, or below the image),
  so without the wrapper the frame's cursor jumped into the picture on every
  repaint. `placeAt` restores the visibility the frame asked for, not
  unconditionally `?25h`.
- **The sixel DCS introducer is `ESC P 0;1;0q`**: P2=1 means a pixel the stream
  does not describe keeps the background the terminal already has. With P2=0 the
  terminal paints those pixels with its background colour, which most terminals
  render as black — the logo's transparent margin arrived as a black rectangle.
  On top of that the raster is composited over the theme's page colour and that
  colour is reserved as palette entry 0 (`sixelQuantize`), so a terminal that
  ignores P2=1 still shows the page colour rather than black. With no page colour
  known the margin stays unpainted on purpose, so the terminal's own background
  shows through.
- **A sixel or iTerm2 picture is never placed on the last row.** With sixel
  scrolling left at its default (DECSDM off, what every terminal ships) a sixel
  whose bottom band reaches the last row scrolls the screen up by a band and
  leaves the cursor below the image. Turning DECSDM on is not portable —
  terminals disagree about whether it also moves the image to the origin — so
  `placeLogo` (`internal/tui2/app/header.go`) reports no box on a frame where the
  mark would touch the bottom row and the frame repaints it as cells. Proven by
  `TestCellPictureNeverTouchesTheLastRow`.
- The artwork is rendered from `web/public/logo{,-dark}.svg` by
  `scripts/render-tui-logo.sh` into `internal/tui2/app/brand/*.png` (800x560,
  four times the box at a 10x20 px cell, so a box sixel draws up to 320x224 on a
  HiDPI terminal as a downscale; the raster target is always the box in pixels, never
  the master's size). Re-run it
  after changing the SVGs; the PNGs are committed because the binary embeds
  them. `term.Rasterize` downscales with a ratio-scaled Catmull-Rom kernel
  (`resample` in `internal/tui2/term/raster.go`), which keeps the drone trails
  and facet edges that a plain box filter smeared.
- WSL is not a separate release target: use the Linux build. Windows Terminal,
  console hosts, SSH, and WSL remain distinct terminal environments, and
  cross-compiling the binary does not certify behaviour in any of them.

## Termux

Termux on Android is not a supported release target. A Linux `arm64` artifact is
not thereby an Android/Termux artifact: Android uses a different libc and
process/filesystem environment. Building with the Android NDK or compiling
inside Termux may work, but is not covered by the release verification script.
Background-process limits, app sandbox paths, terminal protocols, keyboards,
Python/`uv` availability, and Android lifecycle behavior can also differ. Do
not advertise daemon persistence or normal Linux compatibility on Termux
without dedicated build and device tests.
