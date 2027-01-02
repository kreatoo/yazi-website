# Install and update

Four release targets are produced: Linux and macOS on amd64 and arm64. Builds are pure Go (`CGO_ENABLED=0`). amd64 uses `GOAMD64=v1` and arm64 uses `GOARM64=v8.0` for older CPUs. The compile matrix is CI validation, not runtime certification.

## Unix installer

```sh
curl -fsSL https://releases.primeintellect.ai/yazi/install.sh | sh
```

Options are `--channel stable|nightly`, `--version VERSION`, `--origin URL`, `--install-dir DIR`, `--bin-dir DIR`, `--offline`, and `--no-version-check`. Matching `YAZI_*` environment variables are also supported. Offline installs require a pinned version and an archive already in `INSTALL_DIR/downloads`. `--no-version-check` skips checksum fetching and validation and should only be used for a trusted local origin.

The installer will not replace an existing unrelated `yazi` command. It installs versioned files, atomically switches `current`, then requests a daemon checkpoint and executable handoff. Older daemons that do not expose these calls continue to work after restart.

```sh
YAZI_CHANNEL=nightly YAZI_BIN_DIR=$HOME/bin sh install.sh
sh uninstall.sh --install-dir "$HOME/.local/share/yazi" --bin-dir "$HOME/bin"
```

The uninstaller removes the public command only when it is the symlink owned by this installation. It leaves unrelated commands untouched.

## Publishing

`.goreleaser.yaml` creates deterministic archives and `SHA256SUMS`. Channel metadata (`stable` and `nightly`) is canonical JSON signed with Ed25519 by `internal/release/publish`; clients must verify its signature before trusting URLs or checksums. Release builds use `-trimpath` and fixed archive timestamps. Run `scripts/release/verify-targets.sh` to compile-check all four targets.


## Source builds and split executable layout

`yazi` is a small frontend that handles `--help`, topic help, and
`--version`. All other arguments are passed unchanged to the sibling
`yazi-runtime` executable. The frontend uses `exec`, so signals, exit status,
the process ID, standard streams, daemon spawning, `__sandbox`, and interactive
terminal ownership remain runtime behavior.

Build or install both commands:

```sh
go build -trimpath -o yazi ./cmd/yazi
go build -trimpath -o yazi-runtime ./cmd/yazi-runtime
# or (both land in GOBIN):
go install ./cmd/yazi ./cmd/yazi-runtime
```

For optimized native release builds with cgo available, the runtime can use
SQLite's cgo driver instead of the portable pure-Go driver. The two tags must
be supplied together so FTS5-backed evidence search remains available:

```sh
go build -trimpath -tags 'yazi_sqlite_cgo sqlite_fts5' -o yazi-runtime ./cmd/yazi-runtime
```

Default and `CGO_ENABLED=0` builds continue to use the pure-Go SQLite driver.
Startup validates all schema migrations, including FTS5, and fails rather than
silently running with reduced database functionality.

Keep the two executables in the same directory. `YAZI_RUNTIME` can point
the frontend at another runtime for development and tests. Release archives and
managed updates always ship and replace both files as one verified unit.

The Nix package, the release archives and the desktop app all bundle the pure-Go
`yazi-sandbox` helper for managed SSH endpoints under `lib/yazi/remote/linux-amd64/` and
`lib/yazi/remote/linux-arm64/` (about 7 MB each, 2.7 MB compressed each). Each release
archive carries both, which adds about 5.8 MB to its `.tar.gz`. The helper runs sandboxes
through runc, so only Linux endpoints get a packaged copy; the Nix package also carries the
darwin agents. Older packages ship `yazi-runtime` there instead, which the client still
accepts. Managed targets are Linux and macOS on amd64 and arm64; a macOS endpoint has no
packaged helper and needs a source checkout or a cached helper. When an endpoint has
`managed_binary = true` and no explicit `remote_binary`, Yazi detects the
remote platform, uploads the matching helper into the remote user's private
cache, verifies it, and reuses it. An explicit `remote_binary` is unmanaged:
Yazi expects that command or path to already exist remotely.
