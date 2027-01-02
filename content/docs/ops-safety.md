# Ops safety: shutdown, daemon replacement, and the bash tool boundary

Three behaviours make a daemon's life and death explainable. All three exist
because a daemon that vanished looked like a crash: it logged nothing, nothing
recorded why, and nothing stopped the command that killed it. Two more bound what
a tool can do to the machine it runs on: a detached child cannot hold a call open
past its timeout, and a chatty background command cannot fill the disk.

## A daemon says why it stopped

Every exit path records a `ShutdownCause` and writes one line to the daemon log
(`<state>/daemon.log`):

```
Yazi daemon shutting down: cause=signal signal=terminated
Yazi daemon shutting down: cause=request client=yazi-shutdown pid=51234
```

- `cause=signal` names the signal that arrived. `signal.NotifyContext` discards
  which one it was, so the serve loop keeps the channel and reports it.
- `cause=request` names the client that sent `daemon.shutdown`: the `client_id`
  it declared at handshake and, where the transport can report one, its pid
  (`SO_PEERCRED` on Linux, `LOCAL_PEERPID` on macOS and the BSDs). A TCP peer has
  no peer credentials, so it reports the client id only.
- `cause=unknown` means the server stopped without recording anything. That is a
  bug in the caller, and it is reported rather than hidden.

The same cause is written to the database as a `supervisor-stop` incident event,
so `yazi incident` still explains the shutdown after the process is gone:

```sh
yazi incident --since 1h
```

A `supervisor-start` event already existed; a pair of them across a restart is
what `yazi incident` reads as an update restart. `supervisor-stop` now closes the
pair.

## A mismatched daemon is never replaced silently

A client whose runtime revision or sandbox configuration differs from the live
daemon's refuses to touch it:

```
yazi: a running daemon (pid 51234) at /…/daemon-v2.sock does not match this
client: daemon configuration openai/gpt-5 sandbox="seatbelt", want …; it was NOT
stopped because it may be serving another session - re-run with
--replace-daemon to stop it and start this one
```

The old behaviour stopped the daemon and started its own. That discarded every
open session, in-flight turn and pending permission request on the old daemon,
with no warning and no record — the only visible effect was that the other
client's work was gone.

`--replace-daemon` is the explicit opt-in. It stops the mismatched daemon over
the connection that already completed its handshake (so the shutdown record
names this client) and then starts a replacement.

`YAZI_SOCKET_PATH` still selects an isolated socket, which is how a test or a
second runtime avoids the question entirely.

## The bash tool refuses to signal its host

The bash tool runs unsandboxed on the host, in the daemon's own process tree.
Nothing in a shell stopped `kill -9 $(pgrep yazi-runtime)` from killing the
daemon that was hosting the turn, and because the daemon logged nothing, the
result looked like a crash.

Before a command runs, the tool checks it against the processes it must not
signal:

- **this process** — the one running the command;
- **its ancestors** — the daemon is one of them;
- **the daemon binary** — anything whose executable is `yazi-runtime`.

A `kill` naming one of those pids, or a `pkill`/`killall` whose pattern matches
one of those names, is refused with an error the model can read:

```
refusing to run "pkill yazi-runtime": it would signal "yazi-runtime", which
matches yazi-runtime (pid 51234). The bash tool runs on the host in the daemon's
own process tree, so this would kill the runtime serving this session. Target
the specific process you mean, or use a different approach.
```

`pkill -f` is matched against the full command line where the platform exposes
it, and `kill -9 $(pgrep …)` / `$(pidof …)` are resolved against the guarded set
rather than executed. A signalling command whose text names `yazi-runtime`
anywhere is refused too, which is what catches the computed-target loop
(`for p in $(ps aux | grep yazi-runtime …); do kill $p; done`) and `| xargs
kill`. Ordinary process management is unaffected: a command that signals a
process it started itself still works.

`internal/procguard` is the one implementation, and two callers use it: the
`bash` tool and the host process manager that the Python kernel's `bash()`
helper runs through, so the kernel's shell cannot reach the daemon the tool
refuses to signal.

### A test binary is never started as the daemon

`connect()`, the restart path and managed updates start `os.Executable()`
detached to replace a mismatched daemon. Under `go test` that is the test
binary, which ignores `daemon serve …` and runs the whole suite in the
background against the developer's real state — an orphan that outlived the
test and stopped the live daemon twice. `refuseTestBinaryDaemon`
(`cmd/yazi-runtime/daemon_spawn_guard.go`) refuses any executable whose name
ends in `.test`/`.test.exe`, and the `cmd/yazi-runtime` test binary exits if it
is ever launched as `daemon …`.

### This is a guard, not a sandbox

