# The yazi-store

`yazi-store` is the service that owns your projects, specs, requirements, tasks
and evidence. It is a separate process with its own SQLite database, and the
daemon (`yazi-runtime`) talks to it over HTTP: a unix socket by default, HTTPS
with a bearer token when a team shares one store. The daemon keeps the
conversation side in `agent.db` - sessions, transcript entries, notifications,
the task execution journal - so a spec outlives the session that made it, and
two machines can read the same projects.

The store is an API only: it has no web page. You create and edit projects,
specs, requirements and tasks from the existing terminal and web clients.

```
terminal / web client
        |
        v
   yazi-runtime  --->  agent.db       (sessions, transcript, task journal)
        |
        v
   yazi-store   --->  store.db        (projects, specs, tasks, evidence, keys)
        ^
        |
 another machine's daemon (central mode, over HTTPS)
```

The domain types and the interface both sides implement are `internal/yazistore/api`;
the daemon's supervisor, routing and offline cache are
`internal/yazistore/runtime/manager.go`, and the store's only surface is the
JSON API in `internal/yazistore/server/routes.go` (there is no web page).
Deleting a session detaches and releases its spec work instead of deleting it
(`TestSessionDeleteDetachesAndReleases`), and two daemons see each other's
changes through the shared store (`TestTwoDaemonsSeeEachOthersChanges`).

## Local by default

There is nothing to configure. With no `store` block in `config.json`, the daemon
starts one local yazi-store next to itself, waits for it to answer, and uses it.
With autostart on (the default) the local store also keeps running when you
switch to a central store, because pushing a project exports from it and
switching back must be one action.

Everything lives under the daemon's state directory (`YAZI_STATE_DIR`,
`state_dir` in `config.json`, or the platform default):

| Thing | Path | Mode |
| --- | --- | --- |
| Store database | `<state-dir>/store.db` (plus `-wal` and `-shm`) | 0600 |
| Store socket | `<state-dir>/store.sock` | 0600, directory 0700 |
| Store lock | `<state-dir>/store.sock.lock` | 0600 |
| Store log | `<state-dir>/store.log` | 0600 |
| Central token | `<state-dir>/store-token` (or `store.token_file`) | 0600 |

One process owns a state directory, enforced with a file lock: a second
`yazi store serve` on the same directory prints `yazi-store: already running
(pid N)` and exits 0 instead of competing. If the running store was started by
an older binary, the daemon stops it and starts the current one - versions must
be equal, there is no "compatible enough" comparison.

The daemon serves chats while the store starts. A store that has not answered
within 10 seconds (a cold or busy disk) is tried again until it does; meanwhile
Projects and Specs say the store is not reachable instead of listing nothing.

Proof: `internal/config/store.go` (the defaults), `cmd/yazi-runtime/store_serve.go`
(socket and lock), `internal/yazistore/runtime/supervisor.go` (start, readiness,
restart, version check), `internal/yazistore/sqlite/open.go` (private files and
WAL). Tests: `TestOpenCreatesPrivateFiles`, `TestSecondServeExitsOnLock`,
`TestSupervisorStartsAndBecomesReady`,
`TestStartAgainReachesAStoreThatWasNotReadyAtStart`, `TestSupervisorDegradesAfterACrashLoop`,
`TestVersionMismatchReplacesOldStore`.

### The first start after the upgrade

The first start that opens an `agent.db` whose spec tables are still live
copies them into the local store, once. The copy runs after the daemon's own database migrations
and after the local store answers, even when `store.mode` is `central`: it is
the local specs that are moving. It is `internal/yazistore/runtime/migrate.go`,
and the daemon-side schema change is
`internal/store/migrations/037_store_split.sql`.

In order:

1. Every live spec is read with its history, snapshots, requirements, tasks,
   evidence, session attachments and seen marks.
2. The same data is written as JSON to
   `<state-dir>/agent.db.pre-store-specs.json` (0600, temp file, fsync,
   rename). This is the backup, and it is deliberately not a copy of
   `agent.db`: a real `agent.db` is measured in gigabytes, and a second copy
   can fill the disk. The backup is kept - a rerun never overwrites it.
3. Each project is imported into the store through the store's own HTTP API,
   with a stable push id per project. A crash halfway re-runs from the top:
   completed projects are no-ops, never duplicates.
