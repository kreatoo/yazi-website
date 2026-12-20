# Invocation completion gates

Use `--autonomous-gate <command>` once per completion check. Any autonomous option enables autonomous mode, without requiring `--goal`.

```sh
yazi --cwd /path/to/project --print \
  --autonomous-gate 'go test ./...' \
  --autonomous-gate 'git diff --check' \
  --autonomous-gate-timeout-ms 300000 \
  --autonomous-gate-retries 3 'Finish the change'
```

These are explicit shell commands with the user's permissions. Only configure commands you trust. They run in the session working directory, not through model tools. `--no-tools` does not disable them.

Checks run in order after each successful assistant turn. The first failure stops that pass. Passing every check ends autonomous continuation. A failure inserts bounded command output and a repair instruction into the next turn. Each command gets three retries by default (four failed attempts total). A successful check resets its failure count. The default per-command timeout is 300000 ms. Timeout and retry values must be positive integers. Cancellation and runtime shutdown terminate active checks and their process groups.

The fresh invocation runtime owns gate commands, attempts, and continuation counters. They do not modify shared `autonomy.json` or carry into a resumed session. Autonomous invocation defaults are 12 turns, 80000 input/output tokens, 3 continuations, and 30 minutes. Explicit autonomous budget flags override these defaults. Checks run before budget evaluation, matching installed 0.9.5: a final successful check can confirm completion at a budget boundary. Failed checks cannot create further turns after a budget is exhausted. Gate timeout is separate from the autonomous wall-time budget.

As in installed 0.9.5 `dist/core/autonomous.js`, a failed check is not rerun if its Git worktree snapshot is unchanged. The skipped attempt still consumes retry budget. Snapshots include status, diff against HEAD, and untracked file contents or symlink targets. The same generated-path exclusions are used: `verification`, `target`, `.vf-prime-agent`, `Cargo.lock`, `submission.tar.gz`, and `runner_args.log`. Outside a Git worktree, or when a snapshot cannot be read, checks always rerun. Output is bounded at 6000 bytes with a truncation marker.

Current differences from 0.9.5: output limits count bytes rather than JavaScript characters; automatic continuations do not implement its subagent keep-alive window. Persistent goal scheduling remains a separate controller; invocation autonomous limits and gates take priority when both are configured.