It reads the command text. An obfuscated signal — a script written to disk and
then executed, `eval` of a computed string, a compiled helper making the syscall
directly — gets past it. The real containment is the sandbox backend
(`docs/sandbox.md`); this stops the accident that actually happened. A host-mode
session has no sandbox, so this guard is the only thing between an agent's
`pkill` and the runtime.

## A tool's timeout holds even when a child detaches

`bash` runs a command in its own process group and kills the group on
cancellation, but a child that leaves the group (`setsid`, a daemon that forks
away) keeps the inherited output pipe open. Copying output ends only when every
holder lets go, so the tool used to wait for that child: the `timeout` argument
and the caller's cancellation were both ignored, and `sleep 8 & echo hi` blocked
for eight seconds.

Two bounds close it. `cmd.WaitDelay` caps the wait for the pipes once the
command itself has exited, so a detached grandchild cannot hold the call open;
and the cancellation path waits at most that delay after signalling, so a child
that never received the signal still cannot wedge the caller. A command that
exited while a descendant kept the pipe is reported as a normal exit with
`detached: true`, not as a failure. The sandboxed and remote backends apply the
same `timeout` to their own execution.

## A tool's output is bounded on every backend

The local `bash` tool always kept only the last 64 KiB of a command's output,
with a marker naming what it dropped. The other two backends did not: a command
on an SSH endpoint returned every byte `Manager.Output` handed back, and a
sandboxed command returned every byte its instance buffered - the Seatbelt
instance kept a plain `bytes.Buffer`. A `yes` in a remote or sandboxed session
therefore grew the daemon's memory until it was killed, and the endpoint's own
log file on disk is not what the daemon was holding.

All three now apply one rule (`toolout.Buffer`): the result carries at most 64
KiB, the tail rather than the head, and a leading
`[output truncated: N earlier bytes omitted]` when anything was dropped, with
`truncated: true` and `dropped_bytes` in the metadata. A command under the limit
is returned verbatim with no marker. The streaming sink still sees every byte, so
live progress in the UI is unaffected; only the copy that enters the transcript
is bounded. Because a backend's own buffer may trim before the tool sees it (the
Seatbelt instance keeps its last 64 KiB), the sandboxed tool counts the bytes it
streamed and adds the difference to what its own buffer dropped, so a `yes` is
reported as truncated even when the instance already threw the head away.

A `read` on an endpoint is bounded before the transfer, not after it. The
endpoint program stops at `file.MaxReadBytes` (8 MiB), the same bound the local
tool applies, so reading a 2 GiB log over ssh moves 8 MiB instead of 2 GiB, and
the result reports `partial: true` with `max_read_bytes`. Because only the
endpoint can see the file it read, the program prints one `@@yazi-read` line
first: the resolved path and the file's line count. That is what lets a remote
or sandboxed `read` report the same `path`, `start_line`, `end_line` and
`total_lines` the local tool reports instead of only `truncated`.

## A remote process is addressed by its own id, and its failures are projected

An SSH endpoint runs the same process contract as the local and sandboxed
backends (`internal/process/remote`), and three of its rules are security rules
rather than conveniences.

**The id is validated before it becomes a path.** Every session on one endpoint
shares `<RemoteStateDir>/execution/<session>`, and `process.*` takes the id
straight from the model (`hostschema` allows 256 bytes of any character). The
endpoint programs build `<dir>/<id>.json` from it, so an unvalidated id was a
path component: `../<other-session>/<id>` let one session read another's record
and output, and then kill another's process with `Kill` answering `nil`, so
`process.kill` said `{"killed": true}`. `remote.validID` now accepts exactly 32
lowercase hex characters and nothing else, in one place (`Manager.call`, which
every read, poll and kill goes through), and answers `process.ErrUnknownProcess`
otherwise - the same rule `sandboxed.validID` enforces. `List` drops a record
whose name is not one of the manager's ids, so `Recover` cannot adopt one.

**A transport timeout is not a caller deadline.** `process.wait` reads
`context.DeadlineExceeded` as "the caller's wait expired, the process is still
running and was left running". The call-timeout branch used to wrap both
`process.ErrUnavailable` and `context.DeadlineExceeded`, so one slow ssh poll made
`process.wait` answer `timed_out: true` for a backend that never answered - with
no `timeout_seconds` in the request at all. The cause is now a distinct
`errCallTimeout`, so "the endpoint did not answer" and "the caller stopped
waiting" are different values and no caller has to order two `errors.Is` checks
correctly. A caller's own deadline still arrives as itself.

