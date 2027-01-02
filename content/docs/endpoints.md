# Endpoints: running a session on another machine

An **endpoint** is a machine a session can run on. There are two kinds:

- `local` - this computer. Every session starts here, and it always exists.
- a **named SSH endpoint** - another machine you reach over ssh. The models,
  credentials, conversation history and session database stay on this computer;
  only the tools (bash, file reads and edits, the Python kernel) run over there.

That split is the point: the control plane never leaves your machine, so an
endpoint that is unreachable costs you the tools, not the conversation.

```sh
# add a machine
yazi endpoint add tulip rocky@tulip --remote-cwd /home/rocky/project

# see what is registered, and which one new sessions use
yazi endpoint list

# check that it works before you rely on it
yazi endpoint test tulip

# make it the default for new sessions
yazi endpoint set-default tulip
```

Endpoints live in `~/.config/yazi/endpoints.json`. You can read it, and the
daemon validates it every time it loads it: an unknown field, a bad version, or
a value that would be read as an ssh option is refused with a message rather
than half-applied.

## Workspaces

A **workspace** is a directory on an endpoint. It is not a new concept you have
to maintain: the daemon merges two sources and de-duplicates them by path.

- **registry** - the endpoint's configured working directory (`--remote-cwd`,
  stored as `remote_cwd`). The local endpoint has none: this machine is not a
  directory.
- **session** - the distinct directories the endpoint's sessions work in. For a
  session on an SSH endpoint that is its directory *on that machine*; for a local
  session it is the session's own working directory.

So adding an endpoint with `--remote-cwd /srv/api` gives you `/srv/api` under
that endpoint before anything runs there, and starting a session in
`/srv/other` on the same endpoint adds a second workspace.

Version 1 never scans a remote filesystem. A listing shows what the daemon
already knows, which is why it is instant and why it works for an endpoint that
is currently unreachable - the machine you are trying to diagnose is exactly the
one you cannot list.

One consequence worth knowing: a remote session's *local* working directory is
where you launched yazi, not where the work happens. Clients group and title a
remote session by its directory on the endpoint (`remote_cwd` in the roster),
never by the local path.

### The `endpoints.workspaces` answer

Clients read the tree from one daemon method:

```json
{
  "default": "local",
  "endpoints_error": "",
  "endpoints": [
    {
      "name": "local",
      "type": "local",
      "workspaces": [
        { "path": "/home/you/project", "source": "session", "sessions": 2, "running": 1,
          "last_active_at": "2026-11-09T21:14:03Z" }
      ]
    },
    {
      "name": "tulip",
      "type": "ssh",
      "target": "rocky@tulip",
      "workspaces": [
        { "path": "/srv/api", "source": "registry", "sessions": 1, "running": 1 }
      ],
      "status": {
        "endpoint": "tulip", "attempt": "9f3c...", "phase": "binary_upload",
        "message": "uploading the runtime", "done": 42188, "total": 120000,
        "started_at": "2026-11-09T21:14:01Z", "updated_at": "2026-11-09T21:14:04Z"
      }
    }
  ]
}
```

`local` is always present and always first; registered endpoints follow in name
order, **including ones with no sessions at all**. That is what makes the header's
"endpoints N total" a count of machines rather than a count of machines in use: a
registry with three endpoints and one busy session says four, not one.

`endpoints_error` is set when the registry could not be read. The tree is still
usable - local, plus whatever the sessions say - so a client shows the reason and
keeps working instead of painting an empty registry as a fact.

## Progress: what each phase means

Connecting to an endpoint is several steps, and each one is reported by name, so a
client can show where a slow connect is stuck instead of a spinner.