4. The copy is verified against `agent.db`: per-table counts, each spec's
   highest revision, evidence, attachments, seen marks, and a hash of
   `(spec_id, revision, updated_at)`.
5. Only after that, `store_meta('spec_migration')` records the store id and the
   verified counts, and the old tables are renamed: `legacy_specs`,
   `legacy_spec_revisions`, `legacy_spec_requirements`, `legacy_spec_tasks`,
   `legacy_spec_evidence`, `legacy_session_specs`, `legacy_spec_seen`. The old
   evidence index and its triggers are dropped; the store builds its own.

The `legacy_*` tables stay in `agent.db` as the second copy, read-only, until a
later cleanup. The daemon reads them only for an explicit
`yazi store migrate --from-legacy`, which re-runs the copy against the running
local store and prints `nothing to migrate: <reason>` when the marker already
names that store or the tables are already legacy.

What can go wrong, and what you see:

| Failure | What happens |
| --- | --- |
| The backup cannot be written (disk full, permissions) | Nothing is imported and nothing is renamed. The daemon keeps running on the legacy tables, and `store.status` reports `degraded` with the reason. Free the disk and restart. |
| The copy does not verify | No marker is written and the live tables stay. The daemon stays on them and reports degraded; the next start repairs the copy. |
| A crash at any point | The next start re-runs and finishes; the import rows make completed work a no-op. |
| The marker names a different store (for example after replacing `store.db`) | The daemon does not migrate: it logs that the migration belongs to another store, and Projects starts empty. The marker is the record of which store the copy belongs to. |

A degraded store is reported through `store.status`: the fields are
`degraded` and `degraded_reason` in `internal/yazistore/runtime/status.go`.

Proof: `internal/yazistore/runtime/migrate.go`, `internal/store/legacy_specs.go`,
`internal/store/store_meta.go`. Tests: `TestMigrationCopiesARealAgentDBFixture`
(also checks the 0600 JSON backup and that no full `agent.db` copy exists),
`TestMigrationBackupFailureLeavesAgentDBUntouched`,
`TestMigrationVerifiesCountsAndHash`, `TestMigrationIsIdempotentAfterCrash`,
`TestMigrationMarkerPreventsARerun`, `TestMigrationMarkerOfAnotherStoreIsRefused`,
`TestMigrationLeavesTheJournalInAgentDB`, `TestMigrationLargeAgentDB`.

## Running one store for a team

One machine hosts the store; everybody else points their daemon at it. The
service is the same binary, in the foreground:

```sh
yazi store serve \
  --state-dir /var/lib/yazi-store \
  --tcp-addr 0.0.0.0:7443 \
  --tls-cert /etc/yazi-store/tls.crt \
  --tls-key  /etc/yazi-store/tls.key
```

- It always listens on the unix socket as well, so an administrator on that
  host can manage the database without a token.
- `--tcp-addr` adds a TCP listener. A non-loopback address **requires**
  `--tls-cert` and `--tls-key`: the bearer token must not travel in the clear.
  Plain HTTP is accepted only on loopback (tests and local development).
- `--db` and `--socket` override the paths under the state directory.

Proof: `cmd/yazi-runtime/store_serve.go` (both listeners, the TLS
requirement), `internal/yazistore/server/server.go`. Tests:
`TestServeTLSAndShutdown`, `TestTCPNeedsAuthentication`,
`TestRejectsPlainHTTPOffLoopback`, `TestBadTLSCertificateFailsTheCreate`.

A systemd unit (the store runs as its own user, with a private state
directory):

```ini
[Unit]
Description=yazi-store
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=yazi
Group=yazi
StateDirectory=yazi-store
StateDirectoryMode=0700
UMask=0077
ExecStart=/usr/local/bin/yazi store serve \
  --state-dir /var/lib/yazi-store \
  --tcp-addr 0.0.0.0:7443 \
  --tls-cert /etc/yazi-store/tls.crt \
  --tls-key /etc/yazi-store/tls.key
Restart=on-failure
RestartSec=2

[Install]
WantedBy=multi-user.target
```

### Keys

A key (a bearer token) belongs to one user (a principal) and has a scope:

```sh
# on the store host, as the store's user; --db is the server's store.db
yazi store token create --user alice --scope write --label alice-laptop \
  --db /var/lib/yazi-store/store.db
yazi store token list --db /var/lib/yazi-store/store.db
yazi store token revoke <token-id> --db /var/lib/yazi-store/store.db
```

`create` prints the token once (`yzs1_<id>_<secret>`) and a reminder on stderr;
only a SHA-256 hash is stored, so it can never be printed again. `list` prints
id, user, label, created, last used and revoked - never the token. `revoke` takes
effect on the next request. The token's `last_used` timestamp is updated at most
once a minute. A token cannot be created for the built-in local principal: the
store administrator is the local socket or this CLI, not a principal.

| Scope | What the key may do |
| --- | --- |
| `read` | Read what the user can read. It caps every right at read, even for an owner. |
| `write` | Whatever the user's membership allows: read, write, or owner. |

Proof: `cmd/yazi-runtime/store_token.go`, `internal/yazistore/server/auth.go`,
`internal/yazistore/api/project.go`. Tests: `TestRevokedTokenRefusedImmediately`,
`TestTokenLastUsedIsThrottled`, `TestTokenNeverAppearsInErrors`,
`TestRoleAndKeyScopeValid`, `TestReadKeyCannotWrite`.

### Visibility and members

Each project is `private` (the default) or `public`, and has members with a
role `read`, `write` or `owner`. The creator becomes the owner; an owner can
change visibility and members.

- A **private** project is readable only by its members (and the administrator).
  A caller who cannot read it gets `not found` - the same answer as a project
  that does not exist - so its existence does not leak.
- A **public** project is readable by everyone who can reach the store,
  including a request with no token.
- The effective right is the weaker of the key's scope and the member's role: a
  read key is read-only even for an owner; a write key keeps the role. A public
  project grants read to a user with no role.
- A write without write right is `forbidden`. Managing visibility and members
  needs owner.
- The last owner of a project cannot be removed or demoted.

```sh
yazi store project visibility <project-id> public --db /var/lib/yazi-store/store.db
yazi store member add <project-id> alice --role write --db /var/lib/yazi-store/store.db
yazi store member list <project-id> --db /var/lib/yazi-store/store.db
yazi store member remove <project-id> alice --db /var/lib/yazi-store/store.db
```

The same operations are daemon methods (`project.visibility.set`,
`project.members.list`, `project.member.put`, `project.member.remove`), user-only
and declared in `internal/app/projects.go`; the store re-checks owner rights on
every call.

**What a read key or a read member can do:** read projects they may read - the
project list, specs, the board, revisions, diffs, evidence search, the change
feed - and nothing that writes: no new or edited specs, requirements or tasks,
no claims or completions, no approvals, no visibility or member changes. Both
are refused with `forbidden`, and neither can see a private project they are not
a member of.

Proof: `internal/yazistore/api/project.go` (`EffectiveRight`), the store's
`internal/yazistore/sqlite/projects.go`, `internal/app/projects.go`. Tests:
`TestProjectAccessContract`, `TestProjectVisibilityAndMembers`,
`TestEffectiveRight`, `TestPrivateProjectIsNotFoundForAStranger`,
`TestPublicProjectIsReadableWithoutAPrincipal`,
`TestUnauthenticatedSeesOnlyPublicProjects`, `TestLastOwnerCannotBeRemoved`,
`TestDemotingTheLastOwnerIsRefused`, `TestAdminIsAConnectionProperty`,
`TestAdminIsTheUnixSocketNotAPrincipal`.

### Backing up the central store

`store.db` is an ordinary SQLite database in WAL mode
(`internal/yazistore/sqlite/open.go`), so copying the file while the service
runs can miss recent commits. Use SQLite's own online backup (or `VACUUM INTO`) while it runs:

```sh
sqlite3 /var/lib/yazi-store/store.db \
  ".backup '/var/backups/yazi-store-$(date +%F).db'"
```

Without the `sqlite3` tool, stop the service cleanly and copy `store.db`
together with its `-wal` and `-shm` files. The backup holds everything the store
knows - projects, specs, history, memberships and hashed tokens - so treat it as
a secret. To restore: stop the service, put the file back, keep the directory
0700, start it again.

## Connecting a daemon

The approved design puts these settings under **Settings > Projects** in both
clients (the mockup `.yazi/curios/yazi-store/index.html`):