**Every endpoint failure is one line, and every transport failure is projected.**
Each endpoint program wraps its whole body in `try`/`except` and answers exit 46
with one line of JSON, mapped to `process.ErrUnavailable` with the reason. Before
that, a corrupt record, a permissions error or a missing interpreter printed a
Python traceback and the fallback shipped it to the model verbatim. A raw ssh
failure (exit 255, or no ssh binary) used to reach the model as ssh's own stderr -
host name, port and banner text; it is now `process.ErrUnavailable` with only the
class of failure named (`TestRemoteTransportFailureIsProjected`).

**A transient outage does not orphan a process.** The watcher used to end on any
`Await` error, so one failed poll dropped the completion notice: the session was
never woken for that command, and `RunningCount` had already fallen to 0, so the
settings guards no longer saw it either. It now retries `process.ErrUnavailable`
at `RetryInterval` and ends only on a terminal result, an unknown id, or `Close` -
the same rule `sandboxed.Manager.watch` follows. `Await` retries a transient
failure a bounded number of times (`maxAwaitFailures`) and resets the count on
every successful read.

**Remote `bash` never abandons a command it started.** A poll that failed with a
transport error returned the error alone, so the command kept running on the
endpoint and the result named no `process_id` - the agent could neither find nor
stop what its own tool had launched. It now retries `process.ErrUnavailable` a
bounded number of times and, when the endpoint stays down, kills the command and
answers metadata naming `process_id`, `killed` and, when the kill could not be
proven, `kill_error` (`TestRemoteBashNeverAbandonsAStartedCommand`).

## Background process output is bounded on disk

`bash(background=True)` and the kernel's `process.start` write the combined
output to `<state>/processes/<session>/output/<id>.log` (the durable journal's
own layout, `internal/process/durable/journal.go`), and a later
`process.output` reads that file. A session on an SSH endpoint keeps the same
shape on the endpoint instead, under `<RemoteStateDir>/execution/<session>`:
`<id>.json` is the record and `<id>.log` the output. The in-memory ring was
always capped; the file was not, so a build server or a `yes` filled the disk and
nothing ever deleted it. The journal directory itself holds
`metadata/<id>.json` (the record), `output/<id>.log` (the artifact) and
`owner.lock` (the single-owner lock below); collection removes the first two and
never the lock.

- **The artifact is capped** (`process.DefaultArtifactMaxBytes`, 8 MiB): the
  first quarter of the budget is kept, the rest is a rolling tail, and the file
  ends with a marker naming how much of the middle was dropped. `Status.Truncated`
  is true when either the ring or the artifact truncated.
- **Finished handles are collected.** `processruntime.Open` passes the session's
  `Retention` (24 h) to the handle manager, which starts the reaper that drops a
  finished handle and its ring. The same tick calls `journal.GC`, so the durable
  record and its artifact go too. Before this, `Retention` reached the journal
  but not the manager, and the journal only collected at `Open`.

`process.kill` on a record recovered from the journal signals the recorded pid
only after proving that pid still runs the recorded command, and reports an
error when it cannot prove it. A pid is not an identity: after a restart it may
belong to something else entirely. Two answers are not errors: a process that is
already gone is the goal the kill exists for, so it returns `nil` (a second
`handle.kill()` after a restart must not raise), and a record written before the
command was tracked says so - "recorded before command tracking; verify by hand"
- instead of claiming the pid runs something else.

"Gone" is a claim about the kernel, not about what this process can read. It is
answered only for a pid the kernel no longer has (`kill(pid, 0)` says `ESRCH`) or
for a zombie, which still answers `kill -0` but runs nothing. Everything else is
"cannot verify", and a kill that cannot verify refuses instead of reporting a
success it did not have:

- **A live process with no command line.** A kernel thread has none at all, and
  a process that rewrote its own argv - `setproctitle`, which ssh-agent, nginx
  and postgres all use - leaves nothing but NUL bytes. Both are errors. Folding
  the empty line into "gone" made `process.kill` answer `{"killed": true}` for an
  ssh-agent that was still running.
- **A pid this process cannot see.** `/proc` hides a live pid for reasons that
  have nothing to do with the process: `hidepid=2`/`invisible`, `ProtectProc`,
  a chroot or a container without procfs. The kernel is asked instead, so a
  hidden pid is an error naming the unreadable entry rather than a silent
  success. The same rule covers a `ps` that exits non-zero on a platform without
  `/proc`.
- **A descendant the kill walk can see only by name.** The kill walks the
  process tree down from the recorded pid. A descendant it reaches through its
  parent's `/proc` children file whose own signals are denied (`EPERM`) and
  whose own stat is unreadable (`hidepid=2`, an LSM) can be proven neither
  alive nor dead, and reading the failed signal as death used to report a kill
  that left it running. Such a descendant counts as alive, so the kill keeps
  signalling and ends with the not-killed error - the same verdict the walk's
  gone rule hands a pid it cannot confirm
  (`TestKillRefusesALiveDescendantWhoseStatIsUnreadable`).