| Phase | What is happening | What a failure means |
| --- | --- | --- |
| `ssh_connect` | The first ssh to the endpoint: TCP, authentication, the multiplexing master. | The host is unreachable, or the key or port is wrong. |
| `host_key` | The host key check. | The key is not in `known_hosts` (a first connection), or it changed. |
| `platform_probe` | Asking the endpoint for its OS, architecture and home directory. | The endpoint cannot run a shell, or answers nonsense. |
| `binary_build` | Compiling the endpoint agent (or the runtime binary) for the endpoint's platform on this host, when no packaged one exists. | No packaged agent for that platform, no Go toolchain and no source checkout, or the cached agent cannot be built. |
| `binary_upload` | Copying that binary over, gzip-compressed for the agent. `done`/`total` are bytes. | The endpoint's state directory is not writable, or the link dropped. |
| `binary_verify` | Verifying the uploaded binary (the agent's sha in the handshake, or running the runtime once). | The upload was truncated, or the CPU cannot run it. |
| `runtime_upload` | Copying the Python runtime the kernel needs. `done`/`total` are bytes. | The state directory is not writable, or the disk is full. |
| `sandbox_image` | Preparing the sandbox image, seeding its Nix store into the project (once per project), and starting the container on the endpoint. Large steps report bytes: the image download and the store seed. | The image cannot be pulled or unpacked there. |
| `daemon_start` | Starting the endpoint daemon and waiting for it to answer. | The port is taken, or the daemon crashed (its log says why). |
| `handshake` | Authenticating to that daemon with the endpoint token. | The state directory was replaced, so the token does not match. |
| `ready` | The endpoint answers. It is the terminal phase of a plain connect attempt. | - |
| `done` | The terminal phase of a successful switch (a session moved to the endpoint and its runtime rebuilt there). Clients treat it like `ready` and drop the row after the status window. | - |
| `failed` | The attempt ended. `message` is the error. | Read the message. |
| `waiting_for_turn` | A live session switch was queued because a turn is running. | It starts when the turn ends, or is dropped if cancelled. |
| `stopping_processes` | The switch is stopping the session's background processes on request. | A process could not be stopped; the switch did not run. |
| `connect` | A live switch is connecting to the target endpoint (the connection phases above are folded into this step). | The target is unreachable or its agent could not start. |
| `sync` | A live switch is copying the project to the target and reporting the file count and milliseconds. | The copy failed; the session stays where it was. |
| `kernel` | A live switch is building the new tools and kernel and restoring kernel state. | The new runtime could not be built. |
| `done` | A live switch completed. | - |

Steps that do not apply are skipped, not reported empty: an endpoint with a
pre-installed binary never reports `binary_build`, and a session that does not use
the sandbox never reports `sandbox_image`. A live switch reports its own steps
(`waiting_for_turn`, `stopping_processes`, `connect`, `sync`, `kernel`, `done`)
with explicit `steps` entries (`name`, `files`, `ms`), so clients can paint the
steps card with per-phase times.

Byte progress (`binary_upload`, `runtime_upload`) is reported at most every 250 ms,
so a fast upload does not flood every connected client, and the last report of a
stream carries the full size so a bar lands on 100% instead of stopping wherever
the last interval fell.

One attempt belongs to one endpoint, not to a session, so every connected client
sees it. Progress reaches a client two ways:

- the daemon broadcasts **`endpoint.progress`** on every phase change, with one
  status object as its payload;
- a client that attached mid-connect asks **`endpoint.status`**
  (`{"endpoint": "tulip"}` to narrow it, `{}` for all of them) and gets the latest
  status per endpoint for any attempt in the last ten minutes.

The terminal UI receives the broadcast through its daemon connection
(`internal/connection` `deliverGlobalEvent`), like the web UI does through its
bridge. Until that forwarding existed the terminal dropped the broadcast and its
activity line only showed what its `endpoint.status` read returned when it
attached, so a connect started after that showed no live phase or byte progress. Pinned by
`TestGlobalBroadcastsReachTheSubscriber/endpoint.progress`
(`internal/connection/global_event_test.go`) and `TestIngestEndpointProgressEvent`
(`internal/tui2/host/endpoint_progress_ingest_test.go`).

### Cancelling an attempt

**`endpoint.cancel`** takes `{"endpoint": "...", "attempt": "..."}` and answers
`{"cancelled": true}` when it stopped the attempt. The attempt ends with phase
`failed` and the error `cancelled`, and the ssh or upload it was in the middle of
is cancelled with it.

The attempt id matters: a client that read a status ten seconds ago and cancels
with a stale id gets `{"cancelled": false}` rather than stopping the newer attempt
that has since replaced it. `false` is not an error - the attempt may have
finished, or been replaced.

Cancelling is a user action, so it is `user-only` on the plugin surface: a plugin
holding `sessions:write` cannot stop your connection attempt, and only an explicit
full-access (`unsafe`) grant reaches it. The two reads beside it -
`endpoints.workspaces` and `endpoint.status` - are client-shaped reads a plugin
may make under `unsafe`, gated by `sessions:read`.

## The endpoint agent: one connection per endpoint

Sessions on a remote endpoint run through **one persistent connection** to a
small `yazi-agent` process on that machine, shared by every session, subagent and
tool that uses the endpoint. The local daemon starts it on demand; you do not
install anything by hand.

- **One ssh exec on the warm path.** The daemon runs
  `ssh -T -o BatchMode=yes ... -- <target> '<connect command>'`. The remote
  command checks for `<state-dir>/agent/v2/bin/yazi-agent-<sha>`, execs it in
  `connect` mode, or prints `YAZI_AGENT_MISSING` so the daemon can install it. Every tool
  call after that is a frame on the open connection: no ssh process and no
  `python3` per call. `bash` output streams as it is produced, so the first
  byte reaches the tool before the command exits.
- **Install once, cached locally.** When the binary is missing (or is a
  different protocol version), the daemon probes `uname -s -m` and `$HOME` in one
  ssh call and takes the agent from the first place that has it:
  1. `<local-state>/agents/<os>-<arch>/<build-key>/yazi-agent`, the cache of
     earlier connects (the key is this yazi's VCS revision, modified flag, Go
     version and agent sources, so a cache hit builds nothing);
  2. the packaged agent next to the runtime:
     `lib/yazi/agents/<os>-<arch>/yazi-agent` under the binary's own directory
     (the macOS app bundle and a versioned release install) or
     `../lib/yazi/agents/<os>-<arch>/yazi-agent` (a Unix prefix); the Nix
     package and `scripts/desktop/build.sh` ship all four Unix platforms
     there, `agents/<os>-<arch>/yazi-agent` works beside the binary, and a flat
     `yazi-agent` from `go install` covers this machine's own platform;
  3. only then a cross-build from a source checkout - the development
     fallback, and the one case that needs a Go toolchain.
  The chosen binary is uploaded gzip-compressed in one ssh call: the archive
  goes to a temporary file, is fsynced, `chmod 700`, and renamed into place.
  The same upload first removes programs that no process runs and that are more
  than ten minutes old. A packager that keeps the agents elsewhere sets
  `YAZI_AGENT_DIR` to their root.
- **The agent owns processes and kernels.** A command keeps running across a
  dropped tunnel; the daemon reconnects with backoff (0.2, 0.5, 1, 2, then 5 s)
  and re-attaches to open process streams with `proc.attach` from their last
  byte offset. Other in-flight calls fail with "connection to `<endpoint>` was
  lost" rather than retrying a write or an edit that may already have run.
- **The Python runtime is checked by hash.** `rt.ensure` asks the agent whether
  the runtime for the current hash is unpacked; present is one round trip, and
  only when absent does the compressed archive cross the wire.
- **Warm and idle.** A connection stays up while it is used and closes after 15
  minutes idle. The daemon pre-warms the registry's default remote endpoint when
  it starts. `endpoint.warm` (`{"endpoint": "tulip"}` or
  `{"endpoint": "tulip", "kernel": true}`) opens or reuses the connection
  explicitly; with `kernel: true` it also ensures the Python runtime and a
  ready pooled kernel on the endpoint. Endpoint values are still validated as
  before, and the agent token never leaves the endpoint.

### Several yazi versions on one machine

Two computers often use the same machine with different yazi versions: one is
updated and the other is not yet. They do not disturb each other. Each version
of the agent runs beside the others, in a folder of its own, and none ever stops
another.

```
<state-dir>/agent/                  the agent of yazi before this; left alone
<state-dir>/agent/v2/bin/           the agent programs
<state-dir>/agent/v2/1a2b3c4d/      one running agent: socket, token, log, job output
<state-dir>/agent/v2/9e8f7a6b/      another one
```

The name of a folder is made from the agent's source code, so a release build, a
Nix build and a build of your own from the same code share one agent. Each agent
logs to `agent.log` in its folder, and its first line names the others it sees.

- **Stopping yazi still ends the commands it started**, also those on an endpoint,
  as before. An update stops yazi, so let a running command finish first.
- **A command that survived** that stop, because yazi crashed or was killed, is in
  the agent of before. yazi asks that agent for it, so you still get its output
  and exit code. New commands start in the new agent right away.
- **Cleaning up.** An agent stops after 30 minutes without a connection and
  without a running command. A day after its folder was last written to, the
  next agent that starts removes the folder, with the output kept in it.
- **Memory.** An agent keeps a Python process ready only while a computer is
  connected to it.

What this does not protect:

- yazi from before this version still stops any agent in `<state-dir>/agent/`
  that is not its own build. Two computers that both run such a version still end
  each other's commands.
- A command you started before you updated runs in that old agent. Until it ends,
  another computer with an old version can still end it. The agent is then told
  `ended because another yazi version took over on <machine>`.
- A reboot, or killing the agent by hand, ends everything in it.
- Python on an endpoint ends when the connection to it drops, and its variables
  go with it (see [saved chat states](saved-chat-states.md)).

`TestProcessesOfTheHelperOfBeforeAreTakenOver` and
`TestHelpersOfOtherSourcesRunSideBySide` cover this.

### When the agent cannot run

If the agent cannot be installed or run - an unsupported platform, a state
directory that is not writable, a unix socket path too long for the system
(the state directory may be at most 83 characters on macOS and 87 on Linux), a
`noexec` mount - the endpoint falls back to the older per-call ssh tools for
that session. It keeps working, and `endpoint.status` carries
`agent unavailable: <reason>` on the ready phase so you can see why the faster
path was not used. The unavailable answer is cached briefly (one minute) so a
fallback session does not re-probe the endpoint on every tool call.

### Tree transfers on the connection

The same endpoint connection carries directory trees, for the agent's
`send="project"` and `send=[paths]` options and for `bring_back`. Three wire
methods sit beside the file and process tools: `fs.manifest` (a recursive
listing, with SHA-256 hashes when asked), `fs.put_tree` (a tar stream in, with
deletions applied first and the folder created when missing) and `fs.get_tree`
(a tar stream out, capped by bytes). They are available only on an agent whose
hello advertises the `tree` capability; a client that calls one on an older
agent gets a clear `endpointconn.ErrNoTreeCapability`. yazi installs an agent of
its own version, so that is only the agent of an older version, which yazi does
not use for transfers. Compression is per DATA frame on the existing
streams (`z: true`), and data flows through the existing flow control rather
than being buffered whole. Confinement rules match the other file tools: paths
are relative and cleaned, nothing outside the root, and symlinks are never
followed.

## Helper on the endpoint

A managed endpoint runs one small program for its sandboxes: `yazi-sandbox`, about
7 MB (the full `yazi-runtime` daemon is about 60 MB and stays on your machine). Yazi
uploads it gzip-compressed, once per version, into the endpoint user's cache at
`~/.cache/yazi/endpoints/<sha256>/yazi`, keyed by the helper's `<sha256>`. The next
connect reuses it.

The Nix package carries it in `lib/yazi/remote/<os>-<arch>/yazi-sandbox`. An older package
that still ships only `yazi-runtime` in that folder is used as a fallback, so an
upgrade never needs the new layout first.

The sandbox install also cleans the cache, under these rules:

- A helper folder not used for 7 days is removed. A folder in use by a running process
  or a mount is kept, and the folder of the current helper is never removed.
- Leftover `*.tmp-*` files older than an hour are removed.
- An older yazi does not touch that 7-day time: it leaves the folders alone and uploads
  its helper again at its next start.
- If a chat's helper disappears (the cache was cleared, or the cleanup removed it), the
  next start installs it once more. Nothing else needs to be done.

## Security: an endpoint value is never an ssh option

Every value that reaches ssh as an argument is validated before it is used, because
ssh reads a bare argument starting with `-` as an option:

```sh
# refused: this would run `touch /tmp/pwned` on YOUR machine, before any connection
yazi endpoint add evil '-oProxyCommand=touch /tmp/pwned'
```

The rule covers the SSH target, the identity file, the `known_hosts` file and the
remote binary, and it is one validator shared by the CLI, the store and the web
bridge, so a value cannot get in through one door that another refuses. The
registry file is checked on load as well, so hand-editing one in does not work
either. On top of that, every ssh invocation puts `--` before the destination, so
the argv itself cannot express the bug.

A target must look like `user@host`: letters, digits, `.`, `_`, `-`, `:` and
bracketed IPv6, with an optional `user@` prefix. Anything else - spaces, quotes,
shell punctuation - is refused with a message naming the rule.

## Remote paths expand on the endpoint

A remote state directory or working directory may start with `~` or `$HOME`, and it
expands **on the endpoint**, not here:

```sh
yazi endpoint add tulip rocky@tulip --remote-state-dir '~/.local/state/yazi'
```

The default is `~/.local/state/yazi` on the endpoint. Only the home prefix expands:
the rest of the path is quoted, so a directory whose name contains `$(...)` or a
quote stays a directory name and never becomes shell code. The endpoint's own
Python programs expand `~` and not `$HOME`, so a `$HOME/...` value is normalized to
`~/...` before it is handed over.

## Starting a chat in a folder on an endpoint

The new-chat folder picker has two sources, and one control switches between
them: the source line **`tulip` / `This computer`** in the terminal (Tab
switches) and the switch **`tulip | This computer`** in the web chat. Both start
the chat in the folder you picked, but they do different things with the
project:

- **A folder on the endpoint** starts the chat there with an explicit remote
  folder. Nothing is looked for on this computer and nothing is copied: the
  folder already exists on the machine that will work in it. The chip reads
  `~/src/x` with a folder-in-a-cloud glyph, and the heading over the composer is
  the folder's name with `tulip: ~/src/x` under it.
- **A folder on this computer, with an endpoint chosen**, is the synced flow:
  the project is copied to the endpoint's project folder and kept in two-way
  sync, and the chat runs there. The chip reads `~/Sources/yazi` with a
  folder-and-sync-arrows glyph, and the picker says `Synced to tulip when the
  chat starts`.

The daemon tells the two apart in the request it receives:

```json
// a folder on tulip: one create, run there in that folder, sync nothing
{"cwd": "/home/rocky/src/x", "remote_cwd": "/home/rocky/src/x", "execution_endpoint": "tulip"}
```

```json
// a local project synced to tulip: create here, then point the session at the endpoint
{"cwd": "/Users/you/Sources/yazi"}
{"session_id": "…", "execution_endpoint": "tulip"}
```

With `remote_cwd`, `cwd` may be a path that exists only on the endpoint (or an
absolute placeholder): the local "does this directory exist" check is skipped,
because the directory is not on this machine.
`TestSessionCreateWithRemoteCWDSkipsTheLocalStat` covers that, and
`TestSessionCreateWithEndpointSyncsTheProject` covers the synced path (the
project reaches the endpoint's folder and a pairing marker is written) - a
create that carries `execution_endpoint` without `remote_cwd` runs that same
switch itself, so either spelling syncs. A relative `cwd`, an unregistered
endpoint, or a plugin naming either field is refused
(`TestSessionCreateEndpointRefusals`).

The picker's two sides and their labels are the clients' own:
`TestFolderPickerTabSwitchesSource`, `TestFolderPickerChipNamesTheChoice`,
`TestFolderPickerUseEndpointFolderStartsWithRemoteCWD` and
`TestFolderPickerUseLocalFolderUsesTheSyncedFlow` in the terminal UI, and
`web/tests/endpointfolders.test.ts` in the web chat. A failed start keeps the
picker and the choice, so you can fix the reason and send again
(`TestFolderPickerFailedStartKeepsThePickerAndItsChoice`; in the web chat the
picks ride with the draft, `web/tests/draft_picks.test.ts`).

### Browsing an endpoint's folders

The endpoint side of the picker reads folders with `endpoint.browse`:

```json
{"endpoint": "tulip", "path": "~/src", "hidden": false}
```

`path` is optional and is the folder on the endpoint: `""` or `~` is the
endpoint user's home, `~/...` expands there, and an absolute path is used as
given. `hidden` asks for names starting with `.` too. The answer has the same
shape as the local `fs.browse`:

```json
{
  "path": "/home/rocky/src",
  "parent": "/home/rocky",
  "home": "/home/rocky",
  "entries": [
    {"name": "x", "path": "/home/rocky/src/x", "repo": true, "link": false}
  ],
  "truncated": false
}
```

Only directory names cross - never file names, sizes or contents - and at most
500 of them, with `truncated` saying there were more. Entries are sorted by
name ignoring case, like `fs.browse`; `repo` marks a folder holding a `.git`
entry and `link` a symbolic link that points at a folder
(`TestEndpointBrowseListsTheEndpointsDirectories`,
`TestEndpointBrowseCapsAtFiveHundred`).

The read goes through the endpoint agent, over the same connection every other
endpoint call uses, so the picker shows the connect phases
(`endpoint.progress`) while a cold endpoint comes up. One successful answer is kept
for 30 seconds per endpoint, folder and hidden flag: stepping back up a
breadcrumb is instant, and a folder you changed is at most 30 seconds stale. A
refusal is not kept, so fixing a path and asking again is immediate
(`TestEndpointBrowseCachesPerEndpointPathAndHidden`,
`TestEndpointBrowseProgressIsReported`). It reads the endpoint's filesystem,
never this computer's: `TestEndpointBrowseReadsTheEndpointHomeNotTheLocalOne`
changes this process's home and checks the answer still comes from the agent.

Refusals are one sentence each, with a code a client can switch on:

| code | sentence | when |
| --- | --- | --- |
| `unreachable` | `tulip is not reachable` | the endpoint cannot be connected |
| `not_found` | `~/x does not exist on tulip` | the folder is not there |
| `not_dir` | `~/x is not a folder on tulip` | the path is a file |
| `denied` | `you may not read ~/x on tulip` | the endpoint user cannot read it |

(`TestEndpointBrowseRefusalCodes`.) The picker shows the connecting panel while
the first listing is on its way, and on `unreachable` the one sentence plus
**Use this computer's folders** (`web/tests/endpointfolders.test.ts`,
`TestFolderPickerUnreachableShowsOneSentenceAndAWayOut`).

The endpoint's **Recent** list is what `endpoints.workspaces` already knows:
the endpoint's configured folder first, then the folders its sessions have run
in, newest activity first. No separate method and no remote scan is added for
it (`web/tests/endpointfolders.test.ts`).

## Describing an endpoint and refusing source

Every endpoint can carry a short description, such as "work mac" or "build
server with GPU", so you and the agent can tell the machines apart. An endpoint
can also be marked **Keep code local**: the daemon then refuses a project copy
or a tracked source file for that endpoint, while binaries, testdata and
untracked build output remain allowed.

From the CLI:

```sh
yazi endpoint add tulip rocky@tulip --description "build server" --no-source
yazi endpoint edit tulip --description "build server with GPU"
yazi endpoint edit tulip --no-source
yazi endpoint edit tulip --allow-source
yazi endpoint list
yazi endpoint show tulip
```

`yazi endpoint list` prints each endpoint's description and adds
`keep code local` to a marked row. `yazi endpoint show <name>` prints the
description and `keep code local: true|false`, plus the endpoint's other
fields. Both accept `--json`, which carries the same values under
`description` and `no_source`. `yazi endpoint edit --description ""` clears a
description; `--no-source` and `--allow-source` are mutually exclusive.

In the web chat, open Settings > Endpoints: the add/edit form has a
**Description (optional)** field, the row menu has a **Keep code local**
check item, and a marked row shows a small `code local` tag. The TUI shows the
same description and code-local marker in Settings > Endpoints.

The two fields are stored in `endpoints.json` as `description` and
`no_source`. A description is trimmed and limited to 120 characters; control
characters are refused. The same validation runs for the CLI, the web chat, the
TUI and a hand-edited registry file.

The description is also returned to the agent with the endpoint list, so the
agent can map a phrase like "the work mac" to a registered endpoint and ask when
a phrase is ambiguous. The **Keep code local** rule is enforced by the daemon
for spawned children and live session switches: a project send and tracked source
files are refused. Switching a session to an endpoint marked **Keep code local**
without an explicit `remote_cwd` is refused with `"<name> is set to keep code local;
switch with an explicit remote folder or not at all"`; choose a folder explicitly
to use that machine without copying the project there.

## Spawning a subagent on another machine

The agent can put a subagent on a registered endpoint with
`await rlm.spawn(prompt, name=..., endpoint="tulip", time_limit="1h", ...)`, and it can ask what
machines exist with `await rlm.endpoints()`:

```json
[{"name": "tulip", "description": "build server", "os": "linux", "arch": "amd64",
  "status": "warm", "default": true, "no_source": true, "folders": ["/srv/api"]}]
```

- `status` is `warm` (a live pooled connection with no error), `cold`
  (registered but not connected), `offline` (the last connect attempt failed or
  the connection has an error) or `unknown` (the registry could not be read, or
  a session names an endpoint the registry lacks). `local` is always `warm`.
- `os` and `arch` come from the last successful handshake (`endpointconn.Hello`),
  stored under `<state>/endpoints/probes.json`, so the list never opens a
  connection. `folders` is the endpoint's configured `remote_cwd` plus the
  folders sessions on it work in.
- The system prompt lists the registered endpoints, their descriptions and
  known platforms, the default, and the rule of thumb below whenever at least
  one endpoint is registered (one short section, kept under about a dozen
  lines). `rlm.endpoints()` is the live source of status and folders.

Besides `endpoint` and `remote_cwd`, `agent.spawn` takes `send` (`"none"` -
the default - `"project"`, or a list of local paths) and `bring_back` (a list of
paths to copy back when the child finishes). The result names where the child
runs:

```json
{"session_id": "…", "name": "tests", "depth": 1, "endpoint": "tulip",
 "remote_cwd": "/home/rocky/yazi-projects/api-3f9a1c2b",
 "sent": {"files": 14, "bytes": 48213, "unchanged": 0, "deleted": 0, "elapsed_ms": 64}}
```

The folder is chosen in this order (`internal/app/agent_endpoint.go`):

1. `remote_cwd`, validated through the pooled endpoint agent (`Conn.ResolveDir`,
   behind the `resolve` capability) and cached per connection generation; without
   a warm agent it falls back to `endpoints.ResolveRemoteCWD`;
2. for `send="project"`, `~/yazi-projects/<local folder name>-<path hash>`, so
   two projects with the same name never share one remote folder;
3. for a `send` list, `~/yazi-projects/.scratch/<child id>`;
4. otherwise the endpoint's default (its configured `remote_cwd`, else its home
   directory for an unsandboxed child), the same rule a session uses.