- **Store: Local / Central** - local shows the local service path and whether it
  is running; central asks for the URL and a key.
- **URL** and **Key** (read-write or read), **Replace**, **Signed in as
  <name>** and **Test connection**. The key is written to the token file, never
  to `config.json`.

The same settings in `config.json`:

```json
{
  "store": {
    "mode": "central",
    "url": "https://store.acme.dev:7443",
    "token_file": "/run/secrets/yazi-store-token"
  }
}
```

Every key is optional; the defaults are local mode with everything under the
state directory:

| Key | Meaning |
| --- | --- |
| `mode` | `local` (default) or `central`: where new projects and specs go. Both stores stay reachable. |
| `url` | The central store's base URL. HTTPS unless the host is loopback. |
| `token` | The token inline. Accepted but discouraged: `config.json` is not a secret store, and the value is redacted wherever it is printed. Prefer `token_file` or the environment. |
| `token_file` | The file holding the token. Default `<state-dir>/store-token`. |
| `socket_path` | The local store's socket. Default `<state-dir>/store.sock`. |
| `db_path` | The local store's database. Default `<state-dir>/store.db`. |
| `autostart` | Start the local store with the daemon. Default true. |

`YAZI_STORE_URL` and `YAZI_STORE_TOKEN` override the URL and token from the
environment; the token is never logged or put in an error.

`mode` is a default, not an exclusive switch: a project pushed to the central
store keeps being served from there, and switching back to local only changes
where new work goes.

The central token must be a private file (0600 or stricter): the daemon refuses
a token file other users can read.

Proof: `internal/config/store.go` (`Validate`), `internal/config/config.go`
(the `YAZI_STORE_*` environment overrides), `internal/app/store_manage.go`
(`store.status`, `store.test`, `store.configure`),
`internal/yazistore/runtime/manager.go` (`LoadStoreToken`). Tests:
`TestStoreConfigDefaults`, `TestStoreConfigEnvironment`,
`TestStoreConfigRoundTrip`, `TestStoreConfigValidate`,
`TestStoreConfigRedactsTheToken`,
`TestStoreConfigureWritesTheTokenFileAndNeverLeaksTheToken`,
`TestSwitchLocalCentralAndBack`.

### With home-manager

The module exposes exactly three store options - `settings.store.mode`,
`settings.store.url` and `settings.store.token_file` - and writes them into
`config.json` as the `store` block (`nix/home-manager.nix`). With sops-nix the
secret is decrypted to a runtime path outside the Nix store:

```nix
sops.secrets."yazi-store" = { };

programs.yazi-agent.settings.store = {
  mode = "central";
  url = "https://store.acme.dev";
  token_file = config.sops.secrets."yazi-store".path;
};
```

Never put the token in a Nix option value: the Nix store is world-readable.
There is deliberately no inline-token option in the module.

Proof: `nix/home-manager.nix`, `internal/surfaces/config_keys.go`,
`internal/surfaces/testdata/hm-contract`. Tests: `TestEveryConfigKeyIsClassified`,
`TestHMContractGoldenLoadsThroughTheDaemon`,
`TestHMContractCoversEveryTypedKey`.

## Offline behaviour

When the configured store cannot be reached:

- **Reads** come from the last cached copy. `store.status` carries its age, and
  the daemon formats the banner `Offline - showing the copy from <age>`
  (`Status.Banner`). The cache holds successful read responses (64 MiB, least
  recently used first out), scoped to the store and the principal.
- **Writes** fail with a clear `store_offline` error. Nothing is silently
  accepted, and pending edits are not queued - the only queued operations are
  the detach and task release of a session being deleted.
- **Reconnect** resumes the change feed from the saved cursor, drops that
  store's cache so stale reads are refetched, and replays the outbox. No user
  action is needed.

The status snapshot (`store.status`) carries `connected`, `offline_since`,
`last_sync_at` and `cache_as_of`, which is what the banner is built from
(`internal/yazistore/runtime/status.go`).

Proof: `internal/yazistore/runtime/cache.go`, `internal/yazistore/client/cache.go`,
`internal/yazistore/runtime/feed.go`, `internal/yazistore/runtime/outbox.go`.
Tests: `TestOfflineReadsComeFromTheCache`,
`TestOfflineWritesFailAndAreNotQueued`, `TestReconnectResumesTheFeed`,
`TestCacheIsDroppedWhenTheStoreChanges`, `TestStaleAgeIsReported`,
`TestReconnectDropsTheStoreCache`, `TestCacheIsScopedToThePrincipal`,
`TestStatusOfflineBanner`.

