# Endpoint benchmark (E10)

`scripts/bench-endpoints` measures the current per-call ssh path and the
endpoint-agent path for a remote endpoint against a real `sshd`, and against a
raw `ssh host true` baseline measured in the same run. The sshd runs in a
throwaway `alpine:3.20` container (`--rm`, labelled `yazi.e3.bench`,
`internal/endpointbench/realssh.go`), with an ephemeral key and real network
latency added by `tc netem` (default 20 ms and 60 ms round trip). The qdisc is
on the container's `eth0`, which delays only packets leaving the container, so
the full RTT is applied there; the run measures the real round trip with a ping
from inside the container to its default gateway, prints it next to each RTT
label, and fails if it is more than 20% off the target. In the agent path an `endpointconn` pool
cross-builds `cmd/yazi-agent` for the container's platform, uploads it over real
ssh when it is missing, and then measures every metric on the warm connection.
It never contacts a real host and never touches the live daemon.

`--mode auto` (the default) uses the real sshd when Docker, `ssh` and
`ssh-keygen` are available, and otherwise falls back to `--mode fake`. The fake
`ssh` runs the remote command locally through a loopback latency proxy. It skips
ssh's connection setup (4 or more round trips plus crypto), so it understates the
per-call cost and is meant for unit tests, not for E10 decisions.

Measured on 2026-12-15 (real mode, median of 5, ms; measured RTT is the
container ping round trip printed by the run: 20.4 ms at the 20 ms target and
62.4 ms at the 60 ms target. The cold connect is one cold sample per RTT, with
the agent cross-build cached before the runs; `pass`/`fail` compares the median
with the E10 budget for that row):

| Metric | Budget | 20 ms RTT | Result | 60 ms RTT | Result |
|---|---:|---:|---|---:|---|
| `ssh host true` (new connection) | baseline | 461.9 | — | 981.7 | — |
| `ssh host true` (ControlMaster reuse) | reference | 54.9 | — | 133.6 | — |
| current fs read | <= 1 RTT + 10 ms | 475.3 | fail | 1016.0 | fail |
| current fs edit | <= 1 RTT + 10 ms | 467.4 | fail | 1016.7 | fail |
| current `bash echo hi`, first output | <= 1 RTT + 30 ms | 562.1 | fail | 1149.6 | fail |
| current kernel first cell | — | 1094.6 | — | 2351.7 | — |
| agent cold connect (missing -> upload) | probe + upload + connect | 1898.9 | — | 4115.9 | — |
| agent warm connect (agent present) | one ssh exec, no upload | 471.7 | — | 969.0 | — |
| agent fs read | <= 1 RTT + 10 ms | 21.7 | pass | 62.3 | pass |
| agent fs edit | <= 1 RTT + 10 ms | 23.6 | pass | 61.8 | pass |
| agent `bash echo hi`, first output | <= 1 RTT + 30 ms | 22.0 | pass | 62.3 | pass |
| agent kernel first cell | — | 69.1 | — | 187.8 | — |
| agent `rt.ensure` present | <= 1 RTT + 10 ms | 26.5 | pass | 63.8 | pass |
| agent `spawn_first_tool` | <= 1 s | 1013.9 | fail | 2192.9 | fail |
| agent `spawn_project14` | <= 2 s | 672.0 | pass | 1468.5 | pass |
| agent `projectcopy_sync14` | <= 0.5 s | 87.5 | pass | 166.6 | pass |

The 2026-12-15 run's only E10 miss was agent `spawn_first_tool` at both RTTs
(1013.9 ms at 20 ms and 2192.9 ms at 60 ms against the 1 s budget). The miss
was the spawn path's folder resolution, not the kernel or the child's tool
call: `prepareAgentEndpointSpawn` and the child's remote activation each called
`endpoints.ResolveRemoteCWD`, opening two fresh per-call `ssh` connections.
That is fixed by the ResolveDir change: folder validation now runs over the
already warm endpoint connection (`Conn.ResolveDir`, behind the `resolve`
capability), with the resolved result cached per `(endpoint, connection
generation, path, sandboxed)`, so spawn, the child's activation and a switch
right after a spawn open no fresh ssh; an endpoint without a warm agent or
capability still falls back to `endpoints.ResolveRemoteCWD`. The 2026-12-16
rerun below records the fixed rows alongside the earlier run.