`agent.spawn` waits for the endpoint's warm connection (`pool.Get`) rather than
starting a new one, and the child inherits the parent's endpoint when `endpoint`
is omitted (`"local"` means this computer). Several children on different
endpoints run in parallel: each endpoint has its own connection and its own
folder, and nothing in the spawn path holds a lock across endpoints
(`TestAgentSpawnParallelOnTwoEndpoints`).

### Permission to run on another machine

When the child's endpoint differs from the parent's, the daemon asks for the
new `endpoint` permission with the endpoint name as its resource
(`internal/app/agent_endpoint.go`, `authorizeEndpointSpawn`). That includes a
child running on a remote endpoint that asks for `endpoint="local"`: a machine
cannot reach this computer's files without the same approval, with the resource
`local` (`TestRemoteChildNeedsApprovalToSpawnOnLocal`). The check is on the
daemon side, so it applies to unsandboxed sessions too, and it is configurable
for once, session, project or global scope like every other permission
(`internal/permission/permission.go`). The request is raised and waited for the
same way a treg spend confirmation is (`confirmTregCharge`), so both clients
show their existing permission prompt: **Run subagent <child> on <endpoint>**,
with the child's name in `Operation["child"]` and `AgentName`, and a one-line
send summary in the reason (`will send: nothing`, `will send: the project
(N files)`, or `will send: N paths: a, b, c`). A prompt raised by a child or
grandchild is answerable on the attached ancestor session. Deny, or no answer,
fails the spawn with a message naming the endpoint and no child is created. If
the spawn was already cancelled when the user answers, the decision notice says
the spawn was not retried and to call `rlm.spawn` again, rather than claiming
the sandbox was updated (`TestEndpointPromptNoticeAfterCancel`). A plugin caller
that passes `endpoint` (or a remote folder, `send` or `bring_back`) is refused
before any of that (`TestPluginCannotChooseAnEndpointInSpawn`).

Grants are keyed by the endpoint **name** (the permission resource, and
`endpoint` for a remote child coming back to `local`). Re-pointing a name in
`endpoints.json` at another host keeps the grants made for that name; remove or
deny the grant if the machine behind a name changes.

### What the child is told

A short preamble is prepended to the child's prompt: the machine name, its
description and OS/arch, the folder; how many files and bytes it received, or
that nothing was sent; which of `sh`, `git`, `go`, `python3`, `node`, `bun` are
present and which are missing (from `sys.info`); and the instruction to name the
machine in its report and to say which tool is missing when the work needs one.
`agent.list`, `agent.status`, `agent.collect`, the completion notices and
`agents.view` all carry the child's `endpoint` and `remote_cwd`
(`TestUnapprovedEndpointSpawnAsksAndApprovedOneRuns`,
`TestAgentChildToolRunsOnEndpoint`). Endpoint and copy failures that reach the
model, `agent.collect` or a notice are the endpoint name plus a classified
reason (`unreachable`, `authentication failed`, `host key mismatch`, `not
enough space`, a refusal by rule, `too large for the copy limit`, `timed out`,
`agent outdated`); raw transport stderr (identity paths, hosts) goes only to
the daemon log with the session id (`TestAgentSpawnProjectsRawEndpointError`,
`TestAgentBringBackErrorIsProjected`).

## Switching a live session

A session can move between `local` and a registered SSH endpoint through
`session.settings` with `execution_endpoint` (and optionally `remote_cwd` or
`stop_processes`). The conversation, model and credentials stay on this
computer; only the tools and the Python kernel move. A switch is reported as an
`endpoint.progress` attempt with the steps `waiting_for_turn`,
`stopping_processes`, `connect`, `sync`, `kernel` and `done`, and each phase
carries its elapsed milliseconds (and the sync file count) so clients can paint
the steps card.

- **Background processes.** If the session has running background processes,
  the first request answers `{"switch": "needs_confirmation", "running": [{"id",
  "command"}], "count": N}` and leaves the session where it is. Resend with
  `"stop_processes": true` to stop them through the normal process kill path and
  complete the switch. A failed switch leaves the previous process manager,
  tools, preferences and pairing working (`TestFailedEndpointSwitchLeavesAWorkingProcessManager`,
  `TestFailedEndpointSwapRollsBackPreferences`).
- **During a running turn.** A switch requested while a turn is running is
  queued: the answer is `{"switch": "queued"}`, the attempt reports
  `waiting_for_turn`, and the switch is applied once the turn ends. A newer
  switch request replaces the queued one only after validation/confirmation and
  waits for the replaced attempt to exit (`TestQueuedSwitchIsReplacedByNewerRequest`);
  `endpoint.cancel` drops it without changing the session
  (`TestEndpointCancelDropsQueuedSwitch`).
- **Moving to an endpoint with no folder configured.** When neither the session
  nor the endpoint has a `remote_cwd`, the session uses the project folder
  `~/yazi-projects/<local folder name>-<path hash>` on the endpoint (the same
  folder rule a spawned child uses). The daemon copies the project there with
  `projectcopy.SyncProject`, reporting `sync` with the file count and
  milliseconds, then turns on two-way project sync and swaps the tools and
  kernel. An explicit `remote_cwd` (on the request or the endpoint) switches to
  that folder without copying the project.
- **Two-way sync while paired.** A paired session keeps the local project and
  the endpoint folder in sync through `internal/projectsync`. Before every tool
  call on the endpoint the daemon flushes local changes to the endpoint, and
  after it flushes and refreshes endpoint changes back, so the model's edit is
  visible in the local working copy and a remote test build is visible locally
  without a manual copy. The daemon calls `Syncer.Refresh(ctx)` after each
  remote tool call so the tool's own 200 ms-debounced remote writes are pulled
  without waiting for a watch batch; `Flush` keeps its fast no-change path (no
  remote round trip when neither watcher saw a change). Each call is bounded by
  a timeout, and the sync runs without holding the daemon's service lock.
  Pairing state is keyed by endpoint, local folder and remote folder (not
  session), locked with `<state>/projectsync/<hash>.lock`; a second live `Open`
  gets `ErrInUse`. The daemon shares one syncer per key and serializes the
  initial copy. Each session gets a durable marker under
  `<state>/sync-pairings/` and the syncer's own base under
  `<state>/projectsync/`; after a daemon restart or a runtime replacement the
  pairing is reopened from the persisted base rather than copying everything
  again.
- **Modify/delete.** If one side edits a file while the other deletes it, the
  edited copy wins and is restored on both sides; it is not a conflict. A
  conflict is only when both sides changed the same path to different content.