## How projects match across machines

A project is identified by its git remote **and the folder inside that
repository**, not by a checkout path. Two checkouts of the same repository
folder - on your laptop, on an endpoint, on another daemon - are one project
with one folder mapping each, because their remotes and subfolders agree.
Matching is case-insensitive for the remote; the subfolder is compared as
written. A folder is mapped the first time it is used: the New project form
detects its repository and links the folder to the existing project (or
creates one), and every later resolve of that folder finds the mapping.

The subfolder is the folder's path inside the repository
(`git rev-parse --show-prefix`): `/`-separated, no trailing slash, and empty at
the repository root. So a monorepo is several projects, not one:

| Folder | Remote | Subfolder | Project |
| --- | --- | --- | --- |
| `~/mono` | `github.com/acme/mono` | (root) | `mono` |
| `~/mono/web` | `github.com/acme/mono` | `web` | `mono · web` |
| `~/mono/api` | `github.com/acme/mono` | `api` | `mono · api` |
| `/srv/mono/web` on an endpoint | `github.com/acme/mono` | `web` | the same `mono · web` |

The New project form shows the detected pair read-only, as
`github.com/acme/mono · web`, so you can see which project a folder will
join before creating it. A repository root is `github.com/acme/mono` alone.
The migration from agent.db splits old projects the same way: each old
`(endpoint, path)` becomes its own project, except two folders that resolve to
the same remote and subfolder (one repository folder seen from two endpoints),
which stay one project.

The canonical form is `host[:port]/path`: no scheme, no user, no default port,
no `.git`. For example:

| Remote you have | Canonical |
| --- | --- |
| `git@github.com:acme/web-dashboard.git` | `github.com/acme/web-dashboard` |
| `ssh://git@github.com/acme/web-dashboard.git` | `github.com/acme/web-dashboard` |
| `ssh://git@github.com:22/acme/web-dashboard` | `github.com/acme/web-dashboard` |
| `https://github.com/acme/web-dashboard.git` | `github.com/acme/web-dashboard` |
| `https://user@github.com/acme/web-dashboard/` | `github.com/acme/web-dashboard` |
| `http://GitHub.com/acme/web-dashboard` | `github.com/acme/web-dashboard` |
| `git://github.com/acme/web-dashboard.git` | `github.com/acme/web-dashboard` |
| `ssh://git@gitlab.example.com:2222/team/repo.git` | `gitlab.example.com:2222/team/repo` |
| `https://gitlab.example.com:8443/team/repo.git` | `gitlab.example.com:8443/team/repo` |

A local path (`/Users/k/repo`, `./repo`, `~/repo`, `file:///...`, `C:\repo`) is
never a project identity, and neither is an unsupported scheme (`ftp://...`):
they name one machine's checkout. `git remote` is read from the folder, with
`origin` preferred and the first remote in sorted order otherwise.

**A folder without a remote** is linked by a name you pick. The New project
form asks for a name, and the folder is remembered for that project on that
daemon. Since a name is not unique across projects, resolving by name alone is
refused when several projects share it; the folder mapping or the project id
then picks one.

Proof: `internal/yazistore/gitremote/normalize.go`,
`internal/yazistore/gitremote/discover.go`,
`internal/yazistore/sqlite/projects.go` (`ResolveProject`),
`internal/yazistore/runtime/migrate.go`. Tests:
`TestNormalizeGitRemote`, `TestNormalizeGitRemoteEdgeCases`,
`TestNormalizeGitRemoteRejectsNonRemotes`, `TestNormalizeIsIdempotent`,
`TestSameGitRemote`, `TestDiscoverPrefersOrigin`,
`TestDiscoverFallsBackToFirstSortedRemote`,
`TestDiscoverReturnsTheRepoRelativeSubdir`,
`TestProjectIdentityIsRemoteAndSubdir`, `TestProjectCRUDAndResolution`,
`TestProjectNamesAreNotUnique`, `TestMigrationKeepsMonorepoSubfoldersApart`,
`TestMigrationMergesOneRepoFolderOnTwoEndpoints`.

## Pushing a local project