### Rerun after the ResolveDir fix (2026-12-16)

Real mode, median of 5, measured RTT 20.5 ms at the 20 ms target and 62.0 ms at
the 60 ms target. The `ssh host true` baseline was 459.1 ms / 979.0 ms, matching
the idle-machine range (the earlier rows above and the before/after table below
are kept for the record).

| Metric | Budget | 20 ms RTT | Result | 60 ms RTT | Result |
|---|---:|---:|---|---:|---|
| `ssh host true` (new connection) | baseline | 459.1 | — | 979.0 | — |
| `ssh host true` (ControlMaster reuse) | reference | 53.3 | — | 139.4 | — |
| current fs read | <= 1 RTT + 10 ms | 435.0 | fail | 1053.8 | fail |
| current fs edit | <= 1 RTT + 10 ms | 456.9 | fail | 1010.8 | fail |
| current `bash echo hi`, first output | <= 1 RTT + 30 ms | 525.8 | fail | 1155.7 | fail |
| current kernel first cell | — | 1012.0 | — | 2298.2 | — |
| agent cold connect (missing -> upload) | probe + upload + connect | 2140.1 | — | 4259.2 | — |
| agent warm connect (agent present) | one ssh exec, no upload | 456.7 | — | 984.5 | — |
| agent fs read | <= 1 RTT + 10 ms | 21.9 | pass | 70.0 | pass |
| agent fs edit | <= 1 RTT + 10 ms | 22.1 | pass | 65.6 | pass |
| agent `bash echo hi`, first output | <= 1 RTT + 30 ms | 24.9 | pass | 61.5 | pass |
| agent kernel first cell | — | 67.7 | — | 186.1 | — |
| agent `rt.ensure` present | <= 1 RTT + 10 ms | 21.5 | pass | 66.3 | pass |
| agent `spawn_first_tool` | <= 1 s | 124.1 | pass | 270.2 | pass |
| agent `spawn_project14` | <= 2 s | 203.3 | pass | 486.5 | pass |
| agent `projectcopy_sync14` | <= 0.5 s | 134.6 | pass | 174.2 | pass |

The spawn miss is fixed: `spawn_first_tool` fell from 1013.9 ms to 124.1 ms at
20 ms RTT and from 2192.9 ms to 270.2 ms at 60 ms RTT, both well under the 1 s
budget, and `spawn_project14` (203.3 / 486.5 ms against 2 s) and
`projectcopy_sync14` (134.6 / 174.2 ms against 0.5 s) also pass at both RTTs.

### E5 first copy and E10 live switch (2026-12-16)

Real mode, median of 5, measured RTT 20.3 ms at the 20 ms target and 60.2 ms at
the 60 ms target. `ssh host true` baseline **498.2 ms / 981.5 ms**. The first
copy rows have no fixed target; the E10 rows are pass/fail as usual.

