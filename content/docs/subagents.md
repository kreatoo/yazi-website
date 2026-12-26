# Subagents

A subagent is a child session the model starts from its Python kernel with
`await rlm.spawn(prompt, name="worker", time_limit="1h")`. Each child is a
full session of its own: a transcript, a Python kernel with its variables, a
working folder (and an execution endpoint, see [Endpoints](endpoints.md)), a
model and thinking level, and the right to spawn its own children up to the
configured depth.

The parent manages its children from the kernel:

- `rlm.spawn(...)` starts one, optionally on another endpoint, model or account.
- `rlm.list_subagents()` lists them and `rlm.collect()` waits for them.
- `rlm.stop(name)` stops one.
- `rlm.extend(name, time_limit=..., idle_limit=...)` gives one more time and
  re-arms its limit notices.
- `rlm.set_model(name, model, thinking=None)` switches one's model in place.

A child copies its parent's account choice for each provider family;
`rlm.spawn(..., account="work")` runs that child on another account instead
(an account id or name of the model's provider family, see
[Accounts](accounts.md)).

## Time limits

A child can run for a long time, or sit doing nothing, so every spawn names how
long it may take. `time_limit` is the total time since spawn (a message from
you restarts it) and `idle_limit` is the time without progress; at least one is
required:

```python
await rlm.spawn("run the suite and fix what fails", name="worker", time_limit="2h", idle_limit="20m")
```

Each is a duration (`"90s"`, `"20m"`, `"2h"`, `"1h30m"`) or `"forever"`. A
spawn that names neither is refused with
`rlm.spawn needs time_limit or idle_limit: a duration like '2h' or 'forever'`
(`TestSpawnRefusesWithoutATimeLimit`; the Python facade raises the same message
before calling the daemon, `test_spawn_requires_a_time_limit`). A zero, negative
or unparseable duration is refused too (`TestParseAgentLimit`,
`test_spawn_rejects_bad_limits`). Values are normalized (`90m` is stored as
`1h30m`) and become absolute deadlines in the child's durable clock row
(`TestSpawnRecordsTheLimits`, `internal/store/agent_time_limits.go`).

Progress is a turn starting or finishing, a tool call starting or finishing,
assistant output, or a message to or from the child; a message from the parent
restarts both clocks. `TestIdleLimitHeldWhileWorking` proves progress keeps the
idle clock moving, `TestIdleLimitNoticesWithoutProgress` proves no progress
fires it, `TestParentMessageRestartsBothClocks` the restart, and
`TestChildEventsFeedTheClock` that the child's real event stream feeds it
(`agentActivityOf` and `noteAgentMessage` in `internal/app/agent_time_limits.go`).

### The notice

When a limit passes and the child has not finished, the parent gets one notice
per limit per clock period, on the same path as `[subagent completed]`:

```
[subagent time limit]
worker (4864719442526ef8a3689fd759a9f2ff) passed its total limit of 2h: 2h3m since spawn, idle 12m. Now: running a turn, last activity 14:32. Check it, message it, extend it with rlm.extend, or stop it.
```

The line names the limit (`total` or `idle`) and its value, then the elapsed
time since spawn and the idle time. `Now:` is what the child is doing
(`running a turn`, `waiting on a tool` or `idle`) and `last activity` is the
HH:MM of its last progress. The same deadline notices once
(`TestTotalLimitNoticesOnce`, `TestDecideAgentTimeLimits`), and a child that
already finished gets nothing (`TestTotalLimitSilentAfterFinish`, whose control
child proves the sweep was running). A parent that is not running gets the
notice when it comes back: it is marked delivered only once accepted
(`TestNoticeWaitsForTheParentsActor`).

