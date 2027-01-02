# Sandboxed execution

A chat started without a folder is always sandboxed in no-file mode, with its
private folder as the only folder it can reach. See
[Chats without a folder](chats-without-a-folder.md).

Yazi uses native Seatbelt on macOS and managed rootless `runc` on Linux. Named
SSH endpoints use remote `runc`. The host daemon remains the trusted control
plane for credentials, model calls, sessions, permission decisions,
and audit state.

New persistent sessions are sandboxed by default: a fresh session, an imported
one (`session.import`, `--resume session.jsonl`) and a launch that adopts this
directory's unstarted session all get the marker, and the marker is
"sandboxed" whenever the daemon has a backend. A session that predates the
marker, or that is not covered by the previous sentence, remains in host mode
until you turn its sandbox on. A subagent does not take this default: it
inherits its parent's setting, so a child of a sandboxed session is sandboxed
and a child of a host-mode session stays in host mode.

An old `sandbox_backend` value of `container-api` is normalized to `seatbelt` on
macOS or `runc` on Linux; it is not a selectable execution backend. An empty
backend remains an explicit global opt-out.

Sandboxing can also be changed per session. Use `/settings` and set **Sandbox
this session**, or run `/sandbox off` and `/sandbox on`. The session must be
idle and have no running background processes. Changing the setting rebuilds
the tool runtime immediately. Disabling it makes tools execute directly on the
selected local or SSH endpoint. Enabling it requires a configured global
backend. A failed rebuild restores the previous setting and runtime.

A change that reaches the daemon while a turn runs is held until the turn ends.
What you change meanwhile (model, effort, speed tier and the rest) stays, and two
held changes apply in the order you made them
(`internal/app/session_settings_held_test.go`). The same holds while an endpoint
switch is still connecting: what you pick then stays. If work started in the
chat meanwhile, the switch is refused and you repeat it. A switch that fails
takes back its own change only
(`internal/app/session_settings_switch_test.go`).

`/sandbox status` answers with the session's stored preference, not with what a
process happens to be running under: `Sandbox: on (read-write) · backend
seatbelt` when the session is sandboxed, `Sandbox: off · backend seatbelt` when
it is not, and `· unavailable on this daemon` when the daemon has no backend at
all (an empty `sandbox_backend`, the global opt-out). The same answer is what
the web chat's sandbox switch and the settings panel show. It comes from the
daemon method `sandbox.status`, which reads exactly one field, `session_id`
(`internal/app/service_handle.go`). A client that misspells that field gets a
refusal rather than a reassuring "off": the payload is decoded strictly, a blank
`session_id` is a `bad_request`, and so is one naming a session the daemon does
not have. A call with no session at all is the one exception - the landing
composer asks before its conversation exists - and it answers the daemon-wide
part only (`available`, nothing enabled).

The daemon-wide answer, `sandbox.global_settings`, reports the backend, socket
and image this daemon is running with, not what `config.json` says now. The
web's **sandbox_enabled** row and the TUI's **Global sandbox backend** row are
drawn from it, and an empty backend reads as "sandbox off". Re-reading the file
made a daemon enforcing Seatbelt (or runc) report off whenever the file held no
backend: an edit since the daemon started, or a daemon started with a
different `YAZI_CONFIG` or `YAZI_SANDBOX_BACKEND`. A change written through the
setting updates the live value with the file; a hand edit of `config.json`
shows after a daemon restart, which is also when it takes effect. Seatbelt and
runc report through the same code: `TestSandboxStateIsReportedOnForEveryBackend`
(`internal/app/sandbox_state_backends_test.go`) injects each backend through
`Config.SandboxBackend` and a stand-in backend, and checks `sandbox.status`
before and after the runtime starts, and checks the global answer.

## Breaking changes

Behaviours that changed with this release, each described in its section below.

- **macOS: SSH needs two approvals per destination.** `host.ssh` shares the
  agent and the public ssh files, and every destination you connect to also
  needs its own standing `network.ssh` grant for `host:port` (a bare host means
  port 22) - see "SSH from the macOS sandbox".
- **macOS: the sandbox rewrites `~/.ssh/config`.** A generated `Host *` block
  routes every host through the session broker's CONNECT helper, your copied
  config folds in after it, and `ssh`, `scp` and `sftp` wrappers on the worker
  PATH pass that config explicitly - see "SSH from the macOS sandbox".
- **A missing SSH agent socket no longer fails the sandbox.** When the approved
  socket is absent or not a socket, the sandbox starts without an agent - no
  `SSH_AUTH_SOCK` - instead of refusing to start; the generated ssh config, the
  broker helper and the copied ssh files are still written, and the missing
  socket is recorded as a `sandbox-ssh-socket-missing` incident.
- **`sandbox.status` refuses a session it does not have.** A blank or unknown
  `session_id`, and any field name other than `session_id`, is a `bad_request`
  instead of a status saying "off" - see the per-session paragraph above.
- **`fec0::/10` counts as private.** The IPv6 site-local range is refused on
  the public routes like the other reserved ranges, so a destination in it
  needs `network.private` ("Permissions").
