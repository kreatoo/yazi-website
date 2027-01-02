# Profiling

Measure a cold start or a slow daemon instead of guessing. Every tool here is opt-in
or free when unused, and none listens on TCP.

A start that takes four seconds has one cause and several suspects. Three knobs
answer which, and none of them listens on a network port: the daemon has **no
`/debug/pprof` HTTP endpoint**, because that endpoint serves `cmdline` and `env`
— the daemon's arguments and its whole environment — to anything that can reach
the port. Every profile here travels back over the unix socket the client
already authenticated on.

## The startup table is always recorded

`internal/profiling` records named spans for the phases a start actually has, and
the daemon prints them at `listening` only when one phase exceeded 250 ms or when
`YAZI_STARTUP_TIMINGS=1` is set. A fast start logs nothing; the table is still in
memory, and `yazi daemon timings` reads it back.

```sh
yazi daemon timings          # the table, with each phase's offset from process start
yazi daemon timings --json   # the same, machine-readable
```

```
Yazi daemon pid 10567, up 29ms
  PHASE                          START      DURATION
  runtime assets                 5.244ms    1.625283s
  store open (incl. migrations)  5.402ms    37.745ms
  service config                 5.418ms    6.016ms
  skills                         7.059ms    5.618ms
  service                        1.630584s  182.538ms
  listen                         1.813135s  262µs
  process recovery               1.813897s  354µs
  ready                          1.813795s
```

Offsets are from `profiling.Origin()`, a package-level `time.Now()` in
`internal/profiling/profiling.go`: package initialisation runs before `main`, so
the first span already includes the runtime's own startup and every package
`init`. A variable set in `main` would be later than that and would hide exactly
the part a cold start is usually about.

The spans in `serve` (`cmd/yazi-runtime/main.go`) are `runtime assets`, `store
open (incl. migrations)`, `skills`, `service config`, `service`, `listen` and
`process recovery`; `ready` is the instant the socket was listening. A span that
failed carries its error, so "store open failed after 3ms" is a timing too. The
recorder is stopped once the start is over, so a daemon that has been up for a
week holds a handful of spans, not one per request.

The TUI records the same shape — `exec (launcher + init)` from the launcher,
`launcher + init`, `connect daemon` (the dial or the autostart, which is where a
TUI start spends most of its time when it has to start a daemon), `snapshot`,
`first frame`, `composer ready` — and prints it **on exit**, never onto the
screen: the terminal is in raw mode and the alternate buffer, so a line written
mid-run would land inside the frame.

```
  phase                             start   duration
  exec (launcher + init)               0s     4.77ms
  launcher + init                      0s  1.761452s
  connect daemon                  6.465ms  1.751891s
  snapshot                      1.764319s    1.718ms
  first frame                   1.782034s         0s
  composer ready                1.782037s         0s
  ready                         1.782037s
```

Between `snapshot` (the attach) and `first frame` the table lists the steps a start walks
through, in order, so a slow start names its step: `theme`, `root build`, `keybindings`,
`preferences`, `terminal setup`, `boot snapshot` (the daemon's snapshot read, the only step that
waits on the daemon before the first paint), `image probe` (it never waits for the terminal's
answer) and `first render`. The loop reports the last four through
`Loop.SetStartupRecorder`; `TestTUITimingsAttachRecordsTheLoopStages`
(`cmd/yazi-runtime/tui_timings_stages_test.go`) and `TestStartupStagesAreRecordedInOrder`
(`internal/tui2/app/boot_usage_test.go`) pin them.

The first frame does not wait for usage. The daemon's snapshot returns without the usage
statistics; the context meter in the footer shows `◔ …` until they arrive a moment later, and then
fills in with the real numbers (cost and token counts included). If the read fails the placeholder
simply goes away. `TestFirstFramePaintsBeforeUsageStatsArrive` proves a one-second stats call
does not delay the first frame, and `TestFooterShowsTheUsagePlaceholderUntilTheStatsArrive`
(`internal/tui2/app/footer_branch_test.go`) proves the placeholder is what the first frame paints.
What each reading means, and why the numbers follow the branch you are on, is
[footer statistics](footer-statistics.md).

The two `exec`-shaped rows are the launcher and the runtime it exec'd into: they
are separate processes with separate origins, and the gap between them is the
point.

```sh
YAZI_STARTUP_TIMINGS=1 yazi
```

## A profile of the running daemon

```sh
yazi daemon profile cpu            # 30s by default
yazi daemon profile heap --seconds 5 --output /tmp/heap.pprof
yazi daemon profile goroutine      # instant: the goroutine dump as a profile
yazi daemon profile block --seconds 10
yazi daemon profile mutex --seconds 10
yazi daemon profile trace --seconds 5
```

`cpu`, `heap`, `goroutine`, `block`, `mutex` and `trace` are collected with
`runtime/pprof` and `runtime/trace` inside the daemon (`internal/profiling/
collector.go`), and the bytes come back to the CLI, which writes them 0600:

```sh
go tool pprof -top yazi-cpu-20261107-190359.pprof
go tool pprof -top -alloc_space yazi-heap-*.pprof
go tool trace yazi-trace-20261107-190359.pprof
```

The default output is `./yazi-<kind>-<timestamp>.pprof` in the working
directory. `--seconds` is bounded at 300, a profile is refused above 32 MiB
(JSON carries a byte slice as base64, so that is a 43 MiB frame under the
protocol's 64 MiB limit), and **one profile runs at a time**: a second request
gets `a profile is already being collected; wait for it to finish or let it time
out (running: cpu for 4s)`, rather than queueing behind a five-minute window.
`block` and `mutex` set their sampling rate for the duration of the collection
and restore it afterwards — a rate left on would make every later blocking event
or contended mutex pay for a profile nobody asked for. A client that goes away
cancels the collection instead of leaving the daemon profiling for the rest of
the window.

Both methods are `user-only` in the plugin surface: a plugin holding
`sessions:write` cannot read the daemon's stack or stop it to take a profile, and
the web bridge has no entry for either. `TestProfilingMethodsAreUserOnly`
(`internal/pluginapi`) pins the exposure;
`TestPluginCannotReadDaemonTimings` and
`TestCommandExecuteRefusesProfilingMethods` (`internal/app`) drive both plugin
doors.

## A profile from the very first instruction

`YAZI_PROFILE_STARTUP=<dir>` makes the process start a CPU profile and an
execution trace before anything else it does, and stop them a few seconds after
it is ready — so the profile covers package init, the runtime's own startup and
the first requests, which is the part no in-process instrumentation can reach.

```sh
# daemon: process start -> listening, plus 10s of steady state (the default)
YAZI_PROFILE_STARTUP=/tmp/yazi-startup yazi daemon serve --socket /tmp/s.sock --db /tmp/s.db
# the same window, shorter
YAZI_PROFILE_STARTUP=/tmp/yazi-startup YAZI_PROFILE_STARTUP_SECONDS=3 yazi

# TUI: process start -> first frame
YAZI_PROFILE_STARTUP=/tmp/yazi-startup yazi
```

The directory is created 0700 (an inherited wider mode is tightened) and the two
files are 0600, named for the process id so a restart does not overwrite the
previous run's evidence:

```
/tmp/yazi-startup/startup-cpu.pprof.<pid>    go tool pprof -top <file>
/tmp/yazi-startup/startup-trace.out.<pid>    go tool trace <file>
```

The variable is exported in a shell, so a command that is neither the daemon nor
the TUI inherits it. A process that never became ready removes its own empty
files on exit (`StartupProfile.Close`), and the files appear at process start but
stay empty until the profile stops, so wait for content rather than for the name.
`yazi daemon timings` reports the paths in `startup_profile` while a run is
active.

## Init costs: `GODEBUG=inittrace=1`

No profiler sees package `init` functions cheaply; the runtime can print them.
`inittrace` writes one line per package that has an `init`, with the time it took
and the bytes it allocated, to **stderr** — which for a daemon is
`<state>/daemon.log`:

```sh
# a daemon started in the foreground, so its stderr is the terminal
GODEBUG=inittrace=1 yazi daemon serve --socket /tmp/s.sock --db /tmp/s.db 2>/tmp/init.log
sort -k5 -n -r /tmp/init.log | head -20     # the slowest packages

# or the daemon the CLI starts for you, whose stderr is <state>/daemon.log
# (${XDG_STATE_HOME:-$HOME/.local/state}/yazi unless YAZI_STATE_DIR says otherwise)
GODEBUG=inittrace=1 yazi list
grep 'init ' "${YAZI_STATE_DIR:-${XDG_STATE_HOME:-$HOME/.local/state}/yazi}/daemon.log" | sort -k5 -nr | head -20
```

Each line is `init <package> @<startup offset> ms, <duration> ms, <allocated>
bytes, <allocations> allocs`. A package near the top of that list is a package
whose top-level work should be lazy.

## What starts after `listening`

`app.New` (the `service` phase) never waits on the network or on a plugin process. The
daemon sets `Config.DeferStartup`, and `Service.StartDeferred` (`internal/app/provider_adoption.go`,
`internal/app/deferred_start.go`) starts the slow work once the socket listens. It belongs to
the service's lifetime, so shutdown cancels it and `Close` waits for it.

| Work | When | If you need it sooner |
| --- | --- | --- |
| Plugin processes | in the background after `listening` | A plugin tool, command, hook, provider or method waits for the start (a few tens of milliseconds for a small plugin). Clients are told with `plugins.changed` when the plugins are ready and re-read the lists. |
| Model lists for stored logins and API keys | in the background after `listening` | The bundled or cached list answers until the real one lands; clients are told with `models_changed`. |
| The one provider an invocation pinned (`yazi -p ... --provider X --model Y`) | before the run starts | That is the only wait on the network, and only for that one provider. |

Each provider is asked **once** per start. The daemon's plan (`planProviderDiscovery`,
`cmd/yazi-runtime/provider_discovery.go`) asks `openai`, `opencode-go`, `commandcode`,
`nanogpt` and the configured compatible gateways; the service asks every other stored login
(ChatGPT, Anthropic, Mistral, Google, ...). The service skips whatever the plan owns.

`yazi daemon timings` splits the `service` phase so a slow start names its part:
`service: providers`, `service: knowledge and mcp`, `service: plugins` (about zero when
plugins are deferred) and `service: store`.

Measured on an isolated state dir with two stored logins that cannot reach the network
(requests through a proxy that holds each connection for one second), a clone of the
`mentions` plugin and one custom gateway:

| | before | after |
| --- | --- | --- |
| `service` phase | 46-55 ms | 1.6-3.2 ms |
| socket listening | 85-158 ms | 34-43 ms |
| requests to `api.openai.com` | 2 | 1 |

### A failed discovery is remembered

- A failed discovery (401, timeout) is remembered for 10 minutes per provider and
  credential in `<state>/catalog-cache/failures/<provider>.json`
  (`catalogFailureTTL`, `internal/app/catalog_cache.go`). The daemon's plan and the
  service's pass both read and write it. A different key or token retries at once; a
  success clears the marker.
- Stored credentials are discovered in parallel, each with `storedDiscoveryTimeout`
  (5 s), not serially with 30 s each.
- An OAuth refresh holds a per-provider slot, never a service-wide mutex
  (`refreshCredentialIfExpired`, `internal/app/provider_credentials.go`), so a hanging
  issuer cannot stall another provider's first prompt; a waiter honours its context.

### A login that expired is asked about once

When the issuer refuses a refresh token for good (`invalid_refresh_token` from ChatGPT,
`invalid_grant` from an OAuth provider), the stored credential is marked as needing a
login, in `<state>/auth-login-expired/<provider>.json`, by a digest of the credential. No
start and no request tries that token again, however long ago the last attempt was. You see
one line in the daemon log per start and the auth status shows the provider as stale:

```
yazi: ChatGPT login expired: run /login openai-codex
```

A prompt sent to that provider fails with the same sentence. Signing in again stores a
different credential, which lifts the block by itself; deleting the marker file does too.

Proven by `internal/app/boot_after_listen_test.go` (no network call in `New`, each provider
asked once, a dead login not refreshed on the next start and refreshed after a new sign-in,
a plugin method that waits for the deferred start, `Close` without a start) and
`cmd/yazi-runtime/boot_discovery_test.go` (the plan reads the failure cache).
`internal/app/startup_discovery_test.go` still pins the failure window and the parallel
budget.

### Shutdown order

On a stop the daemon closes its listener and in-flight requests, stops its scheduler and
restart recovery, closes the service (web bridges, sessions, plugins), and only then
checkpoints and closes the database, so no reader of its own is left to block the final
checkpoint (`TestDaemonShutdownCheckpointsTheStoreFully`,
`cmd/yazi-runtime/daemon_shutdown_store_test.go`). A reader in *another* process, such as
a `sqlite3` shell holding a transaction open, can still make the checkpoint report
`checkpoint is busy`; the next start recovers the log.

## The instruction-file check around every tool call