The identity check is the command line alone. The record's start time is a wall
clock and `/proc` counts ticks since boot, so comparing the two would refuse to
kill the process's own children after a suspend or an NTP step moved one against
the other; `ps` has no parseable start time at all. A pid that was recycled onto
a process with the same command line is therefore not caught, which is the limit
of this check and was already the behaviour before it.

`Status.OutputBytes` is the number of bytes the process produced, recorded in the
journal at completion (`runtime.Manager.observe`). It used to be the size of the
artifact file on the journal path, so a 200 000-byte command under a 1 KiB
artifact changed meaning across a restart. The artifact is a bounded window; the
byte count is not.

### One journal directory, one owner

`durable.Open` takes an advisory `flock` on `<dir>/owner.lock` and holds it until
`Close`, and a second `Open` over a live directory is refused with
`durable.ErrLocked` instead of marking the first owner's running records
orphaned. Before the lock, the endpoint switch (`session_settings.go`) opened the
new manager over the same directory while the old one was still running, so the
new journal recorded "process owner stopped before recording completion" for
processes that were still alive and the two journals disagreed about them
forever. The switch now closes the old manager before it opens the new one, and
closes a new manager it did not install on every path that returns early.

A record file that cannot be parsed is quarantined - renamed to `.corrupt` and
logged - rather than failing `Open`, which used to make one bad file an
unstartable session. Records written before `Command` existed still load; they
are the ones `Kill` refuses to guess about.

A filesystem that cannot `flock` at all - NFS without `lockd`, some FUSE mounts,
a read-only or `noflock` mount, where `flock` answers `ENOLCK`/`EOPNOTSUPP` - is
*not* another owner. It used to be reported as a lock failure, so every session
on such a state directory could not be activated at all. The journal now runs
without the lock there and logs one line per directory naming the reason; the
single-owner rule is then unenforced, exactly as `lock_other.go` documents for a
platform without `flock`. `ErrLocked` stays reserved for the case a caller can
act on: another manager holds the directory.

`runtime.Manager.Start` registers a process with both of its owners - the live
handle map and the journal - inside one critical section that `Close` shares, and
`Close` sets `closed` under the same lock before it kills and waits. A start
therefore either finishes registering before `Close` begins waiting, or is
refused with `ErrClosed`; there is no window in which an observer goroutine is
added after `Close`'s `Wait` returned. That window used to lose the terminal
record (the next `Open` reported a process the manager had killed as an orphan
with no exit code) and deliver `OnTerminal` after `Close` returned, which is a
wake submitted to a session that had already been torn down. `Close` also answers
the same thing on every call, and a second caller waits for the first instead of
being told "nothing of mine is running" while it is still killing.

## "Killed" means observed dead

The local manager's `Kill` used to return as soon as the `SIGKILL` to the
process group was delivered, so a caller that reported "killed" could read
`Status` a moment later and still see `running` - and `Close`, which kills what
it owns, discarded the error entirely. Both now wait for the exit they caused:
`Kill` returns nil only once the reaper has recorded the terminal state (and,
for a group whose leader exited while a daemonized child held the output pipe,
once the whole group is gone), and `process.ErrNotKilled` when it could not
observe that in time. `Close` returns the kills it could not prove instead of
`nil`, because leaving a process behind is exactly what it must not report as a
clean shutdown.

The caller's context bounds the observation, never the signal: a cancelled
`!!`-style wait still stops its command, and reads `ErrNotKilled` when the wait
was cut short. `Await` answers the same way in reverse - a terminal process
returns its result even when the context is already done, so `process.wait`
with a tiny timeout no longer reports `timed_out` for a command that finished.

The sandboxed manager (`internal/process/sandboxed`) makes the same promise
inside the sandbox, and it needed the same fix. Its kill script claimed to check
that the recorded pid still was the process it started, but it read field 1 after
the last `)` of `/proc/<pid>/stat` - the *state* letter, which is `S` for every
live process - and only asked whether it was non-empty, so the check always
passed; the manager recorded no command and no start time, so there was nothing
to compare. A record whose pid had been recycled killed an unrelated process.

The launcher now fingerprints the pid it just took and writes it to
`<id>.ident` next to the pid: field 20 of `/proc/<pid>/stat` after the comm field,
which is the process start time in clock ticks, or `ps -o lstart=` where `/proc`
does not exist. `Kill` compares that fingerprint with the pid's fingerprint now
and refuses with `process.ErrNotKilled` - signalling nothing - when the file is
missing, unreadable, or different. The start time is also written to `<id>.start`,
so a manager opened over a directory another manager wrote can still report
`Status.StartedAt`.