- **Host grants match regardless of case.** A `network.private` or
  `network.ssh` grant answers a request whose host spelling differs only in
  letter case, and an exact `network.ssh` grant passes the broker's exactness
  check in either spelling ("Permissions"). The case-insensitive folding
  applies to the literal text of a grant's pattern only: glob syntax
  (`*`, `?`, `[...]` ranges, `\` escapes) is matched as written, so a range
  such as `[A-Z]` keeps its case and never covers lowercase hosts the user did
  not grant ("Permissions").

## macOS native layout

Seatbelt launches every shell, file/image helper, Python kernel, and background
process under a generated deny-default profile. Each canonical project gets:

- its real project path as `$YAZI_WORKSPACE`, read/write;
- private `home`, `cache`, and `tmp` directories under Yazi state;
- read-only access to the pinned standalone Python runtime and kernel source;
- minimal macOS runtime libraries and executables;
- no real home, unrelated projects, credentials, browser data, Yazi database,
  daemon socket, or other project storage;
- no arguments and no environment of programs outside the sandbox, where API
  keys often are. macOS shows them to every program of the same user unless a
  profile denies it (`TestSeatbeltHidesOtherProgramsEnvironment`).

The launcher clears the host environment. It supplies a minimal PATH, private
HOME/cache and a private temp path through `TMPDIR`, `TMP`, and `TEMP`, plus the
workspace path, locale, and the session network broker address. Commands and
child processes inherit the Seatbelt profile. The real shared `/tmp` remains
denied. Programs that hard-code absolute `/tmp` paths must support a configurable
temp path; Seatbelt controls host-path access but cannot remap a path into a
private filesystem namespace. Closing or
replacing a worker cancels tracked commands, kernels, and background managers
before policy activation completes.

The output of background processes is kept
[outside the sandbox](subagents.md#when-a-background-process-is-lost), so the agent
can still read it through yazi when the sandbox is gone. No sandbox can read these
files, not even the one of the same chat
(`TestSandboxedProcessOutputOutlivesTheSandbox`).

Seatbelt does not provide Linux namespaces, a read-only root filesystem, cgroup
limits, PID namespaces, or seccomp. The macOS contract is OS-enforced host-data,
IPC, and network authority—not a claim of container-equivalent kernel isolation.
Unsupported resource limits fail instead of being ignored.

## The first sandbox on Linux

The first sandbox on a machine has to fetch the image (about half a gigabyte to
download, 1.7 GB unpacked). The daemon starts fetching as soon as it runs, so a
chat opened later often finds it ready. A message sent before that waits, is
shown in the chat at once, and says where the set-up is:

    Setting up the sandbox for the first time: downloading 312 of 900 MB
    Setting up the sandbox for the first time: unpacking 420 of 900 MB
    Setting up the sandbox for the first time: preparing the Nix store

Stop ends the wait. There is one download per image: a second chat joins it.
A download that stops or sends nothing for a minute is taken up from where it
was, twice more by itself, and again by the next message. An unpack that was
cut off is thrown away and done again from the downloaded files.

Before any of that, yazi checks in milliseconds that the machine can run a
sandbox at all, and if not says everything that is missing in one message:

| Missing | What to do |
|---|---|
| `slirp4netns` (network access) | `sudo apt install slirp4netns`, `sudo dnf install slirp4netns` or `sudo pacman -S slirp4netns` |
| AppArmor restricts user namespaces (Ubuntu 23.10 and later) | a profile for yazi's runc only (below); or turn the protection off for the whole computer with `echo kernel.apparmor_restrict_unprivileged_userns=0 \| sudo tee /etc/sysctl.d/60-yazi.conf && sudo sysctl --system` |
| user namespaces turned off | `user.max_user_namespaces=15000` (or `kernel.unprivileged_userns_clone=1` on older Debian), set the same way |
| less than 4 GB free where the image goes | free some space |

`/sandbox off` runs the chat without a sandbox instead.

To keep the Ubuntu restriction for everything else, give yazi's runc its own
AppArmor profile. Save this as `/etc/apparmor.d/yazi-runc`, with the state
folder of your account, then run
`sudo apparmor_parser -r /etc/apparmor.d/yazi-runc`:

    abi <abi/4.0>,
    include <tunables/global>
    profile yazi-runc /home/*/.local/state/yazi/sandbox/bin/runc flags=(unconfined) {
      userns,
    }

## Linux layout

Linux uses Yazi-managed rootless `runc` with a read-only root, dropped
capabilities, `no-new-privileges`, seccomp, PID limits, private writable state,
and a private network namespace. Yazi downloads pinned runtime assets and
verifies their SHA-256 digests. No Docker engine is required on Linux.

The seccomp allow-list permits the timerfd syscalls the GHC runtime uses
at startup (`internal/sandbox/runc_backend.go`, `defaultSyscalls`), so
GHC-built tools such as nixfmt and ShellCheck run inside the sandbox
instead of aborting with `timerfd_create: Operation not permitted`.
It also permits `creat`, which GNU tar uses to create an archive, so
`tar -cf out.tar dir` works inside the sandbox instead of failing with
`Cannot open: Operation not permitted`
(`TestRuncSeccompAllowsCreatForGNUTar`).
`membarrier` and `sched_setaffinity` are allowed too because .NET (CoreCLR)
calls both at startup and aborts with `Failed to create CoreCLR` when either
returns `EPERM` (`TestRuncSeccompAllowsMembarrierAndSchedSetaffinityForCoreCLR`).
The macOS Seatbelt sandbox does not use seccomp at all (it is a deny-default
profile and has no syscall filter), so it has no equivalent restriction.

The container runs in its own user namespace with one mapped uid/gid, and
keeps `no-new-privileges`. Its capability sets contain exactly
`CAP_DAC_OVERRIDE` (bounding, effective and permitted; nothing in inheritable
or ambient). Without it `nix` cannot install packages: it downloads a
read-only unpacked directory and renames it into `/nix/store`, and the
ownership check fails with `renaming /nix/store/tmp-...: Permission denied`
(`TestRuncSpecGrantsOnlyDacOverrideInItsUserNamespace`). Because the process
is in a mapped user namespace, the capability only applies to files whose
owner is mapped into that namespace. It does not override read-only mounts
(they fail with `EROFS`) and does not bypass seccomp. Adding `CAP_FOWNER` was
tested and made no difference.

Resource limits (`Specification.Limits`: memory, CPUs as a fraction of one CPU,
and PIDs) are written into the container's OCI `linux.resources`, so the kernel
enforces them through the container's cgroup instead of yazi watching
processes. The container gets a cgroup namespace, so `/sys/fs/cgroup` inside is
its own cgroup and a process reads back the limit it runs under. Rootless runc
needs the host to delegate a writable cgroup v2 with the memory, cpu and pids
controllers. A limit someone asked for explicitly is refused with the reason
when the host cannot delegate (`checkLimitDelegation` in
`internal/sandbox/runc_backend.go`). The default hardening cap (PIDs 1024,
marked `Limits.BestEffort`) is best effort instead: it is dropped with one
logged line and the sandbox starts, and if runc itself cannot apply it, `Start`
retries once without it - a default must never stop a sandbox. The shared suite
runs under a transient `systemd-run --user --scope` so its limits case has a
delegated cgroup when the machine has a user manager
(`scripts/sandbox-suite.sh`).

### Content-addressed images, Nix stores, and GC

Linux runc image roots are immutable once unpacked. A new install is laid out
under `<sandbox state>/images/<sha256(image)>.cas/`:

- `<digest>/` is one unpacked image root, named from its content digest and
  holding `.complete` and `.digest`. Nothing is ever renamed or deleted under a
  running container: the container's `config.json` `root.path` names that
  digest directory, so a live sandbox keeps its own root for as long as it
  runs (`resolveCurrentImage`, `configFor` in
  `internal/sandbox/runc_backend.go`).
- `current` is a tiny pointer file naming the digest to use. It is written
  atomically (temp file plus `fsync` of the temp and parent directory, then
  rename) under `<base>.lock`. Every digest used as a path is validated as
  `sha256:` plus 64 lowercase hex digits; an invalid index digest or manifest
  body is rejected before anything is unpacked. An empty or unparseable
  `current` is recoverable: it is moved aside to `.current.bad-*` with a log
  warning and Yazi falls back to the legacy root or a fresh pull.
- The legacy layout is `<sandbox state>/images/<sha256(image)>/` with
  `.complete` and no pointer. It is read as the current image with an unknown
  digest until the first update check replaces it; a legacy image with no
  `.digest` counts as different from the registry and is updated. Legacy
  directories are never modified by Prepare.

Each project's persistent Nix store is keyed the same way:
`<project>/nix-<digest-short>` for a content-addressed image root. For a
legacy image the store is `<project>/nix` only when its `.yazi-seeded` marker
names that image (and its digest when the marker records one) and the image's
`/bin/sh` target exists in the store; otherwise Yazi seeds a separate
`<project>/nix-legacy-<short hash of image>` store. A legacy store is never
seeded in place over a store another image may be using. Prepare mounts the
store matching the root it resolved (`/nix` in the container), seeds a missing
store once from that image's `/opt/yazi-nix-seed.tar` via a temp directory and
rename (marker written last), and records the current store name atomically
in `<project>/nix.current`. A new digest gets a fresh store; the old store
stays untouched until GC. Packages you installed with `nix profile install` or
`nix shell` are therefore kept across sessions with the same digest and are
gone from a new digest's fresh store (they download again from the binary
cache on first use); the sandbox logs `Sandbox Nix store refreshed for the new
image; nix packages you installed will download again on first use.` when a
new store is seeded and the project already had a previous store (including a
legacy re-seed).

#### The shared Nix store

A content-addressed image is not copied into every project. The image's `/nix`
is kept once per digest, beside its digest root, at
`<images>/<sha256(image)>.cas/.nix-<sha256-digest>` (outside the rootfs, so it
can be a bind source; the leading dot keeps an older yazi sharing the state
folder from collecting it, since its collector deletes every other folder in
`.cas` after an hour). It is made on
first use from the image root's own `/nix`: files are hard links and
directories are new (`ensureNixBase` in `internal/sandbox/nix_shared.go`);
Prepare and the startup prewarm make it when the image arrives. A state folder shared with an older yazi: its
collector leaves the hidden base alone (tried with the collector of f72c3069
over such a state folder: the released digest root went, the bases stayed),
and the current collector takes the base together with its digest root
(`TestSharedNixBaseIsCollectedWithItsDigest`).

Each project gets a small skeleton instead, `<project>/nix-<digest-short>-shared`:
`store/` holds one symlink per store entry of the image pointing to
`/opt/yazi/nix-base/store/<name>`, `store/.links` is an empty writable
directory, and the rest of `/nix` (the Nix database and the other files of
`var/`) is copied. The container mounts the skeleton read-write at `/nix` and
the image's base read-only at `/opt/yazi/nix-base` (a directory in the image
root, made when the base is). Nix therefore sees the image's paths without a
copy, and `nix profile install`, `nix shell` or `nix build` write into the
project's own skeleton. No project can change the image's store or another
project's: the base is mounted read-only and every skeleton is a directory of
its own.

**Mount targets stay in the image root.** The only mount targets are `/nix`
and `/opt/yazi/nix-base`, both directories of the read-only image root. The
skeleton's `store/` *is* readable and writable by the project's sandboxes, and
they can exchange it for a symlink; no mount lands there, so that only breaks
the project's own sandboxes (their `/bin/sh` is not found) and leaves the
image root, the base and other projects untouched (tried in the VM: 200 starts
while the folder was swapped 781 times).

A project that already has a full store of its own (`nix-<digest-short>`, made
by an older Yazi or by the fallback below) keeps using it and whatever was
installed in it. One whose `store/` holds nothing the image's store does not
(no package installed; `.links` is not a path) becomes the shared skeleton -
but only while no live container mounts it: a running chat may still install
into it. The old full store is then the collector's: taken once the skeleton
is current, nothing mounts it and its hour has passed
(`TestAnOwnStoreWithOnlyImagePathsBecomesTheSharedSkeleton`,
`TestAnOwnStoreWithAPackageInstalledIsKept`,
`TestAPristineOwnStoreWithALiveMountIsNotConverted`). Once a project points
at its skeleton, later starts follow the pointer and do not touch the
released full store. A legacy image layout, or an image whose rootfs carries no
`/nix`, still gets the full copy from `/opt/yazi-nix-seed.tar` as described
above. The shared base is collected with its digest root
(`CollectReleasedStorage`): it is kept while the digest is current, inside the
one-hour grace, or while a live container mounts a path under it. On an image
update the pointer moves to the new digest: running sessions keep the mounts
of the old base and their own store until they stop, and the old base goes
with the old digest after the grace.

**Which runc.** A runc below 1.4.3 (without the 2021 mount-race fix,
CVE-2021-30465, and the November 2025 symlink-exchange fixes, CVE-2025-31133,
CVE-2025-52565, CVE-2025-52881) or one whose version cannot be read gets the
full copy in each project instead (`sharedStoreAllowed` in
`internal/sandbox/nix_shared.go`). When a start fails on the shared layout
itself (runc's error names `/opt/yazi/nix-base`, `/nix` or that `/bin/sh` is
not there), Yazi makes the project a full copy of the image's Nix store as
for a project without the shared store, and tries once more; the daemon log
has one line saying why (`Start` in `internal/sandbox/runc_backend.go`). What
was installed in the shared skeleton downloads again (the refresh notice says
so); the skeleton itself stays where it is, for a chat of the project that
may still be running on it, and the collector removes it once it is no longer
current, not mounted, and past its hour
(`TestAReleasedSkeletonIsCollectedWhenNotMountedAndOld`). The full copy the
fallback made carries a `shared-layout-failed` third line in its marker, so
later starts and a restarted daemon keep it instead of converting it back to
a skeleton for that image digest. The backend also remembers the layout
failed: other projects get a full copy directly until the daemon restarts
(`TestAFailedSharedLayoutIsRememberedAndMarksItsFullCopy`). Any other failure
(the network helper, a port, a full disk) leaves the project's store as it
was (`TestAStartThatFailsForAnotherReasonKeepsTheSharedStore`).

**`nix-collect-garbage` in a skeleton** (tried on the test machine with the
default image, Nix 2.36.1): it works and ends without an error. On a fresh
project `nix-store --gc --print-dead` lists no path - every store path of the
image is rooted by the profile the skeleton copied, so GC does not try to
delete anything in the read-only base. A path added in the project
(`nix-store --add`) is listed as dead and deleted from the skeleton; after
`nix profile install nixpkgs#hello`, `nix profile remove hello` and
`nix-collect-garbage -d`, 152 paths were deleted (48.4 MiB) and none was the
base's. `nix-store --verify` passes, and `nix path-info --all` counts as many
paths as `ls /nix/store` lists, before and after: the database still tells
the truth. `nix build` of a local derivation (`builtins.derivation` with
`builder = "/bin/sh"`) builds into the project's store and works.

**Limit: `nix-store --verify --check-contents`** reports every path of the
image as modified and exits 1. It hashes `/nix/store/<name>` as the symlink it
is, where the database records the directory of the base; plain
`nix-store --verify` (existence and registration) passes. Tried on the test
machine with Nix 2.36.1, 623 paths reported; nothing was changed by it.

#### Daily update check for a tag

A tag reference (`ghcr.io/kreato/yazi-docker:latest`) is checked at most once
per 24 hours per image. `(*RuncBackend).CheckImageUpdate(ctx, image)
(updated, err)` is synchronous and does the whole check: it reads the
24-hour stamp `<image base>.checked`, takes the image lock, re-checks the due
gate under that lock, makes one manifest request with the same `Accept`
headers and anonymous bearer token flow the image client uses for pulls, and
downloads a new digest directory when the digest differs. The compared digest
is the manifest content digest the platform uses: the per-architecture
manifest digest for an index, or the digest of a single manifest
(`oci.Client.Digest`, matching `UnpackWithDigest`, pinned by
`TestDigestAgreesWithUnpackForIndexAndManifest`). Manifest digests are
validated (`sha256:` plus 64 lowercase hex) and the fetched per-architecture
manifest's computed digest must equal the index descriptor before unpacking;
a malformed or mismatched digest fails Prepare/Check without touching files
outside the state directory. When the image is newer it
unpacks into `<digest>/`, flips the `current` pointer atomically, runs GC, and
returns `updated=true`. A download error leaves the old pointer in place and
returns the error; `Prepare` never fails because of a check or download.

The daemon owns the timer (`startSandboxImageUpdateCheck` in
`internal/app/service_new.go`): a live runc daemon starts one goroutine on the
service lifetime, runs the check at start and every 24 hours, logs errors,
and reports `updated` as one session-less `ui.notify` notice: "Sandbox image
updated" / "New sandboxes use it; nix packages you installed will download
again." The web shows it as a plugin notice toast and the TUI as a timed
status notice. The goroutine is tracked by `Service.bg`, so `Service.Close`
cancels the lifetime and waits for it instead of waiting for the next tick.
In offline mode (`--offline`) the daemon starts no check and makes no
registry request; the timer runs only where the startup prewarm would
(`PrewarmSandboxImage`, which is `!Offline` in `cmd/yazi-runtime`). The goroutine
reads the backend and image from the config on every tick, so switching
`sandbox_image` or the backend applies at the next check.
The backend starts no goroutines and has no `Close`. While no image is
unpacked yet, `CheckImageUpdate` is a no-op: `PrewarmImage` and the first
`Prepare` own the first pull, so the startup check cannot race it. A pinned
reference (`@sha256:...`) is never checked; pinning is how you opt out of the
daily check and background updates. A local image without `.digest` counts as
different, which is what moves an image unpacked by an older Yazi onto the
content-addressed layout.

#### Garbage collection

Old digest roots and old project stores stay on disk until they are
unreferenced, not current, and past a one-hour grace period. The shared
function is `CollectReleasedStorage` (`internal/sandbox/prune.go`):

- The current root named by a `.cas/current` pointer and the current store
  named by `<project>/nix.current` are never collected. A legacy store
  (`<project>/nix`) with no pointer is treated as current.
- An image digest root or project store referenced by a running, created or
  paused container is kept: GC reads each live bundle's `config.json`
  (`BundleImage` for `root.path` and `BundleMountSources` for the `/nix` mount
  source). An unreadable live bundle makes GC skip rather than guess.
- Anything else is collected only once its last-use stamp — the directory's
  mtime — is at least `releasedStorageGrace` (one hour) old. Prepare touches
  the image root immediately after resolving it (before a potentially slow
  Nix seed) and touches the store before returning, which covers the
  Prepare-to-`runc create` window without a new lock.
- Crashed seed temps `<project>/nix*.tmp-<pid>` are collected once the pid is
  dead (malformed suffixes get the same one-hour grace as image unpacks), and
  stale image pointer temp/bad files (`.*.tmp-*`, `.*.bad-*`) are collected
  past the grace. Unreadable entries and invalid pointers are reported as GC
  errors rather than skipped silently.

Store paths are read-only directories, so a store is deleted by
`removeNixStore`: it renames the store to `<store>.tmp-gc-<n>`, makes its
directories writable, and removes it. If Yazi exits halfway, a later GC goes on
with that leftover, and no session can mount a half-deleted store.

Prepare starts this GC in the background after resolving and stamping its
storage (`collectInBackground` in `internal/sandbox/runc_backend.go`), so a
session never waits for old stores to be deleted. It uses a non-blocking GC
lock: if another GC or a prune holds the lock it simply skips. `yazi sandbox prune` calls the same function with the same
live references and reports its work and errors (`CollectReleasedStorage`,
`ReleasedStorageOptions`); `PruneState` appends GC scan errors to
`report.Errors`. Disk use therefore includes the previous image root and its
Nix store until no container uses them and one hour has passed; after that
they are collected by the next Prepare GC, prune, or update check.

Proof: `internal/sandbox/runc_image_update_test.go` (running container's root
and store survive an update and GC, atomic pointer flip, legacy layout update
and grace, GC reachability and lock skip, due gate re-checked under the lock,
pinned reference, failed download keeping the pointer),
`internal/sandbox/runc_nix_store_test.go` (store per digest, legacy store kept,
unreadable marker/digest fails Prepare and deletes nothing),
`internal/sandbox/nix_shared_test.go` (skeleton over the image's base, mounts,
own store kept, a pristine own store becoming the skeleton only when no live
container mounts it, the fallback's full copy staying and the layout failure
remembered across starts, base collected with its digest), and
`TestPruneCollectsReleasedImageDigestsAndNixStores` /
`TestPruneReportsGCErrors`.

Egress is **not** filtered on this backend. The namespace is backed by
`slirp4netns` with public access and there is no broker, so `network.url`,
`network.private` and `network.listen` are never asked for, and a
grant stored for one is enforced nowhere: an approved URL is not the only URL the
sandbox can reach, a refusal does not block one, and a `network.listen` grant changes no rule (the
container's own loopback is already reachable from inside it, and nothing filters
it per port). `sandbox.PermissionEnforcement(BackendRunc, name)`
is the predicate that says so, and `sandbox.ScopeEnforceable` is the one the
prompt's offered choices (`internal/app/permission_choices.go`) and the
permission guide both ask; `filesystem.read`, `filesystem.write`, `host.ssh` and
`device` are enforced by a rebuild, and `host.kernel`/`host.computer_use` are enforced
daemon-side because the daemon performs them. Host-loopback protection comes from
`--disable-host-loopback` plus the port relay, not from the permission store.

Each sandbox with public network access runs one `slirp4netns` helper beside
its container. The helper ends with its sandbox: closing a sandbox closes the
helper's exit pipe (`--exit-fd`), signals its process group and waits for it,
so it leaves the process table instead of lingering as a zombie of the daemon
(`stopNetworkHelper` in `internal/sandbox/runc_backend.go`;
`TestRuncCloseReapsTheNetworkHelper`). The same pipe closes when the daemon
itself dies without cleaning up, so a crashed or killed daemon no longer leaves
helpers running under `init`
(`TestRuncCloseClosesTheExitPipeAndReapsAHelperThatLeftOnItsOwn`). Helpers left
behind by a daemon from before this change are not touched: they stay until
that machine reboots or you end them by process id.

Two consequences to know about:

- A sandbox whose daemon died loses its public network the moment the helper
  leaves. Such a container has no owner any more; the next daemon removes it
  once the dead daemon is provably gone (see "Containers a dead daemon left
  behind"), and until then it keeps running without outside network.
- The helper needs a `slirp4netns` that understands `--exit-fd` (0.4 or later;
  the flake pins 1.3.x). An older one on `PATH` refuses the flag, and a sandbox
  with public network access then fails to start with "start sandbox network"
  or "sandbox network helper exited during startup".

## Bindings and host ports

Local Linux `runc` sessions accept `sandbox_bindings` from `config.json`.
Each entry has a `type`, `source`, and `dest`:

```json
{
  "sandbox_bindings": [
    { "type": "filesystem", "source": "~/data", "dest": "/data", "access": "ro" },
    { "type": "hostport", "source": "127.0.0.1:8765", "dest": "127.0.0.1:9765" }
  ],
  "sandbox_port_relay": "/nix/store/.../socat"
}
```

- `filesystem` binds a host path into the sandbox. `~` expands to the host home
  directory, and is expanded for `sandbox_port_relay` too. `access` is `ro`
  (default) or `rw`. Duplicate targets fail validation, and so does a target
  that exactly matches a mount the backend owns: `/proc`, `/dev`, `/tmp`,
  `/etc/resolv.conf`, `/workspace`, `/home/agent`, `/nix`, `/cache`,
  `/opt/yazi/python`, `/opt/yazi/relay`, and `/run/yazi-relay`. Nested paths
  such as `/workspace/data` are allowed.
- `hostport` exposes a host loopback port inside the sandbox. `source` and
  `dest` accept `:PORT` or `127.0.0.1:PORT`; destination ports must be `1024` or
  higher and unique within a session.
- `sandbox_port_relay` points at a directory containing `bin/socat` and is
  generated by the Home Manager module when a port binding or an MCP
  `bindToSandbox` entry is present.
- Port relays use a Unix socket and do not disable the sandbox's host-loopback
  protection. Only the configured ports are reachable.
- Bindings apply only to local Linux `runc`. Seatbelt and remote SSH endpoints
  do not apply them. The Home Manager module refuses to evaluate host-port
  bindings or `bindToSandbox` on a non-Linux host rather than emitting a config
  that fails at activation.
- Changing bindings requires rebuilding the session sandbox or restarting the
  daemon.

## Extra DNS servers

Local Linux `runc` sessions accept `extra_dns` from `config.json`:

```json
{ "extra_dns": ["192.168.1.1", "8.8.8.8"] }
```

Each entry must be a DNS server IP address. When set, these servers replace the
default sandbox resolver in the generated `/etc/resolv.conf`, mirroring
Docker's `--dns` and daemon-level `dns` configuration. Any host binding that
mounts over `/etc/resolv.conf` still wins, because user bindings are applied
after the generated one.

### HTTPS on macOS, and programs that ignore the proxy

Two limits explain most "the network is broken" reports from a macOS sandbox:

- **The keychain trust is not in the sandbox.** macOS outside trusts a TLS
  chain through the system keychain as well as the file bundle at
  `/etc/ssl/cert.pem`. The sandbox is allowed to read the file bundle, not the
  per-user keychain (a helper that could would read every item in it). So
  `curl https://example.com` fails with "unable to get local issuer
  certificate" for a chain that only the keychain trusts, while github.com,
  pypi.org and registry.npmjs.org work. `openssl verify -CAfile
  /etc/ssl/cert.pem` fails for the same host outside the sandbox too. If a site
  fails that way, use one whose chain is in the bundle, or fetch it outside
  the sandbox.
- **Node's `fetch` ignores the proxy.** The sandbox routes network through
  `HTTP_PROXY`/`HTTPS_PROXY`; `curl`, `git` and `bun fetch` honour them, but
  Node's built-in `fetch` does not unless the program passes a proxy
  dispatcher. A Node script that fetches nothing while `curl` works is this,
  not a sandbox denial.

## How a prompt lists its answers

What allows is listed first and what refuses last, in the terminal and the web,
for sandbox prompts and for the questions agents and plugins ask. A plain yes/no
question in the terminal still opens on Deny, so a stray Enter allows nothing. So does
a question whose author put the refusal first.

In the terminal, a prompt that opens while you are typing does not take your
keys. For about a second after it appears (and after your last keypress) your
keys keep going into the message you were writing, the prompt paints no `›`
marker and its footer says "↑↓ or click to answer · Enter sends your message"
("↑↓ answer · Enter sends message" where that does not fit). Over a half-written
message it says so from its first frame, also a prompt that is left when the one
above it goes, so what Enter does is what the prompt says
(`internal/tui2/app/approval_draft_test.go`). Once you pause, the prompt takes the
keyboard; a held key does not answer it,
and a paste never does. When the message already holds text, only `↑`, `↓`,
`Tab`, `Esc` or a click on the prompt hand the keyboard to it, so Enter still
sends your message until you do. A click on one of the prompt's answer rows
answers it at once, whatever the message box holds - it is a deliberate act -
except in the moment the prompt appeared (400 ms), when a click was aimed at
what the screen showed before it did and answers nothing
(`internal/tui2/app/approval_click_test.go`). The guard is armed again when the
prompt in front is answered somewhere else - on your phone, say - so the prompt
revealed underneath is not answered by a click that was already on its way
(`TestAClickOnARevealedPromptAnswersNothing`,
`internal/tui2/app/approval_cut_test.go`).

**No letter answers a prompt by itself.** `y`, `n` and `d` move the highlight to
the narrowest allow, to Deny and to Deny with comment, the way `a`, `p` and `g`
move it to the session, project and global answers; Enter gives the highlighted
answer, and `Esc` denies at once. A second, different letter means you are
writing: the highlight goes back, the letters go into the message box, and Enter
sends your message while the prompt stays open. So "happy to" or "lg" and Enter
answer nothing. The same letter twice (`yy`) still only highlights, and a pause of
a second starts over. Where the prompt stands over another panel there is no
message box to write into: the word goes nowhere and the prompt waits again, so
an Enter at its end answers nothing either. This holds for every prompt that opens
on its own in the terminal: sandbox and file prompts, cards, questions of agents
and plugins, and the first-run trace question (where Space no longer answers
either). If you answer one prompt and another is already waiting behind it, the
same key press does not answer the second one. Tests:
`internal/tui2/app/approval_words_test.go`.

A diff that hides content (an instruction file's line cut at the size cap, or
rows cut from the end of the diff) is never allowed by one activation: the
first Enter or click on an allow answer only arms a confirmation the dialog
then paints (`again to confirm`), and the second one writes. One gesture never
does both: a held or doubled Enter only arms (the second Enter counts after the
same one-second pause as a new prompt), and so does a double click
(`internal/tui2/app/approval_twice_test.go`). Deny and Esc need only one -
refusing writes nothing. The web card asks twice the same
way with its Allow button. A diff that shows whole lines answers on the first
activation, as before.

In the terminal a prompt that arrives while a password, token or other text
field is open waits underneath that field, so the rest of what you type never
leaves it; close the field and the prompt is in front, with the status row
saying a question is waiting.

A prompt that opens over another prompt or over another panel (the model or
folder picker, say) hides what you were working in, the message box too. It waits
the same second, after it appears and after your last keypress, and drops the
keys you press meanwhile: they answer nothing and do not reach the hidden message
box, where Enter would send a draft you cannot see. After the pause the prompt
has the keyboard, also when the hidden box holds a draft. A click answers it as
above (`TestKeysGoNowhereBehindADialogThatCoversAPanel`,
`TestKeysGoNowhereBehindAPromptOverAPrompt`,
`TestAPromptThatSurfacesOverAPanelKeepsItsKeysFromTheMessage`,
`internal/tui2/app/approval_cut_test.go`).

Proof: `TestApprovalWhileTypingKeepsTheDraftAndTheDialog`,
`TestApprovalLetterPointsAtALastingScope`,
`TestApprovalReplacingAnotherDoesNotTakeTheSameKey`,
`TestHeldLetterDoesNotAnswerTheNextPrompt`,
`TestPasteWhileApprovalWaitsGoesToDraft`,
`TestExtensionDialogIgnoresTypingUntilQuiet`,
`TestAppliedDiffTypingDoesNotUndo` and `TestConfirmDialogIgnoresInFlightKeys`
(`internal/tui2/app/approval_typing_test.go`); the two-activation allow on a
cut diff is
`TestAllowOnACutDiffAsksTwice`, `TestAllowOnACutDiffByClickAndEnterAsksTwice`
and `TestDenyAndWholeDiffKeepTheirKeys`
(`internal/tui2/app/approval_cut_test.go`).

You are only asked when you can say yes. On Linux (`runc`) there is nothing to
approve for `network.url`, `network.private`, `network.ssh` and `network.listen`,
so the agent is told that right away and you see no prompt. It is told to go
ahead, because that sandbox filters no connection.

Proof: `TestEveryPromptCanBeAllowed`, `TestSelectListsRefusalsLast`
(`internal/app/prompt_answers_test.go`), `TestAllowsFirstKeepsTheAgentsOrderWithinEachGroup`
(`internal/acpbackend`) and `TestAccessDoesNotAskForWhatCannotBeGranted`
(`internal/tool/sandboxed`).

## On-demand filesystem grants

When the agent asks for a host path that the sandbox does not expose, the TUI
offers an allow/deny prompt. On a local `runc` session an approval rebuilds the
sandbox with that path bind-mounted at the same location, and the agent resumes
with the answer.

- The host path is checked before the prompt appears. A missing or relative
  path is answered to the agent immediately, so the user is only asked about a
  directory that can actually be shared. The prompt itself refuses a pattern or
  a path that disappeared in the meantime.
- A path already covered by another mount, or one that collides with a sandbox
  built-in target, is not mounted twice: `runc` rejects duplicate destinations,
  which used to fail the whole runtime.
- Only the session a session-scoped grant belongs to is rebuilt; a global or
  project grant rebuilds every matching session.

### Graphics cards and other devices (Linux)

The Linux sandbox starts without your computer's devices. When a program in it
needs one, the agent asks for it by its path, for example `/dev/dri` for the
graphics card. Answer **This project** and every chat in this project has it from
then on, also after a restart of yazi. **Always** gives it to every project. There is
no "once", because a device stays for as long as the sandbox runs.

You can also set it up yourself:

- For one project, tell the agent "ask for access to `/dev/dri`" and answer
  **This project**.
- For every project, in a terminal. `set` replaces the list, so name all devices
  you want:

  ```sh
  yazi sandbox permissions set device /dev/dri,/dev/kvm
  ```

- With home-manager:

  ```nix
  pinned.sandbox_permissions = [
    { permission = "device"; resource_pattern = "/dev/dri"; decision = "allow"; }
  ];
  ```

To take a device away again, remove its row under `/sandbox permissions` in the
terminal, or under Settings → Agents & tools → Sandbox permissions in the web
chat.

Good to know:

- **Your account needs access too.** Graphics devices usually belong to the groups
  `video` and `render`, `/dev/kvm` to `kvm`. When your account may not open the
  device, you are not asked; the agent is told which group is missing. Add yourself
  (`sudo usermod -aG render,video $USER`), log in again and restart yazi.
- **The drivers are not included.** The sandbox gets the device; the agent still has
  to install what the program needs, such as Mesa.
- **A folder stands for the devices in it** when the sandbox starts. Links such as
  `/dev/dri/by-path` are left out, and a device you plug in later is there after the
  next sandbox start.
- **To keep one device out** of an allowed folder, add a rule for it with
  `decision = "deny"`. It can also name a folder in between.
- **A device that is missing** stays approved and is left out until it is back.
- **Never passed on:** disks, under any of their device names, because raw access to
  one reaches every file on it; text consoles such as `/dev/tty1`; and the parts of
  `/dev` the sandbox has itself.
- A chat on another machine and a sandbox in no-file mode get no devices. On macOS a
  `device` approval is only for a container socket (see "Docker inside the sandbox").

Each device is bound on its own (`deviceMounts` in
`internal/sandbox/runc_backend.go`); which ones a grant stands for is decided by
`DeviceNodes` (`internal/sandbox/devices.go`) and `applyDeviceGrant`
(`internal/app/sandbox_device_grant.go`). Proof: `TestDeviceGrantReachesItsProjectOnly`,
`TestDeviceFolderGrantLeavesOutRefusedDevices`, `TestDeviceRequestOnLinux`,
`TestOnlyApprovedDevicesAreMountedWithoutNodev` and the suite's `devices/granted`.

### The project stays where it is

The agent can change everything in the project folder, but it cannot rename, move or remove
the folder itself. The same goes for the folders between a project and one you let it write to
above that project.

yazi also remembers where the project really was when the chat first started its sandbox. If the
folder leads somewhere else later, the chat does not start and names both places. When you moved the
project yourself, start a new chat in it. A project you reach through a link of your own works as
before. (`projectPins` in `internal/sandbox/runc_backend.go`, `pinGrantAncestors` in
`internal/sandbox/seatbelt_githooks_darwin.go`, `internal/app/project_root.go`; the contract cases
`files/workspace-root-stays`, `grants/folder-above-project` and `grants/project-parent-write`.)

### Denies inside an allowed folder

A deny grant is enforced on runc by masking: after every allowed bind mount,
the denied host path is mapped through each mount's source to every container
path it appears at (a binding of `/tmp/x` at `/data` exposes `/tmp/x/secret` as
`/data/secret`), and each one is covered by an empty file or directory from the
sandbox's own bundle (a writable directory, so a narrower allow can still be
mounted inside it; a read-only file). A project path is mapped to
`/workspace/<relative path>` too, because the workspace is the project mounted
there. For a `filesystem.write` deny under a read grant the path is instead
bound read-only (host path as source, container path as target) so reads keep
working and writes fail; if other mounts live under it, that half-enforcement
is reported rather than done. A write deny at or under a hidden path adds
nothing - hiding wins - unless a narrower allow re-opens that path. The mask never creates anything at the denied
host path. Order carries the permission store's own precedence: a narrower
allow under a denied folder is mounted after the mask and stays visible,
because a deny wins only when scope, permission and specificity tie.

A deny that cannot be masked - a path that does not exist yet, a glob such as
`/data/**`, a link that cannot be resolved - never stops the sandbox from
starting: the allowed folder containing it is left out instead, and the daemon
logs why. A missing path or a pattern inside the workspace is only reported as
not enforced: the workspace is the whole project and cannot be left out, and the
sandbox starts. A pattern (`**/.env`) or a path that does not exist yet inside
the project is not enforced on Linux and is reported in the daemon log.

A deny added while the sandbox runs takes effect on the next apply, exactly as a
revoked allow does: the backend replaces the Seatbelt worker or restarts the
runc container, so commands started afterwards see it, while commands already
running keep running (`grants/deny-added-while-running`). On an endpoint sandbox filesystem grants are not mounted at all (the
endpoint asks again with its own permission flow), so denies are not applied
there either, exactly like allows.

### Waiting for the answer: `background`

`request_access(...)` and `host_operation(...)` take `background: bool = False`
(also `rlm.request_access` / `rlm.host_operation`, and the `background` param of
the `permission.request` / `permission.host_operation` host methods).

- **Answering on a stopped chat.** A chat you stopped, and a subagent that
  Cancel stopped, can still have an open prompt. Your answer is recorded (the
  grant is stored, an instruction file is written or undone) and starts no turn:
  the agent reads it with your next message
  (`TestAnAnswerToAStoppedChatStartsNoTurn`,
  `TestAnAnswerForACancelledSubagentStartsNoTurn` in
  `internal/app/permission_stopped_test.go`). One case still starts a turn: a
  chat stopped with `session.stop_work` (which does not archive it) and answered
  only after a daemon restart, because nothing saved says it was stopped.
- **`background=False` (default): the call waits.** The agent stops inside the
  call until the user approves or denies, and the decision is the call's result
  ("allowed ..." or "denied by the user. User comment: ..."); an approved
  `host_operation` runs in that same call. The wait ends early, with the
  "approval required" answer, only when the request is withdrawn, the user
  cancels the turn, or the session's last client detaches (nobody can answer).
  Leaving does not lose the request: if you switch to another session, or were
  in another one when the agent asked, the prompt is shown when you open the
  session again, and your answer continues the task. A paid lookup and a
  subagent spawn on an endpoint are the exceptions: those requests authorize one
  call, so they end with it — unless a paired phone that is told about
  permissions would hear of the ask, in which case the request stays open for
  the phone to answer (see "No window open" below).
  There is no short timeout: `permissionWaitTimeout`
  (`internal/app/permission_wait.go`) is a 24-hour safety cap, so a prompt the
  user is away from stays answerable. Open prompts are also saved in the
  daemon's database and listed again after a restart, for the rest of that day:
  the answer you give then still applies the grant and resumes the session. A
  paid lookup and a subagent spawn are not saved, because the call they
  authorize is gone. A pending instruction-file change comes back too, with the
  before and after text the diff was made from, so allowing it writes what the
  diff showed; a change on a remote endpoint also remembers the endpoint, the
  folder and the exact edit call (every argument the agent gave), and makes that
  same call through the session's current edit tool
  (`TestARestoredRemoteChangeMakesTheSameCall`). If one of those
  changes cannot be rebuilt after a restart, it is dropped and the agent is told
  to propose it again.
  What is saved: the saved prompts live in the `permission_requests` table of
  the daemon's `state.db` (in yazi's state directory, readable only by you). A
  row holds what the prompt shows and what its answer needs: the permission and
  resource, the reason, and for a host command its argv and folder (environment
  variable names only, never their values). For an instruction-file change it
  holds the file's whole text before and after the change, because that is what
  the answer writes. A row is deleted as soon as the prompt is answered, replaced
  by a newer one, withdrawn, expires after 24 hours, or its session is deleted
  (`TestAReplacedPromptDoesNotComeBack`). At a restart every row is checked
  for consistency: a row that names another session, an instruction change
  whose id does not match its own content, or a change to a file that is not
  one of the project's instruction files is dropped, and the diff you are shown
  is rebuilt from the saved change rather than read from the row
  (`TestAnInconsistentSavedPromptIsDropped` and
  `TestASavedChangeToAnOrdinaryFileIsDropped` in
  `internal/app/permission_lost_test.go`). This is a consistency check, not a
  signature: the id is an unkeyed digest, so it catches a damaged or mixed-up
  row, not a deliberate edit by someone who can already write your state
  directory. What protects you there is that the change is still only written
  after you see its diff and allow it. A grant that must restart the sandbox to
  take effect (`filesystem.*`, `network.private` and `network.listen` on Seatbelt, `host.ssh`: the permissions whose backend entry has `Rebuilds`) cannot continue
  inside the turn, because replacing the runtime waits for the turn to end. The
  call then answers "approved, the sandbox is restarting, the harness continues
  automatically", the turn ends silently, and the harness starts the continuation
  turn from the restart notice itself (`finishDeferredDecision` in
  `permission_wait.go`); the user does not have to say "continue".
- **`background=True`: today's asynchronous workflow.** The call raises the
  request and returns "User approval is required" at once; the decision arrives
  later as a notice that starts a follow-up turn. Use it only when there is
  independent work to do meanwhile.

A one-time approval given while the agent's turn is still running belongs to
the turn the decision notice starts, not to the turn that raised the request:
ending that turn does not revoke it, and a prompt you type before the notice
runs does not spend it either. It ends with the notice's turn (or the next turn
if the notice could not be queued). Killing the daemon after approving while
the notice is still queued keeps the one-time grant, because the queued notice
is the prompt it was given for - but only for the rest of the ask's own day: a
restored approval ends when the request it was given for would have expired,
24 hours after it was raised, whether or not the daemon was up in between
(`TestARestoredOnceApprovalExpiresWithItsRequest`,
`TestTheExpiryTickEndsARestoredApprovalPastItsAsk`). An approval whose notice
turn is already running is never ended under it.