Before and after every command, yazi compares `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and the
skills folders with what they held before (`instructionWatch.scan`,
`internal/app/instruction_watch.go`). It looks in the project and every folder above it, so
the cost is the number of filesystem questions, and on a slow disk (a project under `/mnt/c`
in WSL2, a network mount) each one takes milliseconds. One scan now asks once per path:

| per tool call, project five folders deep | before | after |
| --- | --- | --- |
| stat and lstat calls | 5,600 | 550 |
| time, fast local disk | 5.6 ms | 1.5 ms |
| time, 1 ms per stat | 8.3 s | 0.8 s |

`TestInstructionScanAsksTheFilesystemOncePerPath` keeps it there.

## When the Python kernel starts

A session's Python kernel is a separate interpreter process, and starting it costs about
0.4 s. It starts when the model first streams a tool call that names the `ipython` tool,
not when the first cell runs: the call's name arrives at the beginning of the streamed
call, so the interpreter boots while the rest of the response is still arriving and the
first cell finds it ready. A session that never calls the tool never starts a kernel.

Nothing about the cell changes. The same kernel starts with the same configuration and the
same restored state, and a cell that arrives while the start is still in flight waits for
it and gets the same result or the same error it would have had. A start that fails is not
remembered: the next cell tries again and reports the failure to the model, and the daemon
logs one line for the failed early start:

```
yazi: ipython: prestarting the kernel failed: ...
```

`internal/app/kernel_prestart.go` decides when to start it, and
`Python.Prestart` (`internal/tool/ipython/ipython.go`) does the start. Proven by
`TestPrestartKernelOnlyForThePythonTool` (`internal/app/hotpath_regression_test.go`: another
tool's call, a text delta and a session with no kernel start nothing) and by
`TestPrestartStartsOneKernelAndInvokeReusesIt`, `TestConcurrentPrestartStartsOnce`,
`TestPrestartFailureSurfacesOnInvoke`, `TestPrestartThenCloseLeavesNoKernel` and
`TestPrestartWithoutACallNeverStarts` (`internal/tool/ipython/prestart_test.go`).

## One encode per session event

Every session event reaches clients through three transports: the replay ring, the
attachment registry and the client broadcast. The event is encoded once, and the attachment
registry carries the bytes the replay ring committed, so a streamed reply does not pay for
the same payload twice. `publishSessionEvent`
(`internal/app/session_projection_events.go`) is the one place that does it, and
`TestStreamedDeltasReachEveryTransportWithOneEncoding`
(`internal/app/hotpath_regression_test.go`) pins that the replayed payload decodes to the
event and that the concatenated text is exact.

There are fewer events to encode than there used to be. The actor coalesces streamed prose
before it publishes anything (`internal/session/coalesce.go`): the first delta of a run is
published at once, and the deltas that follow are buffered and published as one event 16 ms
later or at 4 KiB, whichever comes first. A buffered run is always published before any
other event of that session, so nothing is reordered, and the concatenation is the bytes the
provider sent. The benchmark's mock streams ~120 prose chunks per turn, so a five-prompt
session published ~600 model events; it now publishes a few dozen. The contract is pinned by
`internal/session/coalesce_test.go`, and the user-facing statement of it is in
[`plugin-python-sdk.md`](plugin-python-sdk.md#streamed-text-arrives-in-coalesced-deltas).

A plugin hook that nobody registered is not built. `session.before_prompt` carries the whole
message history, so the daemon checks whether any plugin registered that hook before it
marshals anything (`pluginPromptHook`, `internal/app/plugin_hooks.go`). A plugin that does
register it still receives the full history and can still rewrite or block the turn.

### The payload is not encoded a fourth time

The last encode on that path was the client broadcast. `Server.Broadcast` marshalled the
event into an envelope, and `protocol.Codec.Write` then marshalled the envelope again — and
because the payload is a `json.RawMessage`, `encoding/json` ran a full compact-and-escape
pass over it, plus `json.Valid` over the same bytes twice. On one 16-character streamed
delta that was 2.7 µs of the 4.6 µs the whole sink chain cost.

The daemon now hands the broadcast the bytes the replay ring committed, through
`Server.BroadcastRaw` and `protocol.EventEncoded`, and `Codec.Write` writes the envelope
header by hand (`protocol.AppendEnvelope`) with the payload verbatim. What a client receives
is byte-identical: the payload is `json.Marshal` output, so it is already compact and
HTML-escaped, and the header is written in the same field order with the same escaping.
`TestAppendEnvelopeMatchesMarshal` and `TestCodecWriteFrameIsByteIdenticalToMarshal` pin
that over unicode, HTML-escaped strings, nested raw JSON and a 400 KB payload, and
`TestBroadcastRawSendsTheSameBytesAsBroadcast` pins it through a real daemon peer. Measured
per streamed delta, CPU time: 2,713 → 417 ns for the broadcast encode, and 4,629 → 1,601 ns
for the whole three-sink chain.

The speed comes from skipping two byte walks, so it is only safe for a payload that is
already in that form. `EventEncoded` is therefore not a general constructor: its one caller
passes what `replay.Publish` committed, and it is skipped when that commit failed. Anything
that arrives from a client, a plugin or the network still goes through `protocol.Event`,
which marshals and validates it exactly as before — `TestUntrustedPayloadIsStillValidated`
pins the refusal of a truncated, non-JSON or trailing-garbage payload, and
`TestDecodedEnvelopeIsNotTrusted` pins that reading a frame never marks its payload as
trusted. The envelope's structural rules (which kind may carry an id, a method, an error)
are checked on both paths (`TestShapeIsValidatedOnBothPaths`).

### A frame is decoded once, and its payload is not copied

`protocol.Codec.Read` used to decode each frame with `encoding/json`. That cost four
walks of the payload bytes plus a copy of them: `json.Unmarshal`'s own `json.Valid`
pre-scan over the whole frame, the decoder's walk of the payload region (a
`json.RawMessage` is filled by skipping the value), the copy
`RawMessage.UnmarshalJSON` makes, and then the typed decode the caller ran on those
bytes — which validated them a third time. On an interactive client's stream the
envelope alone was 27% of its session CPU.

`Codec.Read` now parses the frame itself (`internal/protocol/frame.go`): one pass
that reads the envelope's own fields, validates the payload region exactly as
strictly as `json.Valid` does, and returns the payload as a window on the frame
buffer. The caller then decodes it once, into the type that wants it.

The parser accepts a strict subset of what `encoding/json` accepts — no whitespace
between tokens, no escape or non-ASCII byte in a field name, id, method or kind, no
unknown key, no `null`, no number that is not a plain unsigned integer. Anything
else falls back to `encoding/json`, which stays the definition of what a frame may
be, so the fast path cannot make the protocol accept something it rejected before.
`TestParseFrameAgreesWithEncodingJSON`, `TestReadAcceptsEveryFrameEncodingJSONAccepts`,
`TestReadRejectsEveryFrameEncodingJSONRejects` and
`FuzzParseFrameAgreesWithEncodingJSON` pin that both ways, and
`TestParseFrameIsDeterministicOverRandomFrames` throws 20 000 mutated frames at it.
A frame nested past `encoding/json`'s depth bound is refused by both, and at the
same boundary: the parser refuses the 10 001st open container, which is where the
scanner refuses it, so a payload nested 10 000 deep is accepted and 10 001 is not.
`TestParseFrameDepthBoundaryMatchesEncodingJSON` compares the two deciders at 9 999, 10 000 and
10 001 for arrays and objects rather than against a constant.

What a client receives is unchanged: the payload bytes are the frame's own bytes,
and `TestReadRejectsInvalidPayloadInFrame` still pins that a frame whose payload is
not well-formed JSON is refused. Untrusted input is validated exactly once — by the
parser, on the way in. The TUI's daemon is local, but the parser does not rely on
that: the web bridge (`internal/remoteui`) never goes through `Codec.Read` at all
(it decodes its own JSON frames), and a peer that is not this package produces
frames the parser refuses, which take `encoding/json` and its full validation.

Measured on one ~350-byte streamed delta (`BenchmarkReadStreamedDelta`): 1 628 →
267 ns/op, 12 → 3 allocations, 952 → 432 B/op. On a 1 MiB snapshot reply
(`BenchmarkReadLargeResponse`): 3.72 → 0.63 ms, 10 → 2 allocations, 2.11 MB → 1.06 MB
per read — the payload copy is gone.

### A compaction progress frame is decoded once, not three

`internal/connection` had three decodes of the same progress payload: the reader's
kind check, `deliverCompactionProgress`'s own check, and `publish`'s compaction
fence. Each decoded the whole `app.SessionEvent` — message, entry, queue, tool
metadata — for three fields. The reader now makes one narrow decode
(`decodeCompactionFields`: kind, session id, compaction sequence) and passes it to
both, so `publish` does not decode at all. `TestProgressFrameIsDecodedOnce` and
`TestProgressFrameDecodeCountIsOneThroughTheReader` pin the count (3 → 1, and 4 → 1
through the reader), and `TestReplayedEventIsDecodedOnce` pins that an ordinary
streamed delta still costs zero decodes here because the substring pre-filter keeps
it out of the decoder.

### Measure keeps a running total

`transcript.Model.Measure` is asked for the transcript height several times per
painted frame, and it used to re-walk every entry each time. It now keeps the sum
over the entries whose height cannot change without a counter moving (width, theme,
entry count, content revision, run toggle, collapsed mode, output row cap) and adds
only the live entries — a running tool, whose height reads the clock — on every
call. `TestMeasureDoesNotRewalkOnASecondCall` pins that a second call touches no
entries, and `TestMeasureEqualsTheRewalk` compares it against the old straight walk
over every kind, folded and expanded runs, a live tool, ten widths, two themes, four
output row caps, a prepend, a compaction update, a delta and a reset. On a 10 000
entry transcript (`BenchmarkMeasureTenThousand`): 68 221 → 3.5 ns/op.

### One encode per event

Every session event the app publishes is encoded once, by `replay.Publish`, and
those bytes go to the attachments transport and the client broadcast. The one
exception was a *transient* projection event (compaction progress, ACP status, models
changed): it was encoded for the attachments transport and then handed as a value to
`Server.Broadcast`, which marshalled it again. It now reuses its own bytes through
`broadcastSessionEvent`, so a progress frame costs one encode. What a client
receives is byte-identical — `TestBroadcastRawSendsTheCommittedBytes` pins it.

## What a replay flush costs

A client that shows a streaming answer polls `session.connection.flush` to collect the
events it was sent. Until ad019f14 it polled once per received event - a prompt in the
benchmark's session scenario delivers 653 events, so a session of five prompts issued about
3,265 flushes; it now flushes at once when idle and at most once per 4 ms window (16 ms cap)
while a burst is arriving, so the same prompt takes a few dozen (`internal/connection`,
`TestBurstCoalescesFlushesAndDeliversEveryEvent` and `TestIsolatedEventIsFlushedWithoutWaitingForTheBurstDebounce`). The reply to a flush is a *replay window* — the
events after the caller's cursor — so the only live state the daemon needs from the running
turn is the position that window is keyed by. Three things used to make that poll more
expensive than its answer.

**The live-state read copied the stream.** Answering a flush asked the actor for a full
`StateSnapshot`, which clones every partial tool call's arguments (`strings.Clone` in
`toolCallAccumulator.argumentsText`). Partial text and reasoning are only string headers, but
the arguments are a real copy, so a flush cost O(arguments so far): a 400 KB write tool call
streaming in 100 pieces was re-copied on every one of the 653 flushes that carried it. The
flush now uses `Actor.SnapshotCursor`, which returns the sequence, the turn generation and
*busy* and nothing else; `Actor.SnapshotState` and `Actor.Snapshot` still return the whole
live picture for the reads that show it (`session.connection.state`, the web page's
live-thought seeding, and every internal "is a turn running" check).

Measured per call on an actor holding a streaming tool call
(`go test -run XXX -bench BenchmarkLiveStateReadMidToolCall ./internal/session/`):

| arguments streamed | full read | cursor-only read |
| --- | --- | --- |
| 32 B (the benchmark's session scenario) | 684 ns, 584 B | 598 ns, 464 B |
| 400 KiB | 30.4 µs, 410 KB | 0.60 µs, 464 B |

So the saving is nothing on a short tool call (which is what the benchmark's session scenario
streams) and the difference between up to ~1.3 GB and ~1.5 MB of copying in a session whose
tool call carries hundreds of kilobytes: 3,265 flushes times the arguments held at that
moment, which is bounded by 410 KB each. If you are chasing the per-flush *count*
instead, coalescing the polls is the fix that matters; this one bounds the latency tail of a
single poll.

**A state read no longer emits an event.** The actor queued an `EventSnapshot` for every state
command, and the daemon's forward loop dropped each one after using it to record the actor
position. A flush therefore paid a queue slot, a channel hand-off and a forward-loop iteration
for an event no client could ever see, 3,265 times a session. The sequence is in the reply, so
the event is gone. One consequence worth knowing: the reply to `session.connection.snapshot`
used to inherit its cursor from that event, so the cursor is now taken from the replay buffer
directly, *before* the transcript read, which means an entry committed during a snapshot can
be delivered twice (deduplicated by entry id) but never missed.

**The footer's branch summary is cached per branch revision.** `session.connection.stats` runs
on every footer refresh — about 30 times a session — and used to sum the branch's usage with a
recursive CTE each time. Entries are append-only and nothing rewrites a parent link, so a
branch is exactly the parent chain ending at the session's `active_entry_id`, which every
append advances in the same transaction that writes the entry. The summary is therefore cached
against that leaf and re-read only when it moves (`connectionUsageSummary` in
`internal/app/connection_usage_cache.go`). Usage is the one thing the leaf cannot see: a turn
writes its message first and its usage event second, so the service records usage through one
entry point that drops the cached summary, and a read that overlapped the write refuses to
cache what it read.

### What proves it

- `internal/session/snapshot_bound_test.go` — `TestLiveStateReadEmitsNoEvent` (a state read
  advances nothing and queues nothing; a turn's own events still advance the sequence and the
  read reports the newest one) and `BenchmarkLiveStateReadMidToolCall` (the table above).
- `internal/app/connection_flush_cursor_test.go` —
  `TestConnectionFlushDoesNotClonePartialToolArguments` runs a real turn through the daemon
  with 400 KiB of arguments streaming, parks the provider, and requires a flush to allocate
  under 128 KiB; without the cursor-only read it allocated 414,696 bytes. It also requires the
  burst's final events to arrive after the provider is released.
- `internal/app/connection_stats_cache_test.go` — a new entry is reflected on the next read,
  usage recorded *after* its entry was appended is reflected on the next read, three refreshes
  at one branch revision read the branch once (counted with `tracing.EnableForTest`), one
  session's summary is not another's, and no cached summary survives a session delete.
- `internal/app/connection_live_test.go` — `TestConnectionTypedSnapshotIdentityAndCapabilities`
  is the guard on "a snapshot's cursor covers everything the snapshot returned"; it is what
  caught the cursor regression when the event was removed.

## One round trip per turn end

Every turn end used to cost the TUI six daemon round trips: the snapshot, the pending sandbox
queue (`sandbox.requests.list`), the pending extension requests (`extension.ui.pending`), the
roster totals (`agents.view.totals`), the session record (`session.meta`) and the footer stats
(`session.connection.stats`). A session with 25 turn ends paid 150 round trips for state the
daemon already had in hand.

`session.connection.snapshot` now takes an optional `include_extras: true`. When it is set the
reply also carries:

- `extras.sandbox_requests` and `extras.extension_requests` — the same rows the two list calls
  answer, in the same order;
- `extras.header` — the `agents.view.totals` aggregate;
- `extras.meta` — the `session.meta` record;
- `stats.context_usage` — the footer meter, which a bounded snapshot deliberately leaves out so
  the first frame never waits for the branch walk;
- `stats.branch_leaf` — the entry the reply's summary and meter were read from.

The TUI asks for it only at a turn end (`host.Daemon.SnapshotExtras`). Boot and resync keep the
bounded snapshot, so the first frame still never waits for the roster or the branch.

Both directions are additive, and each part is independently optional:

- An older daemon ignores `include_extras` and sends no `extras` block. The TUI then makes exactly
  the six calls it always made, and the footer, header and status row are identical either way.
- An older client sends no flag and gets exactly the reply it always got. `extras` and
  `branch_leaf` are the only new fields, and both are omitted when unused.
- A part a new daemon could not answer (a failed roster read, say) is left nil, and the client
  asks for that one part only. An empty non-nil list is the real answer "nothing is pending", so
  the two cases are distinguishable.

The second saving is a skipped stats read. A turn end follows the turn's own usage event, which
already read the same branch, so the meta read is skipped when the last applied read named the same
`branch_leaf` **and** no usage event has landed since. The event count is required because usage is
recorded for an entry already on the branch, so recording it does not move the leaf; a leaf alone
would let a read that predates the write be trusted. A daemon that names no leaf gives no evidence,
and every read is issued. A skipped read leaves the numbers on screen untouched — it never blanks
the footer.

Only a turn end skips. Boot, a resync, a session switch and `/refresh` all mean "the numbers on
screen may be wrong" and always read.

What proves it: `internal/tui2/app/turnend_rpc_test.go` counts the RPCs a turn end issues through
a fake daemon — one with the extras, six without — and asserts the footer, header, status row and
pending queues are identical on both paths; `internal/app/turnend_snapshot_test.go` pins the wire
shape in both directions and checks the extras answer the same rows as the separate calls.

## Batched writes to a client

The daemon used to write each event to a client with its own `write` call, so a streamed answer
(one ~350-byte event per few characters) spent about a third of its CPU in write syscalls. The
per-client writer now takes every frame already waiting in that client's queue and writes them
together, up to 64 KiB per write. Nothing waits for more frames: a lone event is written
immediately, and the queue is never held back to fill a batch.

What a client sees is unchanged: the bytes on the wire are exactly the concatenation of the same
frames in the same order, a slow client is still dropped-and-resynced by the same queue limits, and
a write error still closes the connection. Frame ids, event names and the protocol did not change,
and there is no setting to turn it on or off.

Measured with `BenchmarkWritePeerBurst` (`internal/daemon/writebatch_test.go`, a 256-event burst
into a recording connection): 256 writes became 1, and encoding a frame dropped from 240 to 63 ns
per event and from 5 to under 1 allocation per event, because short ASCII fields (the kind, id and
method) are now copied into the frame instead of going through `encoding/json` (the bytes are the
same; `TestAppendJSONStringMatchesMarshal`). Proof of the byte-for-byte claim:
`TestWritePeerBatchesQueuedFramesWithIdenticalBytes`, `TestAppendFrameMatchesWriteAndRefusalAppendsNothing`.

## A client can decline the events it never reads

A session event is published to every client, and one kind dominates: a tool call whose
arguments stream in small pieces produces one `model`/`tool_call_delta` event per piece. A
400 KB file written through the Python tool is about 26,000 of them, 26 MB of payload, and
they are 99.9% of the frames on the wire for that turn.

Not every client reads them. The headless print client (`yazi -p`) prints the model's text,
the tool lifecycle and the turn result; it never prints a tool call's arguments, because it
has no place to put them. So it now says so when it subscribes:

```go
events := client.SubscribeEventsWith(buffer, daemon.SubscriptionOptions{
    ExcludeSessionKinds: []string{"model/tool_call_delta"},
})
```

A kind is matched against the event's `kind`, or, when it contains a slash, against
`kind/model_kind`. The exclusion is applied in the daemon client that owns the socket
(`internal/daemon/subscriptions.go`), so an excluded frame is never queued for that reader
and never wakes it. The frame still arrives over the socket — one connection carries every
reader of a client — and every other reader, and every other client, still gets it. The
daemon-side declaration further down stops it crossing the socket at all.

Nothing else changes. The event is still published, replayed and persisted, so a client that
resyncs from the replay buffer still sees every delta, and the TUI and the web bridge, which
pass no options, receive exactly the bytes they received before. A frame the client cannot
classify — a different method, or a payload it cannot read — is always delivered: an
exclusion may only drop an event whose kind the declaration actually names
(`TestExclusionDoesNotDropUnreadableOrForeignFrames`). `TestExcludedKindIsNeverDeliveredToThatReader`
pins both halves: the declaring reader gets the events it wants with their payloads
untouched, and the reader that declared nothing gets all three events, byte for byte.

Measured on the 400 KB write, client process CPU: 492 ms → 310 ms.

### A reader that cannot lose an event

The print client used to read a fixed 1024-slot queue, and the daemon drops broadcasts for a
reader whose queue is full. A tool call that streams 26,000 deltas therefore overflowed it,
and `yazi -p` failed outright with `event stream overflowed; the transcript would be
incomplete` — 8 of 10 runs once the daemon was fast enough to outrun the printer. Raising
the buffer does not fix it: the loss also happens on the daemon's per-peer queue, and a
262,144-slot client still failed.

A resumable reader (`daemon.NewResumableSubscription`, `internal/daemon/resume.go`) does not
drop. Its queue grows instead of discarding, so every event the daemon published reaches the
consumer in order, exactly once, and there is no cursor arithmetic that could deliver one twice
or skip one. The backlog is bounded so a consumer that stops reading entirely cannot grow the
process without limit; passing that bound is the only way this reader loses an event, and then
it ends with `ErrEventsUnrecoverable` and the client says the transcript would be incomplete
rather than printing a transcript with a hole in it.

The live queue is still the delivery path, so the common case costs one channel receive per
event, exactly as before.
`TestResumableSubscriptionSurvivesAnOverflow` floods a 1024-slot reader with the real
workload's 26,000 events and requires every one of them, in order, exactly once;
`TestResumableSubscriptionReportsUnrecoverableLoss` pins the one honest failure.

One loss happens before the client ever sees the event: when the daemon's own queue for a
connection is full, it drops broadcasts and sends a `transport.lost` marker instead. A growing
client queue cannot fill that gap, so the resumable reader ends on the marker
(`ErrEventsLost`) and `yazi -p` reports the incomplete transcript instead of waiting for a
turn result that was itself dropped (`TestResumableSubscriptionEndsOnADaemonDroppedBroadcast`,
`TestPromptRequestReportsEventLossInsteadOfHanging`). On the 400 KB write that happened in
about 1 of 10 runs while the exclusion was only local, because every delta still crossed the
socket before the client discarded it. The daemon-side declaration below removes it.

The marker marks a position in the stream, not just a loss. A peer whose broadcast was dropped
is suspended until the writer has written the marker, so no event published after the gap can
be queued ahead of it; the marker itself waits until every event published before the gap has
been written. A client therefore reads the true prefix, then `transport.lost`, then newer
events — never a newer event followed by a marker for the ones before it, which would make the
gap look like ordinary traffic. The suspension lasts one batch and ends when the marker is
written (`TestDroppedBroadcastSuspendsThePeerUntilTheMarker`,
`TestLostMarkerFollowsEveryEventPublishedBeforeTheGap`).

### The daemon stops sending what the client will not read

A local filter saves the client work, but the frames still cross the socket, so the daemon's
per-peer queue still fills on a 26,000-delta tool call and still drops. The client can now
tell the daemon what it never reads, once per connection:

```go
client.Call(ctx, app.MethodConnectionEventFilter, app.EventFilterRequest{
    ExcludeSessionKinds: []string{"model/tool_call_delta"},
}, nil)
```

The daemon then skips those kinds when it queues events for *that connection*
(`Server.SetPeerEventExclusion`, `peerWantsSessionEvent` in `internal/daemon/daemon.go`), so
they are never encoded for it and its queue does not fill. Every other connection is
unchanged, byte for byte — the filter is per peer, and the peer is the connection the request
arrived on, never anything in the payload, so one client cannot silence another's stream.
Publishing, replay and persistence are untouched: the event is still committed and still
replayable, and the client's own filter stays installed regardless.

It is optional in both directions, which is why it is a method rather than a handshake field.
The daemon advertises `peer_event_filter` in its handshake; a client that does not see it does
not ask and keeps filtering locally, and a daemon that does not know the method answers
`unsupported`, which the client treats as "filter locally". `TestOldClientAgainstNewDaemon`
and `TestNewClientAgainstOldDaemon` pin both directions.

Measured on the 400 KB write, client process CPU: 492 ms (before any of this) → 310 ms (local
filter) → 51 ms (daemon-side), and 40 of 40 runs complete where the first ten at HEAD failed
eight to ten times.

### What proves it

- `internal/daemon/subscription_filter_test.go` —
  `TestExcludedKindIsNeverDeliveredToThatReader` (the declaring reader gets only what it
  wants, payloads untouched; the reader that declared nothing gets every frame byte for
  byte), `TestExclusionDoesNotDropUnreadableOrForeignFrames` (fail-open for anything the
  client cannot classify) and `TestExcludedKindDoesNotCountAsLoss` (an excluded flood is not
  reported as loss, so it cannot make a reader resync).
- `internal/daemon/resume_test.go` — `TestResumableSubscriptionSurvivesAnOverflow` publishes
  the real workload's 26,000 events into a 1024-slot reader and requires every one, in
  order, exactly once; `TestResumableSubscriptionReportsUnrecoverableLoss` pins the one case
  it may fail in; `TestResumableSubscriptionHonoursTheExclusion` pins that the exclusion and
  the recovery agree. Proven to fail without the fix: with the recovery disabled, the
  overflow test ends early with `ErrEventsUnrecoverable`.
- `internal/daemon/subscriptions_test.go` — the existing subscription contract (a slow
  reader is marked lost, a closing reader detaches only itself) still holds for the default
  `SubscribeEvents`, which is what the TUI, the web bridge and the ACP client use.

## How the TUI paints a streaming answer

While a model streams text, the terminal UI repaints at most every 33 ms, about 30 frames a
second. Text that arrives between two frames appears in the next one; nothing is dropped, and
a frame still pending when you quit is painted before the terminal is handed back. Keys,
resizes and every other event still repaint at once, so typing never waits for the stream.
Only the part of the answer that is still changing is laid out again on each frame: finished
paragraphs, code blocks and tool output keep the rows they were wrapped into. The rendered
result is the same as rendering the whole answer at once (`internal/tui2/widgets/markdown`
`stream_test.go`, `internal/tui2/app/transcript` `incremental_test.go`).

Two marker files turn on frame diagnostics without a restart: `touch /tmp/yazi-frames.on`
logs each frame, `touch /tmp/yazi-deltas.on` logs each streamed delta. The TUI notices a
marker within 250 ms of it appearing or disappearing.

### Long tool output and repaint cost

A tool call can print hundreds of kilobytes, but its panel shows only the last few lines
(five by default; the detail mode "all" shows every line). The terminal UI used to wrap the
whole output into rows, throw all but the tail away, and do it again for every frame while
the call ran, once more when it finished, and for every entry again when the window width or
the row cap changed. It now does less work for the same picture:

- Rows that do not fit the panel are counted, not built. Only the lines that end up in the
  panel are wrapped; the "... (N earlier lines)" marker still reports the same number.
- While a call runs, the UI remembers how its finished lines wrapped, so a new chunk costs
  only the new lines. The call that just ended reuses that work instead of wrapping its whole
  output again, and the memory holds the row count and the visible tail, never every row.
- Text made of printable ASCII (nearly all program output and prose) is cut into rows by
  arithmetic instead of walking Unicode grapheme clusters; anything else takes the old path,
  so wide, combining and emoji text wraps exactly as before.
- Streamed output and streamed answers are appended in place. Each chunk used to copy the
  whole text so far, which made a long stream quadratic in garbage; the text is now stored
  with spare room and trimmed to its exact size when the call ends or the next block begins.
- Measuring a long transcript (scrolling, the first frame after loading history) keeps the
  painted cells only for the newest entries, folding or unfolding tool runs no longer
  throws the layout away, and a frame is handed to the terminal writer without being copied
  a second time.

Nothing you see changes: the same rows, colours and bytes reach the terminal. What it saves,
measured on one machine with `go test -bench` (the harness shape: 80 tool calls of 64 KB,
and a 60,000-character streamed answer rendered and encoded at 116x40):

| | before | after |
| --- | --- | --- |
| every entry laid out again (width change) | 437 ms | 22 ms |
| a frame while a 64 KB call runs | 2.3 ms | 0.12 ms |
| 60,000-character answer, view + encode | 233 ms, 483 MB allocated | 134 ms, 220 MB allocated |

The numbers come from throwaway benchmarks, not a shipped command. What proves the picture is
unchanged are the equality tests in `internal/tui2/app/transcript` (`wrap_fast_test.go`:
the fast path against the grapheme walk, the tail against the full wrap, streamed against
single-chunk output; `wrap_cache_test.go`; `panel_row_test.go`) and `encode_bytes_test.go` in
`internal/tui2/term`.

## How the web page paints a streaming answer

Every delta parses the whole reply again, and until this change the page then replaced all of
its prose with the new HTML, so the browser laid out the whole answer 25 times a second: the
longer the answer, the slower the page. The page now draws a reply piece by piece
(`markdownPieces` in `web/src/lib/markdown.ts`): a paragraph, list item or table row whose
HTML did not change keeps its nodes, and only what grew is rebuilt. The markup is the same as
before. Measured in headless Chromium with a 4x CPU slowdown, main thread busy while the last
part of a 57,000-character answer streams: 65% before, 33% after; layout alone 30% and 3%. A
code block is one text node and was never the expensive part.

Proven by `web/tests/stream_dom_browser.test.ts` (the nodes drawn stay while the reply grows,
and the markup matches `markdownSegments`) and by `markdown: the pieces add up to the
segments` in `web/tests/ui_conversation.test.ts`.

The sidebar works out each row's times again whenever its list changes, every second or two
while a turn runs. It now keeps its date formatters (`web/src/lib/protocol.ts`) instead of
building one per row and call: with 200 chats that was 440 ms of a 30-second stream at the
same slowdown, about 20 ms in one go each time, and is now below 10 ms in all
(`web/tests/sidebar_times.test.ts`).

## What the TUI writes to the terminal, and how to turn the row diff off

A frame of the terminal UI is a grid of cells, and until this change every frame was written
whole: all 40 rows of a 120x40 terminal, every time. Most of those rows do not change between
two frames of a streaming answer. The encoder now remembers the frame it last wrote and writes
only the rows whose cells differ, then moves the cursor to the row the frame's cursor belongs
on. On the benchmark's 60,000-character answer that is 6.5 MB of terminal traffic instead of
19 MB, and about a quarter less CPU in the TUI process.

Two smaller savings ride along:

- A row that ends in blank cells is not written out as spaces. Such a cell shows only the
  background it sits on, and the erase-to-end-of-line that ends every row already paints
  exactly that, so the row opens the background and lets the erase fill the rest. This is
  the same background-colour erase the encoder has always relied on for the last cell of a
  full-width row, so it needs nothing a terminal was not already assumed to do. A blank that
  is a visible mark — reverse video, an underline, a foreground colour, a link — is still
  written out cell by cell.
- A style change no longer writes a reset before the new style, because the sequence that
  sets a style starts with one anyway.

### Rows that only moved are scrolled

A reply that grows by a line moves every row above the message box, and so does a turn of
the wheel. A row diff alone writes all of them again: 3 KB a frame at 80 columns and 14 KB
at 200, about 300 KB a second while a code block streams, which is what makes an SSH or WSL
session lag. In the alternate screen the encoder now sets a scroll region around the rows
that moved (DECSTBM), moves them with line feeds or reverse index, gives the screen back and
writes only the rows that are new. Inline frames are not scrolled, because rows leaving the
top would go into the terminal's history. `YAZI_TUI_FULL_REDRAW=1` turns this off with the
rest of the diff.

Measured on the clients' rig (a stub model streaming 2,000 characters a second), median
bytes a frame and kilobytes a second:

| | 80x24 before | 80x24 after | 200x50 before | 200x50 after |
| --- | --- | --- | --- | --- |
| streamed code block | 3090 B, 80 KB/s | 471 B, 17 KB/s | 14168 B, 305 KB/s | 495 B, 24 KB/s |
| streamed table | 6203 B, 158 KB/s | 672 B, 26 KB/s | 15234 B, 386 KB/s | 683 B, 32 KB/s |
| streamed prose | 33 KB/s | 11 KB/s | 52 KB/s | 17 KB/s |
| one wheel step | 1793 B | 418 B | 5182 B | 381 B |

Proven by `TestAMovedTranscriptIsScrolled`, `TestInlineFramesAreNotScrolled` and
`TestACutScrollGivesTheRegionBack` (`internal/tui2/term/encode_scroll_test.go`), and by
`TestScrolledRowsMatchTheFullRedraw` (`internal/tui2/app/row_diff_test.go`), which compares
3,000 moved frames cell by cell with full redraws.

Nothing you can see changes. The one thing that is different is timing: a row the terminal
gets wrong on its own now stays wrong until something changes it or the periodic full
redraw arrives (see below), where before every frame repainted everything.

### The screen still repairs itself

A row diff can only rewrite a row something changed, so a screen that went wrong on its own
(a terminal that dropped a byte, a resize it reported late) would stay wrong. The full redraw
therefore comes back on its own:

- every 60th frame, about two seconds of streaming;
- on the first frame after the TUI has painted nothing for a second;
- on every frame that shows the header picture (a sixel, kitty or iTerm2 image) and on the
  frame that removes it, because those frames must not skip the cells the picture covers;
- after the terminal has been handed to an external editor (`$VISUAL`/`$EDITOR`) and taken
  back;
- on a resize, and whenever the alternate screen or mouse reporting is switched.

### Turning it off

If a terminal misbehaves with the row diff — a row that stays stale for a second or two is
the symptom — set:

```sh
YAZI_TUI_FULL_REDRAW=1 yazi
```

Every frame is then written whole, exactly as before this change. `0`, `false`, `no` and
`off` mean the same as leaving it unset.

The variable is read on every frame, from the environment the program was started with, so
`YAZI_TUI_FULL_REDRAW=1 yazi` and `export YAZI_TUI_FULL_REDRAW=1` before launching both work.
Changing it in a different shell afterwards does not reach a running process — the point of
reading it per frame is that a wrapper or a launcher that sets it late still takes effect.

It does not affect where a frame starts. Inline (outside the alternate screen) every frame is
painted over the previous one by moving the cursor back up to the row the frame begins on, and
that move is relative — it depends on where the last write left the cursor, not on whether the
rows are diffed. A frame the terminal did not take whole therefore moves the starting row for
the next frame, and `YAZI_TUI_FULL_REDRAW=1` does not change that: it writes every row, so a
frame that starts too high is overwritten instead of leaving stale rows, which is why it hides
the symptom rather than fixing it. What fixes it is the encoder being told how much of the
frame landed (`term.Encoder.NotePartial`), so the next frame moves back from the row the cut
really left. A resize also repaints the whole screen from a known position, so resizing the
window is the other way to clear a screen that went wrong. Proved by
`TestACutFrameNeverLeavesTheScreenWrong`, `TestTheFullRedrawPathAlsoRewindsFromTheCorrectedRow`
and `TestTheFullRedrawEnvHidesTheCorruption` (`internal/tui2/app/vt_stall_test.go`).

### What proves the picture is unchanged

The bytes differ, the cells do not. `internal/tui2/app/row_diff_test.go` replays the diffed
and the full-redraw encoder through the terminal model in `vt_test.go` (the pessimistic
common denominator of foot, xterm, kitty and iTerm2) and compares the resulting grid cell by
cell, background colours included, for a streamed 60,000-character answer, for a resize
mid-stream, and for a popup opening and closing. It also pins the picture rule, the periodic
repaint and the environment variable. `internal/tui2/term/encode_bytes_test.go` compares the
encoder's bytes against a reference row builder over 400 random frames.

### Where the rest of the TUI's CPU went

The same pass stopped copying things that did not need copying: the frame's cell grid is one
canvas reused between frames instead of a fresh 120x40 grid per frame (`Root.ViewShared` hands
the cells to the encoder; `Root.View` still copies, for tests and the parity harness), the
header's rows are rebuilt only when the width, the mark's mode or one of the metadata strings
changes, and a streaming Markdown block keeps the slice its rows are returned in. For one
60,000-character answer the TUI process allocated 599 MB before and 207 MB after, and its CPU
time fell from 1.58 s to 1.17 s on the benchmark's own pseudo-terminal driver.

The measurements are `go test -bench` runs over the harness's Markdown at 120x40 plus the
harness's own pty driver (`bench/harnesses/run.py`'s `measure.Session`) against binaries built
from the working tree; the numbers above are medians of repeated runs on a loaded machine, so
treat them as shares rather than absolutes.

## Tracing: where did the time go in one request?

The startup table and the profiles above answer "why is the daemon slow to start" and "what is
it doing right now". Tracing answers "where did *this* prompt, tool call, or RPC spend its
time": every request becomes a tree of timed spans (`rpc.session.prompt` → `session.turn` →
`session.model_request` → `provider.http`, `store.AppendEntry`, `tool.bash`, …) that you can open in
Jaeger or any OpenTelemetry viewer, or send to someone as a file.

It is **off** unless you turn it on, and only the daemon can be traced. The TUI and the CLI
never record spans, whatever your environment says.

### Turn it on

Set a variable where you start the daemon (`yazi-runtime daemon serve`, or the environment the
daemon you restart inherits), then restart the daemon:

| Variable | Meaning |
| --- | --- |
| `YAZI_TRACE_ENDPOINT=http://localhost:4318` | Send spans to an OTLP/HTTP collector, to `<endpoint>/v1/traces`. |
| `YAZI_TRACE_FILE=/tmp/yazi-trace.jsonl` | Append spans to a file, one OTLP JSON request per line. |
| `YAZI_TRACE_SAMPLE=0.1` | Keep a fraction of traces (0 to 1, default 1). The decision is made once per trace, so a kept trace is complete. `0` leaves tracing off. |
| `YAZI_TRACE_SERVICE=name` | The `service.name` shown in Jaeger (default `yazi-daemon`). |
| `YAZI_TRACE_FILE_REDACT=0` | Write the file with your raw ids, hostname, and pid. See "Sharing a trace"; never share such a file. |