| Metric | Budget | 20 ms RTT | Result | 60 ms RTT | Result |
|---|---:|---:|---|---:|---|
| `ssh host true` (new connection) | baseline | 498.2 | — | 981.5 | — |
| `ssh host true` (ControlMaster reuse) | reference | 55.7 | — | 134.3 | — |
| current fs read | <= 1 RTT + 10 ms | 458.6 | fail | 1026.8 | fail |
| current fs edit | <= 1 RTT + 10 ms | 435.5 | fail | 1033.2 | fail |
| current `bash echo hi`, first output | <= 1 RTT + 30 ms | 590.6 | fail | 1168.8 | fail |
| current kernel first cell | — | 1114.8 | — | 2396.7 | — |
| agent cold connect (missing -> upload) | probe + upload + connect | 2075.0 | — | 3647.3 | — |
| agent warm connect (agent present) | one ssh exec, no upload | 443.2 | — | 1027.6 | — |
| agent fs read | <= 1 RTT + 10 ms | 21.1 | pass | 61.2 | pass |
| agent fs edit | <= 1 RTT + 10 ms | 23.0 | pass | 66.0 | pass |
| agent `bash echo hi`, first output | <= 1 RTT + 30 ms | 26.2 | pass | 65.0 | pass |
| agent kernel first cell | — | 69.0 | — | 189.6 | — |
| agent `rt.ensure` present | <= 1 RTT + 10 ms | 29.4 | pass | 65.5 | pass |
| agent `spawn_first_tool` | <= 1 s | 144.8 | pass | 305.8 | pass |
| agent `spawn_project14` | <= 2 s | 215.5 | pass | 477.2 | pass |
| agent `projectcopy_sync14` | <= 0.5 s | 78.0 | pass | 175.2 | pass |
| agent `projectcopy_first_copy_10k` | no fixed target | 3916.9 | — | 4169.9 | — |
| agent `switch_first_pair_10k` | no fixed target | 4502.0 | — | 5884.7 | — |
| agent `live_switch_warm` | <= 1 s | 189.9 | pass | 451.4 | pass |
| agent `live_switch_other_max` | <= 100 ms (max) | 2.1 | pass | 1.7 | pass |

Notes from the same run (`table.txt` notes / `results.json` detail):

- **E5 first copy (a), `projectcopy_first_copy_10k`:** 10,029 files and
  2,242,838 bytes (2.24 MB; 10,000 source files plus packed `.git`) sent by
  `projectcopy.SyncProject` to an empty remote folder. Samples ranged
  3687.0–5075.9 ms at 20 ms RTT and 4053.8–4326.0 ms at 60 ms RTT. Both are
  under the 10 s "profile it" line, so no profile/patch was needed.
- **E5 first copy (b), `switch_first_pair_10k`:** the live switch copied the
  same 10,029 files / 2,242,837–2,242,838 bytes and opened projectsync to
  `in_sync` in 4.50 s / 5.88 s (request to `done`). The `done` phase steps were
  **connect 0/0 ms, sync 4471/5811 ms, kernel 34/72 ms** at 20/60 ms RTT: the
  project copy plus the initial projectsync reconcile is ~99% of the switch;
  kernel snapshot/restore is tens of milliseconds.
- **E10 live switch, `live_switch_warm`:** on a live local session (actor
  running, local kernel started) with an 8-file project (37 project files
  including `.git`) and a warm endpoint (`endpoint.warm` with `kernel: true`
  plus one discarded warm-up switch), the switch's `done` phase steps were
  **connect 0/1 ms, sync 153/377 ms, kernel 33/72 ms** at 20/60 ms RTT; sync
  includes the warm copy cache/marker check and the tiny initial projectsync
  reconcile, not a full project transfer. Both medians pass the 1 s budget.
- **E10 no other session frozen, `live_switch_other_max`:** while each switch
  ran, a second live session answered `session.get` every ~5 ms. Per-iteration
  maxima were 1.13–2.66 ms at 20 ms RTT (162 probes, p99 **2.2 ms**) and
  0.89–14.05 ms at 60 ms RTT (356 probes, p99 **1.7 ms**). The overall worst
  request (14.05 ms) is far under the **100 ms max** threshold; both rows pass.

### Before/after (previous recorded run → this run, ms)

