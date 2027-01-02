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

## How many are running

The terminal's footer counts the subagents of the open chat, at every depth: `● 2 · ◐ 1 · ○ 5` is
two running, one idle and five inactive. It follows each start and end, also while the chat's own turn
is still running (`internal/tui2/app/subagent_counts.go`, `TestSubagentCountersFollowARunningTurn`).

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
absolute deadline, so a cached reply cannot show stale time left, and they show
the two limits separately, because they answer different questions. Both are
**notify limits**: when one passes, you (the parent) get a notice and nothing
stops the child - the row tells you when to check in, not when the child dies.

- The **total limit** is the job's fixed budget: it restarts only when you
  message the child or extend it. A row reads `notify 45m · 31m left`.
- The **idle limit** restarts on progress - the child writes, a command's
  output arrives, you message it. A row reads `idle notify 30m · 12m left`,
  and the left part jumping back up is what a reset on new output looks like.

Only a child whose clock is running counts down, and the set is the daemon's
own: a child that is running, starting or idle. An idle one counts too - a
resident child whose turn ended is not finished, and the daemon still counts to
its idle or total notice while it sits (`agents.Status` in
`internal/agents/registry.go`; the sweep in `internal/app/agent_time_limits.go`
skips only finished children). A child that completed, failed, was cancelled or
deleted, or one that is not resident, has a stopped clock, so its row shows
just the notify limits you set (`notify 45m`, `idle notify 30m`) with no
"left" - the old rule counted every finished child's stopped clock down to
`notify 45m · 0s left` and froze
it there while the screen stayed open
(`TestAgentLimitTextCountsExactlyTheStatusesTheDaemonSweeps`,
`web/tests/agentlimits.test.ts`).

The terminal roster paints the total part in its **Notify** column and, when
the roster has room for a second column, the idle part beside it in **Idle
notify**; a tight roster shares one Notify column and drops the idle part whole
before it cuts a word (`TestSessionPanelPaintsSubagentTimeLimits`,
`agentLimitTextWidth` in `internal/tui2/app/agentlimits.go`). The web chat's
subagent tree shows the two parts in the row's limit text and the agent panel
shows them as two separate values in its detail bar, whose hover text says the
parent is notified and nothing is stopped (`web/tests/agentlimits.test.ts`,
`web/tests/ui_panels.test.ts`).

A counting child's countdown repaints while the roster is open: the terminal
ticks only while a visible row counts down (`rosterCounting`, `Animating` in
`internal/tui2/app/root.go`; `TestSessionRosterCountsDownWhileOpen`) and the web
tree re-reads the clock every second for the same rows. Both clients also pick
up a moved deadline at once: the daemon publishes its `subagent_update` event
with the child's complete agent row - limits and the current `deadline` and
`idle_deadline` - whenever a clock moves, and the open roster applies it
(`applySubagentUpdate` in `internal/tui2/app/session_panel.go`,
`applySubagentUpdate` in `web/src/lib/live.svelte.ts`;
`TestSessionPanelSubagentUpdateMovesTheDeadline`,
`web/tests/subagent_model.test.ts`). The kernel's own `rlm.list_subagents()`
(host `agent.list`) is a different answer and carries no limits.

The terminal roster's **Age** column is how long ago the session was created,
not how long since its last activity (`sessionAge` in
`internal/tui2/app/session_panel.go`; `TestSessionPanelAgeIsTimeSinceCreated`):
the roster already sorts by activity, and a finished child's age kept growing
with every poll although it had done nothing since it was spawned.

## When a background process is lost

An agent can start a long command with `bash(..., background=True)`, end its turn
and wait. When the command ends, yazi wakes the agent with
`[background processes completed]` and the exit code. A command that is waited
for, which is every one without `background=True`, wakes nobody: whoever waited
has the result. This section is about the other case: yazi, the sandbox or the endpoint went away before the command ended,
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
| Another yazi version replaced the agent on the endpoint (only for commands started before you updated) | It ended because of that. |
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

**When it is deleted**

You do not have to do anything. An open chat deletes its old files itself. For all
the others yazi looks a minute after its start and then every six hours, so a file can
stay up to six hours longer than the 24. This runs in the background and rests most of
the time. The log says how much it deleted.

- If nobody saw how a command ended, because yazi crashed for example, its 24 hours
  begin when yazi next starts and looks.
- Deleting a chat deletes its files at once, and those of its subagents.
  `yazi db prune` does the same.
- What is left of a chat that no longer exists goes when nothing in its folder has
  changed for 24 hours.