You can set the endpoint and the file together. The daemon prints `Yazi tracing on: …` to its
log (`<state>/daemon.log`) when it starts; a bad setting prints why tracing stayed off and the
daemon starts normally. `OTEL_EXPORTER_OTLP_ENDPOINT` and the other `OTEL_*` variables are
deliberately ignored: a collector configured for some other program must not start receiving
yazi's spans.

### View it in Jaeger

```sh
docker run --rm -p 16686:16686 -p 4318:4318 jaegertracing/jaeger:latest
# (older all-in-one image: jaegertracing/all-in-one:latest with -e COLLECTOR_OTLP_ENABLED=true)

YAZI_TRACE_ENDPOINT=http://localhost:4318 yazi-runtime daemon serve
```

Open <http://localhost:16686>, choose the `yazi-daemon` service, and click a trace. The first
trace after a start is `startup`: its children are the phases from `yazi daemon timings`, with
their real start times, and the store and service work done while starting nests under them.
Jaeger 1.35 or newer, and any OpenTelemetry Collector with an `otlp` HTTP receiver, accept the
format. To use a file with a viewer later, post a line to a collector yourself:
`curl -H 'Content-Type: application/json' -d @line.json http://localhost:4318/v1/traces`.

### What is traced

One span per boundary, never per streamed token: each daemon RPC (`rpc.<method>`), turn
(`session.turn`), model request (`session.model_request`, with token counts and time to first
token), provider HTTP call (`provider.http`), tool call (`tool.<name>`), store method
(`store.<Method>`), sandbox start and exec, plugin and MCP calls, and the startup phases
(`startup.<phase>`). A span tells you what ran, for how long, how big it was, and whether it
failed. Span names are fixed strings; ids are attributes, never part of a name.