Pushing copies one local project - with its specs, revisions, history, tasks
and evidence - to the central store. It is explicit (a menu item or a command),
idempotent (pushing unchanged content again creates nothing), and it never
deletes or changes the local project.

```sh
yazi store push --project <project-id>
```

The approved mockup puts it in the project row menu as **Push to central
store**, with a confirmation and a result ("Pushed ... history kept"). The
daemon method is `project.push`.

What it does: export from the local store, find the project with the same git
remote and subfolder (or the same folder mapping, when there is no remote) in
the central store or create it, import under a push id derived from the
content, then record the link so the merged project list shows one project,
not two. A name is never an identity: the push links by remote and subfolder,
not by name.

Conflicts are reported and skipped, never overwritten: a spec id that already
exists in another project, a same-revision content mismatch, or a newer central
revision. With no central store configured, or one that cannot be reached, the
push fails with an offline error and writes nothing.

Proof: `internal/yazistore/runtime/push.go`,
`cmd/yazi-runtime/store_command.go`. Tests: `TestPushIsIdempotent`,
`TestPushKeepsHistory`, `TestPushConflictDoesNotOverwrite`,
`TestPushToExistingRemoteProjectLinks`.

## Editing items in the clients

The clients edit through the daemon, never the store directly, and every write
carries the revision the screen was showing. If something changed in between,
the daemon refuses the write with a conflict that names what changed; the
mockup words it "Changed by ...: reload to see it" with a Reload button, and
nothing is overwritten.

The approved mockup shows the screens:

- **Projects home**: project rows with their store (`Local` or
  `Central · store.acme.dev`), a New project form (name, folder, detected git
  remote and subfolder, shown read-only), and a row menu with Rename, Project
  settings, Archive and Push to central store.
- **Specs tab**: the spec list and detail, New spec (title, objective), adding
  and editing requirements.
- **Board tab**: New task and task edit (title, description, spec, dependencies,
  affected files, assignee), Move..., and the revision-conflict banner.
- **Project settings**: visibility (Private default / Public), members with
  roles, and Add member - shown to owners; everyone else sees their own role
  read-only.
- **Offline**: the banner ("Offline · showing the copy from 4m ago"), with
  edits disabled.
- **Terminal**: the same screens at 80 and 40 columns, including the store
  marker in the Projects header and the "edits are off while offline" footer.

The daemon methods behind them are `spec.user` (`internal/app/spec_user.go`),
`spec.review.apply` (`internal/app/spec_review.go`) and the project methods in
`internal/app/projects.go`. The terminal Projects UI is
`internal/tui2/app/commands_projects.go` and `internal/tui2/app/panels/projects.go`;
the web UI is `web/src/ui/projects/ProjectBoard.svelte` and
`web/src/lib/projects.svelte.ts`. Existing tests for the editing rules:
`TestUserUpdateSpecKeepsTheRules`, `TestUserPutRequirementKeepsItsStatus`,
`TestUserAssignTaskFencesTheGeneration`,
`TestRevisionConflictIsShownNotOverwritten`, `TestProjectCreateRenameArchive`,
`web/tests/specs_store.test.ts`, `web/tests/projects_store.test.ts`,
`web/tests/ui_spec_pane.test.ts`. The page itself is covered by
[Projects](projects.md) and the spec workflow by
[Spec-driven development](spec-driven-development.md).

## Privacy

- **No polling beyond the change feed.** A connected daemon keeps exactly one
  background request open per store: the change feed's long poll
  (`GET /v1/changes`, held up to 20 s, then reissued). Changes reach open
  clients as events; the daemon does not ask the store for anything else on a
  timer.
- **Keys stay with their host.** The token is sent only to the host in
  `store.url`. The HTTP client refuses redirects and disables the environment
  proxy, so a 3xx or a proxy can never carry the `Authorization` header to
  another host. The token is never in a URL, a log line, an event, a notice or
  an error message; the server's access log records only method, path, status,
  principal, request id and duration.
- **What a stranger can learn.** Without read access to a project they see
  nothing of it: private projects are filtered out of lists, boards, searches,
  revisions and the change feed, and a direct id answers `not found`. The one
  accepted disclosure is the git remote: if they already know a repository URL
  that is linked in the store, creating or resolving a project for it answers
  "this remote is already linked in the store" - nothing else, no name, id,
  owner or specs. Import conflicts against a spec they cannot read are
  reported as unreadable, with no spec id or revision. Public projects are
  readable by anyone who can reach the store, token or not.