- **What counts as deleted on the endpoint.** A file that you, the model or a
  program removes inside the project folder on the endpoint is removed on your
  computer too, once the folder has been quiet for about a second, also when it
  happened while yazi was not running. yazi only does that for the copy it last
  synced with, which it knows by a marker file in the folder, `.yazi-sync`.
  - Git commands in the copy work as usual. A copy of a repository has one line
    in its own `.git/info/exclude` (never in yours), so that `git status`,
    `add -A`, `clean -fd` and `stash -u` leave the marker alone. It also holds
    the marker a second time, in `.git/yazi-sync`.
  - `git clean -fdx`, `git stash -a` and removing `.yazi-sync` by hand take the
    marker away. The repository still says it is the same copy, so changes go
    both ways and what you delete here is deleted there, but what the folder
    lacks is not deleted here: it is sent again. So untracked files that
    `clean -fdx` removed come back once, and `git stash -a` cannot be popped
    until you remove them again (the stash stays). The same holds for a removal
    by hand that broke off after it took the marker.
  - With no matching marker at all (the folder was removed and written into
    again, only half sent, or sent by another computer) nothing is deleted or
    written over. Both sides are put together: files that are only on one side
    are copied to the other, and a file that differs is kept both ways, as a
    conflict. So a file you deleted since the last sync can come back once.
  - A copy that suddenly holds nothing that was synced, or only what yazi had
    just sent there, deletes nothing here: both sides are put together. That
    applies to more than four files; a command that deletes a few, or moves
    files, is taken as it is.
  - While a project is being sent into the copy, from this computer or another,
    yazi leaves the copy alone: a command waits, and says to try again if that
    takes too long. A sending that broke off is believed until nothing has
    changed there for a minute. If another computer's sending stalls for longer
    than that and then goes on, what was changed here meanwhile can be written
    over.
  - A folder or a file that becomes a link in the copy (`ln -s`) is not looked
    into. What yazi had synced there stays on your computer as it was, and
    nothing is copied either way until the link is gone. The daemon's log says
    so once.
- **Git runs nothing the copy wrote.** The machine on the other end is taken
  to be able to write anything into the copy, and git on this computer runs
  programs that its own repository files name. A sync therefore treats the
  copy's git files as data:
  - In a git config file (`.git/config`, every `config.worktree`, the configs
    of submodules and worktrees, and a repository folder outside `.git` that
    has a `HEAD`) a setting that makes git run a program, read another config
    file or write outside the repository keeps the value it has here, and a
    new one is not taken: `core.hooksPath`, `core.fsmonitor`,
    `core.sshCommand`, every `alias.*`, `MERGE_RR` paths, `filter.*.smudge`, `diff.*.textconv`,
    `merge.*.driver`, `credential.helper`, `include.path`,
    `url.*.insteadOf`, `remote.*.uploadpack`, `gpg.*.program`,
    `lfs.*.clean` and the rest of `internal/gitexec`. A setting that names a
    folder of this computer as a remote's address, or as a branch's remote
    where that is no remote the config has, is taken from the copy only when
    this computer already has the same value: a fetch from such a folder would
    bring a private folder into the project, and the sync then sends it away.
    The other settings of the file change as usual, so `git sparse-checkout`
    made in the copy arrives working: `extensions.worktreeConfig` comes along
    and the settings in `config.worktree` are checked like any other. A
    repository that is here, or was at the last sync, keeps how git reads its
    files: `core.repositoryFormatVersion`, `extensions.objectFormat`,
    `extensions.compatObjectFormat` and `extensions.refStorage`. `core.worktree`
    may change in a submodule's config when it names a folder of the project
    outside `.git`, as `git submodule add` writes it.
  - Hooks are not written or deleted from the copy, nor `commondir`, `gitdir`,
    old-style `remotes/` and `branches/` files, a `.git` file that points
    anywhere but into the project's own `.git/modules` or `.git/worktrees`,
    or `.git` spelled another way on a disk that does not tell names apart
    (`.GIT`, `git~1`). A linked worktree's files under `.git/worktrees/` are
    taken: its `commondir` has to be `../..` and its `gitdir` an absolute
    path, and a `.git` file of a worktree made in the copy is pointed at the
    place here. The files of a rebase, cherry-pick or revert that is under
    way are taken only when they are known files, and a list of commands only
    when it runs no command that the list here did not already have.
  - The index is not copied. Git trusts the paths in an index and does not
    look at them again, so a copied index could make `git restore .` write a
    hook, or a file outside the project. The sync reads which paths and
    contents the copy has staged, checks every path, and has git make the
    index here.
  - A `MERGE_RR` from the copy (the paths of open conflicts) is taken only
    when every path in it is relative, clean, outside `.git` and has no link
    on the way here; the next `git commit` copies what it names into
    `.git/rr-cache`, so a path like `../../.ssh/id_rsa` would put a private
    file into the repository. `.git/rr-cache` and `MERGE_RR` are never sent
    to the copy: before this rule the whole `.git` was sent, these included,
    which gave the endpoint this computer's conflict history and the paths of
    its open conflicts. They stay here (what the copy has of them still comes
    here, checked).
  - A deletion in the copy of a file a repository here cannot lose does not
    arrive: `HEAD`, `config`, `index`, `packed-refs` and `sharedindex.*` of a
    repository, and the `.git` file of a worktree or submodule. They are
    treated as the hooks are: what is here stays, the copy keeps its state,
    and the ones that were left out are named once. If any of them goes while
    the rest of its folder stays, every deletion in that git directory waits,
    so the repository here stays whole: `rm -rf .git` in the copy leaves the
    repository here. A repository whose whole folder goes in the copy - a
    worktree, a repository inside the project, a bare one such as
    `testdata/x.git`, a submodule's under `.git/modules` - is removed here
    whole (`TestPullLetsAWholeBareRepositoryFolderGo`,
    `TestPullLetsASubmodulesGitDirGoWhenItIsRemovedWhole`). Ordinary work still arrives: removing
    a worktree, `git submodule deinit`, deleting a branch (loose or packed),
    `git gc` and `rm .git/index && git reset`. New files and changed files are
    written here before anything is deleted, and a copy's deletion of a ref
    or an object makes an incremental sync take a full listing first, so the
    packed-refs or pack that replaces them is written before the loose ones
    go; a connection cut at any request leaves this repository with every ref
    and object it had (`TestGCPulledWithTheConnectionCutNeverLosesARefOrAnObject`).
  - What is left out is named once in the chat: "Project sync left out of what
    came from tulip: .git/config (core.fsmonitor), .git/commondir." This
    computer keeps what it had; nothing is deleted or refused for the rest of
    the sync. The pairing state remembers what was left out, so the next sync
    says nothing and changes nothing until one side changes the file.
  - Limits: a program that your own config already points into the project
    (`.husky/`, `core.hooksPath = .githooks`, a filter script in the project)
    runs project files, and those are ordinary synced files. A sparse index is
    left out and named. A `.git` file that names a directory by an absolute
    path outside the project's own `.git/modules` or `.git/worktrees` is left
    out. Submodules are not fetched or updated. Git lists a submodule or
    another repository inside a project as one name; what the copy has inside
    one comes here and stays, but what is changed inside one here is not sent.
  - The limit: files removed from a folder that still has its `.yazi-sync`
    count as deleted on purpose. That includes a removal by hand that broke off
    before it reached the marker, and an older backup of the folder that was put
    back with it.
- **A copy that is gone.** A copy under `~/yazi-projects` can disappear while a
  chat still works in it: deleted on the Storage page of another computer, or by
  hand. The next command or start of that chat sends your project there again
  and says so in the chat: "The copy on tulip was gone, so your files were sent
  again. Anything changed only there is lost." Switching such a chat back to this
  computer leaves your files as they are and says the same way that the copy was
  gone. This only happens when the machine answers and can show that the folder
  is not there: an unreachable machine or a folder that may not be read changes
  nothing, and neither does a deletion that is looking at the copy once more
  right then. (A deletion that was interrupted at that moment leaves the copy
  under another name. After half an hour your project is sent again, and the old
  folder comes back next to it, ending in `-kept`, when the machine is next
  counted on the Storage page.) A machine that is set to receive no files gets none this way. A
  folder that you named for a chat or a machine is never made again.
- **Switching back.** A live switch finishes the old pairing after the new
  runtime and preferences commit: `Syncer.Finish` runs a final reconcile so
  remote changes are applied locally, removes the persisted pairing state and
  marker once the last session releases it, and writes the new pairing marker
  only afterwards. A failed switch before that commit leaves the old endpoint,
  tools and pairing working. If finalizing the old pairing fails after the swap
  committed, the switch stays committed: the new tools and pairing keep
  working, the failure is logged with the session id, and the old base (and the
  old marker when no new pairing marker replaced it) stays for a later recovery
  attempt (`TestFinishFailureAfterSwapKeepsNewToolState`,
  `TestFailedEndpointSwapRollsBackPreferences`). A sandboxed switch does the
  same after its replacement runtime activates successfully; an activation
  failure restores the preferences, old marker/base and old runtime
  (`TestSandboxSwitchActivationFailureRestoresOldPairing`). An inactive or
  suspended session settles its old pairing before copying or writing the new
  marker, restoring the old marker/base if preparation or the preference commit
  fails (`TestInactiveRemoteToRemoteSwitchSettlesOldPairingBeforeCopy`). Deleting
  a session removes its marker and, when no other session shares the pairing,
  the projectsync base file. Concurrent activations for one pairing serialize
  and share one syncer (`TestConcurrentActivationsShareOnePairing`).
- **Status and conflicts.** The session event `sync_status` carries `session_id`,
  `state`, `done`, `total`, `conflicts` and `error` (`in_sync`, `syncing`,
  `conflict`, `error`, `paused`); snapshots and `session.status` also include
  the current `sync_status`, and closing the pairing (switch back, suspend,
  stop) publishes `state: "idle"`. Sync transport failures reach the model,
  events and user as the classified endpoint message; raw errors stay in the
  daemon log with the endpoint and session ids.
- **Conflict copies and Compare.** A conflict keeps both versions: `<path>` and
  the first free `<path>.<endpoint>` (or `.2`, `.3`, ...), never overwriting an
  existing or previous copy; `Resolve` applies the chosen version to both sides
  and deletes the other copy. If a chosen copy is missing locally, sync recovers
  it from the remote; if both sides lack it, `Resolve` reports a copy-missing
  error and the conflict stays resolvable. The model receives a notice reading
  `Sync conflict on <path>: both sides changed it. Kept both: <local copy> (this
  computer) and <remote copy>. Ask the user which to keep, or merge them.`,
  and the user chooses with the user-only method `session.sync_resolve`
  (`{"session_id", "path", "keep": "local"|"remote"}`). The user's Compare
  dialog calls the user-only `session.sync_compare` (`{"session_id", "path"}`),
  which returns `path`, `local_copy`, `remote_copy`, `local_text`, `remote_text`
  and `truncated`; each copy is capped at 256 KiB, and a binary copy (NUL or
  invalid UTF-8) returns empty text with `local_binary` or `remote_binary` set
  (`binary` is also set when both sides are binary). Plugins cannot call either method; the user's own client can.
- **When a note about the sync appears.** While the model is at work, a note
  from the sync (a conflict, a copy that was gone) waits and reaches the chat
  with the model's next request, after the result of the command that was
  running. If the turn has no request left, it comes with your next message; the
  sync status shows a conflict at once either way.
