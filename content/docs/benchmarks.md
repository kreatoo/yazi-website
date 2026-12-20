# Harness benchmarks

`bench/harnesses/` compares Yazi with other coding-agent harnesses on one machine, with one scripted model, so the numbers
can be reproduced and argued with. It measures start-up, CPU, memory and streaming cost. It does not measure answer
quality, token use or price.

Compared: Pi-Bolt, Pi, prime-agent, Claude Code, Codex, deepseek-harness and Yazi, each at the version pinned in
`bench/harnesses/versions.json`. For Yazi the pin is the commit of the repository checkout the run was started from:
`run.py` writes it into the results' `versions.json` and `meta.json`. The method follows Pi-Bolt's `bench/` (1.1.4). Results are published under
`bench/harnesses/results/<date>/`: `REPORT.md` (tables, charts, versions, commands, the list of things the run does not
control for, and a Disclosures section), `runs.csv` (every run, including FAILs and the discarded warm-up round), `commands.txt`, `versions.json`,
and `*.svg`/`*.png` charts.

## Latest results (2026-11-08)

![overview](../bench/harnesses/results/2026-11-08/overview.png)

Median of 5 rounds, lower is better. Full report, charts, raw data and disclosures:
[`bench/harnesses/results/2026-11-08/REPORT.md`](../bench/harnesses/results/2026-11-08/REPORT.md).

| Harness | Ready to type (ms) | 400 KB write (s) | 60k answer CPU (s) | CPU per prompt (ms) | Interactive CPU (ms) | Memory (MB) |
|---|---|---|---|---|---|---|
| pi-bolt 1.1.4 | **23.1** | **0.154** | **1.34** | **22.6** | **92.4** | **78.7** |
| yazi 822901bd | 44.7 | 0.753 | 2.80 | 336 | 1,550 | 320 |
| prime-agent 0.10.2 | 27.3 | 0.540 | 4.66 | 353 | 1,473 | 1,177 |
| codex 0.167.0 | 84.8 | 0.287 | 5.73 | 273 | 2,432 | 658 |
| claude 2.1.319 | 196 | 0.493 | 5.27 | 377 | 2,249 | 837 |
| pi 1.5.0 | 258 | 0.528 | 9.84 | 160 | 719 | 1,451 |
| deepseek-harness 0.2.2-rc.1 | n/a | 1.32 | ~2.09 | ~192 | ~2,064 | ~740 |

Pi-Bolt is the fastest harness on every metric. Yazi is second on memory and on the 60,000-character
answer (among exact measurements), third on ready-to-type, fourth on interactive CPU, fifth on CPU
per prompt and sixth on the 400 KB write. `~` marks deepseek-harness figures measured without a
terminal UI; they are never ranked.

Before quoting these numbers, read the report's Disclosures: Yazi's build was optimised against this
benchmark the night before the run (a pre-tuning Yazi row is given there), the load gate was skipped
(load 4-8), "ready to type" means a slightly different moment for each harness, and an earlier run
without Pi-Bolt was discarded. An independent audit of the method and results is in
[`AUDIT.md`](../bench/harnesses/results/2026-11-08/AUDIT.md).

## What is measured

| # | Metric | How |
|---|---|---|
| 1 | Ready to type (ms) | spawn on a pseudo-terminal until the ready text is on the screen. Yazi and prime-agent are measured with a **cold** daemon (nothing running) as the headline; a warm-daemon row is shown separately |
| 2 | 400 KB write (s) | headless `-p`; the model streams one `write` call 16 characters at a time, then `wc -c`; the file must be exactly 409,600 bytes |
| 3 | CPU of a 60,000-character answer (s) | TUI on a pseudo-terminal; the answer is Markdown, 24 characters every 20 ms |
| 4 | CPU per prompt, prompts 21-40 (ms) | (CPU at prompt 40 - CPU at prompt 20) / 20 in one session; each prompt reads four files |
| 5 | Interactive CPU (ms) | launch, 5 prompts, quit |
| 6 | Memory after 40 prompts (MB) | sum of resident sizes of the live process tree |

CPU is the whole process tree: the client, the harness's own daemon and kernel processes, and every live descendant.
Yazi's daemon and Python kernel, prime-agent's daemon, worker and kernel, and Codex's helper shells are counted.

## Why you can trust the comparison, and why you should still read the limits

- Same mock model, same prompts, same repetitions, same machine for every harness. Each run has a fresh isolated home and
  dummy keys; defaults everywhere except what is needed to point the harness at the mock, and every such flag is listed
  in the report next to the harness.
- One discarded warm-up round, then 5 measured rounds. The order of runs is shuffled in every round with a logged seed.
  Medians with min-max are reported. No outlier is dropped and no run is repeated to get a better number.
- A run that writes the wrong file size or never shows `Done (prompt N)` is a FAIL and stays in `runs.csv`. When 3 of 5
  runs of a metric FAIL, the report shows `n/a (reason)`. A metric that cannot be measured for a harness (for example,
  deepseek-harness has no TUI) is `n/a (reason)`, never silently left out.
- The run waits for AC power and a one-minute load average below 1.5 before each round, unless it was started with
  `--skip-gate`. In that case the report says so, lists the load average at the start of every round, states that absolute
  values are upper bounds at that load, and "Valid" in its rounds table then means AC power only.
- The report has a Disclosures section: hand-written notes from `DISCLOSURES.md` in the results directory (included
  verbatim: for example, that a harness was tuned against this workload), what "ready to type" means for each harness, and how
  much each harness sent to the mock.
- Yazi's losses are reported the same way as its wins: the report lists, per harness, the metrics where it is not
  the fastest.

Limits you should keep in mind: the mock has no latency; each harness sends its own system prompt and tool list (not
normalised, and shown in the report); prime-agent and Yazi write files through a Python tool while the others have a
native write tool; macOS cannot pin processes to cores; CPU a daemon spends after the client exits is only counted if the
adapter names that daemon; memory is resident size, which counts shared pages. The report ends with the full list.

## Run it yourself

```sh
python3 -m venv /tmp/bench-venv && /tmp/bench-venv/bin/pip install matplotlib
/tmp/bench-venv/bin/python bench/harnesses/run.py --rounds 5
```

A full run takes about 1.5 to 2 hours, needs about 1 GB of disk and the network once (the harnesses are installed into
`bench/harnesses/.install/`, never into your home). Plug the laptop in and leave it alone. Use `--only yazi,pi-bolt` for
a subset and `--out DIR` to keep the results elsewhere; `python3 bench/harnesses/report.py <results dir>` rebuilds the charts
and `REPORT.md` from `runs.csv`. Nothing touches your real homes, keys or daemons: every harness gets its own `HOME`,
`XDG_*`, socket and state directory under `/tmp/yb-*`, and the runner refuses to start a run whose environment points
elsewhere. Details, the file layout and how to add a harness are in `bench/harnesses/README.md`.

What proves the pipeline: `bench/harnesses/tests/` (`test_mock.py` for the mock's profiles and wire formats,
`test_measure.py` for the process-tree accounting and screen matching, `test_pipeline.py` for a full run and report with
fake harnesses). Run them with `cd bench/harnesses && python3 -m unittest discover -s tests -t .`.