### Span reference

| Span | When | Attributes |
| --- | --- | --- |
| `startup`, `startup.<phase>` | Once per daemon start | phase timings from `yazi daemon timings` |
| `startup.discover`, `provider.discover` | Model discovery after the daemon listens | `provider.id` |
| `rpc.<method>` | Every daemon request (`rpc.other` for a method not in the published API) | `rpc.status`, `session.id`* |
| `host.<method>` | A request from the Python kernel or a plugin to the daemon | `session.id`* |
| `session.turn` | One turn; a child of `rpc.session.prompt` when a prompt started it, its own trace for queued, woken and recovered turns | `session.id`*, `turn.id`* |
| `session.model_request` | One request to the model | `provider.id`, `model`, input and output tokens, `ttft_ms`, `stream.events` |
| `session.context` | Building the context for a model request | sizes |
| `session.compaction`, `session.compaction_summary` | Compacting a session | `reason` |
| `tool.<name>` | One tool call (`tool.plugin` / `tool.mcp` for plugin and MCP tools) | `tool.name`* for plugin and MCP tools |
| `provider.http` | One HTTP call to a model provider; ends when the body is read, closed, or the request is cancelled | method, scheme, `server.address`, port, status code, request and response bytes |
| `store.<Method>` | Every database method | `session.id`* |
| `sandbox.start`, `sandbox.prepare`, `sandbox.exec` | Sandbox lifecycle and each command | backend, exit code, output bytes |
| `sandbox.git_guard_open`, `sandbox.git_guard` | The git hooks guard: once at open, and only when a check finds a change | |
| `plugin.start`, `plugin.call` | Plugin processes and calls | `plugin.id`*, method*, params bytes |
| `mcp.start`, `mcp.call` | MCP servers and tool calls | server*, tool*  |