- **The moved notice.** After a completed switch the transcript gets an
  `endpoint_switch` notice with `{from, to, folder, children_elsewhere, names}`
  and the text `Moved to <endpoint> · <folder> · N subagents stay on this
  computer` when subagents were left on another endpoint. Existing children stay
  where they are; new children inherit the parent's new endpoint. The technical
  work lives in `internal/app/session_settings.go`, `internal/app/e4_switch.go`,
  `internal/app/e4_sync.go`, `internal/app/e4_compare.go` and
  `internal/app/e4_resolve.go`.

## What the agent may send

`send` is the agent's decision, and the docstrings of `rlm.spawn`,
`rlm.endpoints` and `rlm.build_tests` plus the system prompt carry the rule of
thumb:

- **build or edit source there** -> `send="project"`;
- **only run or test** -> build locally for the endpoint's OS/arch with
  `await rlm.build_tests(endpoint)` and `send=[paths]`: the returned test
  binaries plus their `testdata`;
- **nothing needed** -> `send="none"`, the default.

An ambiguous machine phrase should make the agent ask the user rather than
guess; the docstring says so explicitly.

### Building test binaries for an endpoint

For "only run or test on that machine", the agent calls the host method
`agent.build_tests` through `await rlm.build_tests(endpoint, packages)` (Python
facade next to `rlm.endpoints`). It cross-builds Go test binaries for the
endpoint's OS/arch on this machine, caches them, and returns the absolute paths
to pass to `rlm.spawn(..., endpoint=..., send=[paths])`:

```python
built = await rlm.build_tests("tulip", ["./internal/foo"])
paths = []
for b in built["binaries"]:
    paths.append(b["path"])
    if b["testdata"]:
        paths.append(b["testdata"])
await rlm.spawn(prompt, name="tests", endpoint="tulip", time_limit="30m", send=paths)
```

`packages` is a list of Go package patterns relative to the session's project
folder; when omitted, the daemon runs `git status` and builds only the packages
holding changed or untracked `.go` files. The result shape is:

```json
{"platform":"linux/amd64",
 "binaries":[{"package":"./internal/foo","path":"/abs/state/testbuilds/linux_amd64/<key>/internal_foo.test","testdata":"/abs/project/internal/foo/testdata","cached":false,"build_ms":1234}],
 "skipped":[{"package":"./internal/notests","reason":"no test files"}],
 "ms":1300}
```

`testdata` is the package's local `testdata` directory as an absolute path, or
`null` when there is none. Binary basenames derive from the package pattern
(`./internal/foo` -> `internal_foo.test`, with a short hash only on a collision)
because a `send` list lands at `<remote>/<basename>`. `"local"` is refused:
local tests run directly with `go test`, not through an endpoint cache.

`agent.build_tests` is refused for sandboxed sessions and for sessions executing
on a remote endpoint, because it runs the daemon host's git and Go toolchains
outside the sandbox. A plugin may call it only with `sessions:write` and only for
a session in its bound session family.

The platform comes from the same source as `rlm.endpoints()`: the endpoint's
cached handshake platform when known (no connection, no approval), otherwise the
daemon connects once like an endpoint switch after the same endpoint permission
approval `rlm.spawn` needs. Builds use `go test -c -trimpath -o` in the project
folder with `GOOS`/`GOARCH` set to that platform and `CGO_ENABLED=0`,
`GOTOOLCHAIN=local`, `GOPROXY=off`, `GOSUMDB=off`, `GOFLAGS=-mod=readonly`,
`GOENV=off` and `GOWORK=off`, so there is no module or toolchain download and
the user's Go configuration cannot change the result. Every `go` command,
including the version probe that fills the cache key, runs with `HOME` and
`XDG_CONFIG_HOME` pointing at a yazi-owned directory under the daemon state
dir (`<state>/testbuilds/gohome`) that holds a Go telemetry `mode` file set to
`off` in both layouts Go reads (macOS
`Library/Application Support/go/telemetry/mode`, Linux
`.config/go/telemetry/mode`): the telemetry mode comes from that file, and
`GOTELEMETRY=off` is inert in this Go, so this keeps every telemetry counter
and upload sidecar out of the user's real home. The user's `GOCACHE`,
`GOMODCACHE` and `GOPATH` are resolved from the real `HOME` (process
environment first, then the user's go env file, then Go's defaults) and passed
to those commands explicitly, so the host Go build cache stays warm and a
custom `GOPATH` keeps its module cache. `GOEXPERIMENT` and target
microarchitecture variables such as `GOAMD64` from the daemon environment are
not passed through and deterministic defaults apply. Git commands run with
`GIT_CONFIG_NOSYSTEM=1`, global config disabled, and `core.fsmonitor=false`,
`core.hooksPath=/dev/null` overrides, so repository configuration cannot run
commands. At most four packages build concurrently and
one request times out after five minutes. Errors name the failing package and
never include the command environment.

The cache lives at `<state>/testbuilds/<goos>_<goarch>/<key>/<name>.test` and
is written atomically. The key is a SHA-256 over the Go version, target
GOOS/GOARCH, `CGO_ENABLED=0`, the canonical project root, `go.mod`, `go.sum`,
every involved module's `go.mod`/`go.sum`, and the content (through a
size+mtime+inode+ctime digest cache on platforms that report an inode and
ctime, so unchanged files are not re-hashed but a same-size same-mtime edit
still changes the digest; elsewhere every file is hashed) of every file the
test build reads, as reported by `go list -deps -test -json` (`GoFiles`,
`TestGoFiles`, `XTestGoFiles`, `EmbedFiles`, `SFiles`, ... of every package and
module the build involves, including replaced modules outside the project
root). A cache
hit runs no build, touches the key directory and reports `cached: true` with
`build_ms: 0`; editing a dependency, changing platform or project root changes
the key. Packages with no test files are listed under `skipped` with reason
`no test files` and are not built. The cache keeps the newest 64 key directories
per platform, never prunes an active build or an entry touched in the last hour,
and prunes before building. A request accepts at most 64 package patterns, a
platform token at most 32 characters, and a `testdata` symlink pointing outside
the project is not returned.

The proof lives in `internal/testbuild` (`TestSecondBuildIsCacheHitWithInjectedBuilder`,
`TestEditingDependencyChangesKeyAndRebuilds`,
`TestDifferentPlatformGetsDifferentKey`,
`TestOnlyRequestedPackagesBuiltAndNoTestsSkipped`,
`TestChangedAndUntrackedGoPackagesWhenPackagesOmitted`,
`TestBuildFailureNamesPackage`, `TestHashCacheAvoidsRehashingUnchangedFiles`,
`TestPruneKeepsNewestEntriesPerPlatform`, `TestExternalReplaceDependencyAndModuleFilesAffectKey`,
`TestGOWORKEnvironmentIsDisabled`, `TestSameSizeSameMtimeContentChangeRebuilds`,
`TestAmbientMicroarchAndExperimentAreNotPassedThrough`,
`TestPruneDoesNotDeleteActiveBuild`, `TestCacheHitTouchesKeyDirAndBoundsHashMap`,
`TestCrossProjectRootKeyAndTrimpath`, `TestRealCompileFailureDoesNotLeakEnvironment`,
`TestPlatformLengthCapAndTestdataSymlinkContainment`,
`TestGitChangedPackagesDisablesRepoFsmonitor`,
`TestResolveGoEnvPinsLocalToolchain`, `TestResolveGoEnvUsesCustomGOPATH`,
`TestGoCommandsKeepTelemetryOutOfTheRealHome`,
`TestDigestCacheRequiresFileIdentity`, `TestBuildFromModuleSubdirectory`) and
the real-`go` host-method end-to-end test
`TestAgentBuildTestsEndToEndCrossBuildAndPlatformFallback`,
`TestAgentBuildTestsRefusesSandboxedAndRemoteSessions`,
`TestAgentBuildTestsUnknownPlatformRequiresEndpointPermission`,
`TestAgentBuildTestsPluginNeedsWriteAndFamilyBinding`,
`TestAgentBuildTestsRefusesWhenPreferencesCannotBeRead`,
`TestAgentBuildTestsRefusesPluginBoundToSandboxedSession`, plus
`TestBuildTestsHostSchema` in `internal/app`.

`send="project"` is `projectcopy.SyncProject` (`internal/projectcopy`): the
file set is `git ls-files -z -co --exclude-standard` plus `.git` in a git
project (uncommitted and untracked work included), or a plain walk in a
non-git folder; credential paths from `internal/secretpaths` are never sent;
a project over the 1 GiB default cap fails with a clear message. A hash cache
under `<state>/projectcopy` (keyed by endpoint name and remote folder) records
size, mtime and SHA-256, so a file whose size and mtime did not change is not
re-hashed or resent; changed and new files travel in one compressed tar and
removed files are deleted. Without a cache the first send asks `fs.manifest`
with hashes and sends only the differences.