When a request is raised together with another
one, an answer is held until the whole batch is decided; if a later request in
the batch expires (after a day) or its call gives up, the held answer is sent
then, so its approval is not lost. A sandbox reload that waits for a long turn
also waits without a time limit; only the reload itself has one.

Sandboxed `bash` waits by default too, for its host-configuration prompts
(kubectl, talosctl, helm, docker, cloud CLIs, ssh, ...; not git, see "Git inside the sandbox"). The
prompts are raised with parking (`awaitCommandAccess`,
`internal/app/sandbox_command_wait.go`) and the turn is not cancelled; the wait
ends on the same conditions as above.

Pass `background=true` to `bash` to use the asynchronous flow for those
prompts: the requests are raised, the command is not run, and the tool returns
"the decision will arrive later as a notice" at once. The decision resumes the
task in a follow-up turn, so the agent can end the current turn instead of
sitting on the prompt. The flag only controls the permission wait; it does not
detach the command. The bash schema is shared by every backend
(`toolout.BashSchema`, pinned by `TestBashSchemaIsIdenticalAcrossBackends`), so
the field is present everywhere, but the local and remote backends refuse it
up front (they never raise a host-configuration approval) and only a sandboxed
command that raises a prompt reads it. What the model sees:

- **Denied:** "Access denied by the user: <paths>. The command was not run. User
  comment: ..." in the same turn.
- **Allowed, no restart needed:** the command runs in the same call.
- **Allowed, needs a restart (a mount):** "Access approved. The sandbox is
  restarting so the requested path can be mounted, and the harness continues this
  task automatically once it is back. The command was not run. Do not retry this
  command or call other tools now; end this turn." The resolve handler ends the
  turn silently and the restart notice continues it.
- **No answer** (no client attached, last client left): "... no
  answer arrived. The command was not run. Approve it, then retry the same
  command." The request stays open, as above. A prompt nobody answers for a day is
  withdrawn, whether or not a client is attached; the command asks again when it is
  retried. A cancelled turn surfaces as the cancellation. When a paired phone is
  told about the prompts, you can answer it from there too (see "No window open"
  below).
- **`background=true`:** "A request was raised for each item. The command was
  not run. The user's decision will arrive later as a notice; do not retry this
  command or call other tools now. End this turn."
- **`background=true` with nobody attached:** the same answer. The requests stay
  open for a day, until someone opens the session, and that decision is the
  notice; a paired phone that is told about them can answer them from there
  (`awaitCommandAccess`, `internal/app/sandbox_command_wait.go`).

Several paths in one command: every prompt is raised first and all are waited on
together; the call answers once every one is decided (restart wins over denial,
denial over no-answer). Waiting on all, concurrently, is the simpler correct
choice: waiting one by one let a decision land on a waiter nobody read yet
(reported undelivered, so a stray notice turn), and returning on the first denial
left other prompts open that would start a turn when finally answered.

A denial answered while a tool is parked is delivered as a denial (it used to be
reported as "approved, restarting" for session-scoped denies, and cancelled the
turn); the stored deny still queues a reload for the next prompt.
Proof: `internal/app/sandbox_command_wait_test.go`,
`internal/tool/sandboxed/bash_config_wait_test.go` (including
`TestConfigAccessBackgroundReturnsAtOnce` and
`TestBashPassesBackgroundToConfigAccess`).

### No window open: the request waits, and a phone can answer it