A kill that cannot see the process tree is a refusal, not a success. The
sandboxed kill script finds a command's descendants from three sources, in this
order: the `/proc/<pid>/task/<pid>/children` file where the kernel provides it
(one read, but it answers for one thread only - a child forked by a non-main
thread is listed in that thread's file, not the main thread's); a scan of the
`/proc/<pid>/stat` table, where every process names its parent, built with
nothing but shell builtins; and `ps` with `awk`. A pid that is already gone is
not a blind case: it cannot fork any more, and the children the walk saw in
earlier rounds are signalled individually, so the kill can finish. "Gone" is
only trusted for a pid the script has reached itself - it signalled it
successfully, `kill -0` answered for it, or its own `stat` was readable - because
`kill -0` fails the same way for a live pid whose signals are denied (EPERM); a
pid the walk knows only by name in a children file, and can neither signal nor
read, keeps the blind refusal. The aliveness check makes the same promise from
the other side: a failed `kill -0` is death only when the pid's own `stat` is
unreadable too, because a readable `stat` means the pid still exists and its
state field says whether it runs - so a live descendant whose signals the
sandbox may not send (a setuid-root helper it launched, say) is never counted
dead, and the kill refuses with `process.ErrNotKilled` instead of reporting a
success it did not have
(`TestKillRefusesALiveDescendantWhoseSignalsAreDenied`). The stat table is scanned once per round, not once
per pid, and only when some pid needs it. (Reading a
dead pid as blind made a kill that had already worked refuse itself in images
without procps: the second round of the walk found no children file for the
corpse and reported the tree unenumerable.) The walk is blind only for a pid
that is still alive and whose descendants no source can enumerate - no `/proc`
children file, no readable `/proc` stat table, and no `ps` or `awk` in the
image; a `ps` that exits non-zero even after printing part of the table; or a
`ps` that prints no rows; or a `ps` table that does not list the pid at all
(another pid namespace, hidepid), which says nothing about its children. Then the script signals what it can see and returns
`process.ErrNotKilled`, saying the sandbox could not enumerate the tree, so the
caller reports "not killed". A container always mounts `/proc`, so with this
table scan a kill is provable in an image without procps; in an image without
`/proc` at all, install procps (`ps` and `awk`) to keep kills provable. The
native Seatbelt backend on macOS does not use this script. Proven by
`TestKillWalksTheStatTableWhenTheChildrenFileIsMissing`,
`TestKillRefusesAGonePidItNeverSignalled`,
`TestKillRefusesALiveDescendantWhoseSignalsAreDenied`, `TestKillStatMapRunsOncePerRound`,
`TestKillPsWalkIsBlindForARootTheTableDoesNotList`,
`TestKillRefusesWhenProcIsUnusable`, `TestKillReportsABlindWalk` and
`TestKillTreatsAnUnreadableProcessTableAsBlind`
(`internal/process/sandboxed/kill_internal_test.go`).

The native Seatbelt manager compares `StartOptions.Cwd` with the policy
workspace after `filepath.EvalSymlinks` on both sides. It used to compare the
strings, and `OpenSeatbeltProject` stores the workspace resolved, so every
background command for a project under `/tmp` or a symlink (on macOS `/tmp` is
`/private/tmp`) was refused and `bash(background=True)` could not start at all.

## Log files are capped

Four logs live in the state directory: `daemon.log`, `store.log` (yazi-store),
`web.log` (yazi-web) and `compaction.log`. Each is capped at 10 MB with one older
copy beside it (`daemon.log.1`, ...): `internal/logfile` (`TestOpenRotatesAnOversizedLog`,
`TestOneRotatedCopyOnly`).

The daemon, yazi-store and yazi-web write their log through the descriptor they
were started with, so their log is checked when the process starts: one already
over the cap becomes `<name>.1` and the process starts a fresh file
(`TestStartDaemonRotatesAnOversizedLog`, `TestStartExecCapsTheStoreLog`,
`TestStartExecRotatesAnOversizedWebLog`). `compaction.log` is written by the
daemon itself and rotates as soon as a write would cross the cap
(`TestCompactionDiagnosticRotatesAnOversizedLog`).

What is no longer logged, because it said nothing on every turn or every
second: the skipped outputs of one notification are one line, not one per output
(`TestNotifyDispatchAggregatesSkippedOutcomes`); yazi-web does not log the
daemon's status probe (`TestAccessLogSuppressesTheStatusProbe`); yazi-store does
not log `/v1/health` and logs an empty change-feed poll once a minute
(`TestAccessLogSuppressesHealthAndThrottlesKeepalives`).

## Database maintenance

`yazi db` runs store maintenance against the local database without a daemon:

```sh
yazi db status                      # file and WAL size, and what a rebuild would free
yazi db checkpoint                  # flush and truncate the write-ahead log
yazi db vacuum [--full]             # give free pages back, or rebuild the whole file
yazi db prune --older-than 30d      # dry run: reports what would be deleted
yazi db prune --older-than 30d --yes
```

`--older-than` (and `--since`) take Go durations plus `d` and `w`: `7d`, `2w`, `1d12h`, `720h`
(`cliinput.ParseAge`). Months and years are refused, because their length is not fixed.

`prune` deletes whole conversations, so it requires `--older-than` and is a dry
run unless `--yes` is passed. It prints the counts and the session ids either
way. `--keep-session <id[,id…]>` exempts sessions, `--dry-run` forces the report
even with `--yes`, and expired command receipts and prompt receipts (7 days)
and session leases (24 hours) are pruned by default. A prompt receipt is the
record that lets a `session.prompt` retried with the same `request_id` return
its first answer instead of queueing the prompt twice (see "Sending a prompt
exactly once" in [plugin-api.md](plugin-api.md)); the report counts them
separately as "prompt receipts".

With a conversation go the files of its [background
jobs](subagents.md#when-a-background-process-is-lost), in `processes/` in the state
folder, and its [saved Python variables](saved-chat-states.md), in `artifacts/`. With
`--db`, those files stay for the moment, because that database may be a copy; yazi deletes
them later.

Prune's steps (sessions, then receipts, then leases) commit separately, so a
failure in a later step leaves the earlier ones done. The command prints the
partial result with a `partial prune:` note and then the error, so a user always
learns which conversations were already deleted.

Only *finished* command receipts (`succeeded`, `failed`) are ever pruned. An
`in_progress` or `pending_event` receipt is a command a client may still retry,
and deleting it makes that retry run the command a second time instead of
replaying the recorded result. The daemon's own per-command prune is bounded to
a few hundred rows and the per-start lease collection to a hundred, so neither
adds a table scan to a hot path; `yazi db prune` is what removes the rest.

A prune is safe to run against a live daemon. Two things protect a session that
is in use: the command adds every session holding a live lease (the daemon
renews a lease every ten minutes for each session it is serving) to the keep
set, and it chooses and deletes in one write transaction, so a session that
somebody resumes at that moment either survives or was not there any more
(`TestPruneDoesNotDeleteASessionResumedWhileItWaits`).

The conversations are gone from every list and search at once. Their messages
take longer, because each has to leave the search index too: they go in short
steps, and a running yazi saves in between. The command returns when the last
one is gone. If you interrupt it before that, nothing comes back: it says that
messages still take space, and yazi deletes them the next time it runs
(`internal/store/session_delete.go`, `TestPurgeGoesOnWhereItStopped`). What the
conversations cost stays on the [Usage page](usage.md#every-call-counted-once).

`checkpoint`, `vacuum` and `status` change no rows and need no confirmation.

### Getting space back

The easiest way is the [Storage page](storage.md) in Settings: it shows what takes the
space, deletes chats, subagents and files you choose, and makes the database smaller at
the next start. The commands below do the last part by hand.

When yazi deletes something, the database file does not get smaller. The space stays inside
the file as *free pages*, and new messages use those first. A file with free pages is healthy,
and it does not grow until they are used up. There are two ways to give the space back to the
disk, and `yazi db status` says which one fits
(`TestDBStatusShowsWhatARebuildFreesAndNeeds`).

**`yazi db vacuum`** cuts the free pages off the file
(`TestIncrementalVacuumGivesBackEveryFreePage`). yazi can keep running: the command works in
short steps, and yazi can write between two of them
(`TestIncrementalVacuumLetsOthersWriteInBetween`). It only works when the status line says
`auto_vacuum 2`. A database made by an old release says `auto_vacuum 0`: there this command
frees nothing, and tells you so. One full rebuild changes the database to `auto_vacuum 2`, and
from then on `yazi db vacuum` works (`TestDBVacuumSaysWhenAnOldDatabaseNeedsARebuild`,
`TestFullVacuumAdoptsAutoVacuumOnALegacyFile`).

**`yazi db vacuum --full`** rebuilds the file: it writes everything that is still in use into a
new copy, without the free pages. It is worth it when status shows `auto_vacuum 0` and a size
you would like to have back on your disk. It is not worth it for a few MB, or when the disk has
plenty of room: yazi uses the free pages by itself.

- **yazi has to be stopped**, because nothing else can write to the database during a rebuild.
  The command refuses while a daemon is serving sessions
  (`TestDBVacuumFullRefusesWhileADaemonIsServing`), and yazi never starts a rebuild by itself
  (`TestOnlyDBVacuumFullRebuildsTheDatabase`).
- **It needs free disk space for a while**: about twice the size of what stays in the file, free
  pages not counted (`TestRebuildSpaceCoversWhatVacuumWrites`). One copy goes to the folder for
  temporary files, a second one to the write-ahead log beside the database. The command checks
  this first. When the space is not there, it says how much it needs and how much is free, and
  leaves the file as it is (`TestDBVacuumFullChecksTheFreeDiskSpaceFirst`).
- **If the disk is too full**, put the temporary copy on another disk, for example
  `SQLITE_TMPDIR=/Volumes/Big yazi db vacuum --full`. Each disk then needs only its half
  (`TestRebuildNeedsAreCountedPerDisk`, `TestSQLiteTempFolderIsWhereVacuumWrites`).

An example; the numbers are made up. First look:

```console
$ yazi db status
/home/you/.local/state/yazi/agent.db: status bytes 12500000768 -> 12500000768, wal 0, free pages 708008, auto_vacuum 0
A rebuild would free at least 2.9 GB.
It needs 20.2 GB of free disk space in /home/you/.local/state/yazi while it runs; 45.0 GB is free there.
To get the space back, stop yazi and run `yazi db vacuum --full`.
```

Then let running work finish, stop yazi, and rebuild:

```console
$ yazi shutdown
$ yazi db vacuum --full
/home/you/.local/state/yazi/agent.db: vacuum bytes 12500000768 -> 9500000256, wal 0, free pages 0, auto_vacuum 2
The rebuild freed 3.0 GB.
It needed up to 20.2 GB of free disk space in /home/you/.local/state/yazi while it ran.
```

Look again, and start yazi as usual:

```console
$ yazi db status
/home/you/.local/state/yazi/agent.db: status bytes 9500000256 -> 9500000256, wal 0, free pages 0, auto_vacuum 2
A rebuild would free next to nothing: the file has almost no free pages.
It needs 20.0 GB of free disk space in /home/you/.local/state/yazi while it runs; 48.0 GB is free there.
```

The rebuild freed a little more than status promised, because it also packs pages that were
only partly filled. That is why status says "at least".

`checkpoint` and `vacuum` report a busy checkpoint as an error ("another
process is reading the database; retry when it is idle") instead of claiming
success: a reader can hold the write-ahead log back, and the log then keeps its
old size.

These commands open the configured database directly. SQLite serialises access
through the WAL, so a concurrent daemon is safe for everything except `--full`.

### The write-ahead log

New data goes into `agent.db-wal` first and from there into `agent.db`. SQLite uses the start of that file again only
when nothing is reading it, so reads that never leave a gap would make it grow until the disk is full. When it passes
256 MB, yazi therefore holds new writes back for a moment (at most 2 seconds), waits for the reads that are running,
and empties it (`TestLogStaysSmallBesideReadsThatTakeTurns`, `TestLogRestartsBesideAnotherProcess`).

One read that does not end, for example a `sqlite3` shell left inside a transaction, cannot be waited out. Saving goes
on and the log keeps growing; after five minutes `daemon.log` says so
(`TestLogKeeperBesideAReadThatDoesNotEnd`):

```
yazi: the database's log (/home/you/.local/state/yazi/agent.db-wal) is 1.4 GB and cannot be emptied: something has been reading the database for a long time
```

### Statistics and shutdown

Closing the database no longer analyzes it. Close used to run `PRAGMA optimize`;
on a large database that takes seconds, it was cut off after two, and the next
close started the same work over. Shutdown now only checkpoints the
write-ahead log, with the whole budget for that.

The daemon refreshes SQLite's planner statistics itself, in the background,
and only while it is idle: no turn running, and two minutes without session
activity. A pass runs at most once a day and only after the database grew by at
least 64 MB (or 5% of the size at the last successful pass, whichever is
larger). Each table is analyzed in its own short transaction with a bounded
sample (`analysis_limit`), so a turn that starts in the middle waits for one
step, not for one long `ANALYZE`. A pass interrupted by shutdown or by a busy
database is tried again the next day; a completed one is not due again.
The `yazi db ...` commands above never start it. The code is
`internal/store/optimize.go` and `internal/app/store_optimize.go`.

### `yazi doctor` exits non-zero when it finds a real problem

`yazi doctor` prints its report and then, if any check came back with severity
`error`, exits 1 with `yazi: doctor found errors in <check>, …` on stderr
(`cmd/yazi-runtime/ops.go`, `doctorFailureSummary`). The report is printed
either way, so a run that fails still says what it found. `--json` is no
different: the JSON is valid and complete, and the exit status is still 1, so a
script can parse the checks and branch on the status in one call.

The predicate is `diagnostics.DoctorReport.Healthy()` — no check at severity
`error` — so a `warning` (a sensitive state file readable by other users, an old
but live artifact) never fails the command. Two checks can reach `error`:

- `state_permissions` — the state directory is group- or world-reachable.
  `--fix` chmods it to 0700 and the check becomes `ok`.
- `runtime_manifest` — a `*manifest*.json` anywhere under the state directory
  does not parse. `--fix` does **not** repair this one: a manifest it cannot read
  is not something it can safely rewrite, so the report keeps the error and the
  command keeps exiting 1.

The exit status is computed from the report *after* the fixes, so
`yazi doctor --fix` on a merely over-permissive state directory exits 0 and says
it fixed it.

This is the one command whose exit status is a health signal rather than "did
the command run", which is why it is worth knowing before wiring it into a
script: `yazi doctor && yazi` starts the TUI only on a clean report.

### Single writer, and the lock order that depends on it

The store assumes one process writes the database at a time: the daemon owns it
for its lifetime, and `yazi db` is a second writer only while the daemon is idle
or absent.

The single-instance guard is the advisory `flock` on `$STATE/daemon-v2.sock.lock`,
which dies with the inode and is not refreshed, so its mtime says nothing about
whether the daemon is alive. `yazi doctor --fix` therefore never judges a
`*.lock` by age: it tries `flock(LOCK_EX|LOCK_NB)`, and treats the lock as live
when the attempt fails, when the answer cannot be established, or when the
socket the lock guards is still accepting connections. Only a lock nobody holds
is reported and removed. Deleting a live lock would let a second daemon flock a
fresh inode and own the same state directory and database.

Every spec mutation takes the `specs` row's write lock first — the no-op
`UPDATE specs SET revision=revision` in `mutateSpec`, which is load-bearing and
must not be "cleaned up" — and only then touches `spec_tasks`. The task-state
path (`mutateTaskAction`) takes `spec_tasks` first and only *reads* `specs`,
which takes no write lock in WAL mode, so the two orders are compatible today.
An event that needed to write `specs` after taking `spec_tasks` would invert
them, and two processes could then each hold one row's lock: SQLite fails one
immediately with `SQLITE_BUSY` (its deadlock detector does not invoke the busy
handler), so the result is a spec mutation that silently did not happen. Keep
the order `specs` → `spec_tasks`, or move the work out of the transaction.

## Two processes write `auth.json`

`auth.json` in the state directory has more than one writer: the daemon owns it
and rewrites it on every token refresh, and `yazi login` / `yazi logout` write it
from the CLI process. `auth.Store` therefore takes an advisory lock on
`$STATE/auth.json.lock` (the same `flock` the account vault and the MCP account
store use) around the whole read-modify-write in `Set` and `Delete`, and around
the merge in `Save`. The lock file is private (0600), is created on demand, and
the store never removes it: unlinking an advisory lock would let two processes
lock different inodes.

Readers do not take it. A write replaces the file with a rename, so a reader sees
either the old file or the new one, never a partial write.

Which `auth.json` a process writes is decided by `YAZI_STATE_DIR`, and a confined
run (`--no-session`, `--session-dir`) republishes that variable with its private
root, so a `yazi login` it starts writes the private copy. A child that resolved
the persistent directory instead would write your real store while the run's own
copy stayed empty; `internal/config`'s `publishConfinedPaths` is what prevents
that, pinned by `TestConfinedRunRepublishesItsPaths`.

`Save` merges the credentials it is given into the file instead of replacing it,
because its callers read the file, change it and write it back: writing the
caller's map verbatim discarded whatever another process stored in between, which
is how a CLI login used to be lost. Removing a provider is `Delete`'s job. A
writer that cannot get the lock within five seconds fails with
`auth.ErrStoreBusy` rather than silently dropping the credential.

## The operator's key never touches the stored credential

`--api-key` (and `config.json`'s `api_key`) supplies the operator's own key for
the provider the daemon is pinned to, and only for that provider. Resolution
returns that key before it looks at `auth.json` at all, so a daemon started with
`--provider anthropic --api-key ...` on a machine that also holds a stored
Anthropic OAuth pair never exchanges that pair and never rewrites it: the request
authenticates with the key, and a token rotation for a credential nothing is
going to use is both a needless network call and a change to the user's stored
sign-in.

A credential store that cannot be read is reported as a store failure, not as a
missing credential. `auth.json` that is corrupt or unreadable surfaces as
`read the stored credential for provider "<name>": ...` instead of the generic
`<provider> is not set up: sign in ...`, because signing in again cannot fix a
file the daemon cannot read. The message names the provider and carries no
credential material. An absent credential is still "not set up", which is the
answer that tells the user what to do.

## Profiling

Moved to [Profiling](profiling.md): startup phase timings, `yazi daemon timings`,
`yazi daemon profile`, `YAZI_PROFILE_STARTUP`, and `GODEBUG=inittrace=1`.