\* hashed in a shared file (see "Sharing a trace"). `provider.id` and `model` are written as-is
only for a built-in provider and a model from its bundled catalog; a custom or plugin provider,
or a model outside the catalog (a fine-tune, for example), is hashed. `server.address` is
written as-is only for well-known public provider hosts. Proof: the `trace_test.go` files in
`internal/app`, `internal/session`, `internal/tool`, `internal/store`, `internal/provider`,
`internal/sandbox`, `internal/plugin` and `internal/mcp`, each of which runs `CheckSafe`.

### What is never recorded

Prompts, model output, tool arguments and results, file contents, file paths outside the
project-relative form, URL paths and queries (only `scheme://host` of a provider call), request
or response headers, credentials, and error text. A failed span keeps the error's Go type and a
coarse class (`timeout`, `canceled`, `not_found`, `permission`, `network`, `eof`, `error`),
never the message. Attribute strings are cut at 256 bytes as a last guard.

### Sharing a trace

If someone asks you for a trace of a slow session, send them the `YAZI_TRACE_FILE` file. It is
built to be shared:

- **It contains** span names, start times and durations, counts and sizes (tokens, rows, bytes),
  status codes, exit codes, booleans, public names (built-in tool names, catalog provider and
  model ids, RPC method names, `service.name`, `service.version`, `os.type`, `host.arch`), and
  *hashed* ids.
- **Your own identifiers are hashed.** Session and turn ids, plugin ids, MCP server and tool
  names, custom provider ids and private hostnames are written as `h:` plus ten hex characters,
  the start of an HMAC-SHA256 keyed with a random salt made when the daemon opened the file. The
  same id gets the same hash inside one file, so a reader can follow one session through the
  trace, but the salt is never written, so the hash cannot be turned back into the id, and two
  files from the same machine cannot be matched with each other.
- **It never contains** prompts, model output, tool arguments or results, file contents or
  paths, URL paths, headers, credentials, error text, your hostname or process id, or any raw id.

The collector (`YAZI_TRACE_ENDPOINT`) is yours, usually on localhost, so it receives the real
ids, `host.name`, and `process.pid` to make local debugging easier. `YAZI_TRACE_FILE_REDACT=0`
does the same for the file; the daemon then prints `UNREDACTED: do not share`, and you should
treat that file like a log of your own machine.

### Uploading a trace to someone else's collector

`/traces login` stores a dedicated credential for trace upload, separate from your
provider keys, and it is bound to the endpoint it was entered for: the uploader refuses a
credential whose stored endpoint is not the configured `YAZI_TRACE_ENDPOINT`, so a trace
cannot be sent to a host you did not sign in to.

The credential is an ordinary entry in the daemon's credential store, named `yazi-traces`.
Builds before the rename to Yazi wrote it as `prime-agent-traces`; the uploader still reads
that name, so a login you already did keeps working and you do not need to log in again.
`/traces login` now writes only `yazi-traces`, and the old entry is left where it is rather
than deleted. The old name will stop being read when the pre-rename entry can no longer
exist on an installation that has been upgraded - there is no date for that yet, and this
page will say so when there is.

### Cost and limits

With tracing off, every call is one atomic load and allocates nothing (`TestZeroAllocsWhileOff`);
a span costs about 3 ns. With it on, starting and ending a span costs about 0.3 µs and a few
small allocations on the calling goroutine (`BenchmarkStartEndOn`), and export happens in a
background goroutine: spans are batched (every second or 512 spans), HTTP posts time out after
5 s and never follow a redirect to another host, and the queue holds 4096 spans. If the
collector is slow or down, spans are dropped and counted rather than slowing a request, and
one error line a minute reaches the daemon log. On a clean shutdown the daemon flushes for at
most three seconds. Spans from before a crash that were still queued are lost. The file
grows without bound: use `YAZI_TRACE_SAMPLE` for long runs.

## One dispatch, one branch read

Assembling a provider request is the expensive part of a prompt, and the daemon used to do
it three times per request. `session.startProvider` loaded the active branch and decoded
every message to build the request; `controller.NeedsCompactionBeforeDispatch` loaded and
decoded it again to measure it against the dispatch threshold; and the proactive checkpoint
the dispatch starts (`controller.compact` via `startCheckpoint`) did it a third time. On a
long session those three passes were roughly half of the daemon's CPU per prompt, and two
of them produced byte-identical values that were then thrown away.

Now the dispatch builds one `context.Branch` — the durable entries, the provider messages,
and the entry index of each message — and hands it to the rest of the dispatch through the
context (`context.WithBranch`). The measurement and the checkpoint reuse it. Nothing else
changes: the messages the model receives are byte for byte what the three-read version
sent, including across a compaction and a branch switch.

The branch is a hint, never an assertion. Every reader re-confirms it first: durable entries
are append-only and name a single parent, so the active entry identifies the whole ancestry,
and `store.ActiveLeafID` answers "is this still the branch?" with one primary-key read. An
append, a branch switch, a compaction, a fork, or an edit all end at a different active
entry, so all of them invalidate the prepared branch and the reader reloads. A branch
prepared for one session is never offered to another.

What it costs, measured with `go test -bench` on a 40-round session with 64 KB tool results
(CPU time and bytes allocated, which hold up on a loaded machine where wall time does not):

| dispatch context work | ns/op | B/op |
| --- | --- | --- |
| three independent reads (before) | 36,000,000 | 36,067,000 |
| one read, two confirmed reuses | 12,700,000 | 12,023,000 |

That is 2.8x less CPU and 3x less allocation for the context work of one prompt, and it
removes two thirds of the JSON decoding the daemon did per request.

The other half of the same measurement is the write path: `responseAccumulator.add` built a
streamed tool call's arguments with `+=`, which copies the whole prefix on every delta. A
400 KB argument streamed 16 bytes at a time cost 375 ms and 5 GB of garbage; with a
`strings.Builder` it costs 0.15 ms and no garbage. The final string is identical.

### What proves it

- `internal/session/dispatch_share_test.go` —
  `TestProviderRequestBytesAreStableAcrossTurnsCompactionAndBranchSwitch` replays a scripted
  session (two turns with a tool round, a compaction, then a branch switch) and compares the
  provider requests byte for byte against `testdata/provider_requests.json`, which was
  captured from the three-read loader. `TestDispatchSharesOneBranchWithMeasurementAndCheckpoint`
  asserts the measurement and the checkpoint were handed the request's own branch, that the
  dispatch hydrated the branch once, and that the checkpoint started when the turn finished
  reused nothing because the turn had moved the branch. That last one holds the running
  checkpoint open until the turn has ended, so the turn-end request is coalesced into the
  pass that is already running: each pass carries the branch of the trigger that asked for
  it (`Actor.startCheckpoint`), and a coalesced pass must not inherit the running pass's.
- `internal/context/branch_test.go` — a prepared branch is discarded on an append, a branch
  switch, and a compaction; it is never offered to another session; and its messages are
  identical to `context.Build`'s, including the entries the projection drops.
- `internal/context/controller/prepared_branch_test.go` — the controller measures and
  compacts a prepared branch with zero branch loads and one leaf probe, reloads when the leaf
  moved, and ignores a branch prepared for another session.
- `internal/session/accumulator_bench_test.go` — `BenchmarkResponseAccumulatorStreamedArguments`
  reports the per-operation allocation for a 400 KB argument (the regression signal for the
  quadratic buffer), `TestStreamedToolArgumentsMatchAConcatenation` pins the exact bytes, and
  `TestPartialToolCallArgumentsDoNotChangeAfterTheSnapshot` pins that a live snapshot is a copy.
- `internal/session/dispatch_failure_test.go` — reading a branch and projecting it are still
  two different failures with two different messages: a branch whose rows read but whose
  projection is invalid still says "Provider context validation failed", not "Failed to load
  durable context". `TestLoadOperationDistinguishesReadingFromProjecting` pins the mapping.

## The next prompt decodes only what is new

Sharing one branch read per dispatch (above) removed two of the three loads a prompt did, but
the one that stayed still decoded the whole history again every prompt: every stored message
went through `json.Unmarshal` although all but the last few were byte for byte what the
previous prompt had already decoded. On a long session that decode was about a quarter of the
daemon's CPU per prompt, and the checkpoint a turn starts when it finishes paid it a second
time, because the turn's own reply had just moved the branch.

Each session now remembers the decoded messages of the branch it loaded last (one branch,
never more; `context.DecodeCache`, held by the session actor and released when the session
closes). The next load of the same session:

- asks the store only for the entries after the remembered leaf (`ActiveBranchFrom`), instead
  of reading every payload again, and
- decodes only the entries it has not seen. An entry is reused only when its id, kind, role
  and payload bytes are all unchanged.

What does not change: the messages the model receives, the entries the session reports, and
every error. The tool-exchange repair, the validation and the compaction replay still run over
the full list on every load, so a call that was unanswered a moment ago and answered now is
projected exactly as before. Anything that is not a plain append - a compaction, a switch to
another branch, a fork, an edit - drops the remembered branch and reads and decodes the whole
thing once, then the next prompt is incremental again. Every branch gets its own copy of the
decoded messages, so one dispatch cannot change what the next one sees. The entry payloads are
the exception: they are read-only bytes (a `Branch` is immutable) and the biggest thing a long
session holds, so the remembered branch, its index and every `Branch` share one copy of each
instead of one apiece (`TestDecodeCacheRetainsEachPayloadOnce`: three copies became one, plus the
decoded text).

There is nothing to turn on or off, and no new setting. The only way to see it is the time a
prompt takes before the request leaves the daemon (`session.context` in a trace, see
"Tracing"), which no longer grows with the length of the history.

Measured with `go test -bench LoadBranchStore -benchtime=200x ./internal/context/` on a real
store: a 400-message branch (600 bytes each) that grows by two messages per prompt, one
branch load per prompt:

| branch load | ns/op | B/op | allocs/op |
| --- | --- | --- | --- |
| every message decoded again (before) | 4,446,000 | 2,193,000 | 21,091 |
| only the new entries read and decoded | 1,335,000 | 803,000 | 844 |

Without the database (`BenchmarkLoadBranchAppend`, the decode alone) it is 1.23 ms against
65 us.

### What proves it

- `internal/context/decode_cache_test.go` —
  `TestDecodeCacheMatchesAnUncachedBuildAcrossBranchChanges` compares a cached load with a
  plain build across appends, a tool call that is answered later, a compaction that retains an
  entry, a switch to an ancestor and to a sibling, and an in-place edit (also a role that
  disagrees with its payload); `TestDecodeCacheReadsOnlyTheNewSuffixFromTheStore` does the same
  on a real store and counts the reads: an append is one suffix read, a compaction, a switch
  away from the remembered leaf and an edit are one full read each, and the entries are equal;
  `TestDecodeCacheDecodesOnlyNewEntries` pins the decode count;
  `TestDecodeCacheBranchesAreIndependent` scribbles over a loaded branch and checks the next
  load; `TestDecodeCacheReleaseDropsAndStaysEmpty` and `TestDecodeCacheConcurrentLoads` (run
  with `-race`) cover the release and the dispatch racing its checkpoint.
- `internal/session/decode_cache_requests_test.go` —
  `TestProviderRequestBytesMatchWithTheDecodeCacheAcrossEveryBranchChange` replays a scripted
  session (tool rounds, a compaction, a switch back to the first prompt, then an edited first
  prompt with a tool round) twice, with and without the cache, and compares the six provider
  requests byte for byte with each other and with `testdata/provider_requests_cached.json`,
  which was captured from the uncached loader. It also checks the cache is empty once the
  session has closed. The earlier pinned file, `testdata/provider_requests.json`, still passes
  unchanged.

## A long session's request body is built in one buffer

Every model request carries the whole history, so on the 40th prompt of the harness benchmark
the body is about 11 MB, and it is built again for each of the four requests a prompt makes.
`json.Marshal` builds such a body in a buffer that doubles as it grows (its pooled buffer is
usually collected between two requests) and then copies the result out: about four bodies of
allocation per request and three live at the peak. That was 80% of everything the daemon
allocated, and because the Go collector lets the heap reach twice what is live, it was most of
the daemon's resident size: the daemon went from about 190 MB to about 280 MB once the decode
cache above kept a branch alive, although the cache itself holds about 20 MB.

A body of 256 KiB or more is now encoded message by message straight into one buffer sized
from the history (`encodeRequestBody` in `internal/provider/openai/body.go`). The bytes are
exactly those `json.Marshal` returns for the same request - the fields around the messages are
still encoded by `json.Marshal` from the same struct - so the provider, the retry wrapper, the
headers and the trace spans see no difference. There is nothing to configure.

