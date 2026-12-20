# Subagents

A subagent is a child session the model starts from its Python kernel with
`await rlm.spawn(prompt, name="worker")`. Each child is a full session of its
own: a transcript, a Python kernel with its variables, a working folder (and an
execution endpoint, see [Endpoints](endpoints.md)), a model and thinking level,
and the right to spawn its own children up to the configured depth.

The parent manages its children from the kernel:

- `rlm.spawn(...)` starts one, optionally on another endpoint or model.
- `rlm.list_subagents()` lists them and `rlm.collect()` waits for them.
- `rlm.stop(name)` stops one.
- `rlm.set_model(name, model, thinking=None)` switches one's model in place.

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