**A request stays open for up to a day whether or not anybody is attached; a
phone that is told about it can answer it from there.** A phone is told when it
is paired with this computer and has allowed notifications, the **Phone**
output is on, and its **Sandbox prompt** row is ticked (see
[notifications.md](notifications.md#phone)). Quiet hours do not change this.
Without such a phone the waiting rules above apply unchanged: a request nobody
is attached to answer stays open and answerable on screen until it expires, so
a prompt you never saw is waiting for you, not gone.

With such a phone, a request raised while no terminal or browser shows the chat
(or, for a subagent, a chat above it) is also kept for the phone. The same
happens when the last window closes while a tool waits. The tool does not wait:
the agent reads "approval required" and goes on or ends its turn. You answer
from the phone, or later in the terminal or the web chat, where the request is
listed as usual. yazi then continues the session with your decision.

A push counts against a limit of 30 an hour for one chat and its subagents, and
30 an hour for one phone. A request past either limit is not kept for the
phone: the phone did not hear of it. It stays answerable on screen as any
other.

For example, a scheduled task asks to run one command on the host overnight. The
phone says the chat needs access; you open it, press **Allow once**, and the
agent runs that command once.

This works for every permission a tool asks for and waits on: files and network,
`host_operation`, running a subagent on another computer, and confirming a paid
call. Answers mean what they always mean. A one-time allow, where it is offered, is for that request:
for a host operation, a subagent and a paid call it covers only the operation
that was shown (the same command; the same subagent name and files; the same
tool and price; a paid call's arguments are not shown, so they are not part of
it), and what is left of it is removed once the continued work is done.

A kept request ends without an answer:

- a day after it was first asked. Asking again does not add time;
- when the chat is stopped, archived or deleted;
- when you edit or retry a message, or go to another branch, and leave behind the
  part of the conversation it was asked in;
- when no phone would be told any more (signed out under Settings → Devices,
  notifications turned off) and no window shows the chat;
- when yazi restarts, as far as the phone is concerned: the push it was still
  owed is not sent again. The prompt itself is not lost, with one exception -
  open prompts are saved in the daemon's database and listed again on screen
  for the rest of their day (see the saved prompts above), but a paid call and
  a subagent spawn are not saved, because the call they authorize is gone.

A decision sent after a kept request ended for one of the reasons above is
refused, and says that nothing was approved. After a restart the saved prompt
is back, so an answer then applies as always.

Where it lives: `internal/app/permission_phone.go`; tests in
`internal/app/permission_phone_test.go` and, for the whole way from the push to
the command running once, `permission_phone_e2e_test.go`.

Proof: `internal/tool/sandboxed/permission_modes_test.go`,
`internal/app/permission_modes_test.go`, `runtime/python/tests/test_permissions.py`.

## Cloud CLIs (kubectl, aws, gcloud, saml2aws)

Cloud CLI tools read their configuration from your home directory, which the
sandbox does not have. The harness closes that gap in two steps: when a
sandboxed command runs one of these tools it raises a `filesystem.read` request
for the configuration the tool needs (`CommandConfigPaths`,
`internal/tool/sandboxed/config_paths.go`; the request is raised by
`ensureConfigAccess`, `internal/app/sandbox_grant_mounts.go`), and after the
approval it points the tool at the approved path through its own environment
variable (`configEnvForPath`, `internal/app/sandbox_config_env.go`):
`KUBECONFIG` for `~/.kube/config`, `AWS_CONFIG_FILE` and
`AWS_SHARED_CREDENTIALS_FILE` for `~/.aws`, `CLOUDSDK_CONFIG` for
`~/.config/gcloud`, `SAML2AWS_CONFIGFILE` for `~/.saml2aws`. Approve the
request, then retry the same command and the tool finds its configuration. On
the Linux (runc) sandbox the variable rides the container environment
(`session_runtime.go`, the filesystem-grant loop); on the macOS (Seatbelt)
sandbox it rides the worker's trusted environment
(`Specification.TrustedEnvironment`, which refuses the variables the sandbox
owns such as `HOME`, `PATH`, the proxy and `GIT_*`; `ValidateTrustedEnvironment`
in `internal/sandbox/sandbox.go`). The approval replaces the macOS worker, and
the replacement carries the new variable (`ReplaceFilesystemGrants`).

What a cloud CLI typically needs:

- `filesystem.read` of its configuration directory. That is the prompt the
  harness raises for you; you do not have to work out the path.
- On the macOS sandbox: `network.url` for each public API origin the tool
  contacts - for example `https://sts.eu-central-1.amazonaws.com` for AWS
  Security Token Service or `https://oauth2.googleapis.com` for `gcloud` - and
  `network.private` with `host:443` instead of `network.url` when the endpoint
  is a private address reached over a VPN (an EKS or GKE cluster endpoint, for
  example). Name the `network.url` origin exactly: a host wildcard such as
  `https://*.amazonaws.com` is refused rather than matched, because the network
  broker cannot enforce what it would cover (`matchURLPattern`,
  `internal/permission/permission.go`; pinned by
  `TestMatchResourceURLPatterns`); a path wildcard (`https://host/*`) is
  accepted and means the whole origin. A private answer to a public URL lookup
  is refused (`PublicNetworkAddress` and `PrivateDestinationError`,
  `internal/sandbox/network_policy.go`), and only the `network.private` grant
  makes the broker dial the private address
  (`internal/sandbox/network_private.go`). When both grants name the same
  endpoint, public answers ride the approved `network.url` origin and only
  non-public answers ride the private grant. Host names in `network.private`
  and `network.ssh` grants match regardless of case, so a grant copied from a
  kubeconfig (EKS endpoints are upper case) answers the broker's lowercased
  request (`MatchResource`, `internal/permission/permission.go`;
  `TestNetworkHostGrantsMatchCaseInsensitively`). Only the literal text of the
  pattern is folded: glob syntax is matched as written, so a character range
  such as `[A-Z]` in a grant keeps its case instead of silently covering
  lowercase hosts (`lowerHostPattern`, `internal/permission/permission.go`;
  `TestNetworkHostPatternKeepsGlobRangesCaseSensitive`).
- On the Linux sandbox no network grant is needed: egress is not filtered
  there (slirp4netns with public access, no broker - see "Linux layout"), so
  you are never asked for `network.url` or `network.private` on that backend.

Limitations to know about:

- The configuration approval is a read grant, so the directory is read-only
  inside the sandbox. Logins that refresh credentials by writing it back -
  `aws sso login`, `saml2aws login` - therefore fail inside the sandbox even
  though `aws sts get-caller-identity` or `kubectl get pods` work. This is a
  current limitation; the harness does not offer write access for these
  directories (an explicit `filesystem.write` request for the directory is the
  only way to write there today, and making that an offered flow is an open
  decision).
- Browser-callback logins do not work either. The command runs inside the
  sandbox, which has no browser to open and whose loopback is not your
  machine's: the container reaches the network through the slirp/relay setup
  (`internal/sandbox/runc_backend.go`) and the Seatbelt worker has no direct
  socket at all (`internal/sandbox/seatbelt_backend_darwin.go`), so a login
  page that redirects to `http://localhost:...` inside the sandbox is never
  seen by your browser. Use the forms that need neither a browser nor a local
  callback: `aws sso login --use-device-code` and `gcloud auth login
  --no-launch-browser`.
- Only the tool's own configuration is detected. A tool another tool starts is
  not: `kubectl` runs `aws eks get-token` through its exec plugin, so `~/.aws`
  needs its own `filesystem.read` approval (ask for it, or run `aws` once).
- Revoking a configuration grant on macOS removes read access to the path, but
  the replacement worker still carries the variable that names it until the
  session restarts; the tool then fails to read it rather than reading it.

### Smoke-testing the cloud CLI path

`scripts/smoke-seatbelt-cloud.sh` answers in one table whether the cloud CLIs
work inside a sandboxed session on this machine. It builds its own binary and
runs an isolated daemon (`YAZI_STATE_DIR`, `YAZI_DB_PATH`, `YAZI_SOCKET_PATH`
point into a temporary directory), never your live one. It creates one
throwaway session, turns the session sandbox on, pre-approves
`filesystem.read` for the config directories of the installed tools, and then
runs read-only probes of each installed CLI inside the sandbox:

```sh
scripts/smoke-seatbelt-cloud.sh            # builds yazi first
scripts/smoke-seatbelt-cloud.sh --yazi ./yazi   # reuse an existing binary
scripts/smoke-seatbelt-cloud.sh --keep     # keep the state dir for debugging
```

On macOS the probes run under the Seatbelt worker (`sandbox_backend: seatbelt`);
on Linux the same script drives the runc worker. The output is one
`TOOL PROBE RESULT DETAIL` row per command, with `PASS`, `FAIL` or `SKIP` (the
tool is not installed). The two network-touching probes
(`aws sts get-caller-identity`, `kubectl get namespaces`) first run outside the
sandbox and are skipped when they fail there too (no login, VPN down). No
network grant is given by default; pass the ones they need, and the AWS profile,
because a sandboxed command does not inherit your shell's `AWS_PROFILE`:

```sh
SMOKE_AWS_PROFILE=my-readonly \
SMOKE_NETWORK_URL=https://sts.eu-central-1.amazonaws.com \
SMOKE_NETWORK_PRIVATE=<cluster-api-host>:443 \
scripts/smoke-seatbelt-cloud.sh
```

Both lists are comma-separated and land in the throwaway daemon's own store.
`SMOKE_EXTRA="<command>"` runs one more command in the sandbox for diagnosis.
A `FAIL` on a network probe with the grants in place means the broker refused
the destination; its answer names the exact origin or host:port it wanted.
The throwaway daemon reads neither your `config.json` nor your plugins
(`YAZI_CONFIG` and `YAZI_PLUGIN_DIR` point into its state dir), and `--keep`
keeps only the state directory, never a running daemon.

Docker probes are opt-in (`SMOKE_DOCKER=1`), because they grant the container
daemon socket - see "Docker inside the sandbox (macOS)" below. Without the
flag the docker row reports SKIP.

The script runs each probe through the documented daemon RPC
(`yazi rpc`, `connection.bash_start` with `exclude_from_context=true` plus
`connection.bash_wait`), because there is no `yazi sandbox exec` CLI verb yet:
the sandbox verbs today are `sandbox permissions list|set|clear` and
`sandbox prune` (`internal/cli/cli.go`, `SandboxPermissionsCommand`). Adding
that verb on top of the same process-manager path is the smallest future
improvement; the script needs no change when it lands.

## Docker inside the sandbox (macOS)

A sandboxed command can run `docker build`, `docker run` and `docker compose`
on the macOS (Seatbelt) sandbox. Docker is never reachable by default: the
daemon socket is daemon-level authority over your whole machine - the daemon
runs outside any sandbox, and through Docker Desktop file sharing it can read
and change your home directory - so the sandbox only touches it after you
approve exactly that socket, and the approval cannot be stored wider than the
session (`seatbeltEnforcement`, `internal/sandbox/enforcement.go`).

What docker needs, and what the approval covers:

- **The daemon socket.** The docker CLI is a thin client: everything a
  `docker build` or `docker run` does happens in the daemon, and the CLI talks
  to it over a unix socket. Approve a `device` grant whose resource is the
  socket path (`request_access(permission="device", resource="/Users/you/.docker/run/docker.sock", reason="...")`).
  The approval is compiled into the worker profile as a connect rule for that
  one socket
  (`SeatbeltStoredSocketGrants` over `seatbeltProtectedSocketPaths`,
  `internal/sandbox/seatbelt_docker.go`), and a socket that names daemon
  authority is refused - one inside the daemon's own state directory, the
  daemon's live control socket when the daemon was started with a custom
  `--socket`/config `socket_path` (the daemon hands the backend the resolved
  path with `SetControlSocket`, wired in `internal/app/sandbox_backend.go`;
  `YAZI_SOCKET_PATH` stays an extra source), the SSH agent socket, or the git
  signing broker socket - so the approval can never reach the Yazi daemon or
  your SSH agent. The agent socket is refused whether or not a `host.ssh`
  grant exists, in every spelling the daemon's own `host.ssh` gate would
  accept: the socket `SSH_AUTH_SOCK` names (a relative value is resolved
  against the directory the daemon was started in), the socket `ssh_config`'s
  `IdentityAgent` names, and 1Password's default sockets
  (`~/.1password/agent.sock`, and on macOS the socket inside its Group
  Container). The daemon feeds the sockets its agent discovery
  (`hostAgentSocket`, `internal/app/ssh_agent.go`) finds to the backend
  (`SetProtectedAgentSockets`, wired in `internal/app/sandbox_backend.go`)
  (`TestSeatbeltProtectedSocketPathsProtectTheAgentSocketWithoutAHostSSHGrant`,
  `TestSeatbeltProtectedSocketPathsProtectTheFedAgentSockets`,
  `TestSeatbeltProtectedSocketPathsResolveARelativeAgentSocket`).
  Both spellings are compared, so a grant naming the
  `/private/...` alias of the socket (macOS resolves `/tmp` to
  `/private/tmp`) is refused too
  (`TestSeatbeltStoredSocketGrantsRefuseTheLiveControlSocket`).
- **The CLI binary.** `/usr/local/bin/docker` (and `/opt/homebrew/bin/docker`)
  is a symlink into `/Applications/Docker.app`, which the profile does not
  read. The same approval adds a read-only grant for the bundle directory the
  symlink resolves into and for the CLI plugin directories beside it
  (`docker compose`, `docker buildx`) and under your `~/.docker`
  (`DockerToolReadPaths`).
- **`~/.docker`, as a generated copy.** The worker does not use your real
  `~/.docker` as its configuration. Instead it gets `DOCKER_CONFIG` pointed at
  a sandbox-generated directory (`GenerateDockerConfig`,
  `internal/sandbox/seatbelt_docker.go`) holding only the non-secret settings
  of your configuration - an allowlist: the current context, aliases,
  features, plugins, detach keys and the display formats - with
  `cliPluginsExtraDirs` naming the plugin directories the worker can actually
  read, and the context metadata under `contexts/meta` copied, so `docker
  context ls`, `docker --context` and your installed CLI plugins keep working.
  Only `contexts/meta` is copied: TLS material under `contexts/tls` - a remote
  context's client certificate and its private key - is never copied.
  Everything else in `config.json` is dropped, and deliberately: the
  credential entries (`credsStore`, `credHelpers`, `auths`) name or carry
  registry credentials, and `HttpHeaders` and `proxies` can embed credentials
  too (a registry mirror's Authorization header, a proxy's
  Proxy-Authorization), so an allowlist that also drops unknown keys keeps
  the copy leak-free. The plugins
  Docker Desktop ships are always found; plugins you installed yourself under
  `~/.docker/cli-plugins` need the `~/.docker` *directory* grant (a grant on
  the `config.json` file alone does not expose the directory, and the
  generated configuration never names a directory the profile denies).
  The daemon writes the generated configuration and the copied context
  metadata through directory descriptors from the sandbox home
  (`ensureHomeDir` and `writeHomeFile`, `internal/sandbox/home_write_unix.go`),
  refusing a symbolic link at every component below the home and replacing a
  planted link instead of following it: the sandbox home is writable by the
  worker, so without this a worker could swap `.docker`, `config.json` or a
  file under `contexts/` for a link and redirect the daemon's next write into
  an arbitrary location
  (`TestGenerateDockerConfigReplacesAPlantedSymlinkAtTheConfigDir` and the
  neighbouring tests, `internal/sandbox/seatbelt_docker_test.go`). The
  credential helper
  (`docker-credential-desktop` with `credsStore: desktop`) answers the macOS
  keychain, which the sandbox cannot reach - and a helper that could would read
  every keychain item it has access to - so the copy strips it and pulls are
  anonymous. The copy keeps one empty `auths` entry for the reserved host
  `yazi-sandbox.invalid`: without any credential entry the docker CLI picks
  `docker-credential-osxkeychain` as a default store on its own and fails the
  same way, and the entry keeps it on its plain file store. A `docker login`
  inside the sandbox therefore writes to the generated copy only. The harness still raises the `filesystem.read` request for
  `~/.docker/config.json` when a sandboxed command runs `docker`
  (`CommandConfigPaths`, `internal/tool/sandboxed/config_paths.go`); approve it
  so the daemon can read your real configuration and the CLI can list the host
  plugin directory.
- **`DOCKER_HOST`.** The worker gets `DOCKER_HOST` pinned to the approved
  socket (`seatbeltApplyDockerAccess`), so the CLI dials the socket you
  approved rather than discovering another one and failing with a denial. With
  more than one approved socket the pick is deterministic - the sockets are
  sorted and the CLI is pinned to the lexicographically first one, while the
  connect rules cover every approved socket. The generated `DOCKER_CONFIG`
  wins over the pointer a `~/.docker` grant would have set (the first spelling
  of a variable wins in the worker's trusted environment).

The same rule runs wherever a device grant is written. One predicate decides
what this backend can store - on the macOS sandbox the resource must be a unix
socket and the scope must be this session - and every write door calls it
(`refuseUnstorableDeviceGrant` in `internal/app/sandbox_permissions.go`, over
the existing `ValidateSeatbeltSocketResource` predicate and the enforcement
table): at request time, before an approval dialog is ever shown
(`rejectProtectedPermissionRequest`); when a pending request is answered
(`sandbox.requests.resolve`, so a request raised before the rule existed and
answered by hand cannot store what the dialog would not offer); on the
admin-scoped `permission.put` write, which is a second door onto the same
store; and on `sandbox.permissions.replace_global`, which stores global rows
and so refuses a `device` grant outright on the macOS sandbox. A resource
activation refuses - a character device such as `/dev/kvm`, a planted file -
or a wider scope is refused there, because an approved or hand-stored grant
that failed every later activation used to brick the session it was meant to
help. The regression tests are
`TestRejectProtectedPermissionRequestRefusesDevicesActivationRefuses`,
`TestSandboxRequestResolveRefusesStaleDeviceRequest`,
`TestSandboxPermissionsPutRefusesStandingDeviceGrant` and
`TestSandboxPermissionsReplaceRefusesDeviceGrants`, all in `internal/app`.
The Linux sandbox has a rule of its own: see
"Graphics cards and other devices (Linux)".

The approved path is re-validated when the docker access is configured for
the session (`ValidateSeatbeltStoredAuthority` calls
`ValidateSeatbeltSocketResource`, `internal/sandbox/seatbelt_authority.go`)
and again when a worker starts, while the device grants are compiled into the
policy and the protected daemon state is re-checked before anything is
rendered (`SeatbeltStoredSocketGrants` and `seatbeltApplyDockerAccess`,
`internal/sandbox/seatbelt_docker.go`): it
must be a unix socket, resolve through a symbolic link to one (Docker Desktop
publishes `/var/run/docker.sock` as a link), or not exist yet - a missing
socket only ever yields a rule for exactly the path you approved, which does
nothing until the container daemon creates it. A planted regular file or any
other non-socket node at an approved path refuses the grant instead of being
dialled, and a socket swapped for a symbolic link after the worker started
simply stops matching: the profile is frozen at build time, so the connect is
denied rather than redirected.

The socket to approve is the one your docker installation uses. An explicit
`DOCKER_HOST` wins; otherwise the current docker context decides
(`docker context ls` outside the sandbox shows it), and finally the well-known
paths are tried in order: `~/.docker/run/docker.sock` (Docker Desktop),
`/var/run/docker.sock`, `~/.colima/default/docker.sock` (Colima),
`~/.orbstack/run/docker.sock` (OrbStack) and `~/.rd/docker.sock` (Rancher
Desktop) (`DockerSocketPaths`, `internal/sandbox/seatbelt_docker.go`). If you
are unsure, run `docker version` inside the sandbox once, read the socket path
from the denial, and approve exactly that path.

```text
docker version
# -> Operation not permitted: /Users/you/.docker/run/docker.sock
request_access(permission="device",
               resource="/Users/you/.docker/run/docker.sock",
               reason="docker build for the project")
# -> approved; the sandbox restarts and the command works
docker build -t my-image . && docker run --rm my-image
```

Limits to know:

- A `device` grant is only enforceable as one concrete unix socket. A device
  grant for anything else (say `/dev/kvm`) fails activation with a message, the
  same fail-closed rule an unpinnable `network.private` destination follows
  (`ValidateSeatbeltStoredAuthority`, `internal/sandbox/seatbelt_authority.go`;
  `TestSeatbeltAuthorityRefusesANonSocketDeviceGrant`). This section applies to
  the macOS sandbox. The Linux sandbox takes device files only, so a request for
  the docker socket is refused there.
- Registry authentication is anonymous inside the sandbox: the generated
  configuration carries none of the credential-bearing entries (`credsStore`,
  `credHelpers`, `auths`, `HttpHeaders`, `proxies` - the copy is an
  allowlist), so pulls from public registries work but a private registry asks
  for credentials the sandbox does not have (`docker login` inside the sandbox
  would store them in the sandbox's own writable configuration, never in your
  keychain). Pull private images outside the sandbox, or mount the needed
  credentials explicitly if a future version offers that. The keychain is
  never reachable from the worker: granting the helper's mach-lookups would
  expose every keychain item the helper can read, which is why the
  configuration is generated instead.
- BuildKit builder state lives under the generated configuration directory,
  which the sandbox home already lets the worker write, so `docker build`
  works without any write grant on `~/.docker`. Builders you created outside
  the sandbox are not visible (`docker buildx ls` shows the default builder
  only); a `docker-container` builder created outside cannot be reached.
- A `tcp://` or `ssh://` docker host names no socket; a sandboxed CLI cannot
  use one (a `tcp://localhost` endpoint would need a separate
  `network.private` grant for `localhost:2375`).

`scripts/smoke-seatbelt-cloud.sh` runs the same path opt-in:

```sh
SMOKE_DOCKER=1 scripts/smoke-seatbelt-cloud.sh
```

It resolves the socket, stores the `device` grant for it, and probes
`docker version`, `docker compose version`, `docker run --rm hello-world` and a
tiny `docker build`. Without `SMOKE_DOCKER=1` the docker rows report SKIP.

## SSH inside the sandbox

A sandboxed session has no private keys and no host `~/.ssh` directory. To give
it an SSH transport it asks for a permission instead: `request_access(
permission="host.ssh", resource="agent", reason="...")` once, and afterwards
plain `ssh`, `scp`, `rsync` and `git` over SSH just work through the normal
tools. Do not run `ssh` itself through `host_operation`; Yazi redirects that to
this permission because an SSH capability is wider than one command. `host.ssh`
gates the agent socket together with the copied ssh config and known_hosts, and
the session broker - not the ssh config - is the enforcement point: the worker
rewrites its own config, so the config is a convenience for ssh's defaults, not
a security boundary.

What the grant actually reaches the sandbox:

- the host's live SSH agent socket, bind-mounted at
  `/run/host-services/ssh-auth.sock` and exported as `SSH_AUTH_SOCK`; private
  keys never leave the host;
- the public ssh files, copied into a sandbox-owned directory and mounted at
  both `/root/.ssh` and `/home/agent/.ssh` (the sandbox's login shells reset
  `HOME` to `/root`), with 0600 modes so ssh does not reject the copied files.
  A symlinked `config` or `known_hosts` is followed when it resolves to a
  regular file no larger than 1 MiB whose content holds no private key - the
  Home-Manager and dotfiles layout, where both files are links into a managed
  store, used to leave the sandbox with the image's empty placeholders and every
  ssh failing with `Host key verification failed`. A link is never followed
  into a directory, a key-shaped name (`id_*`, `*.pem`, `*.key`, `*.p12`) - the
  link's or the target's - is refused whatever the link points through, and
  content containing `PRIVATE KEY` decides over the name, even when an
  `Include` glob reaches it
  (proof: `TestPrepareSandboxSSHDirFollowsSafeSymlinks`,
  `TestPrepareSandboxSSHDirRefusesUnsafeSymlinks`,
  `TestHostSSHGrantRefusesASymlinkedPrivateKeyAndRecordsIt`).
  **The link has to lead somewhere the grant covers.** A target inside your real
  `~/.ssh` is fine (with one exception: a hardlink, which is a file that lives
  elsewhere and only has a second name in `~/.ssh`, is refused because its
  content is not yours to share through this grant). A target outside `~/.ssh`
  is copied only when every local user could already read it: its own mode has
  the "other" read bit (`0644`, not `0600`), and for a file inside your home,
  every directory between it and your home is other-searchable. That is the
  declarative dotfiles store a Home-Manager home links these two files into.
  Anything else is refused, and that is the fix for a real hole: a link to a file
  only you can read outside `~/.ssh` - `~/.ssh/config -> ~/.aws/credentials`, a
  token, a key kept `0600` - used to be copied and bind-mounted read-write at
  `/root/.ssh` and `/home/agent/.ssh`. If you keep `config` or `known_hosts` as
  a link to a private file outside `~/.ssh`, the sandbox runs without it and the
  incident says so; move the file into `~/.ssh`, or make the link point at a copy
  that every local user can read
  (proof: `TestPrepareSandboxSSHDirRefusesALinkOutOfSSH`,
  `TestPrepareSandboxSSHDirRefusesAnIncludeLinkOutOfSSH`,
  `TestPrepareSandboxSSHDirRefusesAWorldReadableFileInAPrivateHome`,
  `TestPrepareSandboxSSHDirRefusesAHardlinkedSecret`,
  `TestReadShareableSSHFileRefusesALinkThatOnlyPassesThroughSSH`,
  and, for the exception, `TestPrepareSandboxSSHDirCopiesAWorldReadableStoreFile`,
  `TestPrepareSandboxSSHDirFollowsSafeSymlinks`).
  The same rule decides what an `Include` line may copy, and it is applied to
  where the bytes really come from: an `Include` that reaches a private file
  through a link - on the file itself or on a directory above it - drops the
  whole line, and the dropped line is reported as one of the refused files
  (proof: `TestPrepareSandboxSSHDirReportsADroppedIncludeLine`).
  The file is resolved once and then opened without following a further link,
  and its kind, mode, size and content are read from that open handle. That
  narrows - it does not close - the window in which a path could be repointed at
  a different file between the check and the read; a bind mount or a hardlink is
  invisible to both checks. The copy directory is also written with
  `O_NOFOLLOW`, because it is mounted read-write inside the sandbox: a process
  there that replaces a copied file with a link to a host path must not make the
  next rebuild write through it
  (proof: `TestPrepareSandboxSSHDirDoesNotWriteThroughAPlantedLink`).
  A host ssh file that exists but cannot be shared is never dropped silently:
  Yazi records a `sandbox-ssh-files-skipped` incident with the per-file
  reasons, and a host with neither `config` nor `known_hosts` records a
  `sandbox-ssh-files-missing` incident, both once per session per day and both
  with an error line in the daemon log. A failed copy is reported the same way
  (`sandbox-ssh-files-failed`) instead of leaving the agent guessing. Those
  reasons name the file (`config`, `known_hosts`, or the `Include` pattern) and
  what was wrong with it, never the host path it resolved to, because the
  incident row and the log line are readable through `diagnostic.logs`
  (proof: `TestHostSSHGrantRefusalReasonsCarryNoHostPaths`).
- that copy is rewritten for the sandbox: any `IdentityAgent` line points at
  the mounted agent socket, and `Include` lines whose files are not in the copy
  are dropped, so the host's config cannot make ssh look for an agent that does
  not exist in the container. Relative includes that resolve to safe public
  files in the host's `~/.ssh` (for example `Include conf.d/*.conf`) are copied
  along.

Until the sandbox is actually replaced, the grant is not in force. The agent
is told so, not sent against the old container:

- `request_access` answers "the sandbox is being replaced..." and keeps the
  approval stored (`internal/tool/sandboxed/access.go`, `RebuildPending`,
  proof: `access_rebuild_pending_test.go`).
- The kernel's own shell (the Python tool's `ipshell`/process path) answers the
  same way instead of raising a second request for an approval the user already
  gave or spending a one-time approval on the old container
  (`internal/app/sandbox_command_access.go`, `runKernelShellCommand`, proof:
  `TestKernelShellCommandAnswersRestartingWhileRebuildIsPending`).

Example in a sandboxed shell:

```sh
$ ssh-add -l
256 SHA256:... SSH Key - Main (ED25519)
$ git ls-remote --heads origin feat/your-branch
```

If `ssh-add -l` still works but every git-over-ssh fails with
`Permission denied (publickey)`, look at what the host's own agent is saying.
With the 1Password desktop app as the agent, signing requests from an app it
does not recognise are refused with `agent refused operation` (visible in a
plain `ssh -vvv` run as `ssh_agent_bind_hostkey: agent refused operation`) until
the user approves the request in the 1Password window on the host; the server
never sees a key then. Authorising the sandbox's ssh in the agent's settings, or
approving the per-use prompt, is the fix on the host side.

When the daemon cannot see a live agent socket at all, a stored grant leaves the
sandbox without the transport. This is never silent: Yazi records a
`sandbox-ssh-socket-missing` incident (visible in the incidents list) and writes
an error line with the session id to the daemon log, so the approval is never
wasted without a trace. SSH falls back to the host's own configuration only
through the one-shot `host_operation` escape hatch, where the exact `ssh`,
`scp`, `rsync` or `git` argv runs on the host with the host's own agent after
the user approves it.

### SSH from the macOS sandbox

On the macOS (Seatbelt) sandbox one thing is different from the Linux one: the
sandbox may open no direct socket and has no DNS resolver, so `ssh` cannot
resolve a host name or open a TCP connection itself. HTTPS works there because
clients use the sandbox's proxy; `ssh` has no proxy settings of its own. The
sandbox fills that gap with a broker tunnel:

- The `host.ssh` grant chooses the same live agent socket the Linux sandbox
  mounts (`SSH_AUTH_SOCK`, the `IdentityAgent` line of the host's ssh config,
  then 1Password's default socket) and copies the host's public ssh files
  (`config`, `known_hosts`, safe includes) into the sandbox home, with the
  copied config's `IdentityAgent` pointing at that real socket. Private keys
  are never copied and the host's real `~/.ssh` is never exposed (proof:
  `TestSeatbeltHostSSHGrantCarriesTheAgentSocketAndSSHFiles`).
- On every Seatbelt worker start the worker's `.ssh/config` begins with a block
  that routes every host through the broker (`Host *` with a `ProxyCommand`
  helper and `CheckHostIP no`), followed by your copied config. `ssh`, `scp`,
  `rsync` and every git-over-ssh command therefore never resolve DNS and never
  open a direct socket: the helper tunnels the connection through the
  authenticated broker, which resolves the name and opens the transport. A
  `ProxyJump` or `ProxyCommand` line of your own for a host is overridden by
  that route.
- Each destination needs its own approval: `network.ssh` with the resource
  `host:port`, a bare host meaning port 22 - for example `bitbucket.org:22`
  (`sandbox.NormalizeSSHDestination` is the canonical form; schemes, user names
  and patterns are refused, so a grant covers exactly the one destination it
  names). Approve it for the session, this project, or globally: a one-time
  grant cannot be enforced for a connection the broker checks per attempt.
  After `host.ssh` and `network.ssh` are approved,

  ```sh
  git clone git@bitbucket.org:team/repo.git
  ```

  works in the sandboxed shell. The broker re-resolves the name and refuses
  private answers: a private or LAN SSH host is not a `network.ssh`
  destination - it keeps using `network.private` with `host:22`, which the
  same broker dials. Without an exact standing `network.ssh` grant the helper
  prints one line (`yazi sandbox: SSH to <host:port> is not approved. Ask for
  it with request_access(permission="network.ssh", resource="<host:port>")`)
  and ssh fails.

One macOS quirk shaped how the config is read: OpenSSH resolves `~` and its
default config and known_hosts paths from the passwd database home, not from
`$HOME`. The worker's `HOME` is its private sandbox home, so a bare `ssh`
inside it used to read none of the generated config (`ssh -G host` showed no
`proxycommand`) and tried to append host keys to `/Users/<you>/.ssh/known_hosts`,
a directory the sandbox cannot touch. Whenever the ssh transport is set up,
Yazi closes that gap two ways: the generated block names `UserKnownHostsFile`
and `GlobalKnownHostsFile` as absolute paths inside the sandbox home (never
`~`), and small POSIX-sh wrappers for `ssh`, `scp` and `sftp` are placed first
on the worker's `PATH`, each running the real client with
`-F "$HOME/.ssh/config"`. `git` and `rsync` need no special treatment because
both run `ssh` from `PATH`, and a command that passes its own `-F` is
honoured, not doubled. The Linux (runc) sandbox needs none of this, because
the container's passwd home is `$HOME`
(proof: `TestWriteSSHProxyConfigPinsKnownHostsToTheSandboxHome`,
`TestWriteSSHProxyConfigInstallsSSHClientWrappers`,
`TestSSHWrapperRunsTheRealClientWithTheSandboxConfig`,
`TestSeatbeltWorkerPathPutsSSHWrappersFirst`).

A `~/.ssh` or `.config/yazi-ssh` symlink planted inside the sandbox home - by a
compromised earlier worker, or left over from a changed layout - is replaced
with a real directory on every start instead of being followed (which would
write the generated files into the link's target) or failing the start; the
link's target is never written, and a dangling link is replaced the same way
(proof: `TestWriteSSHProxyConfigReplacesAPlantedSSHSymlink`,
`TestCopySSHFilesDirReplacesASymlinkedDestination`).

Limits on macOS: DNS and direct sockets stay closed - the sandbox gains no
`mDNSResponder` access and no `tcp *:22`; the broker tunnel is the only way out
for ssh. The Linux (runc) sandbox has unrestricted egress, so a `network.ssh`
approval there is recorded and enforced nowhere
(`sandbox.PermissionEnforcement(BackendRunc, "network.ssh")` says so).

### Sharing SSH keys with the sandbox

By default the sandbox never sees a private key: a live SSH agent socket is the
transport, and without one ssh has only what the image carries. If your host
has no agent (keys are files, not a socket), you can opt in to sharing identity
keys with the sandbox:

```json
{ "sandbox_ssh_keys": true }
```

With a Home Manager setup, set the option instead:

```nix
programs.yazi-agent.settings.sandbox_ssh_keys = true;
```

The flake's `home-manager-module` check pins this mapping: the generated
config carries `"sandbox_ssh_keys": true` when the option is set, and the key
is absent when it is left unset (the module writes only what you set; the
daemon's own default is `false`).

Setting it shares, and only, these files - copies at 0600 in a directory of
their own, bind-mounted read-only at `/run/host-services/ssh-keys` so the
sandbox can read a key but never change or delete it, while `/root/.ssh` stays
writable so ssh can keep appending learned host keys to `known_hosts`. The
copied config's `IdentityFile` lines are repointed at that read-only mount:

- the files named by `IdentityFile` lines in `~/.ssh/config` (`~` and `%d`
  expand to your home directory; a link must resolve to a regular file inside
  `~/.ssh`, and a link to a directory or out of `~/.ssh` is refused);
- the default keys `id_ed25519`, `id_ecdsa`, `id_rsa`, `id_ed25519_sk` and
  `id_ecdsa_sk`;
- the matching `.pub` files (0644).

Nothing larger than 1 MiB is copied, contents are never logged, and the file
names that were shared are recorded as a `sandbox-ssh-keys-shared` incident. A
live agent socket always wins: when the daemon sees one, the socket is shared
and no key is copied, whatever the setting says. The copies are removed when
the `host.ssh` grant is revoked or the sandbox rebuilds without it. A key that
is passphrase-protected cannot be unlocked inside the sandbox; the notice the
agent receives after the sandbox build names it so nobody debugs a password
prompt that can never succeed. When the setting is off and there is no agent,
the agent is told once that private keys are not shared and how to enable
`sandbox_ssh_keys` or reach the host with `host_operation` instead
(proofs: `TestHostSSHGrantSharesListedKeysWithoutAgent`,
`TestHostSSHGrantWithAgentNeverCopiesKeys`,
`TestHostSSHGrantWithoutAgentAndSettingOffTellsTheAgent`,
`TestSandboxRebuildWithoutTheGrantRemovesSharedKeys`,
`TestSandboxSSHKeysRoundTripsThroughJSON`).

The Home Manager option is documented in `docs/home-manager.md`.

Proof: `internal/app/sandbox_grant_mounts.go` (`prepareSandboxSSHDir`), the
`host.ssh` case in the runc runtime rebuild
(`internal/app/session_runtime.go`), `noteMissingSSHTransport`, and
`internal/tool/sandboxed/access.go` (`RebuildPending`), with the regression
tests in `internal/app/sandbox_grant_mounts_test.go`,
`internal/app/sandbox_ssh_privacy_test.go`, and
`internal/tool/sandboxed/access_rebuild_pending_test.go`.

### What the agent sees after a runtime replacement

Approving a permission that runc applies by replacing the runtime ends one
runtime and starts another. What reaches the agent around that moment:

- The approval notice is permission-specific. A filesystem grant says to use the
  normal tools "directly on that mounted path"; an SSH-agent, network, device or
  kernel approval says what that approval actually unlocks, never "mounted
  path" or "filesystem grant"
  (`internal/app/sandbox_permissions.go`, `sandboxDecisionPrompt`, proof:
  `TestSandboxDecisionPromptIsPermissionSpecific`).
- If the new Python kernel could not restore every name the earlier turns had
  defined (a snapshot import that now fails, for example), the same notice
  carries a `[kernel restore]` section naming each dropped name and its reason,
  once. A plain `import json` or `from pathlib import Path` is restored by
  re-running the import, because pickle cannot carry a module; a name left in
  the report is one that genuinely could not come back, and re-running the
  import or the cell that defined it is what brings it back.

  Most state comes back on its own. The kernel's own bindings - the
  `websearch`, `mcp`, `curios`, `spec` and other facades, `host_path`,
  `request_access`, `bash`, `display` - are rebuilt by the new kernel and
  never appear in the report, whether a cell uses them directly or does
  `import websearch`. A cell that rebinds one of those names
  (`bash = my_runner`) has made the name its own data, so the rebound value
  is carried like any other and the name comes back as the rebind. A module
  bound with no import statement to re-run (`os = __import__('os')`,
  `subprocess = importlib.import_module('subprocess')`) is re-imported from
  `sys.modules` by name, and `import a, b` restores both names from the one
  statement. A function or class a cell defined - `def sh(...)`, `async
  def`, `class Foo` - is restored by re-running that cell's source for it,
  decorators included, so a decorator runs a second time and its side
  effects fire again; a name the cell redefines keeps the latest source and
  is replayed last, so it still finds whatever the definitions in between
  bound. A second name bound to the same definition (`g = f`) is carried as
  that assignment and re-run after `f`, so the alias comes back too. The
  source is recorded as the `def` executes, so a cell that raised after the
  `def` ran still carries it. An instance of a cell-defined class is not
  carried, because pickle cannot point at that class in the new kernel. One
  definition's source longer than 64 KiB is left out and reported dropped.
  All of this is the kernel's (`runtime/python/src/yazi_kernel/kernel.py`,
  `Kernel.dispatch` snapshot and restore, `Kernel.execute` recording), and
  the proofs are `test_kernel.py`'s
  `test_harness_facades_are_not_reported_after_a_replacement`,
  `test_module_bound_without_an_import_record_survives_snapshot_restore`,
  `test_multi_name_import_restores_every_name`,
  `test_cell_defined_function_and_class_survive_snapshot_restore`,
  `test_decorated_definition_replays_its_decorator`,
  `test_rebound_bash_and_display_are_carried`,
  `test_redefined_definition_restores_after_its_new_dependency`,
  `test_definition_that_ran_before_a_later_statement_raised_survives` and
  `test_alias_of_a_cell_definition_survives_snapshot_restore` under
  `runtime/python/tests/`.

  The report carries names only, never cell values; for a name the report
  does carry, the agent is told to re-run the import or the cell that
  defined it before relying on it (`internal/app/kernel_restore.go`, proof:
  `TestKernelRestoreDroppedNamesRideTheReplacementNotice`). A restore error is
  logged with the session id instead of being discarded
  (`TestKernelRestoreOutcomeLogsTheErrorAndKeepsDroppedNames`).
  The tool side of that report is `Config.OnRestore` in
  `internal/tool/ipython/ipython.go`: it is called once per restore, after the
  tool's lock is released, with the kernel's own dropped list on success or its
  real error on failure (proofs:
  `TestOnRestoreReceivesDroppedNamesAndReason` and
  `TestOnRestoreReceivesRestoreError`).

## MCP bindings

`bind_to_sandbox = true` on an MCP connection exposes its loopback HTTP(S)
endpoint inside the sandbox at the same `127.0.0.1:PORT`. The endpoint host must
be `localhost` or `127.0.0.1`; stdio and non-loopback endpoints are rejected.
This is enforced both for the global config and for connections declared by a
session at create time.

Which connections get a relay is resolved per session, mirroring how MCP tool
calls are routed: the session's own declarations win by id, and the global
config supplies the rest. A session that overrides a globally bound connection
without `bind_to_sandbox` gets no relay for it.
MCP tool calls themselves still run through the host-side MCP client. The flag
only lets sandboxed commands connect directly to that endpoint.

## Background processes

`bash(background=True)` and the kernel's `process.*` methods run through
`sandboxed.Manager` (`internal/process/sandboxed`) whenever the backend is not a
native process provider. The manager owns no process state itself: it generates
one `/bin/sh -c` script per operation and the sandbox executes it, so the record
of a process lives in the sandbox next to its output, under
`/home/agent/.local/state/yazi/processes/<session>/`:

| file | meaning |
|---|---|
| `<id>.log` | combined output, bounded by `MaxOutputBytes` on read |
| `<id>.pid` | the pid the launcher took |
| `<id>.exit` | the real exit code, written by a rename once the command exits |
| `<id>.ident` | the process fingerprint (start time), written before the pid |
| `<id>.start` | when the launcher started it, in Unix seconds |

- **`StartOptions.Cwd` is translated, not ignored.** A host path is mapped through
  the manager's `Project` onto the layout's workspace (or through the instance's
  own `SandboxPath` when it has one), and the command `cd`s there before it runs.
  A cwd outside the project is refused with an error naming it: the two
  filesystems are different domains, so running in the wrong directory is worse
  than not running. `StartOptions.Env` becomes an `env` prefix; an entry without
  `=` is refused rather than silently unsetting the variable.
- **`Kill` proves what it signals.** A pid is not an identity - the kernel reuses
  the number - so the kill script compares the recorded fingerprint with the
  pid's fingerprint now and refuses (`process.ErrNotKilled`, nothing signalled)
  when they differ, when the file is missing, or when it cannot be read. It then
  walks the tree (SIGTERM, a grace period, then SIGKILL) and `Kill` re-reads the
  state: `nil` only when the tree was observed gone, `process.ErrNotKilled` when
  something survived.
- **An unknown id is `process.ErrUnknownProcess`**, and a caller-supplied id is
  checked against the manager's own shape (32 lowercase hex) before it reaches a
  script, so a crafted id cannot name a path outside the process directory.
- **`Close` cancels and joins its watchers before it kills**, so teardown never
  waits on a callback that would have to run in the session being torn down; a
  process it killed is not news, so `OnTerminal` does not fire for it.

## When the sandbox stops

The sandbox's container can stop without the session ending: it is killed for
using too much memory, something outside yazi kills it, or logging out ends the
processes it runs under. The daemon notices on the first `bash`, `ipython`, file
or background-process call that fails because the container is gone, instead of
failing every later call until yazi is restarted.

What happens then:

- The session's sandbox is rebuilt once, with the settings, permissions,
  mounts and execution endpoint it had, and the Python kernel is restored from
  the last snapshot. Several calls that fail at the same moment share that one
  rebuild.
- A call that provably never ran (the command was refused before it started)
  is not retried automatically: the agent is told that nothing ran and to end
  its turn, and the notice after the restart names the calls by tool and count
  so it makes them again itself. A call that may have run is not repeated: the
  agent is told that the sandbox stopped while it ran and that it must not
  repeat it.
- Waiting for the turn has no time limit of its own; the five-minute bound
  covers only the replacement itself, so a long turn (waiting for subagents,
  for example) still ends with a restart.
- If you cancelled the turn, or the stop was noticed outside a turn (a kernel
  prestart, a background process), the agent's notice about the sandbox waits for
  your next message.
- The Python state of the old sandbox is gone. The last kernel snapshot
  ([saved chat state](saved-chat-states.md)) is restored when one exists, and the
  agent is told in one sentence what came back and that names defined after the snapshot are gone.
- Background processes that lived in the sandbox have ended with it. An agent that
  waits for one is woken and told that it
  [was lost](subagents.md#when-a-background-process-is-lost).
- You see one notice: "The sandbox stopped and was restarted." When the reason
  is known it is added, for example "(killed for memory)".

If the new sandbox stops again within two minutes, it is restarted at most
twice in a row; after that the daemon stops restarting and tells you the reason
and what to do (raise the sandbox memory limit, or turn the sandbox off for the
chat). A sandbox you turned off, and a session you are closing, are never
restarted.

## Reclaiming disk

A sandbox leaves state behind under `<state>/sandbox` that outlives the session
which made it: the bundle of a container whose session ended badly, an unpacked
image (or the half-unpacked leftovers of a failed pull) no session uses any more,
and the private per-project storage of a project that has moved or gone — `home`,
`nix`, `cache` and `bundles` on runc, `home`, `cache` and `tmp` on macOS.
`yazi sandbox prune` reclaims it.

```text
yazi sandbox prune [--endpoint <name>] [--images] [--older-than <age>] [--yes] [--json]
```

The command is a **dry run by default**: it lists every item it would remove with
its reason and the bytes it would free, and deletes nothing until `--yes`
(`--force` and `-y` are the same flag). `--json` prints the `PruneReport` itself,
not a wrapper, so a script reads the same fields the text form summarises.
`--dry-run` is accepted for symmetry with `yazi db prune` and wins over `--yes`,
so a wrapper script that passes both gets a report and no deletion (the parser
computes `Confirmed` as `(--yes or --force) and not --dry-run`). The flags are
parsed in `internal/cli/cli.go` (`SandboxPruneCommand`, help text
`sandboxPruneHelp`, `TestSandboxPruneParsesFlags`), and `--images` is refused on
any other command. `TestSandboxPruneDryRunDeletesNothing` and
`TestSandboxPruneYesRemoves` are the two halves of that default. The command
never dials a daemon socket: the state directory is the whole story, so it works
with the daemon stopped and cannot disturb one that is running
(`runSandboxPrune` in `cmd/yazi-runtime/sandbox_prune.go`, dispatched from
`runOps` in `cmd/yazi-runtime/ops.go`).

One report describes a dry run and a real run the same way (`PruneReport` in
`internal/sandbox/prune.go`): `Items` — kind `container`, `image`, `partial` or
`project`, each with path, project, reason, bytes, removed and error — `Bytes`,
`Kept` (what was considered and deliberately left, with the reason), `Note`, and
`Errors`. The text form is a header naming the state directory, the verb
(`would remove` or `removed`), the per-kind counts and the total bytes, then one
line per item with its reason, size and path, then — in a dry run that found
something — `dry run: pass --yes to delete`, the kept entries, the note, and the
errors (`printSandboxPruneReport`, `TestPrintSandboxPruneReportText` and
`TestPrintSandboxPruneReportJSON`; the JSON shape is
`TestPruneReportJSONCarriesTheContractShape`, and `Count` — which the summary
uses — excludes failures, `TestPruneCountExcludesFailures`). A dry run's byte
count is what the real run frees (`TestPruneDryRunBytesMatchTheRealRun`). A
failure part-way still prints the report before the error, so what was already
removed is not hidden (`TestSandboxPrunePartialFailurePrintsReport`).

### Containers a dead daemon left behind

Each runc sandbox is one container whose init is a shell that sleeps forever
(`/bin/sh -lc trap : TERM INT; while :; do sleep 3600; done`, `config` in
`internal/sandbox/runc_backend.go`); commands enter it with `runc exec`. A daemon
that exits normally deletes every container it holds. A daemon that is killed,
runs out of memory or crashes cannot, and before this check its containers kept
running on the host as one `sh` + `sleep 3600` pair each, because a prune never
touches a running container.

When the daemon starts on the runc backend it now removes the `yazi-*`
containers in its state directory that nothing owns, running or stopped, and
logs each one (`reapOrphanContainers` in `internal/app/service_new.go`,
`(*RuncBackend).ReapOrphans`). It keeps a container when:

- the daemon that created it cannot be proven gone. Every container records
  its owning daemon - the pid and that pid's kernel start time - in
  `yazi-daemon.json` inside its bundle at creation; the reaper reaps only when
  that pid has no `/proc` entry any more, or was reused by a process that
  started at a different time. This is what keeps a live container of a second
  daemon sharing the state directory safe even when no lock is held and the
  grace window has passed. A container without such a record was written by a
  daemon from before the record existed - the leaked `sh` + `sleep 3600`
  pairs this reaper is for - and is judged by the two rules below alone, so the
  first start after an upgrade cleans them up
  (`TestRuncReapOrphansDestroysOnlyUnownedContainers`,
  `TestDaemonOwnershipGoneDecidesByPidAndStartTicks`);
- its project's in-use lock is held, which means a live worker of any daemon
  still uses it (the kernel drops the lock when that process dies);
- its bundle is younger than two minutes, which covers a start by an older yazi,
  which takes its lock later than this one does;
- its name does not start with `yazi-`.

Bundles are removed with the same containment check a prune uses
(`TestRuncReapOrphansDestroysOnlyUnownedContainers`). A `Start` that fails after
`runc create` also deletes the container it created
(`TestRuncStartDestroysTheContainerWhenItsStateIsUnreadable`), and a delete is no
longer dropped when the caller's context is cancelled.

The same start also reclaims by lease (`(*RuncBackend).ReapLeased`), which is
how an endpoint cleans up after a daemon that crashed on another machine: a
container is in use while its daemon keeps touching
`<state>/sandbox/leases/<container id>` (every minute while a chat holds it, and
on every exec or kernel start), so a lease older than ten minutes means no live
daemon. A stale lease alone is still not proof enough to destroy anything: the
ownership record, the project lock and the container's own processes all keep
it, and a local sandbox takes a lease at start too. An init that survives its
container is killed only when it carries the markers of *this* state directory
(the container id, the state directory, and the daemon that started it), its
lease is stale and that daemon is provably gone. Only the init of a container's
PID namespace counts: a kernel or a command started with `runc exec` inherits
the init's environment but is not pid 1, so a reaper never mistakes the agent's
own kernel for an init. The markers have their own variable names, so an older
yazi's reaper, which scans for the old ones, does not see this version's inits
at all. An init from a version without the new markers is left alone: its id
alone does not say which yazi owns it, and two yazi processes (a dev build, a
test run, an endpoint helper) may run side by side. Before these checks a second
yazi, or yazi's own test suite, could stop the live sandboxes of the first one,
and every later command there failed with `cannot exec in a stopped container`
(`TestReapLeasedLeavesAnInitOfAnotherStateDirectory`,
`TestReapLeasedKeepsAContainerOfALiveDaemon`,
`TestReapLeasedKillsALeftoverInitOnlyAfterItsLease`).

### A sandbox that has stopped

When the container behind a sandbox is gone or its init is dead, an exec, a
kernel start or a process start fails with `the sandbox has stopped` as the
message (the Go contract is `sandbox.ErrStopped`, checked with `errors.Is`), and
the runtime's own words follow as detail - on a local runc sandbox and through
an endpoint helper alike. The check is runc's state, never the error text: a
command that exits non-zero inside a healthy sandbox is its own failure, not a
stopped sandbox (`TestRuncExecAFailedCommandIsNotErrStopped`,
`TestRuncExecOnAGoneContainerReturnsErrStopped`).

To see what is running, list the containers with the managed runtime:

```sh
R=~/.local/state/yazi-agent/sandbox
$R/bin/runc --root $R/runc list
```

A container's id is `yazi-` followed by its session id.

### Stopped containers, always

Every run considers the managed `yazi-*` runc containers whose status is not
`running`, `created` or `paused`. With `--yes` the container is deleted first and
its bundle second: a bundle removed under a container runc still knows about
leaves the container undeletable. The rules are OS-independent in `PruneState`
(`internal/sandbox/prune.go`, `TestPruneRemovesStoppedContainersAndNeverALiveOne`);
`(*RuncBackend).Prune` (`internal/sandbox/runc_backend.go`) is only the runc half
of them (`TestRuncPruneDrivesTheRuntimeThroughContainerOps`), and
`(*RuncBackend).ListManagedContainers` reports no containers without downloading
the managed runtime when neither it nor its root exists, so a machine that never
ran a sandbox does not fetch a binary to find nothing (`listForPrune`,
`TestRuncListForPruneDoesNotFetchTheRuntime`).

A live container is never touched, and neither is the storage it holds:

- its bundle, and the per-project directory its `config.json` mounts, are
  collected before anything is removed (`BundleProjectDirs` in
  `internal/sandbox/prune.go`, which only accepts a directory directly under
  `<state>/sandbox/projects/`), so a live sandbox's `home`/`cache`/`nix` is not
  stale even when its marker is old. The bundle's own project directory counts
  too, because `runc` needs the bundle to delete the container: a container whose
  destroy failed keeps its project directory for exactly that reason
  (`TestPruneKeepsTheProjectOfAContainerItCouldNotDestroy`). A dry run removes
  nothing, so it does not hold a stopped container's bundle — holding it would
  make the dry run promise less than the real run does;
- its image is collected the same way (`BundleImage`, which reads the bundle's
  `root.path`).

### `--images`

`--images` also reclaims unpacked images under
`<state>/sandbox/images/<sha256(image)>` (`(*RuncBackend).imageRoot` in
`internal/sandbox/runc_backend.go`; the on-disk name is the hex SHA-256 of the
image reference, `imageDigest` in `internal/sandbox/prune.go`). An image is kept
when it is the configured sandbox image (`sandbox_image`, default
`ghcr.io/kreato/yazi-docker:latest` — `runSandboxPrune` passes the configured
value and `PruneState` falls back to `sandbox.DefaultImage` when a caller names
none, so a forgotten option can never make the image the next `Prepare` needs a
candidate), or when it is the root of a live container's `config.json`. Every
other image directory goes, and one without a `.complete` file is reported as an
incomplete unpack rather than as unused (`pruneImages`,
`TestPruneImagesKeepsDefaultAndLiveImagesAndReclaimsLeftovers`; the configured
default is the one kept, `TestRuncPruneImagesUsesTheConfiguredDefault`). An image
whose pull is still running is not a candidate either — that is the leftovers
rule below.

The same pass reclaims the leftovers of failed pulls, and it is deliberately
conservative about them. A pull writes its blob cache while it unpacks and only
renames the unpack into place after `.complete` is written, so the cache is in use
precisely when the image directory does not exist yet. A `<digest>.blobs` cache
therefore goes only when all of these hold: the image it belongs to is absent or
is being removed in this same pass, no pull is running for it, and no live
`images/<digest>.tmp-<pid>` unpack of it exists (`pruneImages`).

- `pullInFlight` probes `images/<digest>.lock` with a non-blocking `flock`:
  `pullImage` holds that lock exclusively for the whole pull and touches it as a
  heartbeat, so a lock that cannot be taken means someone is still working on the
  image.
- `liveUnpack` looks for a `.tmp-<pid>` whose pid is alive.
- An incomplete image (no `.complete`) that sits beside its own `.blobs`
  directory is not a candidate either, and neither is an image whose `.lock` is
  held.
- A `.tmp-<pid>` unpack is removed only when that pid is gone
  (`abandonedUnpack`; a name with no readable pid waits an hour).
- Released content-addressed image digests and project Nix stores are
  collected by `CollectReleasedStorage` with the one-hour grace and the live
  references described above. Legacy `.next-<pid>` and `.old-<unix>`
  directories from older Yazi versions are still reclaimed as `partial`
  items: a live pid's `.next` is kept, malformed suffixes get the same
  one-hour grace as an abandoned unpack, and an `.old-*` is kept while a live
  bundle references its base image root.

Everything is decided before anything is removed — two passes over the images
directory — so an image removed in this pass cannot make its own cache look
orphaned, and the outcome does not depend on `ReadDir` order.
`TestPruneKeepsTheBlobCacheOfALivePull` and
`TestPruneRemovesTheBlobCacheOfAnAbandonedPull` are the two halves of that rule,
and `TestAbandonedUnpackNamesItsOwner` pins how an unpack is attributed.

A dry run's byte total equals what a real run frees, item by item: a stopped
container's bundle lives inside `projects/<hash>/bundles`, so the project item
subtracts the space the container item already claimed (`claimedInside`) instead
of reporting the same bytes twice (`TestPruneDryRunBytesDoNotCountABundleTwice`).

A live container whose `config.json` cannot be read blocks image pruning
altogether instead of guessing: the report's `Note` names the container and no
image is removed (`TestPruneRefusesAnUnreadableLiveBundleImage`).

### `--older-than <age>`

`--older-than` also reclaims per-project storage — `projects/` on runc,
`seatbelt-projects/` on macOS (`SeatbeltProjectRoot` in
`internal/sandbox/prune.go`) — whose last use is older than the
age, or whose project directory is gone. The age is read by `cliinput.ParseAge`
(`internal/cliinput/duration.go`), so `30d`, `2w` and `720h` all work; an
unusable or non-positive age is refused before anything is touched
(`sandboxPruneOptions`, `TestSandboxPruneRejectsBadAge`). Without
`--older-than`, project storage is never a candidate: `pruneProjectRoots`
returns immediately on a zero age (`TestPruneRemovesNothingWithoutAnAge`), and
the four cases — stale, project gone, fresh, mounted by a live container — are
`TestPruneOlderThanRemovesStaleAndOrphanedProjectStorage`. A directory a live
sandbox holds is skipped whatever its age, through the in-use lock described under
macOS below (`ProjectInUse`, `TestPruneKeepsAProjectALiveSandboxHolds`).

"Last use" is the `.yazi-project` marker (`ProjectMarkerFile`), a JSON body of
`{"project": "<path>", "last_used": "<RFC3339>"}` that `WriteProjectMarker`
rewrites when a sandbox starts (`(*RuncBackend).Prepare` in
`internal/sandbox/runc_backend.go`, `OpenSeatbeltProject` in
`internal/sandbox/seatbelt_instance_darwin.go`), once an hour while it runs, and when
it ends (`endProjectUse`, `TestEndProjectUse`). So a sandbox that ran for a week and has
just closed was used just now. A directory without a readable marker is dated by
its own mtime and reported as `unknown project`. Each removal names the path, the
size and the reason — `unused for 21d`, `unknown project, unused for 2d`, or
`project /old/path no longer exists, unused for 30d`. `humanAge` reads days up to
90 days and weeks beyond that, so a 100-day-old marker reports `unused for 14w`
rather than a day count (`TestProjectMarkerRoundTrip` pins the marker format).

### macOS: Seatbelt has nothing to prune but projects

Seatbelt keeps no containers and no unpacked images, so `--images` does nothing
there and the report says so; only `--older-than` reclaims anything, and with no
age the report is a note rather than a list (`seatbeltPrune` in
`internal/sandbox/seatbelt_prune_darwin.go`,
`TestSandboxPruneLocalOnThisPlatform`).

**Partly unenforced from the CLI:** `sandbox.PruneLocal` — the path `yazi
sandbox prune` takes on macOS — cannot ask the daemon which workers are live, so
it removes only storage unused for longer than the age, and a directory whose
project is gone but whose last use is within the age is reported under `Kept`
with the reason "project … no longer exists, but last use is within … and a live
sandbox cannot be ruled out".

The age alone is not proof that nobody uses the storage: a yazi from before the hourly
note writes the marker's `last_used` once, when its worker starts.
What closes that hole is the in-use lock: `HoldProjectLock` takes a shared
`flock` on `<project>/.yazi-inuse` before a sandbox puts anything there and for as
long as it runs (`OpenSeatbeltProject` on macOS, `(*RuncBackend).prepare` on Linux),
the kernel releases it when the holder dies, and `ProjectInUse` probes it without
keeping it. Several sandboxes can share a project. Deleting its storage on the
[Storage page](storage.md) needs the lock alone, also against the sandboxes of the
same yazi (`TestRemoveProjectStorageRefusesASandboxOfThisProcess`): the folder first
gets another name, `.deleting-…`, and a sandbox that starts at that moment notices and
makes a new one (`TestASandboxNoticesThatItsFolderIsGone`).
`pruneProjectRoots` skips any directory whose lock is held, whatever its age, so
a long-lived worker's storage survives. If the lock cannot be taken at start
(a read-only or full state dir) the sandbox still runs and says so on stderr, and
the storage is then only as safe as the age rule.

`(*SeatbeltBackend).Prune` is the in-daemon form. `--older-than` still switches
project pruning on there, but the age is not the guard: it enumerates its live
instances under the backend mutex — which `Start` holds while it opens a
project's directories and publishes the instance, so a prune cannot interleave
with one — and protects their directories outright. It therefore reclaims a
directory whose project is gone however recently it was used, while a directory
whose project still exists is left alone unless it is older than the age. Only
the CLI path is age-limited. No command reaches it today: it is reserved for a
daemon-side prune. On any other platform `PruneLocal`
(`internal/sandbox/prune_local_other.go`) refuses outright, because there is no
local backend whose disk it could reclaim.

### Endpoints: `--endpoint <name>`

`--endpoint <name>` runs the same prune on that SSH endpoint through its helper
(`pruneSandboxEndpoint` in `cmd/yazi-runtime/sandbox_prune.go`,
`(*RemoteBackend).Prune` in `internal/sandbox/remote_backend.go`). With no flag,
`YAZI_ENDPOINT` or else the configured default endpoint is used — the same
`selectedEndpoint` (`cmd/yazi-runtime/endpoint_connect.go`) every command uses —
and a non-SSH endpoint is refused. The request is versioned (`helperPruneRequest`,
`helperPruneVersion = 2`) and the helper accepts both shapes
(`internal/sandbox/helper_linux.go`, verb `prune`): a version-2 request gets the
full `PruneReport`, anything older gets the container-only `[]string` it always
had. An endpoint whose `yazi` binary predates the versioned request is refused
with "the endpoint's yazi binary is too old for `sandbox prune` … update the
endpoint binary" rather than silently pruning containers only, and a helper that
answers a lower protocol version is refused the same way
(`TestRemotePruneRefusesAnOldHelper`, `TestRemotePruneRefusesALowerProtocolVersion`,
`TestRemotePruneReportsAnUnreadableAnswer`). The request carries the state dir,
the protocol version and the options unchanged
(`TestRemotePruneSendsTheVersionedRequestAndReturnsTheReport`,
`TestRemotePruneDryRunTravelsWithTheOptions`), and an `--endpoint` prune never
falls back to the local state directory
(`TestSandboxPruneEndpointIsNotSilentlyLocal`).

`yazi endpoint sandbox-prune <name>` keeps its old behaviour: stopped containers
only, printing their ids (`(*RemoteBackend).PruneManaged`, called from
`cmd/yazi-runtime/endpoints.go`), and `yazi endpoint sandbox-list <name>` still
lists the containers.

### Safety

- Every removed path must be strictly inside the sandbox state directory: the
  `filepath.Rel` check in `removableWithin`/`removeWithin` refuses `.`, `..` and
  the state directory itself, so neither a marker's project path nor a directory
  name can make a prune delete something outside it. Ancestors are resolved and
  the last element is not, so a state dir reached through a symlink (macOS `/tmp`,
  a linked state directory) and a bundle `runc` reports under its resolved
  spelling still compare equal — while a link that leads out of the state dir
  resolves outside it and is refused
  (`TestPruneRemovesInsideASymlinkedStateDir`)
  (`TestRemoveWithinRefusesAPathOutsideTheStateDir`,
  `TestPruneMarkerNamingAnEscapeDeletesNothingOutside`,
  `TestPruneContainerBundleOutsideTheStateDirIsRefused` — the bundle path comes
  from the runtime's own list, so it is checked too).
- Symlinks are never followed. `removeWithin` refuses a path that is itself a
  symlink (`TestRemoveWithinRefusesASymlink`), `stateSubdir` refuses a symlinked
  — or non-directory — `images/` or `projects/`
  (`TestPruneRefusesSymlinkedStateSubdirectories`,
  `TestStateSubdirReportsASymlinkDirectly`), and `dirSize` neither follows nor
  counts a link. A symlink or a plain file inside `projects/` is skipped rather
  than walked (`TestPruneSkipsASymlinkInsideProjects`).
- A failure part-way reports what was already removed before the error
  (`PruneReport.addAll` collects the failures and `PruneReport.Err` returns them
  once the report is printed; the helper encodes the report and only then
  returns the failure — `TestPruneReportsAnUnremovableDirectoryAndKeepsGoing`,
  `TestSandboxPrunePartialFailureStillReports`).

## Permissions

Typed decisions live in `sandbox-permissions.json`. Supported scopes are once,
session, project, and global. Session applies to one session; project applies to
every session using the same project directory; global applies everywhere.

Files, the SSH agent and devices have no "once": the sandbox keeps them until it
stops, so the shortest answer is **This session**. A one-time answer is there for
what yazi does itself, one action at a time, such as a command on your machine.
Until 30 December 2026 Linux offered "once" for files and SSH too, although the
chat kept the access.

A one-time deny is an answer for the current prompt only and is not persisted as
standing policy. Deny-with-comment carries the user's comment into the harness
rejection. A one-time allow is deleted when the turn ends, except while its
decision notice is still on its way to the agent or a sandbox reload is still
pending (see "Waiting for the answer: `background`").

### Answering a request with `/sandbox allow` and `/sandbox deny`

The prompt is not the only way to answer a pending request. The access-request
notice the model and the transcript show ends with
`To approve: /sandbox allow <id>. To deny: /sandbox deny <id> once <comment>`,
and both clients run exactly that line:

```
/sandbox requests                          # pending ids, with permission and resource
/sandbox allow <id> [once|session|project|global]
/sandbox deny  <id> [once|session|project|global] [comment...]
```

- Both resolve the request through `sandbox.requests.resolve`, the call the
  prompt makes, so the daemon applies the same rules: an `allow` the backend
  cannot enforce at that scope is refused, a one-time deny is not stored.
- Without a scope, `allow` takes the shortest answer the request offers and
  `deny` is for once. A `deny` whose second word is not a scope
  treats everything after the id as the comment (`/sandbox deny <id> too risky`
  denies once with that comment); an `allow` with an unknown scope is an error.
- The id is case-sensitive, and so is the comment: only the verb is
  case-folded. A prefix of an id is accepted when exactly one pending request
  starts with it; an unknown or ambiguous id is an error that lists the pending
  ids.
- The answer is the daemon's: when it refuses (a `host.ssh` grant must be
  `session`, for example) its message is shown unchanged.
- Success prints one line, e.g. `Allowed network.connect pypi.org:443 once`.
- In the web chat `/sandbox` with arguments runs the action; a bare `/sandbox`
  still opens the sandbox picker.

Proof: `internal/tui2/app/commands_sandbox_test.go` (terminal),
`web/tests/slash.test.ts` (web).

### Managed rules and exclusive mode (home-manager)

Rules seeded from home-manager's `pinned.sandbox_permissions` are
**managed**: they join the store like any global rule, and the
`/sandbox permissions` panel lists them with a `· managed by config.json
(home-manager)` tag on the row. Enter on such a row never asks for
confirmation: it answers with the daemon's own sentence
(`permission <id> is managed by config.json (home-manager); remove the rule
there and reload`) and deletes nothing. The rows carry a `managed` flag from
`sandbox.permissions.list` (`internal/permission` owns it).

A managed rule is stored exactly like a UI-written grant: a destination-scoped
network rule is canonicalized into the one `host:port` form the broker asks
with (`canonicalizeManagedGrants`, `internal/app/sandbox_permissions.go`), so
`github.com` decides for `github.com:22` instead of loading inert, and a
destination the daemon cannot enforce (a `network.private` address without a
port) refuses the start or the `/reload` and names the rule. Managed rows
never touch `sandbox-permissions.json`: they live in the store's memory
(`Store.SetManaged`, `internal/permission/permission.go`) and a rollback
snapshot drops them (`Store.ReplaceSnapshot`), so a rule removed from the
configuration and reloaded is really gone after a restart too. A refused
reload leaves the previous rule set live: the managed set is applied only
after the staged runtime build succeeded (`reloadOnce`,
`internal/app/runtime_reload.go`).

Pinned by `TestManagedNetworkGrantsAreCanonicalized`,
`TestManagedGrantWithUnenforceableDestinationRefusesStart`,
`TestManagedNetworkGrantReloadCanonicalizesAndRefusesInvalid`,
`TestReloadRefusesManagedListenGrantInsideTheNewCurioRange`
(`internal/app/managed_permissions_test.go`) and
`TestReplaceSnapshotNeverPersistsManagedRows`
(`internal/permission/managed_test.go`).

With `pinned.sandbox_permissions_exclusive = true` the daemon also refuses
*new* global-scope grants, and the flag rides `sandbox.global_settings` as
`permissions_exclusive`, so the terminal knows before answering. It re-reads
the flag on attach, after `/reload` and whenever the `/settings` sandbox rows
read the block, so a config.json change counts without a restart:

- the approval card drops the **Always allow** answer and paints the reason in
  its place (`Global rules are managed exclusively by home-manager`);
- typing `/sandbox allow <id> global` is refused locally with the daemon's own
  sentence (`global sandbox permission grants are disabled: sandbox permissions
  are managed exclusively by config.json (home-manager); add the rule there, or
  use a session-scoped grant`) without a round trip;
- the usage line `/sandbox` prints on a bad argument stops advertising
  `global`, and the unknown-scope error lists only the scopes that work;
- `session` and `project` scopes still resolve, and the daemon refusal stays
  the backstop for a stale flag (the request goes through when the flag is
  cached before the reload that turned exclusive mode on).

The web chat has the same list in Settings → Agents & tools → Sandbox
permissions (`web/src/ui/settings/SandboxPermissionsSection.svelte`), and it
does not need a conversation open: the stored rules are the daemon's own, not
a session's, so the panel reads the list without a session id and shows the
global rows (managed and unmanaged). Only the session- and project-scoped
rows wait for the conversation they belong to; the panel says so, and refuses
to remove one of them with no conversation open. A managed row carries the
same **Managed by home-manager** tag, and **Remove** on it shows the daemon's
sentence under the row and deletes nothing. The bridge reaches the store
through `sandbox.permissions.list` and `sandbox.permissions.delete`
(`internal/remoteui/api.go`), both of which take the session id only when the
page has one to name: named, it is validated and forwarded (and the delete
goes through `useSession` like every session-bearing call); absent, the list
asks for the daemon's store with no params and the delete forwards the row id
alone — the daemon's delete takes `session_id` optionally
(`internal/app/service_handle.go`). An unknown key is refused by name on both
doors.

Without a `session_id` the daemon removes only a global rule. A session- or
project-scoped grant is refused with `permission <id> is <scope>-scoped;
session_id is required to remove it`, and the grant stays stored: its removal
is remembered per conversation, and with no conversation to anchor it the
record would be lost while the grant disappeared. A global rule removed with no
conversation open records no "removed by you" notice: there is no conversation
to tell. An agent that later reaches for it is simply asked again. Pinned by
`TestSessionlessDeleteRefusesAScopedGrant` and
`TestSessionlessDeleteRemovesAGlobalGrant`
(`internal/app/sandbox_delete_sessionless_test.go`).

The web gets the exclusive flag on the wire: `sandbox.global_settings`
answers `permissions_exclusive` (the daemon's live lock, applied on start and
`/reload`), and the bridge carries it through `settings.get` as
`sandbox_permissions_exclusive` (`internal/remoteui/api_web.go`), so the page
pre-refuses like the terminal does. It is answer-only — the bridge's writable
set does not list the key, and a patch naming it is refused before the daemon
is called. While the flag is true:

- the approval card disables the **Always in yazi** chip with the daemon's own
  refusal sentence (`global sandbox permission grants are disabled: sandbox
  permissions are managed exclusively by config.json (home-manager); add the
  rule there, or use a session-scoped grant`) as the chip's title and the
  reason line, and the starting pick skips the blocked scope, so **Allow**
  never pre-loads a grant the daemon would refuse;
- `/sandbox allow <id> global` and `/sandbox deny <id> global` are answered
  locally with that same sentence and nothing is sent;
- `session` and `project` scopes still resolve, and the daemon's sentence
  stays the backstop for a choice the page could not pre-refuse (a daemon
  that turned exclusive mode on after the page read the settings).

Under the live grants the web panel also lists the removals the agent has not
been told about yet, the way the TUI's permission panel does
(`sandboxPermissionRows` in `internal/tui2/app/sandbox_permissions.go`): the
bridge relays `sandbox.permissions.revoked` with the session the page names
(`internal/remoteui/api.go`), and each removed row shows the permission, the
resource, `removed by you · at HH:MM · the agent is told on its next attempt`
(once the notice has been handed over: `· the notice was sent`) and any
comment. A removed row offers no **Remove**: the grant is gone, the same
refusal the TUI panel answers with. A fresh decision for the same permission
clears the row.

Pinned by `TestManagedPermissionRowCannotBeDeleted` and
`TestManagedPermissionRowPaintsTheTag`
(`internal/tui2/app/panels/sandbox_managed_test.go`),
`TestSandboxGrantRowsCarryTheManagedFlag` and
`TestSandboxAllowGlobalShowsTheExclusiveRefusal`
(`internal/tui2/app/managed_tui_test.go`), the terminal's exclusive-mode
gating by `TestSandboxAllowGlobalRefusedLocallyWhenExclusive`,
`TestSandboxAllowGlobalRoundTripsWhenNotExclusive`,
`TestApprovalDialogDropsGlobalWhenExclusive`,
`TestReloadRefreshesSandboxExclusive` and
`TestBootRefreshesSandboxExclusive`
(`internal/tui2/app/sandbox_exclusive_tui_test.go`),
`TestAPIBridgeSandboxPermissionsListKeepsManagedFlag` and
`TestAPIBridgeSandboxPermissionsDelete`
(`internal/remoteui/api_sandbox_test.go`), the sessionless reads by
`TestBridgeSandboxPermissionsListWithoutSession` and
`TestBridgeSandboxPermissionsDeleteWithoutSession`
(`internal/remoteui/api_sandbox_test.go`), the web panel by
`web/tests/managedlock.test.ts` and `web/tests/sandboxglobal.test.ts`, and on
the daemon by
`TestManagedSandboxPermissionsLifecycle` (`internal/app/managed_permissions_test.go`).

Decisions are compared in this order, and the order matters:

1. scope, widest-lived last - once, then session, project, global;
2. an exact permission name over a `*` wildcard;
3. the **more specific** resource pattern (more literal characters pinned down);
4. deny over allow, only when scope, permission and specificity all tie;
5. the most recently updated row.

Specificity is compared *before* the decision, so the narrower grant wins
whatever it says: a narrow allow (`filesystem.read` on `/repo/docs`) overrides a
broad deny on `/repo`, and a narrow deny overrides a broad allow. Deny wins only
on a genuine tie - same scope, same permission, same breadth. Scope is compared
first, so a session allow beats a global deny of the same pattern. Seatbelt
cannot express "allow inside deny" (its profile is last-match-wins), so an
approval that overrides a broader deny is stored as effective and refused by the
profile; `BuildSeatbeltFilesystemGrants` reports it in its `Refused` list instead
of failing the activation.

A stored grant's identity is its semantic key - scope, permission, resource
pattern, the session for session and once rows, the project for project rows, and
the request id for a once row - so two approvals of the same standing permission
are one row and removing the row the user sees removes the authority they meant
to remove. Opening the store repairs rows an older build wrote with the request
id in the key for every scope: same-resource rows are merged, keeping the newest
(latest `UpdatedAt`, then latest `CreatedAt`, and the survivor takes the loser's
earliest `CreatedAt` so it looks like the grant the user made first). A merged
row's comment is the newest approval's comment; the loser's comment is lost. An
allow and a deny for the same resource are never merged - that would be a
permission change the user did not make - and `Put` settles that pair on the next
approval.

**Once** authorizes one action, and which action depends on what the approval
guards. A sandbox access grant is spent by the action that uses it
(`ConsumeOnce`), and it is *also* swept at the prompt boundary (`DeleteOnce` at
turn end) because one prompt legitimately asks about several paths and retries
the same command - a deferred runtime reload keeps the row until the next prompt
boundary, since the mount it authorized is not in the worker yet. An approval
that guards exactly one command - a host configuration path, the SSH agent
pre-check - is spent by that command (`ConsumeOnceForAction`), so it does not
authorize every later command in the same prompt that touches the path. A once
row surviving a daemon restart is dropped at startup, because turn identities are
process-local.

A **session** grant whose session no longer exists is pruned at daemon start
(`pruneMissingSessionGrants`, `internal/app/grant_sweep.go`), so a grant a failed
delete-time cleanup left behind cannot be inherited by a later session reusing
the id. The permission file lives in the state directory and a grant carries no
database identity, so the sweep skips entirely while another daemon appears to
be running out of the same directory - a live unix socket in it, or a `<name>.lock`
file some process still holds (a daemon proves ownership of its state directory
with that socket lock before it opens its store). On a filesystem that does not
support `flock`, that lock check cannot run, so a neighbour that keeps no live
socket in the directory is not detected and the sweep proceeds as if none were
live. A stale socket or an unlocked
`.lock` from a crashed daemon does not block the sweep. A daemon whose socket
lives outside the shared directory is not detected, and in that setup the sweep
stays conservative the same way: the delete-time cleanup, which retries once and
logs, remains the authoritative cleanup.

On macOS:

- Concrete `filesystem.read` and `filesystem.write` decisions compile into
  Seatbelt paths. Symlinks and canonical aliases are checked. Narrow denies are
  emitted as OS-enforced holes.
- A grant path is canonicalized through its **parent only**. The final component
  is taken as approved, so a symlink swapped in after approval is refused rather
  than followed, and an approved path that only matches after following a link is
  refused with the real path named.
- A deny is never dropped. A deny on a path that does not exist yet is emitted as
  spelled (harmless until it appears, in force the moment it does), and a deny on
  a link covers both the link and what it resolves to. Only a deny that cannot be
  spelled in a profile at all fails the activation, closed.
- An allow that cannot be honoured is **skipped and reported**, not fatal:
  `BuildSeatbeltFilesystemGrants` returns `SeatbeltRefusedGrant` entries, the
  backend logs each one, and the activation proceeds. That covers a grant on a
  path that no longer exists, a grant on a symlink, a grant inside protected
  daemon state, and a grant naming protected state directly.
- A grant that is a strict **parent** of protected daemon state is narrowed
  instead of dropped: the parent is granted and the protected subtree is denied
  as a hole, so the approval does something and the daemon's own state stays
  unreadable.
- Root-wide and wildcard grants still fail: a profile cannot spell them, and a
  wildcard permission is refused by every backend.
- An allow inside a denied path is skipped and reported too. Seatbelt is
  last-match-wins, so the deny would silently override the narrower "yes";
  failing the build there used to wedge every activation of the session,
  including the rollback meant to recover it.
- The worker has no DNS resolver of its own: a direct lookup such as Python's
  `socket.getaddrinfo` or `dig` fails with "nodename nor servname provided".
  Host names are resolved by the session broker, so tools reach them through the
  `HTTP_PROXY`/`HTTPS_PROXY` the harness sets. The execution prompt tells the
  model so (`systemPrompt` in `internal/app/service_new.go`).
- A filesystem grant covers the approved path and what is inside it. On a file
  grant the parent directory stays unreadable, so `ls ~/.kube` fails after
  `~/.kube/config` is approved; that is expected.
- `/usr/bin/curl` is built on LibreSSL, which opens
  `/private/etc/ssl/openssl.cnf` at start, so that one file is readable next to
  the trust bundle `cert.pem` (`TestSeatbeltProfileAllowsLibreSSLConfig`).
- The worker gets the same `NIX_CONFIG` as the Linux sandbox
  (`experimental-features = nix-command flakes`,
  `TestSeatbeltCommandCarriesNixConfig`), so `nix shell nixpkgs#<pkg>` is not
  refused for a disabled feature. Whether Nix then works depends on the
  install: the store is read-only in the sandbox and the Nix daemon socket is
  not reachable, so this is unverified on a multi-user macOS install.
- `network.url` is authorized for every actual HTTP(S) request, including scheme,
  host, port, and path. DNS results are checked for private/reserved addresses -
  the loopback, link-local, private and reserved ranges, including the IPv6
  site-local `fec0::/10` (`PublicNetworkAddress`,
  `internal/sandbox/network_policy.go`) - then the exact checked IP is dialed. Each worker can connect only to its
  authenticated loopback broker port. Standard HTTPS `CONNECT` is allowed only for an approved whole origin with no applicable narrower deny. Path-scoped grants use request-aware proxy mode. WebSocket upgrades, private destinations, and listening sockets remain rejected on this path; a listening socket is `network.listen`, below. A `network.url` grant never authorizes a destination whose every DNS answer is private: the broker refuses it and names the `network.private` row to ask for instead - the connected `host:port`, or one row per resolved address (see the split-DNS bullet under `network.private`). The refusal body carries nothing but the `host:port` and those resolved addresses.
- A `network.url` pattern is a URL, not a glob: scheme and host compare
  case-insensitively, and a pattern's path covers itself and everything below it
  on a `/` boundary, so `https://host/*` covers `/v1/x/y` while `https://host/v1`
  covers neither `/v1extra` nor `/v2`. A pattern with no path (or a bare `/`) is
  an origin grant. A host wildcard such as `https://*.example.com/*` is
  deliberately refused rather than matched by accident: it would silently cover
  every subdomain, and the broker's `CONNECT` path refuses wildcard grants
  anyway.
- `host.kernel` and `host.computer_use` remain daemon-mediated operations; they do
  not widen the Seatbelt process.
  `host.computer_use` additionally needs the optional official adapter on disk;
  a session whose adapter is missing simply has no `computer_use` tools and still
  starts (see [Computer Use](computer-use.md)).
- `host.ssh` exposes the approved live SSH agent socket - the same socket the
  Linux sandbox mounts (`SSH_AUTH_SOCK`, ssh_config `IdentityAgent`, or
  1Password's default socket) - and a sandbox-owned copy of the host's public
  ssh files inside the worker home. The host's real `~/.ssh`, sibling sockets,
  and private keys remain denied, and no private key is ever copied
  (`TestSeatbeltHostSSHGrantCarriesTheAgentSocketAndSSHFiles`). Revocation
  replaces the worker and removes both. Each SSH destination additionally
  needs `network.ssh` (see "SSH from the macOS sandbox").
- `network.private` names one exact `host:port` destination, for example
  `10.74.16.70:6443`. Seatbelt's `remote ip` filter can only name `localhost`,
  so the grant is enforced by the same authenticated loopback broker as
  `network.url`: the destination is resolved once in the daemon, every answer
  must be private, and only those pinned addresses are dialed. Proxy-aware
  clients (`HTTPS_PROXY`, exported by the worker) reach it; direct sockets do
  not. Patterns, CIDR ranges, public addresses, and one-time grants fail
  activation or approval rather than being silently weakened.
- A split-DNS endpoint - a cluster API endpoint a VPN resolves to several
  private addresses, for example - needs the private grant by name
  (`network.private eks.example.com:443`) or one row per address
  (`network.private 10.192.57.117:443` and
  `network.private 10.192.96.57:443`): a request or tunnel is served only when
  EVERY resolved address is covered. A `network.url` grant for the same origin
  is never enough on its own; the broker resolves the name once and pins the
  answers, so it re-resolves nothing between the check and the connection.
  When both grants name the same host, the private route is the fallback for
  non-public answers, not a veto over them: a name that resolves publicly is
  served by the approved `network.url` origin
  (`AuthorizeSessionConnect`, `internal/sandbox/network_private.go`, proof
  `TestSessionProxyConnectPublicAnswersFallBackToTheURLOrigin`), while a lookup
  that fails outright - a VPN-only name reached from outside the VPN, say - is
  refused with "did not resolve on the host", a message that names the
  destination and never the raw resolver error (`UnresolvedDestinationError`,
  `internal/sandbox/network_transport.go`, proof
  `TestSessionProxyConnectUnresolvedWithBothGrantsReportsTheLookup`).
- `network.ssh` names one exact SSH destination, `host:port` (a bare host means
  port 22), for example `bitbucket.org:22`. It is enforced by the same
  authenticated loopback broker as `network.url` and `network.private`, but per
  connection instead of by rebuilding the worker: the broker accepts the
  destination for an exact standing `network.ssh` grant, re-resolves the name,
  and refuses private answers (a private SSH host needs `network.private`
  with `host:22` instead). Patterns and one-time grants fail approval rather
  than being silently weakened. On the Linux sandbox the grant is recorded and
  enforced nowhere, like `network.url` there. A public IP literal is also
  served by a `network.ssh` row for its `ip:port`, the same shape a DNS name
  takes (`TestPrivateRouteConnectHostnameServesPerAddressGrants` in
  `internal/sandbox/private_route_fallback_test.go` covers the name path;
  `TestAuthorizeSessionConnectServesAPublicIPLiteral` the literal).
- A network CONNECT tunnel is re-checked whenever a network permission
  decision is stored or a grant removed, and closed when the grant set no
  longer backs it (`RevalidateTunnels`,
  `TestTunnelClosesWhenItsGrantIsDenied`). DNS is never resolved again: the
  tunnel re-checks the same rows that authorized it, so a deny - whether it
  lost to a narrower session allow before - takes the connection down at
  once instead of waiting for a worker replacement. What counts is the grant
  that authorized the dialed address: a tunnel the public route opened whose
  dial was recovered onto pinned private answers answers to the
  `network.private` grant that serves it, so revoking that grant closes the
  tunnel even while the route's own grant still stands, and revoking the
  route's grant leaves the private-served tunnel alone (proof:
  `TestConnectTunnelServedByThePrivateFallbackClosesWhenThePrivateGrantIsRevoked`).
- `network.listen` names one loopback listening socket, `127.0.0.1:<port>`
  (`localhost:<port>` is accepted and normalized to `127.0.0.1`; the port must be
  1024-65535). `sandbox.NormalizeListenAddress` is the one parser: the grant-write
  path and the profile compiler both go through it. On Seatbelt the grant is
  compiled into the profile: the worker may bind and accept inbound connections
  on that loopback port, and may connect out to the same port, so the agent can
  curl the server it just started. `PermissionEnforcement(BackendSeatbelt,
  "network.listen")` reports it enforced and rebuilding, and a stored listen
  grant no longer fails activation. Applying it replaces the runtime, which kills
  running processes - so the grant has to be approved *before* the server is
  started. Only a standing scope is offered: the profile carries standing grants
  only, so a one-time approval would be recorded and enforce nothing. See
  "Listening sockets" below.
- Wildcard authority fails activation on Seatbelt rather than being silently
  weakened. `device` is enforced for one concrete unix socket (a container
  daemon socket such as docker's) and fails activation for any other resource,
  the same fail-closed rule (`ValidateSeatbeltStoredAuthority`,
  `internal/sandbox/seatbelt_authority.go`). The scope is the session only: a docker socket is daemon-level authority
  over the user's machine, so project and global rows are not offered, and a
  one-time row is not either because the profile carries standing grants only
  (`seatbeltEnforcement`, `internal/sandbox/enforcement.go`;
  `TestDeviceGrantScopeIsLimitedToTheSession`).

Host configuration is checked on both doors into the sandbox: the `bash` tool
and the kernel's own shell, which the agent reaches through `ipython`. A command
that needs a configuration path or the SSH agent raises its request before it
runs, so the kernel shell cannot bypass the policy the tool enforces. The `bash`
tool waits for the answer; the kernel shell still refuses the command and asks
for a retry.

A removed grant is remembered per session in `revoked_permissions`. Three paths
answer through that table, because an agent reaches a resource in three ways: a
tool result, a command line handed to the sandbox shell (including the kernel's
own shell), and a host request such as a computer-use action. A command line is
enough to recognise the removal - the path, URL, device node, or permission name
is in the text - so the notice arrives before the shell runs it. Every
sandboxed tool also answers through the table: a filesystem path, URL, SSH agent, or
exact host command the user removed adds the removal to the failure it caused, so
a missing mount does not read as a missing file. The agent may also still act as
though it holds the permission, so the next action that needs it queues one
notice naming the removal and the call to make. That notice steers: the turn
that needed the removed permission is stopped, and the report is the next thing
the model sees. It never waits in the follow-up queue behind the work it
invalidates, and it names the call to make rather than asking the user in prose:
`request_access(permission=..., resource=..., reason=...)`.

A removal is matched with the same matcher a grant uses, in both directions: a
removal recorded as `/data/*` covers `/data/report.csv` and says nothing about
`/data/sub/report.csv`, exactly as the grant it replaced would have decided. The
narrowest match wins, so a blanket removal does not hide the specific one.

The notice is sent once per removal. A later decision - allow or deny - answers
only the resource it was about: removals recorded for other paths keep waiting
for the agent, while a removal of the whole permission, which names no resource,
is answered by any decision for that permission. `/sandbox permissions` lists
removals in its own `removed` category with the time they happened and whether
the notice has been sent.

A permission mutation is transactional. Active sandbox sessions must be idle.
The daemon updates the store, replaces affected workers, and restores the prior
store and workers if activation fails. Replacement preserves files. The Python
snapshot path runs before shutdown; an unavailable or incompatible snapshot can
still reset in-memory Python state and must be reported by the session lifecycle.

## Listening sockets

`network.listen` is how the agent asks to accept connections on a loopback port
inside its sandbox. It is what makes a dev server reachable, and it is what
[Curios](curios.md) needs before the agent can publish one.

The resource is an address and a port, never a host:port of another machine:
`127.0.0.1:5173`. `localhost:5173` is accepted and normalized to `127.0.0.1`,
the port must be 1024-65535, and anything else - a LAN address, a wildcard, a
privileged port - is refused rather than narrowed silently
(`sandbox.NormalizeListenAddress`). Ask for it the usual way:

```python
await request_access(
    permission="network.listen",
    resource="127.0.0.1:5173",
    reason="serve the preview site for the user",
)
```

On macOS the grant compiles into the Seatbelt profile as three rules for exactly
that port: `network-bind`, `network-inbound` and `network-outbound` on
`localhost:<port>`. The worker may bind and accept inbound connections on that
loopback port, and may connect out to the same port, so the agent can `curl` the
server it started. Nothing broader is rendered - no wildcard bind, no second
port, no remote address (`SeatbeltPolicy.ListenPorts`, rendered by
`RenderSeatbeltPolicy`). Because the grant is part of the profile, applying it
**replaces the session's runtime**, which ends the processes that runtime owned -
so the order is: request, get the decision, then start the server. A server
started first is killed by the approval that was meant to allow it. A stored
listen grant no longer fails activation; it used to, which left the session
unable to start at all (`internal/sandbox/enforcement.go`,
`seatbeltEnforcement`, and `internal/sandbox/seatbelt_authority.go`,
`ValidateSeatbeltStoredAuthority`). Only a standing scope is offered: the profile
carries standing grants only, so a one-time approval would be recorded and
enforce nothing. A resource the profile cannot spell - a wildcard bind, a
hostname, a privileged port - fails activation instead of being narrowed to a
port the user never approved.

`internal/sandbox/network_listen.go` holds the whole rule: `NormalizeListenAddress`
parses and normalizes, `ListenGrantActive` answers whether one port is actually
granted, `SeatbeltStoredListenPorts` compiles the effective set for the profile,
and `RequireListenGrant` is the check a publisher makes before it serves a port:
it refuses a port that was never granted, and its error names the call to make
and the ordering rule, so an agent that started a server first learns why the
approval it is about to request would kill it.

### Ports the daemon owns are never granted

A listen grant renders bind, inbound **and outbound** on the granted port, so a
grant for a port the daemon itself listens on would hand the sandbox that
listener's authority: the web chat's API and the login cookie it accepts, the
network broker's whole set of grants, another curio's page. Those ports come from
uiprefs and from listeners the daemon opens at runtime, so `internal/sandbox`
cannot know them; the caller supplies them as one predicate,
`sandbox.ReservedListenPorts` (`ReserveListenPorts`), and every reader of a
listen grant consults it. `internal/app` builds it in `curioReservedPorts`
(`internal/app/curio_host.go`): the web chat's port, the whole `curio_ports`
range, and the session's sandbox network broker.

Four doors refuse it, and the sandbox start skips it:

- **The prompt.** `request_access(permission="network.listen", ...)` for a
  reserved port is refused before the user is asked, so the agent gets the
  reason instead of an approval that must then be taken back
  (`rejectProtectedPermissionRequest` in `internal/app/sandbox_permissions.go`).
- **The answer.** A hand-built approval for one is refused at the resolve step as
  well, so an answer cannot store what the request path would not raise
  (`sandbox.requests.resolve` in `internal/app/service_handle.go`).
- **Every store write.** `sandbox.permissions.put` and
  `sandbox.permissions.replace_global` refuse it too, so an admin-scoped caller
  cannot store what the dialog refuses (`refuseReservedListenGrant`,
  `refuseReservedListenResource`,
  `TestReservedListenPortsAreRefusedOnEveryStoreWrite`). The same two doors refuse
  a pattern that is not exactly one loopback port - `127.0.0.1:44*`, `*`,
  `0.0.0.0:8080` - because every stored listen grant is read back through
  `NormalizeListenAddress`, and one it cannot parse would fail every later
  activation of every session the grant applies to
  (`TestUnparseableListenGrantIsNeverStored`).
- **The publisher.** `RequireListenGrant` takes the same predicate and refuses a
  reserved port first and unconditionally, without naming `request_access`,
  because asking again can only produce another approval the profile must not
  carry (`TestRequireListenGrantRefusesReservedPort`).
- **Sandbox start skips it.** On Seatbelt - the only backend that compiles a
  listen grant into a profile - a grant already in the store for such a port is
  **skipped, never failed**: the profile does not carry it, the daemon logs the
  grant id and the port (`logSkippedListenGrant` in
  `internal/sandbox/seatbelt_backend_darwin.go`), and it records a
  `sandbox-grant-refused` incident so an approval that does nothing can be found
  and removed (`recordRefusedSandboxGrants` in
  `internal/app/sandbox_permissions.go`, `TestSkippedListenGrantIsRecorded`).
  Failing instead would make one stored grant brick every later activation of
  that session, which is the failure mode the listen grant was fixed for
  (`TestReservedListenGrantDoesNotFailActivation`). The filter runs twice - when
  the grant set is compiled and again when the profile is about to be applied -
  because the reserved set can grow in between (the web chat's port is read from
  uiprefs, and a listener may have opened).

A backend also always reserves the loopback ports it opened itself, whatever the
caller passes: the session's network broker is one of them
(`reservedListenPortsSnapshot`, `TestSeatbeltBackendAlwaysReservesTheBrokerPort`).

On Linux `runc` the approval is recorded and enforces nothing: the container has
unrestricted egress and no broker, so a listen grant changes no rule. The
container's own loopback is reachable from inside it, and a curio reaches it
through the relay in [Curios on runc](#curios-on-runc), so a curio needs no grant
on `runc`.

An unsandboxed session has no profile to compile, so there is no grant to check:
a server the agent starts on loopback is reachable, and yazi refuses to publish
one that would proxy the daemon's own ports.

## Curios on runc

A [curio](curios.md) on a `runc` sandbox - local, or on an SSH endpoint - needs no
`network.listen` grant. The container has its own network namespace, so its
loopback is not the host's, and the daemon cannot dial it directly. Instead,
`curios.expose` starts a small Python relay with the sandbox's own kernel
(`sandbox.OpenPortRelay` in `internal/sandbox/curio_relay.go`):

- The relay runs in the container with the sandbox's Python. The port is passed
  to it as an argument, never written into the code.
- It connects to `127.0.0.1:<port>` inside the container and copies bytes both
  ways until either side closes. That is the only address it reaches.
- Each new connection to the curio starts its own relay. When the client stops
  sending, the relay half-closes the socket and keeps passing bytes back until the
  server side finishes. If the server stays silent for 10 seconds after the client
  stopped sending, the relay exits with an error, so the response is reported as
  cut short rather than complete. It also exits when writing its output fails
  (`portRelayIdleSeconds` in `internal/sandbox/curio_relay.go`;
  `TestPortRelayExitsIdleAfterStdinEOF`, `TestPortRelayExitsOnStdoutWriteFailure`).
  A port nothing listens on fails when the relay opens, with `ECONNREFUSED`
  (`TestPortRelayRefusedFromOpenPortRelay`).

What it does not do:

- It adds no grant and changes no network rule. Egress on `runc` is unrestricted,
  as it was before, and the relay does not change that.
- It does not reach the host's loopback, the daemon's ports, or another sandbox.
- It is not the `sandbox_port_relay` setting (socat) in `config.json`. That one
  serves `sandbox_bindings` and is a different mechanism.

Lifetime: closing the curio closes its connections, and each relay then exits
within about 10 seconds, as above. Stopping the sandbox ends the relays with it.
The runc contract test `TestSandboxContractRunc` (its `network/curio-relay` case)
runs on Linux only, and only with `YAZI_SANDBOX_TEST_RUNTIME_DIR` set. On Seatbelt nothing
changes: a curio there still needs the `network.listen` grant (see
[Listening sockets](#listening-sockets)).

## Git inside the sandbox

`git` raises no permission prompt. It used to ask for `~/.gitconfig` and
`~/.config/git` (`config_paths.go`, now without a `git` entry:
`TestGitCommandsRaiseNoConfigPrompt`). Instead every sandbox gets its own
generated global git config, `GIT_CONFIG_GLOBAL=<sandbox home>/.config/yazi-git/config`
(`/home/agent/.config/yazi-git/config` on runc, the per-project Seatbelt home on
macOS), with `GIT_CONFIG_NOSYSTEM=1`. It is rewritten at every sandbox start
(`sandbox.InstallGitConfig`, called by `prepareRuncGitConfig` and
`SeatbeltInstance.installGitConfig`) and contains only:

- `user.name` and `user.email`, read on the host by the daemon with
  `git config --includes -z --get-regexp <allow-list>` and no scope flag, so it sees
  what the user's own git sees outside a repository: the system file (NixOS
  `programs.git.config` writes `/etc/gitconfig`; `GIT_CONFIG_SYSTEM` and
  `GIT_CONFIG_NOSYSTEM` count), `$XDG_CONFIG_HOME/git/config` (also through a
  home-manager symlink into the store), `~/.gitconfig` or `GIT_CONFIG_GLOBAL`, and
  `include`/`includeIf` files, last value winning. The daemon's environment is passed
  through except repo-selecting variables (`GIT_DIR`, `GIT_WORK_TREE`,
  `GIT_INDEX_FILE`, `GIT_CONFIG_PARAMETERS`, `GIT_CONFIG_COUNT/KEY_*/VALUE_*`,
  `GIT_CEILING_DIRECTORIES`, ...); `HOME` is the resolved home; the working directory
  is a fresh empty temp dir whose parent is the ceiling, so no repository config leaks
  in. 3 s bound, read at every sandbox open (never cached, so a home-manager switch is
  picked up). git is looked up on the daemon's `PATH`, then in the Nix profile
  directories (`~/.nix-profile/bin`, `/etc/profiles/per-user/$USER/bin`,
  `/run/current-system/sw/bin`, ...). Git missing, failing or timing out is logged
  with the reason, never silent; an incomplete identity logs once per sandbox open
  which config files git read and where each allow-listed key came from (names and
  origins, no values: `diagnoseHostGitConfig`). The signer resolver
  (`resolveSignerProgram`) uses the same command setup (`hostGitCommand`,
  `internal/app/sandbox_git_config.go`). Proven by the `TestGitHostConfig*` tests in
  `internal/app/sandbox_git_host_view_test.go`;
- `core.hooksPath` when the host sets a global one that names an existing absolute
  directory (the directory itself is mounted read-only; see "Git hooks");
- `safe.directory` for the workspace as the sandbox sees it: `/workspace` on
  runc, the project path on Seatbelt;
- the signing keys below, only when the host signs.

No pager, alias, credential helper, include, URL rewrite, or the host's signer
path is copied (`TestSandboxGitConfigCopiesOnlyAllowedKeys`). The generated
file is always the one git uses: a `filesystem.read` grant on `~/.gitconfig` or
`~/.config/git/config` only makes that file readable and no longer re-points
`GIT_CONFIG_GLOBAL` at it, on either backend (`configEnvForPath` has no git
rule, `TestConfigEnvForPath`; the Seatbelt trusted environment refuses
`GIT_*`). Git never needs such a grant. Remote SSH endpoints get no generated identity; see
signing for what they do get.

### Which SSH agent the sandbox uses

`host.ssh` and commit signing use the first live agent socket of:

1. `SSH_AUTH_SOCK` in the daemon's environment;
2. the first `IdentityAgent` in `~/.ssh/config`, following `Include` lines the
   way ssh does (a relative path is below `~/.ssh`, a pattern such as
   `overrides/*.conf` expands in order) and keeping a quoted path with spaces
   whole - 1Password's own setup line
   `IdentityAgent "~/Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock"`
   works as written;
3. 1Password's default socket: `~/.1password/agent.sock` on Linux, and on
   macOS `~/Library/Group Containers/2BUA8C4S2C.com.1password/t/agent.sock`,
   so a Mac needs neither `SSH_AUTH_SOCK` nor a hand-made
   `~/.1password/agent.sock` link.

(`agentSocketInHome` and `sshConfigIdentityAgent`,
`internal/app/ssh_agent.go`; `TestSSHConfigIdentityAgentFollowsIncludeAndQuotes`,
`TestAgentSocketInHomeFindsTheMacOS1PasswordDefault`.)

### Commit signing

If the host git config signs (`commit.gpgsign=true` and/or `tag.gpgsign=true`,
with `gpg.format` of `ssh`, `openpgp` or `x509`), `git commit` and `git tag` in
the sandbox are signed automatically with the user's own key. There is no yazi
prompt and no `host.ssh` grant is needed, and the SSH agent and the GPG keyring
are never forwarded into the sandbox. Signing is **brokered**:

1. The generated config sets `commit.gpgsign`/`tag.gpgsign`, `gpg.format`,
   `user.signingkey` and points the format's program (`gpg.ssh.program`,
   `gpg.program` or `gpg.x509.program`) at a small helper in the sandbox home
   (`sign`, embedded from `internal/sandbox/gitsign_helper.py`). The host's own
   program path is not copied. For ssh the key is written as
   `key::<public key text>`; a `user.signingkey` that is a path is replaced by the
   contents of its `.pub` file, so no host file is needed and a private key is
   never read.
2. Git runs the helper exactly as it runs `ssh-keygen -Y sign` / `gpg -bsau`. The
   helper sends one request - the buffer, the format, the key, the SSHSIG
   namespace - over a per-session unix socket (`SignBroker`,
   `internal/sandbox/gitsign_broker.go`) to the daemon and writes back the
   signature. Anything else (`ssh-keygen -Y verify`, `gpg --verify`) runs the real
   tool inside the sandbox, which has no keys.
3. The daemon (`signOnHost`, `internal/app/sandbox_git_sign.go`) re-checks the
   request - it does not trust the helper, since any process in the sandbox can use
   the socket. It refuses anything that is not a git signature with the configured
   key: the format must be the host's, the SSHSIG namespace must be `git`, the key
   must be `user.signingkey` (for gpg without one, `Name <email>`), and the
   payload must be a commit (`tree <id>`) or tag (`object <id>`). It then runs the
   user's signer on the host.

**Channel per backend.** Seatbelt: a socket in a private temp directory, allowed
by one `network-outbound (remote unix-socket (path-literal ...))` rule
(`SeatbeltPolicy.SignSocket`; the SSH agent rule is separate and still needs
`host.ssh`). runc: that directory bind-mounted at `/run/host-services/git-sign`.
Both are closed with the sandbox instance. A filtering SSH agent proxy was not
needed. The runc path is covered by unit tests of the rendered config, mount and
wrapper only; it has not been exercised against a live runc container.

**The signer.** It is resolved at *sign* time through git itself
(`git config --includes --get --type=path gpg.ssh.program`, no scope flag, the daemon's
environment), so XDG configs, includes and home-manager generated files count and
an upgrade that moves a `/nix/store/...-1password-gui-.../bin/op-ssh-sign` path
needs no sandbox restart. A bare name (`op-ssh-sign`) is looked up on the daemon's
`PATH`; unset means git's defaults `ssh-keygen`, `gpg`, `gpgsm`
(`TestResolveSignerProgram`). For ssh it is run as
`<program> -Y sign -n git -f <file with the public key> -U <buffer>`, the same
command line git uses for a literal key, with the daemon's normal environment
(`HOME`, GUI session variables, `SSH_AUTH_SOCK` when set; for the default
`ssh-keygen` the daemon's agent socket is added when it has none).

**1Password.** With `gpg.format=ssh`, `gpg.ssh.program=.../op-ssh-sign` and a
public-key `user.signingkey`, `git commit` in the sandbox runs `op-ssh-sign` on the
host. 1Password's own Touch ID / approval dialog appears on the host for each
signature; that is expected and is not a yazi prompt. Nobody answering is bounded:
after 120 s (`Config.GitSignTimeout`, else `YAZI_GIT_SIGN_TIMEOUT` such as
`300s`) the commit fails with "signing was not approved within 120s; 1Password (or
your signer, op-ssh-sign) is waiting for confirmation" instead of hanging the tool
call. The signer's stderr (for example "unlock 1Password") is passed through,
control characters removed and trimmed to 1500 bytes. `cmd/yazi-runtime` does not
yet expose `GitSignTimeout` as a setting; the environment variable is the knob.

**Never unsigned.** When the host requires signing and it cannot be done, the
commit fails with the reason; there is no fall back to an unsigned commit. The
reason comes from a helper that only prints it: an unsupported `gpg.format`, an
ssh `user.signingkey` with no readable public key, no `user.signingkey` for ssh,
a signer that has moved, or a sandbox without a channel to the daemon
(`TestGitCommitFailsWhenSigningIsRequiredButUnreachable`). Remote SSH endpoints
cannot reach the local keys, so on a remote endpoint a host that signs gets that
failing signer: commits fail with a clear error rather than going out unsigned.
A host without `commit.gpgsign`/`tag.gpgsign` gets no signing keys and no helper
in the config.

**Audit and limits.** Every request appends a line to
`<state dir>/sandbox-git-sign-audit.jsonl`: time, session, format, key
fingerprint, `commit`/`tag`, the object id the payload names, a SHA-256 of the
payload, and `signed`/`refused`/`failed` with the reason. At most 2 signatures run
at once and 30 are accepted per minute per session. Proven by
`TestSignOnHostRefusesWhatIsNotAGitSignatureWithTheConfiguredKey`,
`TestGitCommitIsSignedThroughTheBroker` (a real `git commit` with a fake signer,
ssh and openpgp), `TestSignOnHostTimesOutWhenNobodyApproves`, and, on macOS,
`TestSeatbeltSigningHelperReachesTheBroker`.

`host.ssh` is now only about SSH transports (`ssh`, `scp`, `rsync`, `git` over
SSH); committing never asks for it.

### Instruction files

`AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and the skills folders are read-only in a local
sandbox, whatever is granted around them, because yazi loads them into every session.
The edit tool asks with a diff instead: [Changes to AGENTS.md and
skills](instruction-files.md). `Specification.Seals` (`internal/sandbox/seal.go`)
carries them. On Linux each is a read-only bind mount over the writable project, and
the folders above it are bound onto themselves so they cannot be moved. A file the
host replaces by renaming loses its mount; the daemon notices after the next command
and seals it again before the next prompt. On macOS they are deny rules in the
profile, which also refuse to create one.

Git on Linux sees the project's files with another owner than the host does, and
`git checkout -f` or `git rebase --abort` then try to rewrite a file whose
content did not change, which a sealed file refuses. While files are sealed, the
sandbox's git config therefore sets `core.checkStat = minimal` and
`core.trustctime = false`: git compares a file's size and modification time only
(`TestSealedSandboxGitIgnoresStatNoise`). The limit: a change that keeps both the
size and the time of a file goes unseen by `git status` in the sandbox. A
repository's own setting of these keys wins.

"Allow for this session" lifts the seals by rebuilding the sandbox, and the
rebuild is not tied to a prompt: when the answer arrives after the asking turn
has ended - or while no turn is running - the session is rebuilt as soon as it
is idle, the same way any other runtime-replacing grant is applied. When a
background process still holds the runtime, the rebuild waits and the agent is
told so: the job keeps running on the sandbox as it is, with the files still
sealed, the grant is stored, and the rebuild happens before the next prompt.
The change you allowed is written at once all the same, and the notice says so:
only commands wait
(`TestALateApprovalOfAWrittenFileIsNotCalledNotApplied`,
`TestLateSessionApprovalStillRebuildsTheSandbox` and
`TestLateSessionApprovalTellsTheAgentAboutABusyBackgroundJob` in
`internal/app/instruction_reload_idle_test.go`).


### Git hooks

Git hooks are the one place under a project where a file is executed by the next
git command - on the host as much as in the sandbox. Two things follow: hooks must
*run* in the sandbox (a pre-commit hook is part of committing), and the sandbox must
not be able to *plant* one that runs later on the user's host.

**What runs where.** `git commit` in the sandbox runs the project's
`.git/hooks/*` and the user's global hooks inside the sandbox, with the
sandbox's tools and no host access. The global hooks directory is the host's
`core.hooksPath` (`~/` expanded; a relative, missing or non-directory value is
skipped with a log line: `globalHooksPath`, `TestHostGitConfigReadsAGlobalHooksPath`,
`TestHostGitConfigSkipsAnUnusableHooksPathAndSaysWhy`). It is added to the
generated git config as `core.hooksPath` and the directory is readable, never
writable, in the sandbox; a repository's own `core.hooksPath` still overrides it, as
on the host. Only a local sandbox gets it (a remote endpoint has no such path). A hook
that needs the host goes through `host_operation(argv=[...])` with the user's approval;
the agent is told not to pass `--no-verify` unless the user asks. When a sandboxed
`bash`/`ipython` result shows a hook that could not run (`cannot run .git/hooks/`,
"hook was ignored because it's not set as executable", `command not found`,
`pre-commit not found`), one hint line is appended: install the missing tool in the
sandbox or ask the user and use `host_operation` (`withGitHookHint`,
`TestGitHookHint`).

**The read-only mount.** At open the daemon asks the host's git for the project's
common dir (`git rev-parse --path-format=absolute --git-common-dir --git-dir
--show-toplevel`, worktree-aware, through the hardened git below) and sets
`Specification.GitProtect` (`gitProtectFor`, proven by `TestGitProtect*`): runc mounts
`<common>/hooks` read-only (created `0755` first if missing, so the agent cannot
create it), Seatbelt denies writes to it, and both pin the git dir, a worktree's
`.git` file and the project root against being renamed away. runc mounts the hooks
dir read-only; Seatbelt denies writes to it. Granting `filesystem.write` on exactly
the hooks dir lifts it (both sides canonicalised, so `.git/hooks/`, `..` and symlink
spellings name the same directory). A hooks directory that is a symlink is
protected at the link and at its target when the agent could write there. Global
`core.hooksPath` is read-only inside; symlink entries to paths not visible on runc
(`/nix/store`) fail at run time - the hint above covers that.

**What the backends pin** (`sandbox.GitProtect`, `internal/sandbox/gitprotect.go`).
Seatbelt: writes to the hooks dir (and its symlink target) are denied; the git dir, the
project root and a worktree `.git` file cannot be renamed or removed
(`file-write-unlink`), but their contents stay writable. runc: the git dir is
bind-mounted onto itself so it cannot be renamed, a worktree `.git` file is bound
read-only onto itself, the hooks dir is mounted read-only (at the resolved directory
for a symlinked one), in that order after the project mount; the container has no
capabilities, so none of these can be remounted or unmounted. Only paths inside the
project or a read-write mount are mounted: a linked worktree's main repo is protected
only if it is visible. A hooks entry that is a file, a dangling or non-directory link,
or a missing git dir stops the sandbox from starting (never a `mkdir` over it).
`rm -rf .git` empties the git dir but cannot remove it, and replacing a symlinked
`.git/hooks` on runc cannot be prevented, only caught by the guard.

**To allow an install**, the agent asks
`request_access(permission="filesystem.write", resource="<project>/.git/hooks")`;
the normal grant and restart-to-mount path applies. A write grant on a parent
directory does not answer for it ("already attached" is refused for this one path,
`gitHooksGate`, `TestRequestAccessForTheHooksDirReachesTheUserUnderAParentGrant`),
and the approval prompt says: *hooks run on your host when you commit; this lets
sandboxed code execute outside the sandbox.* A hooks grant exempts the hooks only,
never the config keys below; those need a grant on `<common>/config` or on the
whole git dir.

**The guard** (`internal/app/sandbox_git_guard*.go`) is the backstop for what a mount
cannot stop (`mv .git .git2 && git init`, an edit to `.git/config`, a background
process). At open it records a fingerprint: the project root and git dir identity
(device and inode, not only the path), each hook (name, mode, SHA-256; a symlinked hook
also its target's hash), the exec-capable keys of every config file git reads or could
read (key, value and file: `include.path` and every `includeIf.*.path` are followed,
whether or not their condition holds and whether or not the file is there yet, as are
`config.worktree` files), `info/attributes`, `objects/info/alternates` (other
repositories git takes objects from), and the same for
`worktrees/*/{commondir,gitdir,config.worktree}` and `modules/**/{hooks,config,
info/attributes}`. Scripts in a project folder that `core.hooksPath` names are watched
and a change is reported; they are project files, so nothing is moved. It re-checks after every `bash`, `ipython` and `edit` call, before
every `host_operation`, before every yazi host git call (`bash.HardenedGit`), every
2 s while something runs in the sandbox and for a minute after the last command (a
background process writes after any call returns), every 10 s while nothing does, and at
stop after the sandbox's processes are stopped. A check is stat-only (inode,
size, mode, mtime and change time) until a signature moves; only then does it hash or
ask git. The keys it watches are those with which git runs a program, reads another
config that can, or writes or connects elsewhere (`internal/gitexec`, one list for the
guard and the project sync; case-insensitive, `*` is a subsection):

`core.hooksPath core.fsmonitor core.sshCommand core.editor core.pager core.askPass
core.gitProxy core.worktree core.alternateRefsCommand sequence.editor
credential.helper credential.*.helper diff.external diff.*.textconv diff.*.command
difftool.*.cmd difftool.*.path mergetool.*.cmd mergetool.*.path mergetool.*.layout
guitool.*.cmd merge.*.driver filter.*.clean filter.*.smudge filter.*.process
interactive.diffFilter gpg.program gpg.*.program gpg.ssh.defaultKeyCommand pager.*
alias.* hook.*.command include.path includeIf.*.path init.templateDir
remote.*.uploadpack remote.*.receivepack remote.*.vcs remote.*.proxy
uploadpack.packObjectsHook protocol.allow protocol.*.allow url.*.insteadOf
url.*.pushInsteadOf http.proxy http.*.proxy http.curloptResolve http.cookieFile
http.sslCAInfo http.sslCAPath http.proxySSLCAInfo gc.recentObjectsHook browser.*.cmd
browser.*.path man.*.cmd man.*.path instaweb.httpd instaweb.modulePath
trailer.*.command trailer.*.cmd tar.*.command sendemail.smtpServer
sendemail.smtpServerOption sendemail.toCmd sendemail.ccCmd sendemail.headerCmd
sendemail.sendmailCmd imap.tunnel svn.authorsProg lfs.*.path lfs.*.args lfs.*.clean
lfs.*.smudge lfs.standaloneTransferAgent delta.pager delta.*.pager`, and every other key
whose name ends in `command`, `cmd` or `program`.

Some keys count only with certain values: `submodule.*.update` when it starts with "!";
a remote's address when it is `ext::` something; `pull.twohead`, `pull.octopus`,
`branch.*.mergeOptions`, `merge.tool`, `diff.tool` and the like when there is a path in
the value (git runs `git-merge-x/y` of the project for the strategy `x/y`);
`rebase.instructionFormat` when it can hold a line break; `submodule.*.gitdir` outside
`.git/modules`; `http.sslVerify`, `core.protectNTFS`, `core.protectHFS` and
`credential.protectProtocol` when they are off; `format.outputDirectory`, `lfs.storage`,
`gc.repackFilterTo`, `extensions.refStorage`, `commit.template` and
`format.signatureFile` outside the project. An alias always
counts: `-c core.fsmonitor=./x status` needs no "!" to run a program.

**Remotes on this computer.** A push to a folder on this computer runs the hooks of the
repository in it, and a fetch from one brings its content into the project, also from a
folder the sandbox may not read. So a remote's address, `branch.*.remote`,
`branch.*.pushRemote` or `remote.pushDefault` that names a folder is put back, unless it
was there when the sandbox opened; to add one, run `git remote add` yourself with the
sandbox stopped. Remotes on other machines are the agent's to set. The files
`.git/remotes/*` and `.git/branches/*`, with which old versions of git named remotes and
which git still reads, are put back as they were
(`internal/app/sandbox_git_guard_remotes.go`).

Everyday git leaves the guard silent: commits, merges, rebases, stashes, remotes,
worktrees, submodules, sparse checkouts and `git gc`
(`TestGuardLeavesOrdinaryGitWorkAlone`). `core.worktree` in a submodule's config is
accepted where it names a folder of the project outside `.git`, as `git submodule add`
writes it, and `extensions.worktreeConfig` is no exec key: every `config.worktree` file
is watched whether it is live or not. The files that tie a linked worktree to its
repository (`commondir`, `gitdir`) are judged by what they say, since `git worktree add`,
`move`, `repair` and `remove` write them: a `commondir` has to be `../..`, and a `gitdir`
must not name a folder of yours that does not point back. One that is empty or gone is
left alone for 30 seconds, because git writes these files in several steps and on a slow
drive (a Windows drive under WSL) a check comes in between
(`TestGuardWaitsUntilGitHasWrittenAWorktree`).

**Quarantine.** A change not covered by a grant is undone, never deleted. What was
moved lives in `<state dir>/sandbox/git-quarantine/<project hash>/<unix time>/` (0700,
created with `os.Mkdir` after an `Lstat` of every parent - never inside `.git`, which
the sandbox writes). Everything the guard moves or writes in a repository goes through
folders it holds open, reached without following any link, so a folder swapped for a
link while it works cannot send it outside (`sandbox_git_guard_fs.go`); git edits a
copy of a config, never the file in place, and what your own git writes to it at that
moment is kept (`TestGuardKeepsWhatIsWrittenWhileItRepairsAConfig`). New or changed hooks are moved there and the original hook
is put back (a removed one is recreated); exec keys are restored at the file they came
from (`git config --file` with the hardened git; multi-valued keys are unset and
re-added in order; every other key is left alone; a key that only lost its value is
accepted); a config file that became a symlink is moved aside and rewritten from the
snapshot, never edited through the link; a `.git` file whose `gitdir:` line changed is
restored and the directory it pointed to is moved if it is inside the project; a
replaced `.git` directory is moved whole and the notice says where the original went
(found by device and inode near the project; it is **not** moved back); a repository
that appeared where there was none (or took over from an ancestor's) has its non-`.sample`
hooks and exec keys removed. A hook that is a symlink into the worktree is a project
file: a change to its target is reported, never quarantined; the same holds for every
script in a hooks directory that is itself a symlink into the project
(`hooks -> ../.githooks`). A `.git` file the sandbox created or changed is a redirect to
another git dir: it is moved aside (restored, for a worktree's own), and the directory it
pointed to is moved too when the sandbox could write it; a git dir outside the project
that the sandbox could not write is adopted as the baseline. The check runs again once
after acting and the notice says if the change came back. Then the agent gets a session
notice and the user a notification (`Git guard`) naming what changed, where it went,
and how to keep it - grant `filesystem.write` on the hooks dir, or make the change on
the host or with `host_operation`. Notices carry names, paths and short hashes only,
control characters stripped and lines truncated. The guard never fails the tool call.
Proven by `TestGuard*` in `internal/app/sandbox_git_guard_test.go` (planted, changed
and removed hooks, exec keys added/changed/multi-valued with other keys untouched,
an included project file, a config symlink, a replaced and a redirected git dir, a
repository appearing, grants, the ticker, stop, `-race`).

**The guard also reverts your own edits.** It cannot tell the sandbox's write from
yours: a hook or an exec-capable config key you add on the host *while the sandbox is
open* is moved or reset the same way (and kept in the quarantine). Make such edits with
the sandbox stopped, or grant `filesystem.write` on the hooks dir (hooks) or on
`<common>/config` (config keys). The stat baseline follows only the guard's own edits,
so a write that lands while it acts is seen at the next check; a check waits (at most a
few seconds) for one in progress before a host git call runs, and the call is refused
if that is not enough.

**Nothing git would run stays where the guard cannot check it.** A link the sandbox
makes where git looks for a folder or file of its own (under `.git/modules`,
`.git/worktrees`, `.git/info`, or a `commondir` in a main repository) is moved aside,
the link only. So is one anywhere else among git's own files: git writes through a link
in the place of `.git/COMMIT_EDITMSG`, `.git/index` or a file under `.git/logs`, and
`git am --abort` empties the folder that a link in the place of `.git/rebase-apply`
names. Links that were there when the sandbox opened are yours, and those that git or
Emacs makes for itself are left alone. A pipe there, on which git would wait for ever, is
moved aside too (`internal/app/sandbox_git_guard_links.go`). Where
going through these folders takes long (thousands of branches, a slow drive), a command
does not wait for it and the check within the next seconds does it. A permission the
sandbox took away (a hooks folder that cannot be listed or written, an unreadable
config) is given back. A config that is a pipe or a
device, or larger than 64 MiB, is moved aside and the file from before is put back. A
config lock left in place does not keep a planted key: the guard repairs without it.

**A submodule's work folder.** The folder `core.worktree` of a submodule names is
watched too: a link the sandbox puts in its place is moved aside (the link only), so
the user's `git checkout .` in the submodule cannot write outside the project. A link
the user had there at open is theirs and left alone.

**The staging area (index).** Git checks a path when it takes it into the index and
not again, so an index with `../x` or `.git/hooks/y` in it makes your `git restore .`
write there. The guard looks at every index of the repository that changed (its own,
those of linked worktrees, submodules and their worktrees, and the shared files of a
split one). It copies the index into yazi's state folder, lists it in an empty
repository of its own there, and has git itself judge the paths that look odd, with
git's protections for Mac and Windows disks on. A path git refuses is taken out;
everything else you had staged stays, and the old index is kept in the quarantine.
Ordinary names such as `testdata/x.git/HEAD`, `a\b` or `.gitignore` are not touched. An
index git cannot read is a doubt until it can (`sandbox_git_guard_index.go`).

**A rebase in progress.** The `exec` lines of a rebase's todo list run on your computer
when the rebase goes on. A line that a command in the sandbox put there is taken out,
and the list as it was is kept in the quarantine. While that command still runs nothing
is touched, so an agent's own `git rebase -x` works. Lines that were there when the
sandbox opened stay, and so do those that came while nothing ran in the sandbox: your
own `git rebase -x "make test" main` in a terminal is left alone, and a notice names what
it will run (`sandbox_git_guard_rebase.go`).

**Other operations in progress.** A few more files with which git goes on name a program
or a path, and git uses them as it finds them. One that says what git would not have
written is moved aside (`sandbox_git_guard_progress.go`):

- a merge strategy with a path in it (`rebase-merge/strategy`, `sequencer/opts`), which
  git runs as a program of the project,
- `--build-fake-ancestor` in `rebase-apply/apply-opt`, with which `git am --continue`
  writes a file anywhere,
- a file outside the project, or one that is a link, in `MERGE_RR`. The next `git commit`
  copies every file listed there into `.git/rr-cache`, where the sandbox could read it.

**What the guard cannot read, it does not accept.** A config file that git cannot
parse, an include that loops or goes more than ten deep, a `HEAD` written over so that
git no longer opens the repository, or something planted that the guard could not move
or reset leaves what the guard knew as it was. Until it is resolved:

- you are told once in the chat which file it is,
- yazi runs no git of its own in the repository and no `host_operation` command for
  the session, and says why when one is asked for,
- every check reads everything again, and hooks and the readable files are still put
  back.

When the file can be read again it is compared with what was there before. For
example, if you save `.git/config` with a typo while a sandbox is open, you get a
"Git guard" notification naming the file; fix the typo and yazi carries on, and a
command the sandbox added in the meantime is removed. A sandbox that is rebuilt or
restarted while something is unresolved keeps the old baseline, and yazi's git stays
refused after the sandbox is gone until the file is fine; a restarted daemon forgets
this and starts from what it finds. To go on without fixing it, switch the sandbox off
for the chat (the Sandbox menu, or `/sandbox off`).

Git refusing a repository for reasons of its own - another owner (`safe.directory`),
a newer repository format, a broken line in your `~/.gitconfig` - is not such a case:
the guard reads the files itself, and tools run. Without a git it can run (none, or
older than 2.15) the guard watches hooks only.

If the guard cannot read the repository when the sandbox opens, it has nothing to
compare with: it removes nothing, and no tool of the session runs until a reading
succeeds, which is tried again at every call. The refusal names the file. A Stop
while the sandbox is opening does not cut that first reading short
(`sandbox_git_guard_read.go`, `TestGuard*` in
`sandbox_git_guard_unreadable_test.go`).

**Global hooks are offered only when safe.** The user's global `core.hooksPath` directory
is not given to the sandbox when the sandbox could also write it (inside the project or a
read-write mount; `sandbox.GlobalHooksProblem`) or on a no-file sandbox; the user gets a
"Git hooks" notification with the reason and the log has it.

**Host git is hardened.** Every yazi host git call that touches a project - the guard,
discovery, `git config --file`, and `GitDirty` in `internal/tool/bash/gitguard.go` -
(and the completion gate's workspace snapshot, `internal/completiongate`, with
`--no-textconv --no-ext-diff`) uses `bash.HardenedGit`: the absolute git path resolved once; the daemon's environment
minus `GIT_DIR`, `GIT_WORK_TREE`, `GIT_CONFIG_PARAMETERS`/`COUNT`/`KEY_*`/`VALUE_*`,
`GIT_EXTERNAL_DIFF`, `GIT_EDITOR`, `GIT_SSH*`, `GIT_ASKPASS`, `PAGER`, `EDITOR` (the
`GIT_CONFIG_GLOBAL`/`SYSTEM`/`NOSYSTEM` file selectors stay); `GIT_TERMINAL_PROMPT=0
GIT_OPTIONAL_LOCKS=0`; and `-c core.fsmonitor=false -c core.hooksPath=/dev/null
--no-optional-locks`, so `git status` cannot run a `core.fsmonitor` the sandbox wrote
(`TestGitDirtyNeverRunsTheRepositoryFsmonitor`). `status` and `diff` get
`--ignore-submodules=dirty`, so git does not start itself inside a submodule or nested
repository under that repository's config (`TestHostGitStatusStaysOutOfNestedRepositories`).
The same command (`internal/hostgit`) is used for `ls-files`, `check-ignore` and remote
discovery. The guard runs first (stat-only) before each such call.

**Limitations.**

- On runc a hook that points at a host-only path (a Nix store script, `/usr/local`
  tool) fails at run time; the mount does not carry closures.
- Nested repositories inside the project are not protected, except submodule git dirs
  under `<common>/modules` - also not one the project records as a gitlink (`git add
  vendor`), although your own `git status` then runs git inside it, under its config.
  A user who `cd`s into a repository the agent created and runs git is in the position
  of cloning an untrusted repo. Submodule *worktree* `.git` entries are not
  fingerprinted yet.
- The guard is detective for config: between a write and the next check (at most
  about 2 s, or the next host git call; 10 s for a process that detached itself from its
  command, once no other has run for a minute) the host could run git on a changed config.
  A process the agent leaves running on Seatbelt can outlive the sandbox's stop and
  write after the last check; the sandbox is stopped before that last check.
- Files that host tools run from the *worktree* are ordinary project files and
  not guarded: husky (`.husky/`), lefthook, `.pre-commit-config.yaml` (`repo:
  local`, `entry:`), simple-git-hooks in `package.json`, `.githooks/` reached by a
  repo-level `core.hooksPath` pointing into the project (the read-only mount of
  `.git/hooks` then protects nothing - the real hooks are project files),
  Makefile and `package.json` scripts, `.envrc`, `.vscode/tasks.json` and settings,
  `.devcontainer/`, `.mise.toml` and `.gitmodules`. Review agent-edited project files
  before running them on the host.
- Follow-ups, not built: persisting the last known-good fingerprint per project in the
  state dir so the *next* open compares against it (catches a write after the last
  check, or by a crashed session); fsnotify instead of the 2 s ticker; notify when an
  effective repo-level `core.hooksPath` resolves inside the project; a "changed since
  session start" advisory for auto-executed project files; a strict mode with a
  read-only `.git/config`.

## The shared sandbox test suite

`internal/sandbox/contracttest` is one set of cases that runs against every
sandbox backend: the native macOS sandbox (`TestSandboxContractSeatbelt`), the
Linux container backend (`TestSandboxContractRunc`, run on the Linux machine
itself) and a Linux endpoint (`TestSandboxContractEndpoint`, run only when
`YAZI_SANDBOX_TEST_ENDPOINT` names an SSH destination). A case drives a sandbox
only through the public `Backend`/`Instance` interfaces and the permission
store, so it never names a backend; a new backend joins by adding a factory.
`TestCasesDoNotNameABackend` holds that line.

Run all of it with `scripts/sandbox-suite.sh` (`--mac`, `--linux`), or one
backend directly:

```sh
go test -run TestSandboxContractSeatbelt ./internal/sandbox
YAZI_SANDBOX_TEST_ENDPOINT=user@example-host go test -timeout 15m -run TestSandboxContractEndpoint ./internal/sandbox
```

`scripts/check.sh` runs the first two. The endpoint run takes four to five
minutes over ssh, so it is started by hand, with `-timeout 15m`, when
`internal/endpointagent` or the endpoint path of the sandbox changes.

The runner prints one line per backend - `PASS|FAIL|NOT RUN  <backend>  <n>
cases, <m> skipped  <seconds>s` - and the reason of every skip. A skipped case
always names its reason; a run that cannot happen says NOT RUN, never PASS.
The targets are 60 s and 500 MB of temporary disk on the Mac, and 180 s with a
warm image and 1 GB of temporary disk on Linux (not counting the sandbox image);
nothing the run creates may be left behind.

### Adding a case

Add a `<area>/<case>` function to one `cases_<area>.go` file and register it in
its `init`. Use the `Env` helpers - `Start`, `Exec`/`Shell`, `Grant`, `Apply`,
`Host` - and nothing backend-specific; `TestCaseNames` checks the area list and
`TestCasesDoNotNameABackend` checks the rest. A refused case must prove the
action did not happen (the file unchanged, the server saw no connection), not
only that an error came back.

### Listing a difference

When a backend really behaves differently, add a
`Difference{Case, Backend, Instead, Why}` to `Differences` in
`internal/sandbox/contracttest` and branch in the case on `e.Differed()`,
checking what happens instead. An unlisted difference fails the suite (the
strict expectation fails) and a listed one that no longer happens fails it too
(the alternative check fails, or `Run` reports that the case never asked). A
difference about a permission must agree with `sandbox.PermissionEnforcement`;
`TestDifferences` checks that. The table below is generated from the code:

```sh
go test -run TestDifferencesDocumented ./internal/sandbox/contracttest -update
```

<!-- sandbox-differences:start -->
Intended differences:

| Case | Backend | What happens instead | Why |
| --- | --- | --- | --- |
| `devices/granted` | seatbelt | the grant opens no device file: it names one unix socket there | the macOS sandbox enforces a device grant as a connect rule for a container daemon's socket and has no rule for a device file |
| `grants/one-time` | seatbelt | activation is refused: the profile carries standing grants only | a Seatbelt worker's grants are compiled into its profile, which has no request-scoped enforcement for a one-time allow |
| `limits/resources` | seatbelt | the sandbox refuses to start with resource limits | a Seatbelt worker is a set of host processes with no cgroup, so there is nothing to apply a container limit to |
| `network/listen` | runc | the sandbox listens on any port; the grant changes nothing | PermissionEnforcement(runc, network.listen) is not enforced: nothing filters ports in the container's network namespace |
| `network/private` | runc | the connection is decided by the container's network mode; the grant changes nothing | PermissionEnforcement(runc, network.private) is not enforced: the container has unrestricted egress and no broker |
| `network/ssh` | runc | the connection is decided by the container's network mode; the grant changes nothing | PermissionEnforcement(runc, network.ssh) is not enforced: the container has unrestricted egress and no broker |
| `network/url` | runc | the connection is decided by the container's network mode; the grant changes nothing | PermissionEnforcement(runc, network.url) is not enforced: the container has unrestricted egress and no broker |
| `tools/curl-https` | runc | the request is allowed by the container's own public egress; no grant is involved | the runc backend has unrestricted egress and records network grants without enforcing them |

Known problems awaiting a decision (unintended differences: the suite checks them, but they are the user's decision):

| Case | Backend | What happens today | Decision needed |
| --- | --- | --- | --- |
| `process/background-after-close` | runc | a process detached by its shell survives Close and writes its marker | make container teardown kill every process in the container, or document the lifetime |
| `tools/curl-https` | seatbelt | for example.com the TLS handshake completes but certificate verification fails (github.com succeeds) | decide whether the Seatbelt sandbox must reproduce the macOS keychain trust, or document that HTTPS works only for chains in the file bundle |
<!-- sandbox-differences:end -->

## What the sandbox is, and what is outside it

The sandbox is the boundary. It confines the tools that run *inside* it - the
sandboxed `bash`, `read`, `edit`, `index` and image helpers, the Python kernel,
and background processes. It does not confine an **unsandboxed** session, and it
does not confine the daemon-side host methods, which is a deliberate split rather
than an oversight:

- An unsandboxed session's `read`, `edit` and `index` are the ordinary file tools
  with no path confinement (`file.Read`, `file.Edit` and `file.Index` are built
  with `AllowOutsideCwd: true`), so the agent reads and writes any absolute path
  the daemon user can. The working-directory check on
  `session.create` (`internal/secretpaths`) stops a session from being *rooted*
  in a credential store; it is not a read boundary, and a session started in
  `$HOME` reads `~/.ssh` through the file tools with no prompt.
- In an unsandboxed session, `host.path` answers "does this path exist on the
  host?" for any absolute path, from the daemon process, without asking for a
  permission. It is a probe, not a read: it returns existence and
  `file`/`directory`, never contents or size. A remote-endpoint session is
  answered "not on this host" instead, because the remote machine's own host
  must answer.
- The kernel's host methods (`harness.*`, `spec.*`, `host.*`, `image.*`) run in
  the daemon with the session's authority. In an unsandboxed session `image.attach`
  reads any absolute path the daemon user can and `host.path` probes any absolute
  path. In a sandboxed session both are held to the sandbox's file rule: the path
  must be inside the session's working directory or covered by a
  `filesystem.read` grant the sandbox allows, otherwise the call is refused and
  the agent is told to request `filesystem.read` (and `image.attach` is refused
  outright in no-file mode). The kernel's `file.edit` runs on the host too, so it is
  refused outright while the session's sandbox is in no-file or read-only mode
  and otherwise edits relative to the session's working directory - the one host
  file path that is confined.
- A skill runs with the same host authority as the agent that invoked it: its
  Python kernel is built with that session's host handler, working directory and
  sandbox state, so a skill's host calls are the session's own calls and a
  sandboxed session's skill stays inside its sandbox. Each session gets its own
  skill kernel (a daemon-wide one pinned the first session's handler and crossed
  the sandbox boundary for every later session), and it is closed when the
  session is torn down.

So: turn the sandbox on when the boundary matters, and read the permission prompt
as the answer for the sandboxed tools. The unsandboxed tools and the host methods
are the daemon's own authority.

## The retired container-api backend

`container-api` is not a selectable backend and there is no migration command:
the compatibility migration was removed before release. A stored
`sandbox_backend` value of `container-api` is normalized to `seatbelt` on macOS
or `runc` on Linux, and refused where no native backend exists. History and
session preferences already live in the Yazi database, so they need no
transcript rewriting; old container *project data* is not imported by anything,
and nothing deletes the source volumes.