Harness benchmark, "memory after 40 prompts" (sum of resident sizes of the TUI, the daemon and
the Python kernel, one run each from `/tmp/phase34/inv-memreg`): before the decode cache 338 and
354 MB (daemon 178 and 195), with it 415 and 452 MB (daemon 260 and 296), with both fixes
322 to 338 MB (daemon 167 to 183), and the CPU per prompt stays 336 ms (it was 384 with the cache
alone, 729 without it).

### What proves it

- `TestStreamEncodesALongHistoryInAboutOneBodyOfAllocation` (`internal/provider/openai`) fails
  with `json.Marshal`: a 5.4 MB request allocated 20.5 MB (3.8 bodies), the limit is 1.7 bodies.
- `TestRequestBodyIsByteIdenticalToJSONMarshal` compares the bytes sent for plain, empty,
  escaped (`<`, `>`, `&`, U+2028, invalid UTF-8), long, image and tool-definition requests.

## The branch read itself: two phases, not a temp B-tree

Sharing one branch read per dispatch (above) removed two of three loads. The load that
remained still cost more than it should, because of how it was written: `ActiveBranch`
selected the ancestry with a recursive CTE and then asked SQLite to `ORDER BY e.sequence`
over a result set that carried the `payload` column. SQLite cannot deliver that order from
an index, so it sorted every hydrated row in a TEMP B-TREE, and once a conversation is a few
megabytes that tree spills to disk. In a 40-prompt session with ~11 MB of history, writes to
the spill file were 52% of the samples in a CPU profile of the read.

The read is now two statements in one read-only transaction. The first walks the ancestry
and returns only `(row_id, sequence)` — a few hundred narrow rows, answered from the
`(session_id, id)` index with no sort. Go orders those in memory. The second fetches the
full rows by `INTEGER PRIMARY KEY` in chunks of rowids, and the payloads are placed back in
walk order. `ActiveBranchFrom`, which a compacted session reads its provider context
through, had the same `ORDER BY` and the same spill, and got the same treatment.

Nothing a caller sees changes: the same rows, in the same order, with the same
`ErrNotFound` on a missing session and the same fast path for a session with no active
entry. The one thing that is now stronger is consistency — both statements run in one
transaction, so an append that lands mid-read can no longer make the fetch see a row the
walk did not.

| `ActiveBranch`, 40 prompts / 10.5 MB / 200 entries | ns/op | B/op |
| --- | --- | --- |
| one statement with `ORDER BY` (before) | 21,500,000 | 23,736,000 |
| narrow walk + rowid fetch (after) | 5,100,000 | 23,712,000 |

That is 4.2x less CPU for the read, and the spill is gone: the same profile that spent 52%
of its samples in `pwrite` spends 8.6%, all of it ordinary WAL writes. The bytes are
unchanged because the payloads still have to be copied out of SQLite — this fix is about the
sort, not the copy.

To re-measure on this machine:

```sh
go test -run XXX -bench BenchmarkActiveBranchPromptShape -benchmem ./internal/store/
go test -run XXX -bench BenchmarkActiveBranchPromptShape -cpuprofile /tmp/branch.prof ./internal/store/
go tool pprof -peek '_seekAndWriteFd' /tmp/branch.prof   # the spill, when there is one
```

### What proves it

- `internal/store/branch_plan_test.go` — `TestActiveBranchPlansAvoidATempBTree` asserts the
  walk's plan has no `TEMP B-TREE` and never names the payload column, and that the fetch is
  an `INTEGER PRIMARY KEY` lookup; it fails on the pre-fix query, whose plan ends in
  `USE TEMP B-TREE FOR ORDER BY`. `TestActiveBranchFromPlansAvoidATempBTree` does the same
  for the compacted-session path.
- The same file pins the semantics the split must keep:
  `TestActiveBranchReadsTheSameRowsInTheSameOrderAsOneOrderedStatement` compares every field
  of every row against the single ordered statement it replaced, on a branch with a fork
  beside it, and `TestActiveBranchHydratesABranchLongerThanOneFetchChunk` crosses the
  512-row fetch chunk twice to prove no row is reordered, dropped, or duplicated.
- `TestRecursiveBranchQueriesNeverScanEntries` still holds for the new walk: it is driven by
  the CTE and probes `entries` by `(session_id, id)`, never by table scan.

## The compaction trigger measures the branch it will cut

A proactive checkpoint asks two questions: how large is the context, and is it past the
trigger. The size came from two different places. The controller measured the branch it had
just loaded and decoded; then, if the session was near the trigger, it asked the daemon for a
second reading, and the daemon answered by reading the session row, the branch and the
footer's meter out of the store. On the harness session that second reading ran six times per
prompt, and each call was a session read, a branch read and a full decode of the transcript:
about 13 µs and 78 allocations on a 40-exchange branch, on top of the work the controller had
already done on the same messages.

It is now a function of the messages the controller is about to cut. Nothing is read from the
store, and nothing is decoded twice.

What the second reading is for does not change. An ACP agent's reply reports the agent's own
accounting, and an agent totals every request of a turn there, so a 150k context read twelve
times reports 1.8M. The meter estimates such a reply like any other message instead of
trusting it, and dropping it can make the estimate fall back to an earlier, larger base — the
only case where the second reading is larger than the controller's own estimate. When no
message on the branch carries an ACP reply there is nothing to add, and the daemon says so
(`known` is false) rather than walking the transcript a second time to return the number the
controller already has.

One behaviour follows from measuring the right branch, and it is deliberate: a reply that
lands while a checkpoint is running is not in the branch that checkpoint measured, so it is
counted at the next one. The old reading took whatever the store held when it ran, which after
a turn appended its reply was a longer branch than the one being compacted — a checkpoint
could fire on a branch below the trigger and then choose its cut from a different message
list. The turn-end checkpoint runs after the turn's final append, so a turn that crosses the
threshold is still checked at that turn's end, and `NeedsCompactionBeforeDispatch` remains the
pre-dispatch guard against a request that would overflow the window.

| one checkpoint's reading, 40 exchanges, ACP reply at 20 | ns/op | B/op | allocs/op |
| --- | --- | --- | --- |
| store read + footer meter (before) | 12,800–13,200 | 2,864 | 78 |
| over the messages the controller holds (after) | 650–1,130 | 9,472 | 1 |

The bytes go up because the reading copies the message list before it clears the ACP usage —
a shallow copy of the slice header array, not of the content — and it allocates once instead
of 78 times.

### What proves it

- `internal/app/compaction_observed_test.go` — `TestObservedTokensDecisionIsUnchanged`
  compares the number the controller compares against its trigger, old path against new, over
  eight branch shapes (plain, an ACP reply in the history of a session that switched to a yazi
  model, ACP replies only, a compaction, a retained tail, an empty branch) at a known, a small
  and an unknown window; `TestObservedTokensCheckpointDecidesTheSame` runs the real controller
  twice over the same fixture and requires the same `Started`, `Compacted` and `BeforeTokens`,
  which are what a client sees in the compaction event. `TestObservedTokensTouchesNoStore`
  asserts the reading opens no span at all, `TestObservedTokensSkipsTheSecondWalkWithoutAnACPReply`
  pins the "nothing to add" answer, and `TestObservedTokensReadsTheBranchBeingCompacted` pins
  the divergence above: a reply appended between the controller's load and the reading crosses
  the trigger under the old path and does not under the new one.
- `BenchmarkObservedContextTokens` in the same file is the A/B in the table.

### One checkpoint per turn, and only when one would compact

A turn makes one provider request per tool round, and every request used to start a
proactive checkpoint of its own. On the harness session that was six per prompt,
five of them measuring a branch that had not moved since the previous one: the
checkpoint was 103 ms of a 400 ms prompt, and 0 of the 240 checkpoints in a
40-prompt run compacted anything.

A request boundary now starts a checkpoint only when the controller says that a
checkpoint started there, on the branch the dispatch already loaded and decoded,
would compact. It asks `Controller.ProactiveDue`, which is the same function the
checkpoint itself uses to decide whether to do any work (`decideProactive`), so the
answer is equal by construction: a skip happens only when a checkpoint started at
that boundary would have measured the branch and returned.

Two earlier attempts at this got the arithmetic wrong in different ways, and both
are worth knowing about because they are the reason the decision is not
reimplemented:

- The gate compared "the number the last checkpoint measured plus a chars/4
  estimate of what was appended since". The controller's number is the provider's
  own reading on the newest reply it trusts plus an estimate of what follows, so a
  reply reporting more than chars/4 (code, JSON, logs, CJK) moved the base and the
  sum understated the branch.
- The measured leaf is an *entry* while the measured number is a *projection*. A
  checkpoint that lands while a tool runs measures a branch from which the
  unanswered call has been dropped, records that entry, and the call comes back in
  full at that same entry when the result arrives — so anything derived by summing
  what follows the entry misses it.
- Neither attempt applied the provider-reading merge (`ObservedTokensForBranch`),
  so an ACP reply whose stripped meter exceeded the estimate was invisible to it.

The turn-end checkpoint is unchanged and always runs, after the turn's last append,
so a turn whose reply crosses the trigger is still compacted at that turn's end.
`NeedsCompactionBeforeDispatch` remains the pre-dispatch guard against a request
that would overflow the window.

The gate's cost is one estimate walk over messages the dispatch already decoded:
2.1 ms on the benchmark session's 8 MB branch, against the ~10 ms a checkpoint's
branch read cost. It is not free, and it is the floor the design has — the
controller's number is a walk over the projection, and the gate cannot know it
without taking it.

A checkpoint no longer re-reads the branch it was handed either. Its hint is stale
by the time it runs — the turn appended its reply after the request captured it —
but the branch it has to measure is exactly the cached one plus that append, so the
decode cache asks the store for the entries after the cached leaf (one primary-key
probe and one row) instead of walking and hydrating the ancestry.

| one 4-tool-round prompt, 200-entry / 8 MB branch | checkpoints/prompt | ms/prompt |
| --- | --- | --- |
| before | 3.40–4.20 (median 3.60) | 36.8–130.8 (median 64.4) |
| after | 1.00 | 14.6–14.8 |

One checkpoint per prompt is the turn-end one; every request boundary in the turn
is a skip. The figures come from one driver on this Mac (`TestP69PromptCost`, an
overlay probe rather than a committed test, three runs each, same tree apart from
the change); the wall-clock column is noisy on a shared machine, the checkpoint
count is not.

### What proves the gate

- `internal/context/controller/proactive_due_test.go` —
  `TestProactiveDueAgreesWithTheCheckpointItPredicts` runs both answers over every
  branch shape the two reviews found (plain, a provider reading above the trigger,
  an unanswered tool call at the leaf, the tool result arriving at that leaf, the
  provider-reading merge lifting the number over the trigger, an unknown window)
  and requires `ProactiveDue` and the checkpoint it predicts to agree;
  `TestProactiveDueReportsErrorsRatherThanAnsweringNo` pins that a budget that
  cannot be resolved is an error, not a "not due".
- `internal/session/checkpoint_gate_test.go` — the reviews' probes as tests:
  `TestGateNeverSkipsACrossingTheRealControllerWouldCompact` (each case is a shape
  an incremental arithmetic got wrong), plus the plumbing:
  `TestRequestBoundaryCheckpointIsSkippedWhenTheControllerSaysNotDue`,
  `...StartsWhenTheControllerSaysDue`,
  `...StartsWhenTheTriggerCannotBeResolved` and
  `...StartsForACompactorWithoutTheGate`.
- `internal/app/growth_gate_wiring_test.go` —
  `TestCompactorAdapterEngagesTheGrowthGate` drives a real four-tool-round turn
  through the real service and the real `compactorAdapter` and requires the gate to
  have skipped request boundaries. The gate is an optional interface, so a renamed
  method on the adapter would not break the build: it would silently turn the
  optimisation off, and this is the test that fails when it does.
  `Actor.CheckpointGate` reports the two counts, which is the only way to see a
  decision that by design starts no work.
- `internal/context/checkpoint_read_test.go` —
  `TestCheckpointExtendsTheCachedBranchInsteadOfRereadingIt` (a stale hint plus the
  turn's append reads no full branch at all and produces the same branch as an
  uncached load) and `TestDecodeCacheHoldsExactlyThePrefixItVerified`.
- `internal/context/decode_cache_test.go` — the existing
  `TestDecodeCacheReadsOnlyTheNewSuffixFromTheStore` still pins which reads reach
  the store, and `TestDecodeCacheMatchesAnUncachedBuildAcrossBranchChanges` pins
  that a cached load is byte-identical to an uncached one across an append, a
  compaction, a rewind, a sibling and an in-place edit.

## What proves it

- `internal/profiling/phases_test.go` — spans record, order by start offset, keep
  their error, stay safe under concurrent writers, and stop growing after
  `Stop`.
- `internal/profiling/collector_test.go` — every kind produces a file with the
  pprof gzip magic (a trace produces a trace header), a second concurrent request
  is refused, `--seconds` is bounded at both ends, the block and mutex rates are
  restored, and a cancelled collection stops.
- `internal/profiling/startup_profile_test.go` — the two files, their modes, the
  tightened directory, the stop timer, and that a run which never became ready
  removes its files.
- `internal/integration/profiling_test.go` — an isolated daemon: `daemon timings`
  names the real phases, `daemon profile heap` writes a parseable 0600 profile,
  the daemon refuses an unbounded request over the wire, and
  `YAZI_PROFILE_STARTUP` produces a readable CPU profile and trace.