A child that ended its turn to wait for a background process of its own is not
finished. It [stays awake](tui-settings.md#idle-subagents-rlm_idle_timeout) while
the process runs, both limits still count, and the notice says what it waits for
(`TestTimeLimitsCountWhileAProcessRuns`):

```
Now: idle, 1 background process still running, last activity 14:32.
```

The limits also count for a child whose process [was lost](#when-a-background-process-is-lost)
and that was not told about it yet.

What to do with it:

- **Check it.** `await rlm.list_subagents()` lists it, and
  `await agent_observe.observe("worker")` reads its latest activity.
- **Message it.**
  `await agent_message.send("continue", receiver_role="child", receiver_name="worker")`
  restarts both clocks.
- **Extend it.** `await rlm.extend("worker", time_limit="1h")` (the daemon
  method is `agent.extend`).
- **Stop it.** `await rlm.stop("worker")`.

### Extending

`await rlm.extend(name, time_limit="1h", idle_limit="10m")` sets the named
limits from now for a direct subagent of this session and re-arms their
notices; at least one limit is required, and an unknown target is refused
(`TestExtendRearmsTheNotice`, `test_extend_restarts_named_clocks`). It returns
the child's `session_id`, limits and deadlines. After a notice, an extension
means the next deadline notices again - exactly once more.

### What a limit never does

- It never stops the child: the sweep only delivers the notice, and the parent
  decides. `TestTotalLimitNoticesOnce` asserts the child's session is still
  active and its durable status non-terminal after the notice
  (`sweepAgentTimeLimitsOnce` in `internal/app/agent_time_limits.go`).
- `"forever"` never becomes a deadline and never notices
  (`TestForeverNeverNotices`).
- A daemon restart neither loses a deadline nor repeats a delivered notice:
  both live in the `agent_time_limits` rows
  (`TestTimeLimitSurvivesARestart`,
  `internal/store/migrations/039_agent_time_limits.sql`).
- The notice is not instant: the sweep runs on the idle-subagent goroutine and
  checks at most every 15 seconds (`agentLimitTick`), so a notice can arrive a
  few seconds after the deadline.

### What the clients show

The kernel roster (`agents.list`), the client roster (`agents.view.list`) and
`agents.view.detail` carry `time_limit`, `idle_limit`, `deadline` and
`idle_deadline` (RFC3339, or null when there is none) (`TimeLimitView` in
`internal/agents/registry.go`; `TestAgentTimeLimitRosterFields`,
`TestAgentsViewDetailAnswersForOneSubagent`). Both clients word them from the
absolute deadline, so a cached reply cannot show stale time left: a row reads
`2h · 1h12m left` and `idle 20m` in the terminal roster
(`TestSessionPanelPaintsSubagentTimeLimits`, `TestAgentLimitTextComputesLeftFromTheDeadline`)
and in the web chat's subagent tree and detail bar
(`web/tests/agentlimits.test.ts`, `web/tests/ui_panels.test.ts`). The kernel's
own `rlm.list_subagents()` (host `agent.list`) is a different answer and carries
no limits.

## When a background process is lost

An agent can start a long command with `bash(..., background=True)`, end its turn
and wait. When the command ends, yazi wakes the agent with
`[background processes completed]` and the exit code. This section is about the
other case: yazi, the sandbox or the endpoint went away before the command ended,
and nobody saw how it ended.

yazi then tells the agent once:

```
[background processes lost]
2 processes lost, result unknown.
Nobody saw how these commands ended. They may have done all, part or none of their work.
- `npm run bench` (started 14:02 on this computer): yazi was stopped, which ended it. Its output until then: `(await host_request("process.output", {"id": "9f2c..."}))["output"]`
- `make e2e` (started 14:05 on this computer): yazi stopped without warning, so it may still be running (process ID 4711). None of its output is left.
yazi has not started them again. Check what is there, then decide whether to run them again.
```

The notice never gives an exit code and never says "completed" or "failed",
because yazi does not know. Several lost processes are one notice. yazi starts
nothing again by itself; that is the agent's decision.

**What counts as lost**

| What happened | What the agent hears |
|---|---|
| yazi was stopped or updated | It ended the command. |
| yazi crashed or was killed | The command may still be running, with its process ID. |
| The sandbox stopped or was rebuilt | The command ended with it. |
| The endpoint no longer knows the command | It may still be running there. |
| The command ended while yazi was away, and the endpoint kept the result | Not lost: the usual notice with the real exit code. |
| The command ended, and yazi stopped before it could say so | Not lost: the usual notice after the next start. |

**Who is woken**

After a start, yazi wakes agents that wait, at most two at a time and subagents
first. That happens in the background, so yazi does not start slower.

- **A subagent** always waits for its own processes.
- **A chat** is woken when the process was started after the last message you
  typed, or when the chat has an active goal. A development server from an
  earlier message wakes nobody.
- **Everything else** reads the notice together with its next message: a chat that
  does not wait, a chat that was stopped, suspended or archived, and one whose
  process was lost more than 24 hours ago.

Two exceptions. A chat that was suspended (through the API or a plugin) starts again
when a subagent of its own was waiting, because somebody has to hear the result. And
after a crash yazi does not know when a process was lost, so the 24 hours do not
apply.

A command the agent waits for in the same call (`await bash("...")`) is part of its
turn and is not covered here. The same goes for `yazi -p`, which ends with its one
answer.

**An endpoint that does not answer**

If an SSH endpoint does not answer for 30 minutes, the agent hears
`[background processes out of reach]`: which endpoint, which commands, that they may
still be running, and how to look. yazi keeps trying for 24 hours. If the result
arrives in that time, the agent gets it as usual, so there are at most two notices.
After 24 hours yazi stops waiting, and the process no longer keeps a subagent awake.

If yazi is restarted while the endpoint is away, the chat cannot start at all, so
nobody can be told yet. yazi tries again every five minutes for 24 hours.

**Where the output is kept**

- Without a sandbox, and in the sandbox of macOS: in `processes/` in yazi's state
  folder, for 24 hours after the end. Only you can read these files, and no sandbox
  can. Of a very long output yazi keeps the beginning and the end, 8 MB in all.
- On an endpoint: on the endpoint.
- In a container sandbox: in the container, and gone with it.

The tests are in `internal/app/process_watch_test.go`; they stop and kill a real
yazi with real processes.

## Switching a subagent's model without respawning

A child can hit a usage limit, or need a stronger or cheaper model for the next
part of its work. The old answer was to stop it and spawn a replacement from a
handover, which loses the child's kernel state and any uncommitted work.
`rlm.set_model` changes the model of the running child instead:

```python
# The child failed on a usage limit: move it to another provider and wake it.
await rlm.set_model("worker", "anthropic/claude-sonnet-4-5", thinking="high")
await agent_message.send("continue where you stopped", receiver_role="child", receiver_name="worker")
```

`model` takes the same ids as `rlm.spawn(model=...)` (`<provider>/<model>`), and
`thinking` the same values. The result is
`{name, session_id, model, previous_model, thinking, applies}`
(`TestSetModelByNameAndSessionID` pins the shape and the name/session-id
resolution).

The switch keeps the child's session id, transcript, kernel and Python
variables, running processes, endpoint and folder, and uncommitted files: it
writes only the stored provider/model and reasoning preference (the same write
a user's model change from the session settings makes) plus one display-only
transcript row (`handleAgentSetModel` in `internal/app/agent_set_model.go`).
The provider is resolved from the store at every request boundary
(`sessionProvider` in `internal/app/session_settings.go`), so no runtime or
kernel is rebuilt. `TestSetModelKeepsTheSessionsIdentityAndFiles`.

### Limits

- **Ancestors only.** The caller must be an ancestor of the target: its parent,
  or a parent's parent. This is wider than `rlm.stop`, which stops direct
  children only, because a grandparent is the one that has to rescue a
  grandchild stuck on a usage limit. The target is a name or session id
  searched over the caller's whole subagent subtree, direct children first; a
  name that matches more than one descendant is refused, and the caller names
  the session id. A sibling, an unrelated session, a fork, or the parent itself
  cannot be named. `TestSetModelRefusesNonDescendants` and
  `TestSetModelReachesAGrandchildAndRefusesAnAmbiguousName` in
  `internal/app/agent_set_model_test.go`.
- **Not for plugins.** It changes another agent's provider and spend, so the
  plugin API classifies it as internal (`HOST_INTERNAL_EXACT` in
  `scripts/generate-plugin-api.py`): no plugin grant reaches it, not even the
  unsafe one. A user still changes any session's model from the clients.
  `TestSetModelIsNotPluginReachable`.
- **No ACP switch.** Moving a child onto an external ACP agent, or off one, is
  refused with a message naming `rlm.spawn`: the agent is a different runtime
  with its own session and history. `TestSetModelRefusesACPSwitches`.
- **Applies at the next request.** In a child that is mid-turn, the next model
  request of that turn uses the new model; a request already streaming finishes
  on the old one and is not interrupted. An idle, suspended, completed or
  failed child uses it on its next turn. The result's `applies` says which
  (`next_request` or `next_turn`), as a best-effort label read from the live
  agent status: the behaviour is exact, the label can say `next_turn` if a turn
  starts between the read and the write. `TestSetModelAppliesToTheNextRequestOfARunningChild`
  and `TestSetModelIdleChildNextTurnUsesTheNewProvider`.
- **Cross-provider history.** History built for one provider is converted for
  the new one exactly as on a user's model change: reasoning or thinking blocks
  the new provider cannot replay are dropped, never sent across providers (see
  [Thinking replay with Anthropic models](anthropic-thinking-replay.md)).
  `TestSetModelCrossProviderDropsForeignThinking` covers Anthropic as the
  target; `TestStreamDropsForeignReasoning` (Codex),
  `TestDropsForeignThoughtSignatures` (Google) and `TestDropsForeignReasoning`
  (Bedrock) cover the other providers that replay reasoning, and
  `TestReasoningFrom` in `internal/provider/reasoning_test.go` the shared rule.
  The turn records the API family that issued the blob (`response_reasoning`)
  as well as the provider name: a registry name is not always the family -
  `google-antigravity` replays through Google, a plugin proxy through the
  protocol it proxies - so the family decides first and the provider name is
  the fallback for turns stored before it existed. This is not specific to
  subagents: it also fixes a user's own model switch, which used to replay the
  previous provider's blob and could fail every later request of the session.
- **Validation.** The model must be one the catalog knows (or a configured
  custom provider model), its provider must have a sign-in or API key, and
  `thinking` must be valid for it. A refused call changes nothing.
  `TestSetModelValidationRefusesAndChangesNothing`; the strict params are
  pinned in `internal/app/hostschema/schema_test.go`.

### What the clients show

The child's transcript gets one notice,
`Model changed to <provider>/<model> by <parent name>`. It is display-only (a
custom type the context projection skips), so it cannot interleave a user turn
into a running exchange; the child learns its new model from the request it is
sent on.

The daemon publishes the `subagent_update` session event on the parent's
stream (and every ancestor above it) with a complete `agent` row (its status is
never empty) plus two fields:

- `agent_model`: the new model as `"<provider>/<model>"`.
- `agent_thinking`: the reasoning level that goes with it.

A status-only `subagent_update` leaves both empty, so a client keeps the value
it shows. What a client does with it is its own change: the web's subagent tree
and the terminal's subagent listing both read the `agents.view.list` roster,
which carries the same model in `model` (with `provider`, `model_id` and
`effort`), and the web re-reads that roster on a poll. A client that wants the
row to repaint immediately handles `subagent_update` (or refreshes the roster on
it) instead of waiting for the poll. `TestSetModelNoticeAndRosterCarryTheNewModel`
proves the daemon side only.

### Speed

The switch makes no provider call and does not restart the child's kernel: 20
switches on an idle child have a median well under 50 ms, and a Python variable
set before them is still there after them.
`TestSetModelKeepsTheKernelAndIsFast`.

### The system prompt

The delegation paragraph of the system prompt tells the agent when to reach for
it - a child that hit a usage limit or needs a stronger or cheaper model -
instead of stopping and respawning from a handover (`delegationPrompt` in
`internal/app/service_new.go`).

### The Python facade

`rlm.set_model` and its docstring are in
`runtime/python/src/yazi_kernel/agents.py`; the payload and docstring rules are
tested in `runtime/python/tests/test_agents.py`.