| Metric | prev 20 ms | now 20 ms | prev 60 ms | now 60 ms |
|---|---:|---:|---:|---:|
| `ssh host true` (new connection) | 430.5 | 461.9 | 963.4 | 981.7 |
| `ssh host true` (ControlMaster reuse) | 50.4 | 54.9 | 138.3 | 133.6 |
| current fs read | 459.4 | 475.3 | 1020.3 | 1016.0 |
| current fs edit | 441.0 | 467.4 | 1027.5 | 1016.7 |
| current `bash echo hi`, first output | 537.4 | 562.1 | 1175.1 | 1149.6 |
| current kernel first cell | 1003.0 | 1094.6 | 2347.0 | 2351.7 |
| agent cold connect (missing -> upload) | 1816.6 | 1898.9 | 3690.2 | 4115.9 |
| agent warm connect (agent present) | 431.9 | 471.7 | 1003.3 | 969.0 |
| agent fs read | 23.7 | 21.7 | 66.0 | 62.3 |
| agent fs edit | 22.9 | 23.6 | 68.0 | 61.8 |
| agent `bash echo hi`, first output | 26.0 | 22.0 | 65.6 | 62.3 |
| agent kernel first cell | 102.6 | 69.1 | 273.5 | 187.8 |
| agent `rt.ensure` present | 28.2 | 26.5 | 71.2 | 63.8 |
| agent `spawn_first_tool` | — | 1013.9 | — | 2192.9 |
| agent `spawn_project14` | — | 672.0 | — | 1468.5 |
| agent `projectcopy_sync14` | — | 87.5 | — | 166.6 |

## Run

```sh
scripts/bench-endpoints                         # real sshd when Docker is available; 20 and 60 ms RTT, 5 iterations
scripts/bench-endpoints --mode fake             # fake ssh (unit-test harness only)
scripts/bench-endpoints --rtt 20,60 --iterations 5
scripts/bench-endpoints --agent=false           # omit agent-path rows
scripts/bench-endpoints --out /tmp/e3-bench     # default output directory
```

It prints a table and writes the same table plus JSON to:

- `/tmp/e3-bench/table.txt`
- `/tmp/e3-bench/results.json`

Each measurement is preceded by one discarded warm-up call; reported numbers
are the median of the measured iterations (samples, min and max are in JSON).

## Metrics

| Scope | Metric | How it is measured |
|---|---|---|
| raw | `ssh_true` | `ssh host true` over a new connection |
| raw | `ssh_controlmaster_true` | `ssh host true` reusing a ControlMaster connection |
| current | `fs_read`, `fs_edit` | `internal/tool/remote` Read/Edit through the fake ssh |
| current | `bash_echo_first_output` | `internal/tool/remote` Bash + `internal/process/remote` Manager, time to first streamed output for `echo hi` |
| current | `kernel_first_cell` | `remote.Kernel` plus the first cell (`1+1`), from the call through the result |
| agent | `cold_connect` | first connect when the agent binary is missing: platform probe, compressed upload, tunnel start (one sample per RTT; the agent is cross-built once into the local cache before the runs) |
| agent | `warm_connect` | reconnect through a fresh pool when the install record and agent are present: one ssh exec, no probe or upload |
| agent | `fs_read`, `fs_edit` | `internal/tool/remote` Read/Edit with the pool on the warm connection (runs in Go inside the agent) |
| agent | `bash_echo_first_output` | `internal/tool/remote` Bash plus `internal/process/remote` Manager on the warm connection, time to first streamed output for `echo hi` |
| agent | `kernel_first_cell` | `remote.KernelWithAgent` plus the first cell (`1+1`), from the call through the result |
| agent | `rt_ensure_present` | `Conn.EnsureRuntime` on the warm connection for the runtime the kernel path uploaded: one round trip with no data sent |
| agent | `spawn_first_tool` | daemon path (`agent.spawn` host request from a warm parent kernel through an in-process `internal/app` service with a local stub model), spawning a child on the endpoint after `endpoint.warm` with `kernel: true`: from the spawn call to the child's first bash tool result (`echo hi` on the endpoint) |
| agent | `spawn_project14` | same daemon path with `send: "project"` after 14 tracked files changed in a 303-file git repo with Python modules and a `unittest` suite on the endpoint: from the spawn call to the first streamed byte of the child's `python3 -u -m unittest discover -s tests -v` command (a stub model, never a provider) |
| agent | `projectcopy_sync14` | `projectcopy.SyncProject` incremental copy of 14 changed files in the same realistic repo over the warm endpoint connection (full copy and one incremental warm-up outside the measurement) |
| agent | `projectcopy_first_copy_10k` | E5 time to first copy (a): `projectcopy.SyncProject` of a 10,000-file git project to an empty remote folder over the warm endpoint connection, with a fresh remote folder and fresh local cache in every sample (one discarded warm-up; files and bytes sent are the returned `Result.Files` / `Result.Bytes`, which include `.git`) |
| agent | `switch_first_pair_10k` | E5 time to first copy (b): a live session with the 10,000-file project switched through `session.settings(execution_endpoint=bench)` with no configured remote folder, so the switch copies the project into `~/yazi-projects/<name>` and opens projectsync to `in_sync`. From the request to the switch's `done` phase; files/bytes are the fixture's project file set (`projectcopy.ListProjectFiles`), and the detail carries the connect/sync/kernel phase breakdown |
| agent | `live_switch_warm` | E10 live session switch to a warm endpoint: `session.settings(execution_endpoint=bench)` on a live local session (actor running, local kernel started) with a small 8-file project, after `endpoint.warm` with `kernel: true` and one discarded warm-up switch that warms the project copy cache, remote folder and the agent's project-folder kernel pool. From the request to the switch's `done` phase; budget <= 1 s (median) |
| agent | `live_switch_other_max` | E10 "no other session frozen": while the switch above runs, a second live session answers a steady 5 ms stream of `session.get` requests. The row's samples are each iteration's maximum probe latency; pass/fail is the overall maximum <= 100 ms (not the median), and `p99_ms` in JSON plus the table note record the p99 across all probe requests during the switches |