- `cmd/yazi-runtime/daemon_profile_test.go` — the startup line is silent on a
  fast start, names a slow phase, and prints the table when asked.
- `internal/tracing/tracing_test.go` — the OTLP JSON shape against a fake collector (ids,
  parents, attributes, status, resource), the file exporter, sampling per trace, queue
  overflow dropping without blocking, `Shutdown` flushing, redirects to another host refused,
  one export error log a minute without the URL path, zero allocations while off, and that
  the shared file holds no raw private id, hostname, or pid.
- `internal/profiling/trace_test.go` — the startup phases become `startup.<phase>` spans under
  one `startup` root with their real start times.
- `cmd/yazi-runtime/daemon_trace_test.go` — tracing is off by default, ignores `OTEL_*`, and
  a bad setting never echoes a URL path.

## A cold start: who starts the daemon, and when

`yazi` is a launcher that execs into `yazi-runtime`, and the runtime starts the
daemon when nothing is listening. Measured from the fork of `yazi` to the
moment the TUI header shows its totals, a cold start used to be:

| ms | what |
| --- | --- |
| 0.3 | the launcher's own init |
| 15 | the runtime's package init (netdb, catalog, sqlite) |
| 1.5 | spawn the daemon |
| 11 | the daemon's exec and package init |
| 6 | the daemon's `serve`: store, service, `listen` |
| 2.3 | the client's dial loop noticing the socket |
| 7 | handshake, `session.create`, settings, attach, preferences |
| 3 | theme, first frame, the header's `agents.view.totals` |

The two 15ms halves are independent of each other and were paid in sequence.
The launcher now starts the shared daemon **before** it execs
(`cmd/yazi/prespawn.go`), so the daemon's exec, init and `serve` overlap the
runtime's init instead of following it. The pre-spawned process is the one the
runtime would have started: the argv comes from `cli.DaemonServeArgs`, the
config from `cli.SharedDaemonConfig`, and the test-binary guard from
`cli.TestBinaryDaemonRefusal` — one spelling of the command line, used by both
paths (`cmd/yazi-runtime/daemonServeArgs` is now a call to it).

What the pre-spawn does **not** do, and why:

- It does not start a daemon when one is already listening on the resolved
  socket. A second one would exit on the socket lock; spawning it would be a
  wasted process on every warm launch.
- It does not run for `--version`, `--help`, `sessions list`, `shutdown`, or any
  other command the launcher or the runtime answers without the shared daemon.
- It does not run for an invocation-scoped launch (`--no-session`,
  `--session-dir`): those get a private in-process daemon.
- It does not run during a managed update: an activation journal or a held
  `.install.lock` leaves the start to the runtime, which replays the journal
  before it connects.
- It refuses to start a Go test binary as the daemon, exactly as the runtime's
  own autostart does.

**One behaviour difference.** If the runtime fails *before* it connects — a
config that does not parse, a `--theme` path that does not exist — a daemon may
now be running that would not have been started. It is the same daemon the TUI
would have left behind after a normal exit, it holds no session, and it exits on
idle like any other. Nothing else changes: a mismatched live daemon, a managed
update and an invocation-scoped launch all take exactly the path they took
before, because the pre-spawn declines those cases and the runtime's autostart
is still the fallback for everything.

**What it costs.** The launcher now links `internal/config`, `internal/endpoints`
and `internal/update` so it can resolve the daemon it is about to start, and
their package init runs before `main` in every `yazi` invocation. `yazi
--version` and `yazi --help` therefore went from ~3.1ms to ~5.0ms on this
machine: about 2ms on a metadata command, in exchange for 11–16ms on every cold
start. Nothing else in the launcher's behaviour changed.

Two smaller changes on the same path:

- The dial loop that waits for a spawned daemon probes every 1ms for its first
  50 attempts instead of backing off to 5ms after three
  (`cmd/yazi-runtime/daemon_startup.go`). A local unix dial costs tens of
  microseconds, a cold daemon listens ~17ms after the spawn, and the old table
  could add up to 5ms to a start that had been ready for four of them. Past
  50ms the interval grows, because what is still starting then is first-run
  provisioning, not a cold daemon.
- The launch reads `ui.preferences` once and derives the theme, the transcript
  detail mode, the alternate-screen default and the onboarding card from that
  one map (`cmd/yazi-runtime/interactive.go`). It used to ask four times, for
  four keys of one document, before the first frame.

Measured on this machine (parent-observed, the harness's own ready pattern, 8
cold rounds each, interleaved so both saw the same load; the box was busy, so
the minimum is the honest figure and the median is the same change under load):

| | before | after |
| --- | --- | --- |
| TUI's own ready (`ready` row of the table) | min 28.2ms, median 39.3ms | min 14.1ms, median 18.5ms |
| header totals on screen (the harness's pattern) | min 43.8ms, median 66.7ms | min 33.2ms, median 41.4ms |
| warm launch, same pattern | min 43.2ms, median 68.2ms | min 34.9ms, median 48.2ms |

The modernc.org/libc bump that makes netdb lazy (`go.mod`: `modernc.org/libc`
v1.70.0 → v1.80.1, `flake.nix` `vendorHash` updated) removed 3.66MB and 44k
allocations from the init of *every* yazi process, 2.5–12ms of it. It is a
version bump, not a fork: upstream v1.78.0 made the tables load on first use.

`TestPrespawnStartsTheDaemonTheRuntimeWould`,
`TestPrespawnLeavesAListeningDaemonAlone`, `TestPrespawnRaceLeavesOneDaemon`,
`TestPrespawnSkipsMetadataAndScopedLaunches`,
`TestPrespawnSkipsARemoteDefaultEndpoint`, `TestPrespawnRefusesATestBinary`,
`TestPrespawnDetachesFromTheTerminalSession` and `TestLauncherPreSpawnsBeforeExec`
(`cmd/yazi/prespawn_test.go`) pin the launcher half;
`TestDaemonStartupRetryDelayProbesFastWhileAColdStartIsLikely` and
`TestDaemonStartupRetryDelayStaysUnderItsBudget`
(`cmd/yazi-runtime/daemon_startup_test.go`) pin the probe interval;
`TestLaunchPreferencesDeriveFromOneMap`, `TestLaunchReadsUIPreferencesOnce` and
`TestLoadUIPreferencesReportsFailure` (`cmd/yazi-runtime/interactive_prefs_test.go`)
pin the single preferences read.


## A fork copies through the same two-phase read

The branch readers are not the only payload-carrying walk. `Ancestors` — the read
`/fork` uses to copy a session up to (but not including) the message the user
picked — was still one recursive CTE that carried the `payload` column and ended
in `ORDER BY sequence`. SQLite answered it with the same `USE TEMP B-TREE FOR
ORDER BY` the branch read dropped, and the spill was worse here than anywhere
else, because a fork is the one read that walks an *unbounded* ancestry: the
whole conversation up to the picked message, not a tail bounded by entries or
bytes.

What that did to the user: the picker answered (its own projection query is
bounded), the user picked a message, and then nothing appeared to happen. The
daemon was grinding through the sort — measured end to end through
`ForkPosition` on this machine:

| session | before | after |
| --- | --- | --- |
| 4,000 entries, ~125 MiB of payloads | 6.9s | 1.8s |
| 8,000 entries, ~250 MiB of payloads | 14.1s | 3.8s |
| 3,000 entries, ~740 MiB of payloads (64 KB-plus tool answers) | 17.1s | 7.9s |

The spill is also super-linear in the payload bytes: past the sorter's budget
every added row re-reads the spill file it wrote, which is why the fork's cost
grew faster than the history did. And while it ran, the fork's copy transaction
held the store's single writer, so every other write in the daemon queued behind
it — to the user the whole daemon looked wedged, not just `/fork`. The TUI's
`session.fork` call has no deadline, so it reported nothing at all; a plugin
calling the same method through the facade would have hit the 30-second
`session.fork` budget. "The fork produced nothing" was a fork that had not
finished yet.

The read now uses the branch readers' shape: `ancestorsWalkQuery` walks the path
from the picked message to the root as `(row_id, sequence)` pairs — no payload
column, no ORDER BY — and `readBranchRows` orders those in Go and fetches the
full rows by rowid in one read-only transaction. Nothing a caller sees changes:
the same rows, in the same order, with the same `ErrNotFound` on a missing
session or entry. `tree.ancestors`, which serves the tree panel's lineage view,
goes through the same read and gets the same fix for free. The copy half is
unchanged and remains linear in the bytes it duplicates — a fork still has to
write every payload it keeps once.

### What proves it

- `internal/store/treeops_plan_test.go` — `TestAncestorsPlansAvoidATempBTree`
  asserts the walk's plan has no `TEMP B-TREE` and never names the payload
  column, and that the walk probes `entries` by `(session_id, id)` rather than
  scanning. It fails on the pre-fix query, whose plan ends in
  `USE TEMP B-TREE FOR ORDER BY`; the test also explains the pre-fix statement
  itself and requires that plan to still carry the spill, so the pin cannot go
  stale while the reference query is what it replaced.
- The same file pins the semantics the split must keep:
  `TestAncestorsReadsTheSameRowsInTheSameOrderAsOneOrderedStatement` compares
  every field of every row against the single ordered statement it replaced, on
  a branch with a sibling off the walked path and a second session reusing the
  same entry ids; `TestForkPositionCopiesAnAncestryLongerThanOneFetchChunk`
  forks a 1,200-entry chain from its middle, walking a 600-entry ancestry that
  fills one 512-row fetch chunk and spills 88 rows into the next, and checks
  the copy ends one entry short of the picked message.
- `TestRecursiveBranchQueriesNeverScanEntries` still holds for the new walk.
- `internal/app/session_fork_test.go` —
  `TestSessionForkProducesTheConversationBeforeTheChosenMessage` runs the
  daemon's `session.fork` on a 600-entry history and checks the session it
  produces: the 300 entries before the picked message, the inherited cwd, the
  active leaf and message count, and that the fork is lineage, not a subagent.

To re-measure on this machine:

```sh
go test -run XXX -bench BenchmarkForkPositionPromptShape -benchmem ./internal/store/
```

## Daemon memory: allocation churn on a long-lived daemon

A daemon that has been up for hours is usually not leaking. Its live heap is small
(`go tool pprof -top -inuse_space`), and most of its resident memory is GC headroom plus
address space the allocator freed but did not return. What keeps the footprint up is the
allocation rate (`-alloc_space`): the more a daemon allocates per second, the more headroom
the GC keeps and the higher one spike pushes the footprint. A live daemon at ~800 MB
resident had a 337 MB physical footprint (750 MB peak) with only ~71 MB of live Go heap; it
had allocated 72.8 GB in its first twenty minutes.

Measure an isolated daemon, never the one serving you:

```sh
yazi daemon profile heap --seconds 1 --output /tmp/heap.pprof
go tool pprof -top -alloc_space /tmp/heap.pprof
go tool pprof -top -inuse_space  /tmp/heap.pprof
vmmap --summary <daemon pid>        # Physical footprint, and its peak
```

A heap profile is a snapshot, so `--seconds 1` is enough, and alloc_space is cumulative
since process start: two profiles give a rate by subtraction. The rig under `.yazi/rig` is
the isolated daemon to run this on - its own state directory, socket, seed and ports. The
numbers below come from a fixed workload: five idle minutes with a web page and a TUI
attached, twenty turns in a session holding three 3200x2400 images, then twenty session
switches. The store was seeded large (thousands of sessions, agent lifecycle rows and
settings blobs) so one full-table scan is visible where the stock 282-session snapshot
hides it.

### What the churn was

| source | why it repeated |
| --- | --- |
| `imageroute.DefaultResizer.Resize` | Every turn re-routed the whole branch, and every over-limit image in it was decoded and rescaled again (~140 MB per call). |
| `store.AllAgentLifecycles`, `ListSessions`, `AllSessionPreferences` | Three polled methods rebuilt whole tables: the web rail reads `session.list` every 2 s, the roster reads `agents.view.list` every 2.5 s, and every connection snapshot answers `agents.view.totals`. |
| `encoding/json.Marshal`, `protocol.AppendEnvelope` | The same multi-megabyte list replies were marshalled and framed again on every poll. |
| `withACPModels` -> `AllSessionPreferences` | `session.list` decoded every session's settings JSON to find the few sessions running on an ACP agent. |

### What changed

- **A resize is content-addressed.** `imageroute.Router` keeps a byte-bounded LRU of results
  keyed by SHA-256(media type + bytes) plus the limit tuple, checked before the decode and
  filled after validation. The same image and limits never decode or resize twice; a
  changed image or limit is a new key, so nothing needs invalidating. One collection runs
  on a miss: a resize allocates several times the image in temporary buffers, and without
  it one image's garbage overlaps the next (three 3200x2400 images: 559 MB peak without,
  207 MB with).
- **Polled list replies are cached as their exact encoded bytes.** The key is method and
  request; each entry carries the version of the state it was built from - SQLite's
  `total_changes()` on the daemon's single writer connection, a broadcast epoch the Service
  bumps on every published event, a digest of attached clients, actors and processes, and
  the endpoint registry's file stamp. A hit serves `json.RawMessage`, so the envelope only
  compacts bytes that are already compact; a miss rebuilds exactly as before. One entry per
  request means a newer state replaces the old payload instead of keeping every version.
- **`agents.view.totals` is cached the same way.** It is a full scan of sessions, lifecycle
  rows, preferences and usage, and it is answered inside every turn-end snapshot.