- yazi deletes only folders named like a chat, and nothing in a folder that another
  yazi is using. On a drive that cannot lock files (some network drives), only an
  open chat deletes its old files.
- A damaged record is kept, with its output, so that you can look at it.

The tests are `internal/process/durable/sweep_unix_test.go` and
`internal/app/process_sweep_test.go`.

The tests of the notices are in `internal/app/process_watch_test.go`; they stop and
kill a real yazi with real processes.

## When you delete a subagent

You can delete old subagents on the [Storage page](storage.md), or let yazi do it once a day.
The chat that started one keeps what it was told: the answer, up to 12,000 characters. The rest
of a longer answer was only in the subagent and goes with it.

The agent of that chat gets no message about it. Only if it asks for the subagent, to send it a
message, read it, collect it, stop it or give it more time, it hears:

> subagent "copy-orders" was deleted on 3 January 2027 to free space. It cannot be woken or read.
> Its answers in this chat stay; start a new one if you need it.

A subagent that works, waits for a background job, or has an answer that did not reach its chat
yet is never deleted this way (`internal/app/session_fence.go`,
`TestAgentHearsOfADeletedSubagent`).

## The model for subagents

You can choose which model subagents run on. Your choice wins over what an agent asks for.

| Choice | What a new subagent runs on |
|---|---|
| Auto (default) | The chat's model, unless the agent names another |
| Current | The chat's model at the moment of the spawn |
| a model | That model, also an agent's model such as `claude-acp/opus` |

Set it for one chat in the model menu, under **Subagents**, also on the start screen for the chat
you are about to begin. Set the default for chats that have no choice of their own in Settings
(the `rlm_subagent_model` preference; home-manager: `pinned.rlm_subagent_model`). A fork or a
clone of a chat keeps its choice.

Unless the choice is Auto:

- A subagent, and a subagent of a subagent, follows the choice of the chat it belongs to.
- An agent that names another model still gets its subagent, on your model, and is told: "The user
  set the model for subagents to X; Y was not used." A thinking level your model does not have, or
  an account of another provider, is left out the same way.
- `rlm.set_model` to another model is refused with that sentence.
- If your model cannot be used (signed out, gone from the catalog, its agent not connected), the
  spawn fails and says so. Another model is never taken instead.
- Subagents that already run keep their model. The choice counts for the next spawn.

Only you set it: agents and plugins cannot. You can still change one subagent's model yourself,
in that subagent's chat.

When a plan is used up, a subagent on your model may still move to another account that offers the
same model. It never [falls back](quota-fallback.md) to another model: it stops with the plan's
message and "The user set the model for subagents to X, so it did not switch to another one.".

For clients: `session.settings` takes and answers `subagent_model` (`""` follows the default,
else `auto`, `current` or `provider/model`), and answers `subagent_model_effective`, what applies.
The code is in `internal/app/subagent_model.go`.

### In the web

- The model menu has a **Subagents** row under Agent, in an agent's chat too. It reads Auto,
  Current or the model's name; a fixed model that is the chat's own also reads Current.
- The row opens a list: Auto, Current, then the models, with a search. It works with the keys as
  the Model list does. A pick counts for the next subagent, also while a turn runs.
- A chosen model that the list no longer has is shown in the warning colour and as
  "unavailable".
- On the start screen the pick goes to the new chat, before its first message.
- **Settings > Agents & tools > Subagent model** is the default for chats without a choice of
  their own.

The code is in `web/src/ui/composer/SubagentPane.svelte` and `web/src/lib/subagentmodel.ts`; the
test is `web/tests/subagentmodel_browser.test.ts`.

### In the terminal

`/model` has a **Subagents** row above the models; press Up from the first model to reach it. It
shows what applies to this chat: Auto, Current or a model's name. A fixed model that is the
chat's own reads Current. A model that left the catalog, or whose provider is signed out, has
**unavailable** beside its name.

Enter opens the list: Auto (the agent picks), Current (the chat's model), then the models of
signed-in providers. Type to search. Enter applies and returns to the model menu; Esc goes back
one step. A refused choice says why under the row, which keeps the old value. A choice made in
another client shows at once.

```
  Subagents                                        Claude Opus 4.1 unavailable
```

`/model` on the start screen chooses for the chat you are about to begin, and the row is there in
a chat on an external agent too. The default for chats that chose nothing is **Subagent model**
in `/settings`, above Subagent depth and Subagent idle; Enter opens the same list.

The code is in `internal/tui2/app/subagent_model.go`; the tests are in `subagent_model_test.go`
next to it.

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