A `send` list is `projectcopy.SendPaths`: each path (absolute, or relative to
the parent's project folder) lands at `<remote folder>/<basename>`, directories
recursive and exec bits kept, and only content that differs from the endpoint's
hashed manifest is sent. Credential paths and symlinks are refused or skipped.
Secret-looking files inside the project are skipped by default too (never
opted in from `rlm.spawn`): the spawn result's `sent.skipped` carries the count
and the first ten names, and the child's preamble says how many secret-looking
files were not sent.
On an endpoint marked **Keep code local**, `send="project"` is refused by the
daemon before anything is copied, and in a list any file tracked by git - or
anything inside `.git` - is refused by `projectcopy.TrackedSource`; untracked
binaries, testdata and build output are allowed
(`TestAgentSpawnNeverSendSourceRefusesTrackedSource`). An explicitly named
secret-looking path in a list fails the spawn with `not sent: <path> looks like
a secret; ...` and starts no child (`TestAgentSpawnRefusesExplicitSecretPath`).
Switching a live session there without an explicit `remote_cwd` is refused by
the same rule before anything is copied.

## Bringing files back

`bring_back=[paths]` names files or directories in the child's folder on the
endpoint (logs, coverage reports, artifacts). When the child settles, the
daemon calls `projectcopy.BringBack` (`GetTree`) into
`<state>/agents/<child id>/bring-back/`, capped at 256 MiB, and records the
result. On success the target folder's previous contents are replaced; on error
the folder is left untouched. The result is reported as a `bring_back` object
with `local_path`, `files`, `bytes`, `truncated` and `missing` in
`agent.collect`, and in the completion notice the parent receives, alongside
the endpoint and folder (`TestAgentSpawnBringBackReportsResult`,
`TestAgentSpawnNeverSendSourceAndBringBackCap`). A failed copy is recorded and
logged with the child id, and the notice says the folder was left untouched
rather than silently omitting the files. An entry named `.git` (in any spelling
a disk takes for it) is refused, and so is an entry that, with what the archive
already put in the folder, would make of a folder a repository to git: `HEAD`
together with `objects/` and `refs/`, or `HEAD` with `commondir`. A lone `HEAD`
is a file like any other and is brought back; the folder is left untouched
when anything is refused
(`TestBringBackRefusesGitFilesFromAnotherMachine`,
`TestBringBackRefusesWhatMakesAFolderARepository`, `TestBringBackTakesALoneHead`).

## `yazi endpoint test` checks four things

`yazi endpoint test <name>` runs the checks an endpoint has to pass to be usable,
in order, and reports each one:

- **`ssh`** - an ssh connection to the endpoint succeeds.
- **`execution`** - a command runs there and returns its output.
- **`runtime`** - the Python runtime the kernel needs uploads and unpacks, which is
  the same archive and the same script a session uses. Without this check an
  endpoint could pass the test and then fail the first `ipython` call.
- **`sandbox`** - the endpoint's own yazi answers `__sandbox probe`, so a
  sandboxed session there has a working helper. Without this check an endpoint
  could pass the test and then fail the first sandboxed tool call.

The steps run in that order and stop at the first one that fails, so the report
names the step that failed and every step before it that passed - which is what
tells you where the problem is. The command exits non-zero when a step failed, and
`--json` prints the per-step report (the failing step's message is in `error`).

## The endpoint daemon commands are internal

`yazi daemon endpoint-ensure --state-dir <dir> --tcp-port <port>` starts the
endpoint daemon on loopback, prints its token and exits; it is idempotent, so an
endpoint daemon that already answers is reused. `yazi daemon endpoint-serve` is the
same daemon in the foreground, for a supervisor that owns the process. Both are
what an endpoint runs for itself; you do not normally type them. When one does not
become ready, the error names the address, the reason (no daemon listening, or the
token was refused) and the path of the daemon's log.

There is no `--remote-port`. It was parsed, validated and stored, and nothing ever
read it, so it promised a managed daemon port the code never honoured; the endpoint
daemon's port is chosen by the endpoint itself.

## Terminal UI

### Describing machines in Settings

`/settings` -> **Endpoints** opens the machine list. Each row shows its
description under the name and a `code local` tag when the keep-code-local rule
is set; Enter opens the row menu (`Make default`, `Keep code local`, `Edit`,
`Remove`), and `+ Add endpoint` opens the add form with `Description
(optional)`. The Ctrl+E endpoint tree also shows each endpoint's description
and `code local` tag. Remote subagent rows in the sessions list append their
endpoint name, and the session header detail shows the endpoint folder.

### Ctrl+E: the endpoint panel

Press `Ctrl+E` in the session list to open the endpoint tree. It shows the
registry as it is: **every** endpoint, whether or not a session runs on it, with
`local` first and the rest in name order. The header's "N total" is that same
count, so the two always agree.

```
local                       local · 2 workspaces
  /home/you/project         session · 1 session, 1 running
tulip                       ssh you@tulip · 1 workspace
  /srv/api                  registry · 0 sessions
rose                        ssh you@rose · no workspaces
```

| Key | What it does |
| --- | --- |
| `↑` / `↓` | move between rows |
| `→` / `Enter` on an endpoint | unfold it |
| `←` | fold it |
| `Enter` on a workspace | start a new session in that directory, on that endpoint |
| `Enter` on a session | open that session |
| `Esc` / `Ctrl+C` | close the panel |
| `Esc` / `Ctrl+C` on a row whose endpoint is connecting | cancel that attempt |
| `Esc` / `Ctrl+C` on a row showing a failure | dismiss the error |

Entering a workspace creates the session with that directory and then points it
at the endpoint, so the first turn already runs there. The endpoint switch is the
slow part (it may build and upload a runtime); you watch it on the activity line
below.

If the registry cannot be read, the panel shows the error above the tree and
still lists `local` - a broken registry file does not hide the endpoint you are
on.

### Connect progress

While an endpoint connects or activates, the line above the prompt shows what it
is doing, with the spinner it already uses:

```
⠋ tulip: uploading the runtime [42K/120K]
```

The phases are the ones in [Progress](#progress-what-each-phase-means). A failure
stays on the line until you dismiss it, so a connect that failed while you were
reading something else is still visible when you look back. Dismiss it with `Esc`
on its row in the `Ctrl+E` panel, or wait for the next attempt on that endpoint to
replace it.

Progress is a daemon-wide broadcast, so a client that attaches in the middle of a
connect picks the attempt up from `endpoint.status` and shows it without having
started it.

### With an older daemon

Everything here is optional. A daemon that does not have `endpoints.workspaces`,
`endpoint.status` or `endpoint.cancel` answers "unknown method", and the TUI
falls back to what it did before: the header counts the endpoints that own a
session, `Ctrl+E` opens a panel that says "No endpoints.", and no progress line
appears. Nothing shows an error for a feature the daemon does not have.

## Web UI

The web chat shows the same endpoints as the TUI, in its sidebar. Where the
workspace list is, see [The web UI](web-ui.md#sidebar).

Settings > Endpoints shows each endpoint's description under its name and a
small `code local` tag when marked; the add/edit form has a **Description
(optional)** field with the placeholder `e.g. work mac`, and the row menu's
**Keep code local** item toggles the rule. A remote child shows an endpoint
badge in the subagent tree and its endpoint and folder in the subagent pane; the
endpoint permission prompt reads **Run subagent <child> on <endpoint>** with the
existing once/session/project/always scopes.

### The rail

The rail groups conversations by **workspace**: a directory on the machine it
runs on. There are no endpoint headers.

- A **workspace** is a directory *on that endpoint*. A remote session is grouped
  by its directory on the remote machine, not by the local path the session row
  stores, so two conversations in `/srv/api` on `tulip` sit in one `api` row
  however their local rows were created.
- A workspace on a remote endpoint wears a **cloud** glyph, and its tooltip names
  the endpoint. A local workspace shows nothing extra. While an endpoint is
  connecting or has failed to connect, that status shows on its workspaces.
- **Session rows** sit under their workspace. A session's state is the glyph in
  its leading slot (spinner, approval ring, or an idle dot), not a grouping: the rail
  has no Running / Idle / Inactive sections, which used to split one directory
  across three of them.

A workspace holding no live session starts folded, and the one holding the
conversation you have open stays open. The `+` on a workspace starts a new
conversation there; on an SSH endpoint it applies that endpoint to the new
session immediately, so the first message already runs on the remote machine.

Where the workspaces come from is the daemon's answer to
`endpoints.workspaces` (see [Workspaces](#workspaces)): the endpoint's
configured directory plus the directories its sessions run in. A daemon that
predates that method answers "unknown method", and the rail then builds the same
tree from the session list alone - you lose the empty registered workspaces, not
the grouping.

If the endpoint registry cannot be read, the rail says so at the top
(`Endpoints: <reason>`) instead of quietly listing fewer machines.

Where this lives: `web/src/ui/sidebar/WorkspaceList.svelte` (no endpoint headers,
the folding, `Endpoints:` notice), `web/src/ui/sidebar/WorkspaceRow.svelte`
(cloud glyph, `+`), `web/src/lib/rail.ts` (grouping). Tests:
`web/tests/rail.test.ts`.

### The endpoint chip and its progress

The composer's endpoint chip names the machine the conversation runs on. While
a switch is connecting, the chip shows the phase and, when the daemon reports a
size, a bar with the percentage:

```
tulip · Uploading the runtime   ▓▓▓▓▓░░░░░  52%
```

The same line appears on the endpoint's row in the chip's menu, beside a **✕**
that cancels the attempt (`endpoint.cancel`). Cancelling ends the attempt with
phase `failed` and the error `cancelled`; a failed attempt keeps its error on
the row until you dismiss it, because a machine that is not reachable is the
reason its workspace has no sessions.

The menu also lists every registered endpoint with its type and target, and the
phase list is the one in [Progress](#progress-what-each-phase-means).

Progress reaches the page two ways: the daemon's `endpoint.progress` broadcast
when the bridge relays it, and a poll of `endpoint.status` while an attempt is
live. The poll is what makes the chip move on a bridge that does not relay the
broadcast, and it stops as soon as nothing is connecting.

### Switching endpoints takes as long as it takes

A switch to an SSH endpoint may build, upload and start a remote runtime, and
the daemon holds the call until the attempt finishes. The page therefore sends
that one request with a ten-minute budget instead of the one-minute default every
other request uses. A page that gave up after twenty seconds abandoned a switch
the daemon was still working on and redialled the socket for nothing.

### What the web cannot do

- It cannot add an endpoint with a target that looks like an ssh option
  (`-oProxyCommand=...`): the bridge validates the target with the same pattern
  the store does.
- It cannot name a remote binary, state directory or `known_hosts` file; the
  add dialog sends a name, a target, a port and an identity file, and nothing
  else.
- `endpoint.cancel` is reachable from the web on purpose: the paired browser is
  the user, the same reason `session.delete` is reachable. It stays `user-only`
  on the plugin surface, so a plugin cannot cancel your connection attempts.
- `endpoint.default.set` is reachable from the web for the same reason. A plugin
  cannot change the default endpoint: it is `user-only` too.

### Choosing the default endpoint

The default is the endpoint a new session runs on when you have not picked one.
In the web UI, open **Settings › Endpoints**, click **⋯** on an endpoint's row
and choose **Make default**; the row then carries the *default* tag. Under the
hood that is the daemon method `endpoint.default.set`. The command line does the
same thing:

```sh
yazi endpoint set-default tulip
```

- The request is `{"id": "tulip"}`. The id is a registered endpoint's name, or
  `local` to go back to this computer. The answer is `{"default": "tulip"}`.
- An id that is not registered is refused with `bad_request` and the default is
  left as it was. So is a name the validator rejects, such as one that starts
  with `-`.
- Changes to the registry are serialised by a lock file beside it
  (`endpoints.json.lock`), so two writers (the CLI and the web) cannot drop each
  other's change. On a platform without `flock` the lock is a no-op.
- A new conversation starts on the default unless you pick another endpoint. A
  conversation that already exists keeps the endpoint it was given: changing the
  default does not move it.

## Speed: the spawn budgets

E10 sets two budgets for spawning a child on a second machine: from
`rlm.spawn(endpoint="tulip", ...)` on a warm endpoint to the child's first tool
result is at most 1 second, and "test on tulip too" - 14 changed files in the
project copy - from spawn to the tests starting is at most 2 seconds.

Measured on **2026-12-16** (real mode, median of 5, real sshd in Docker;
measured RTT 20.5 ms and 62.0 ms at the two targets; `ssh host true` baseline
**459.1 ms / 979.0 ms**):

| Metric | Budget | 20 ms RTT | 60 ms RTT |
|---|---:|---:|---:|
| `spawn_first_tool` | <= 1 s | **124.1 ms** pass | **270.2 ms** pass |
| `spawn_project14` | <= 2 s | **203.3 ms** pass | **486.5 ms** pass |
| `projectcopy_sync14` | <= 0.5 s | **134.6 ms** pass | **174.2 ms** pass |

The earlier `spawn_first_tool` miss (1013.9 ms at 20 ms RTT and 2192.9 ms at
60 ms RTT) was two fresh ssh connections for folder validation:
`prepareAgentEndpointSpawn` called `endpoints.ResolveRemoteCWD`, and the child's
activation validated the same `remote_cwd` again. Folder validation now goes
through the pooled endpoint connection's `Conn.ResolveDir` (behind the `resolve`
hello capability), with the resolved path cached per `(endpoint, connection
generation, path, sandboxed)`. The child's activation and a switch right after a
spawn hit that cache, and an endpoint without a warm agent or the capability
still falls back to `endpoints.ResolveRemoteCWD`. The spawn and copy budgets are
logged by `TestAgentSpawnE10Budgets` in
`internal/app/agent_endpoint_latency_test.go`, and the rows above are from
`internal/endpointbench` (`docs/benchmarks-endpoints.md`).

At **0 ms RTT** on the fake-ssh test environment (`newAppEndpointEnv`: a warm
`yazi-agent serve` over the fake ssh transport), the same path measured **73 ms**
for spawn to the child's first tool result (budget 1 s) and **62 ms** for 14
changed files sent to the child's first tool result (budget 2 s). The reference
copy timing on a 10,000-file project with 14 changed files is **208 ms per
incremental sync** (`BenchmarkSyncProjectIncremental14Of10k` in
`internal/projectcopy`, budget 0.5 s, quoted from the E5 copy notes).

Two-way project sync on a 10,000-file project with the real endpoint agent
(`BenchmarkRealAgentSync` in `internal/projectsync/real_agent_test.go`):
**181 ms per-change Flush** (local save through `Flush` until the remote copy has
the new content) and **141 ms watcher-triggered sync** on macOS. Linux endpoints
use recursive inotify; other systems fall back to the agent's 2 s mtime/size
scan. The sync uses `projectcopy`'s file-set rules: tracked and untracked
non-ignored files, gitignored build output excluded, credential directories,
project-local secret files and symlinks never synced, git config credentials
redacted, and the endpoint watcher filters `.git` internals to `refs/**`,
`.git/HEAD` and `.git/index`. Remote writes to `.git/hooks/**` and executable
files inside `.git` are refused; any remote `.git` change triggers a full diff
so objects, refs and index move together; pulling a remote git config keeps
local credential sections/headers/URL userinfo while merging non-credential
changes. If the watch stream ends, sync keeps the error status and
re-establishes the watch with backoff, then runs a full diff. A file changed
differently on both sides is kept as both copies (`<path>` locally and the first
free `<path>.<endpoint>` or `.2`, `.3`, ...) until `session.sync_resolve`
applies `keep: "local"` or `keep: "remote"`. A live switch
to a warm endpoint reuses the endpoint connection and the resolved folder cache,
so only the project copy, tool/kernel swap and kernel restore are on the critical
path; the live-switch end-to-end test is
`TestLiveSwitchCopiesProjectAndSyncsAroundToolCalls` in
`internal/app/e4_sync_test.go`.

The folder picker's endpoint listing has its own budget: the first listing
within **1 s** on a warm endpoint connection, and each further folder within
**300 ms**. Measured on **2026-12-21** against tulip over the tailnet with the
real endpoint agent (the `endpoint_folder_pick` cell of
`.yazi/rig/e2e/e2e.py`, which is the test for these numbers): a warm
connection's first listing took **60-66 ms**, another folder **68-71 ms** (a
repeat of the same folder, from the daemon's 30 s cache, **5-13 ms**); a cold
connection's first listing took **0.7 s** to **2.4 s** including the connect.
The same cell starts a chat in the picked folder and checks the turn runs there
with no project sync.

### First copy and live switch

Measured on **2026-12-16** in the E10 real-mode run (median of 5, real sshd in
Docker; measured RTT 20.3 ms and 60.2 ms; `ssh host true` baseline
**498.2 ms / 981.5 ms**): E5's **time to first copy** of a 10,000-file project
(10,029 files including packed `.git`, 2,242,838 bytes = 2.24 MB) through the
real endpoint agent was **3916.9 ms / 4169.9 ms** for `projectcopy.SyncProject`
to an empty remote folder, and **4502.0 ms / 5884.7 ms** for the first pairing
when a live session switches to the endpoint (copy plus projectsync open to
`in_sync`; connect 0/0 ms, sync 4471/5811 ms, kernel 34/72 ms). There is no
fixed target for the first copy; both are under 10 s and the copy+reconcile is
~99% of the switch. E10's **live session switch to a warm endpoint** on a live
session (actor running, kernel started; small 8-file project, 37 files with
`.git`, endpoint warmed by `endpoint.warm` with `kernel: true` and one
discarded switch) took **189.9 ms / 451.4 ms** from request to the `done` phase
(connect 0/1 ms, sync 153/377 ms, kernel 33/72 ms), passing the <= 1 s budget
at both RTTs. A second live session answered `session.get` every ~5 ms during
the switches with a **max of 2.66 ms / 14.05 ms and p99 of 2.2 ms / 1.7 ms**
(162 / 356 probes; "not frozen" threshold is max <= 100 ms), so no session was
frozen. Rows are from `internal/endpointbench` (`docs/benchmarks-endpoints.md`,
`projectcopy_first_copy_10k`, `switch_first_pair_10k`, `live_switch_warm`,
`live_switch_other_max`).

The Linux watchers are tested on Linux itself (Colima VM, linux/arm64):
`TestLinuxAgentWatchUsesInotifyAndIsFast` and
`TestLinuxAgentWatchOverflowFromInotifyCaps` in
`internal/endpointagent/watch_linux_test.go`, and
`TestLinuxLocalWatchUsesInotifyIsFastAndRecursive` and
`TestLinuxLocalWatchOverflowReachesSyncerFullScan` in
`internal/projectsync/watch_linux_inotify_test.go`. They check that inotify,
not the 2 s scan fallback, delivers the events (about 21 ms for the agent with
its 20 ms debounce, under 1 ms for the local watcher), that new subfolders are
watched, and that an overflow leads to a full rescan.

## Curios over an endpoint

A [curio](curios.md) works on an endpoint session. Nothing has to be installed by
hand: the endpoint's agent does the work over the connection it already has.

- **`curios.create` stays on the endpoint.** The folder is served by the agent,
  with the same static handler the local daemon uses (`staticsite.Handler` in
  `internal/staticsite`). The files do not cross to this computer. The daemon
  opens one stream per HTTP connection with the agent method `curio.static`
  (`(*Conn).CurioStatic` in `internal/endpointconn`).
- **`curios.expose` with no sandbox reaches the endpoint's loopback.** The daemon
  asks the agent to dial a port with `net.dial` (`(*Conn).DialNet` in
  `internal/endpointconn`). The agent dials `127.0.0.1` and then `[::1]`, and
  nothing else. A host name is never taken from the caller, so a server on another
  machine on the endpoint's network is not reachable through a curio. Proof:
  `TestCurioEndpointExposeServesHTTPThroughNetDial`,
  `TestNetDialClosedPortIsRefused`, and `TestCurioEndpointSandboxNeverDialsNet`
  (a sandboxed session never sends `net.dial`).
- **`curios.expose` on a sandboxed session** reaches the container's loopback
  through the runc relay, the same as a local `runc` session. See
  [Curios on runc](sandbox.md#curios-on-runc). The relay dialer never uses
  `net.dial` (`TestCurioRelayDialerNeverUsesNetDial`).
- **A folder the endpoint refuses** (missing, or a link out of it) is a `404` or
  a failed `curios.create`, not a lost machine. The agent serves the folder with
  `curio.static`, and its errors come back as errors
  (`TestCurioStaticRefusesLinksOutOfTheFolder`,
  `TestRemoteStaticServesGetHeadRangeAndErrors`).
- **Closing a curio's connection** flushes what was written, then sends the end of
  the stream and resets it in the background within a few seconds
  (`netCloseGrace` in `internal/endpointproto/netconn.go`). Reads after `Close`
  are not promised. Proof: `TestNetConnSmallWriteThenCloseArrives`,
  `TestNetConnAbandonedEndlessStreams`, `TestCurioStaticAbandonedRequestsLeaveNothing`.
- **Reserved ports are refused here too**: the web chat's port, the curio range,
  and the sandbox broker's port (see [Curios](curios.md#reserved-ports)).
- **A dropped connection does not close the curio.** See
  [Limits](curios.md#limits) for the 502 during a drop, the ten-minute
  `endpoint_lost` close, and the idle behaviour.

```python
site = await curios.create(path="site", title="Report")  # the files stay on the endpoint
print(site["url"])                                        # the link is on this computer
```

## Sandboxes left behind on an endpoint

A sandboxed chat on an endpoint runs in a runc container there. Closing the
chat, switching it back to this computer, or stopping the daemon removes the
container. A daemon that crashes, or loses the machine, cannot, so yazi keeps
a lease for every remote container: a file under the endpoint's sandbox
state (`leases/<container id>`) whose modification time the daemon renews
every minute while the chat holds the sandbox, and on every command or kernel
start in it (`TouchLease` in `internal/sandbox/runc_backend.go`,
`startLease` in `internal/sandbox/remote_backend.go`).

The next sandbox start on that endpoint removes a container only when its
lease is more than ten minutes old **and** nothing but the container's own
init is running in it (`ReapLeased`); a container a live chat uses is never
touched, whichever daemon or connection started it. The endpoint harness
proves it on a real machine: `orphan_is_reaped` kills the daemon with a
sandbox open and checks that the next start removes the leftover while the
new chat works, and `two_sandboxes_at_once` checks that starting a third
sandbox leaves two live ones alone (`TestReapLeasedNeedsAStaleLeaseAndAnIdleContainer` in
`internal/sandbox/runc_reap_inits_test.go`).

## Troubleshooting

**The rail or the panel says the registry could not be read.** `endpoints.json`
is not valid JSON, has an unknown field, or has an unsupported version. The
message names the file; `yazi endpoint list` prints the same failure. Fix or
delete the file - the daemon keeps working with `local` either way.

**An endpoint fails at `ssh_connect`.** The host is unreachable, or the key, port
or target is wrong. `yazi endpoint test <name>` says which. A first connection to
a new host may also need its key accepted: `ssh <target>` once by hand, or set
`--known-hosts` to a file you manage.

**An endpoint fails at `host_key`.** The host's key is not in your `known_hosts`,
or it changed. A changed key is worth investigating before you accept it.

**It fails at `binary_upload` or `runtime_upload`.** The endpoint's state
directory is not writable, or its disk is full. `--remote-state-dir` decides where
those files go; the default is `~/.local/state/yazi` on the endpoint.

**It fails at `daemon_start` or `handshake`.** The endpoint daemon could not start
or refused this machine's token. The error names the daemon's log path on the
endpoint; its last lines say why. A state directory that was deleted and recreated
gives a token mismatch, which `yazi endpoint test` reports as `handshake`.

**`endpoint.cancel` answered `{"cancelled": false}`.** The attempt had already
finished, or a newer attempt replaced the one you named. Read `endpoint.status`
again and cancel with the current `attempt` id.

**A session in the panel shows a local path.** It is a local session - its
workspace is the directory it was started in. Only a session on an SSH endpoint
has a directory on that machine.

**A workspace has no sessions.** It is the endpoint's configured `--remote-cwd`.
It is listed so you can start a session there without typing the path.

## What proves it

- `internal/app/endpoint_workspaces.go` - the tree (`endpoints.workspaces`) and
  the roster's `remote_cwd`; `internal/app/endpoint_progress.go` - the attempt
  table, the `endpoint.progress` broadcast, `endpoint.status` and
  `endpoint.cancel`.
- `internal/progress/progress.go` - the phase names, `WithPhase`, `ReportPhase`,
  `Once` and the 250 ms throttle.
- `internal/app/endpoint_workspaces_test.go` -
  `TestEndpointsWorkspacesListsEveryRegisteredEndpoint`,
  `TestEndpointsWorkspacesReportsABrokenRegistry`,
  `TestRosterCarriesTheRemoteCWD`, `TestRosterCarriesTheRegistryError`,
  `TestActivationDoesNotFallBackToLocalOnAPreferencesError`,
  `TestEndpointAttemptReportsPhasesAndThrottlesBytes`,
  `TestEndpointStatusAndCancel`, `TestEndpointStatusExpires`,
  `TestEndpointMethodExposure`, `TestPluginCannotCancelAnEndpointAttempt`.
- `internal/endpoints/validation_test.go` - an option-shaped target is refused.
- `internal/tui2/app` - the panel (`endpoint_panel.go`), the progress line
  (`endpoint_progress.go`) and the wiring (`commands_endpoint_panel.go`), with
  their tests in `endpoint_panel_test.go`, `endpoint_progress_test.go`,
  `endpoint_view_test.go`, `endpoint_wiring_test.go` and
  `commands_endpoint_panel_test.go`.
- `internal/app/roster_detail_test.go` - `TestEndpointDefaultSetWritesTheDefault`
  and `TestEndpointDefaultSetIsUserOnly`; `internal/remoteui/api_endpoint_default_test.go`
  - the bridge narrows `endpoint.default.set` to one `id`.
- `internal/remoteui/api_endpoint_workspaces_test.go` - the bridge passes the tree
  through, narrows `endpoint.status` and `endpoint.cancel`, and refuses every
  other field.
- `internal/app/agent_endpoint.go` - the agent-facing list, folder rules, send
  and bring-back wiring, the endpoint preamble and the endpoint permission.
  `internal/app/agent_endpoint_test.go` -
  `TestAgentEndpointsHostMethodListsMachines`,
  `TestAgentEndpointsUnknownStatusForUnreadableRegistry`,
  `TestSystemPromptListsRegisteredEndpoints`,
  `TestPluginCannotChooseAnEndpointInSpawn`,
  `TestUnapprovedEndpointSpawnAsksAndApprovedOneRuns`,
  `TestEndpointPermissionOnceIsSpentAndProjectScopeMatches`,
  `TestAgentSpawnSendsProjectAndListIncrementally`,
  `TestAgentSpawnTestBinaryRunsOnEndpoint`,
  `TestAgentSpawnBringBackReportsResult`,
  `TestAgentSpawnParallelOnTwoEndpoints`,
  `TestAgentSpawnNeverSendSourceAndBringBackCap`,
  `TestAgentSpawnNeverSendSourceRefusesTrackedSource`,
  `TestAgentSpawnReportsSkippedSecretFiles`,
  `TestAgentSpawnRefusesExplicitSecretPath`,
  `TestAgentChildToolRunsOnEndpoint`, `TestAgentSpawnEndToEndTestOnTulipToo`,
  `TestRemoteChildNeedsApprovalToSpawnOnLocal`,
  `TestEndpointPermissionReasonCarriesSendSummary`,
  `TestAgentSpawnProjectsRawEndpointError`, `TestAgentBringBackErrorIsProjected`,
  `TestAgentBringBackIsAsyncAndCollectWaits`, `TestAgentBringBackTakeAndCleanup`,
  `TestAgentSpawnSameFolderSendsSerialize`,
  `TestGrandchildEndpointPromptAnsweredOnRoot`,
  `TestEndpointApprovalRedecideFailureIsAnError`,
  `TestEndpointPromptNoticeAfterCancel`, `TestAgentSpawnHonorsServiceLifetime`,
  `TestAgentEndpointsIdleClosedIsColdNotOffline`,
  `TestEndpointPrewarmRecordsConnAndProbe`,
  `TestEndpointPreambleNamesRemoteFolderAndSandboxWorkspace`,
  `TestSystemPromptOmitsEndpointsWhenSpawningDisabled`;
  the two E10 budgets in
  `TestAgentSpawnE10Budgets` (`agent_endpoint_latency_test.go`).
- `runtime/python/src/yazi_kernel/agents.py` and
  `runtime/python/tests/test_agents.py` - `rlm.spawn` / `rlm.endpoints()` and
  the rule of thumb in the docstrings.
- `internal/permission/permission.go` + `internal/permission/endpoint_test.go`
  and `internal/app/agent_endpoint_permission_test.go` - the configurable
  `endpoint` permission and its prompt choices on every backend.
- `internal/app/hostschema/schema.go`, `internal/app/hostschema/schema_endpoint_test.go`
  and `scripts/generate-plugin-api.py` - `agent.spawn`'s new parameters and
  `agent.endpoints` in the generated API (`docs/plugin-api.json`,
  `internal/pluginapi/surface.go`, `sdk/python/src/yazi_plugin`).
- `internal/projectcopy` - `SyncProject`, `SendPaths`, `BringBack`,
  `TrackedSource` and `BenchmarkSyncProjectIncremental14Of10k`; its
  `integration_test.go` runs them against the real endpoint agent.
- `internal/endpointconn/tree.go` + `internal/endpointproto/methods.go` - the
  `fs.manifest` / `fs.put_tree` / `fs.get_tree` wire methods and the `tree`
  capability.
- `internal/app/e4_switch.go`, `internal/app/e4_sync.go`,
  `internal/app/e4_compare.go` and `internal/app/e4_resolve.go` - live
  switching answers (`needs_confirmation`, `queued`), the switch steps, the
  `endpoint_switch` notice, two-way sync ownership, conflict notices,
  `session.sync_resolve`, `session.sync_compare`, and folder validation
  through `Conn.ResolveDir` with its cache. Tests:
  `TestEndpointSwitchAsksAboutRunningProcessesAndStopsOnRequest`,
  `TestEndpointSwitchNoticeNamesChildrenElsewhere`,
  `TestEndpointSwitchQueuesDuringRunningTurn`,
  `TestLiveSwitchCopiesProjectAndSyncsAroundToolCalls`,
  `TestFailedEndpointSwapRollsBackPreferences`,
  `TestFinishFailureAfterSwapKeepsNewToolState`,
  `TestSandboxSwitchActivationFailureRestoresOldPairing`,
  `TestInactiveRemoteToRemoteSwitchSettlesOldPairingBeforeCopy`,
  `TestConcurrentActivationsShareOnePairing`,
  `TestQueuedSwitchIsReplacedByNewerRequest`,
  `TestEndpointCancelDropsQueuedSwitch`,
  `TestSyncStatusSnapshotCompareAndBinary`,
  `TestSuspendedPairedSessionSwitchingBackLocalAppliesRemoteChanges`,
  `TestTwoSessionsSharePairingAndPostToolRefreshOnError`.
- `internal/projectsync` - the two-way sync engine (`Open`, `Start`, `Flush`,
  `Finish`, `Resolve`, the persisted base); its tests cover push/pull,
  conflicts, watch overflow and restart; the `guard_*_test.go` files cover
  what is never deleted here (`guard.go`), `real_git_test.go` git in a copy.
  What a sync never takes from the copy is in `incoming.go`, `incomingconfig.go`,
  `incomingindex.go` and `leftout.go`, with `TestPull*`, `TestResolveTakes*`
  and `TestWhatIsLeftOutIsToldOnce` in `incoming_test.go`, `disguise_test.go`
  and `leftout_test.go` (the attack tests among them fail on the tree before
  the change); `everyday_test.go` runs a day of ordinary git work in the copy
  and nothing may be left out; the rule of which settings run something is
  `internal/gitexec` (`TestRuns`); the notice's text is
  `internal/app/sync_leftout.go` (`TestSyncLeftOutTextIsSafeToShow`). The
  flows by which the copy's files reach this computer are the initial full
  sync (`TestStartTakesNoProgramsOfTheCopy`), the ongoing pull, the conflict
  copy (`TestResolveTakesNoProgramsOfTheCopy`), the final reconcile when the
  chat goes back to this computer (`TestFinishTakesNoProgramsOfTheCopy`),
  taking the copy's side in `Resolve` (`TestResolveChecksTheIndexItTakesFromTheCopy`,
  `TestResolveTakesNoProgramsOfTheCopy`), and bring-back
  (`internal/projectcopy/bringback_test.go`). All but bring-back go through
  `vet`; bring-back refuses git's files. What a deletion may not take is
  `keep.go` (`TestPullKeepsTheFilesARepositoryCannotLose`,
  `TestRemovingTheGitDirectoryInTheCopyLeavesItHere`,
  `TestGCPulledWithTheConnectionCutNeverLosesARefOrAnObject`); `MERGE_RR` and
  the settings that name folders of this computer are in `conflicts.go`,
  `incomingconfig.go` and `remotes_test.go`; `PrivateGitState`
  (`internal/projectcopy/git.go`) keeps the rerere cache and `MERGE_RR` out of
  copies (`TestPrivateGitStateIsNotSent`, `TestGitPrivateStateStaysOnThisComputer`);
  `objects/info/alternates` and `http-alternates` are refused
  (`TestPullRefusesAlternatesThatNameFolders`), and a submodule's `.git` pointer
  goes only with its folder (`TestPullKeepsASubmodulePointerUnlessItsFolderGoes`).
  `internal/endpointagent/watch*.go` and
  `internal/endpointconn/watch.go` - `fs.watch` change batches.
- `internal/app/endpoint_browse.go` - `endpoint.browse`, its 30 s cache and its
  refusal codes; `internal/app/endpoint_browse_test.go` -
  `TestEndpointBrowseListsTheEndpointsDirectories`,
  `TestEndpointBrowseReadsTheEndpointHomeNotTheLocalOne`,
  `TestEndpointBrowseRefusalCodes`, `TestEndpointBrowseProgressIsReported`,
  `TestEndpointBrowseCachesPerEndpointPathAndHidden`,
  `TestEndpointBrowseCapsAtFiveHundred`, `TestEndpointBrowseBadRequests`.
  `internal/app/session_create_endpoint_test.go` -
  `TestSessionCreateWithRemoteCWDSkipsTheLocalStat`,
  `TestSessionCreateWithEndpointSyncsTheProject`,
  `TestSessionCreateEndpointRefusals`.
- `internal/endpointagent/fs.go` + `internal/endpointproto/methods.go` -
  `fs.list`'s `dirs_only` / `skip_hidden` options and the resolved path,
  truncation, repo and link fields; `internal/endpointagent/fs_list_test.go` -
  `TestFsListDirsOnly`.
- `internal/remoteui/api_endpoint_browse.go` - the web bridge seat; tests
  `TestAPIBridgeEndpointBrowseForwardsTheThreeFields`,
  `TestAPIBridgeEndpointBrowseRefusesBeforeTheDaemon`,
  `TestAPIBridgeEndpointBrowseCarriesTheDaemonRefusal`, and
  `TestWebDaemonMethodsMatchTheBridge` for the allowlist derivation.
- `.yazi/rig/e2e/e2e.py` - the `endpoint_folder_pick` cell: browse tulip, pick a
  folder, start a chat there, check the turn runs in it with no sync, and the
  listing timings in "Speed".