Agent-path rows are measured in real mode and stay `pending` in fake mode. They
stay `pending` behind `--agent` (on by default; `--agent=false` hides them).
Each row with an E10 numeric target reports `pass` or `fail` against that
target (median <= the fixed 1 s / 2 s / 0.5 s spawn/copy/switch budgets, or
median <= RTT + the per-call allowance); rows without a numeric target (`ssh
true`, kernel first cell, cold and warm connect, and the two E5 first-copy rows,
which the requirement deliberately leaves without a fixed target) show `-`.
The E5 first-copy rows report the files and bytes sent and put the switch phase
breakdown in the table notes; if a 10,000-file first copy exceeds 10 s the run
is profiled and the main cost reported. The E10 "no other session frozen" row
uses a **max <= 100 ms** pass rule (not median): a steady stream of
`session.get` requests on a second live session during the switch must never
take more than 100 ms, and its p99 is recorded in `results.json` and the note.
The spawn/switch metrics drive the daemon path through `internal/app.Service`
(`endpoint.warm`, `session.prompt` with a local OpenAI-compatible stub model,
`rlm.spawn` from the parent's Python kernel, and `session.settings
execution_endpoint=bench`) and watch session/endpoint progress events; the
benchmark still never calls a real provider. Every measurement runs in an
isolated fixture tree (temp projects, temp app state, `t.Setenv` HOME/XDG in
the unit test) and never touches the live daemon.

## Harness for other tests

`internal/endpointbench` exports the fake-ssh harness for tests:

```go
h, err := endpointbench.StartFakeSSH(ctx, endpointbench.FakeSSHConfig{RTT: 20 * time.Millisecond})
defer h.Close()
// h.Script is the fake ssh executable; h.Home is the remote HOME;
// h.Calls() lists the ssh invocations the script logged.
```

The proxy injects half the RTT in each direction, so a short remote command
costs roughly one RTT plus local execution. Tests use `t.TempDir()` for the
scratch root, and `internal/endpointbench` has its own tests for the harness and
the report writer:

```sh
go test -race ./internal/endpointbench/...
```