- **`withACPModels` reads only ACP rows**, through a partial expression index on
  `json_extract(settings,'$.acp_agent')`, so no other session's settings are decoded.
- **WAL commits stop fsyncing every turn.** `synchronous` went from FULL to NORMAL while
  `journal_mode` stays WAL: a process crash keeps every committed transaction (the WAL
  replays), an OS crash or power cut can lose the last commits. The twenty-turn window went
  from 187 fsyncs to 4.

### Before and after

| | before | after |
| --- | --- | --- |
| idle allocation rate (5 min, web + TUI attached) | 15.4 MB/s | 3.2 MB/s |
| idle allocation, total | 4.6 GB | 0.97 GB |
| 20 image turns | 16.1 GB | 3.1 GB |
| per image turn | 803 MB | 154 MB |
| `agents.view.list` per call | 27.0 MB | 5.2 MB |
| `session.list` per call | 10.2 MB | 4.7 MB |
| `agents.view.totals` per call | 10.9 MB | 2.7 MB |
| connection snapshot per call | 1.0 MB | 0.9 MB |
| fsyncs in 20 turns | 187 | 4 |
| physical footprint, turns end | 443 MB | 113 MB |
| physical footprint, peak | 744 MB | 336 MB |

The per-call numbers are five calls averaged, taken right after the switch phase - a state
that just changed, so they include one rebuild of each reply. In steady state (nothing
changing) those calls allocate only the wire copy of the cached payload.

### What is left

The remaining idle allocation is the wire itself. Each polled reply is copied once into
the envelope and once into the frame, and the client contract fixes the payload size: the
web rail asks for every session every two seconds. At this rig's 3100 sessions that floor
is about 3 MB/s, so the idle rate cannot approach zero without a protocol-level zero-copy
reply or a client that pages. The daemon-side recomputation is gone - the after profile's
idle path is `newEnvelope` compacting the cached payload and `AppendEnvelope` framing it,
nothing else. The incremental list polling described below is the protocol change that
removes most of this floor for the two web lists.

### PEAK memory: one decode per image, shared image bytes, a bounded scaler

The numbers above are allocation totals. The peak is a different question: what is
resident at the worst moment. It is the first turn that sends three 3200x2400 images -
the branch is re-routed, every image is over the limit, and each one is decoded, scaled
and encoded. Measured on the same fixed workload, with a fresh image session and a fresh
daemon for every run (reusing one session made later runs carry a longer branch), three
runs each, median with the spread:

| | before | after |
| --- | --- | --- |
| physical footprint, peak | 344 MB (340-353) | 213 MB (204-231) |
| physical footprint, right after the turns | 126 MB (119-147) | 139 MB (111-154) |
| physical footprint, idle | 90 MB (85-96) | 92 MB (91-105) |
| live Go heap, right after the turns | 51 MB (47-52) | 49 MB (46-51) |
| allocated by the 20 image turns | 3.02 GB | 2.12 GB |
| per image turn | 151 MB | 106 MB |
| CPU, 20 image turns | 3.05 s (3.03-3.17) | 2.79 s (2.78-2.85) |
| CPU, first turn (three resizes) | 0.95 s (0.93-0.97) | 0.72 s (0.72-0.73) |

What the peak was. A heap profile taken during the turn: `x/image/draw`'s kernel scaler
allocates `destWidth*sourceHeight*32` bytes for one `Scale` - 153 MB for one
3200x2400 -> 2000x1500 resize, and the turn scales three images - on top of two full
decodes of every source (the validating decode, then the resizer's) and a third decode of
every result. Live at the sample were the copies instead: cache hits cloned per route,
the branch cloned message by message, and the decode cache's clone of every image it
returned.

What changed.

- **One decode per new image.** The router reads the header first (`DecodeConfig`),
  refuses a header claiming more pixels than a decoder may allocate (a decompression
  bomb: 268 MP, a 200 MP photo is accepted), applies the limits to the header, and then
  decodes once: for a pass-through that decode is the validation; for a resize it is
  handed to a resizer that can take a decoded image (`decodedResizer`, implemented by
  `DefaultResizer`). A resizer that cannot take it gets the bytes as before, and only
  then is there a second decode.
- **A streaming scaler.** The Catmull-Rom scale is a port of the two passes of
  `x/image/draw`'s kernel scaler with the same arithmetic: the horizontal pass runs one
  source row at a time into a ring holding only the rows the current destination row
  needs, so the temporary is about `dw*(4*scale+2)*32` bytes - under 1 MB for a 2000 px
  destination - for every source size, coprime or not. It is byte-identical to the
  one-shot scaler (`TestStreamScaleMatchesXDraw`: the nine common sizes, 200 random
  sizes, all source types, non-zero origins, alpha) and faster (3456x2234 RGBA: 136 ms
  and 0.96 MB per op against 194 ms and 143 MB). One destination buffer serves every
  encode attempt, and the JPEG background is flattened into it with the exact integer
  arithmetic of `image/draw` (`TestFlattenMatchesDrawOverWhite`) instead of a second
  full-size image.
- **One resize at a time.** A daemon-wide slot serializes scale-and-encode, so two chats
  sending images at the same moment cannot stack their temporaries
  (`TestResizeIsSerialized`, which fails without the slot with "8 resizes ran at once").
- **Images are shared read-only, not copied.** Routed messages share the caller's image
  bytes (`cloneMessages` copies only the slices routing can replace), a resize cache hit
  is the cached image itself, and a decode-cache hit shares the image payload. Nothing
  in the tree writes into an image: a part that changes is replaced whole.
  `TestResizeCacheResultsAreSharedReadOnly` and `TestDecodeCacheHitSharesImagePayloads`
  pin that a caller that replaces its image leaves the cache alone, and the touched
  packages pass under `-race`.

Hard cases, physical footprint peak (vmmap), three runs each (before -> after): three
3456x2234 screenshots 242/243/257 -> 149/151/149 MB; an odd 3413x2187 window
243/244/245 -> 99/101/101 MB; 1713x1097 is 1.88 MP with both sides under 2000, so it is a
pass-through under the default limits and stays at ~39 MB. Three chats sending an image
at the same moment, five alternating runs each (RSS): 158.9, 163.1, 160.8, 107.5, 160.2
before and 120.0, 143.0, 152.9, 159.6, 121.6 after (median 160 -> 143 MB, spreads
overlapping). A single earlier run of that case read 488 -> 667 MB; it was not
reproducible and its peak was startup and discovery, not the chats.

## Under load: the usage view and the footer

Measured on a copy of a 3 GB database (1,200 chats, 124,000 usage rows and
419,000 of deleted chats).

- The usage view's 30-day chart reads each day as its own range of the time
  index instead of sorting every row of the window: 225 ms down to 115 ms,
  the same sums. One workspace is read as before.
- A chat's footer numbers (tokens and cost of its branch) are read from
  indexes alone, whether the chat was rewound or not: no entry's row is read.
  Over all 1,198 chats the reads fell from 6.4 s to 0.33 s; the chats with
  over 2,000 messages from 1.7 s to 0.07 s in all, and the largest (9,000
  entries, rewound three times) from 0.5 s to 0.02 s.
- The footer's context number fetches only the entries added since its last
  reading, not the whole branch since the last compaction. Per new entry on a
  chat with 4.7 MB since compaction: 5.0 ms and 10.6 MB allocated before,
  1.8 ms and 0.7 MB after.

## Incremental list polling

The web page polls two lists: `session.list` for the sidebar every 2 s and
`agents.view.list` for the subagent roster every 2.5 s. Each answer used to be
the whole list. On this rig (3,100 sessions) one `session.list` answer is about
0.9 MB and one `agents.view.list` answer about 2.5 MB, so an idle page received
about 83 MB per minute while the daemon allocated 3.6 MB/s copying and framing
the same rows again. The reply cache avoided the store reads, but the bytes
still went onto the wire on every poll, and the cache version included a
broadcast epoch that every published event bumped - streamed text deltas
included - so while any turn streamed, every poll rebuilt both lists.

### `since`

A client may send `since` with either method. Without it the reply is
byte-identical to what every existing client gets (checked by running the same
database through the old and the new tree). With it, the daemon answers:

    {"version": "<opaque>", "full": false, "rows": [...], "removed": ["id"]}

- `full: true` carries every row. It is the answer to the first poll, after a
  daemon restart, and whenever the version is unknown or too old.
- `full: false` carries the rows that changed since the client's version and
  the ids that no longer exist. `removed` is left out when it is empty.
- `version` is opaque: the client sends it back and nothing else.
- Row order is not carried. Both lists are ordered by last activity (newest
  first), then id (descending), and every row carries both, so the client
  rebuilds the exact order after merging.

The daemon keeps one state per method and canonical params, shared by every
client: row id -> hash of its encoded bytes and the revision it last changed
at, plus tombstones for removed ids. A row that hashes the same keeps its
revision, so an unchanged rebuild leaves every client's version valid. The
version is a random per-state nonce plus the revision: a restarted daemon, an
evicted state or another daemon can never be taken for the state a client saw.
States are bounded at 64 MB and 32 entries and charged like the reply cache
(payload capacity, ids, tombstones and fixed overhead); there is no per-client
state.

### What invalidates a list

`internal/app/event_invalidation.go` holds the one table. Streamed text,
reasoning and tool-argument deltas, tool progress, side-thread text and
compaction progress no longer invalidate; every other known event kind does,
and an unknown kind always does. A test scans the sources for event kinds and
fails when a new one is not classified. A changed list is rebuilt at most once
per second and concurrent polls share that rebuild; a status, waiting,
created, removed, archived, unarchived, renamed, model or message change
bypasses the floor.

### Measured

Before: dc7ad4cb. After: this change. The
same rig copy, seeded with 3,100 sessions, 5-minute windows, on the same
machine minutes apart. MB = 1024*1024 bytes for the window rows; the
per-call rows are Go's `B/op` from `go test -bench` on the seeded database.

| measurement | before | after |
| --- | ---: | ---: |
| idle 5 min, no client attached: daemon allocation | 0.02 MB/s | 0.03 MB/s |
| idle 5 min, web page + terminal attached: daemon allocation | 3.58 MB/s | 0.04 MB/s |
| idle: bytes sent to the page | 83.4 MB/min | 0.18 MB/min |
| idle: daemon CPU | 0.53 s/min | 0.13 s/min |
| busy 5 min, one streaming chat + five subagents: daemon allocation | 109.4 MB/s | 1.73 MB/s |
| busy: bytes sent to the page | 43.1 MB/min | 3.69 MB/min |
| busy: daemon CPU | 3.20 s/min | 1.35 s/min |
| busy: daemon physical footprint (peak) | 151.7 MB | 142.3 MB |
| one `session.list` poll, steady state | 1.38 MB | 7.3 KB |
| one `agents.view.list` poll, steady state | 2.77 MB | 6.2 KB |
| unchanged answer | 0.9-2.5 MB | 55 B |
| one rename + one removal | the whole list | 331 B |

### Limits

- The machine is shared with other builds, so absolute rates vary by tens of
  percent between runs. The before/after pair is the same harness on the same
  rig minutes apart, not a controlled experiment.
- The busy pair also includes a fix the old profile pointed at: the streamed
  response accumulator and the stream coalescer in `internal/session` now use
  `strings.Builder` for text, reasoning and their signature instead of `+=`,
  which copied the whole answer on every delta. That accumulator was 31.8 GB of
  the old 37.0 GB window; the window is now 1.03 GB in total. The lists' own
  share fell too: `Service.handle` including the reply envelopes went from
  2.92 GB cumulative to 0.43 GB.
- Allocation is `alloc_space` from sampled heap profiles, differenced over the
  window; wire bytes are WebSocket payload bytes counted in the page, not TCP
  bytes.
- The busy rows above use the stub's stream of 1 KB chunks, about 25 times faster
  than a model writes. At a real rate (100 deltas of 4 bytes a second in each of
  six streams, one run each on a loaded machine) the bytes to the page fall from
  77.8 to 3.86 MB/min and the full answers from 247 to 2, but daemon CPU does not
  change (4.94 and 5.13 s/min): the cost per streamed event dominates there.
- Only `session.list` and `agents.view.list` are incremental. Every other
  polled read keeps its reply unchanged.
- A list state remembers at most 4,096 removed ids; a client older than the
  oldest remembered one gets a full answer.
- A changed list is rebuilt at most once per second. A single client polls
  slower than that, so it never waits; with several clients, a change that is
  not one of the important ones can wait out the remainder of a second.
- A poll that waits behind another client's rebuild is answered by the first
  rebuild that began after it arrived, so the wait does not grow with the
  number of clients. A client with no rows yet (a page just opened) is given
  rows under a second old at once. Proven by
  `TestListDeltaQueuedPollsShareTheNextRebuild` and
  `TestListDeltaFirstPollDoesNotWaitForTheFloor` (`internal/app`). Before
  this, with three web pages and a terminal on a daemon with 1,200 chats and a
  chat streaming, the median `session.list` took 1 to 2 s and the slowest in
  twenty 3 s; after, 3 to 6 ms and 1 s.
  Status, waiting, created, removed, archived, unarchived, renamed and model
  changes bypass the floor.
- An incomplete roster read (a live actor that closed between the map copy and
  its snapshot) is not remembered, does not count as a build, and answers a
  client that has a version with an empty delta under its own version - so the
  next complete poll can still be incremental instead of re-sending the list.
- The reply's row order is not sent: the client sorts by last activity then id,
  which is the store's order today. A future daemon order change needs a
  protocol change, not just a client change.