Proof: `internal/yazistore/client/transport.go`,
`internal/yazistore/server/feed.go`, `internal/yazistore/runtime/feed.go`,
`internal/yazistore/sqlite/projects.go`. Tests: `TestFeedWaitIsALongPoll`,
`TestRedirectIsRefused`, `TestProxyIsNotUsed`, `TestTokenOnlyGoesToItsHost`,
`TestTokenNeverAppearsInLogsErrorsOrEvents`,
`TestAccessLogRecordsOnlyTheContractFields`, `TestRemoteConflictIsEverywhere`,
`TestCreateProjectRemoteConflictMessage`,
`TestResolveProjectDoesNotRevealAnUnreadableProject`,
`TestPrivateProjectIsNotFoundForAStranger`,
`TestChangeFeedSkipsUnreadableProjects`, `TestFeedHeadSkipsUnreadableProjects`,
`TestSupersedeHidesAnUnreadableReplacement`,
`TestImportConflictAgainstAnUnreadableSpecIsStripped`.

## Limits

| Limit | Value |
| --- | --- |
| Request body | 8 MiB; 64 MiB for a project import |
| Spec, requirement or task title | 512 bytes |
| Objective, requirement or task description | 64 KiB |
| Acceptance criteria, dependencies, affected files, validation | 200 items of 4 KiB |
| Evidence summary / details | 8 KiB / 1 MiB |
| Review comment | 2 KiB |
| One page of specs / revisions / evidence / changes | 500 / 200 / 50 / 1000 |
| Repeated list values / offset | 32 / 100,000 |
| Long-poll wait | 20 s default, 30 s maximum |
| Concurrent requests per store | 64 (the rest queue) |
| Concurrent feed waiters | 16 (the rest get a retry-after) |

Over a limit is a `limit` error (HTTP 413); a timeout is `unavailable` (or
`offline` when the store was reachable before).

Proof: `internal/yazistore/server/limits.go`. Tests: `TestFieldLimitIsLimit`,
`TestBodySizeLimit`, `TestImportFieldLimits`,
`TestListParamsAndOffsetAreCapped`, `TestFeedLimits`,
`TestAnonymousFeedWaitIsCapped`, `TestFeedHasItsOwnSemaphore`,
`TestQueuedRequestUnderTheConcurrencyLimit`.

## Performance

The split adds a socket round trip to every store call, and S11 budgets that at
**+2 ms p50 and +10 ms p95** over the old in-process store for `spec.get`,
`projects.list` and `project.board` on 200 specs and 2,000 tasks.

Last measured on the development machine (200 samples per operation):
`spec.get` added 0.09 ms p50 / 0.13 ms p95, `projects.list` 0.15 ms / 0.16 ms
and `project.board` 0.95 ms / 0.98 ms - well inside the budget.

Re-measure on an idle machine:

```sh
YAZI_PERF_TEST=1 go test -run TestS11AddedLatency -v ./internal/yazistore/apitest
```

Without `YAZI_PERF_TEST=1` the test skips: under `-race` or a loaded host the
numbers are noise. `BenchmarkS11` in the same file reports the same operations
per backend with p50/p95 metrics. The measurement is
`TestS11AddedLatency` in `internal/yazistore/apitest/contract_test.go`.

## Where the code lives

- `internal/yazistore/api` - domain types, errors, the `SpecStore` interface.
- `internal/yazistore/sqlite` - the local store engine and its schema.
- `internal/yazistore/server` - the HTTP API (auth, routes, feed, limits).
- `internal/yazistore/client` - the HTTP client, token transport, cache, feed.
- `internal/yazistore/gitremote` - remote normalisation and discovery.
- `internal/yazistore/runtime` - supervisor, manager, migration, push, outbox.
- `internal/yazistore/apitest` - the shared contract suite and S11.
- `cmd/yazi-runtime` - `yazi store serve|token|project|member|push|migrate`.
- `internal/cli/store.go` - the command shapes, parser and help.
- `internal/config/store.go` - the `store` block of `config.json`.
- `internal/store/migrations/037_store_split.sql` - the `agent.db` side.
