# Bounded episodes and durable working state

## Status and authority

Bounded episodes are active for sessions with an attached, claimed task. Yazi
builds provider context from canonical task state plus only the current episode's
messages. Full transcripts remain durable audit history. Sessions without an
owned task continue to use normal compaction.

The implementation degrades, it does not fail closed. A projection error here is
a fatal `context_projection` on every later provider request, so the session
could never call the tool that would have fixed it. Each routine condition has a
recovery that keeps the session dispatchable:

- A compaction whose cut lands at or after the episode boundary removes the
  boundary entry from the projected branch. The episode rebases onto the newest
  user turn and the projection says so (`rebased: true`).
- A pending handoff that can never commit (its expected revision is behind the
  durable checkpoint) is dropped with a notice instead of being retried on every
  call; a request that is merely ahead of the checkpoint is left for the tool
  batch that advances it.
- Canonical authority larger than the 64 KiB / 16k-token bound is projected by
  reference: the objective, the task, its dependencies, the checkpoint's
  instructions and decisions stay verbatim, evidence keeps its identity, status
  and provenance, and the model reads a specific record with
  `task.evidence.search`.
- An episode that reaches its hard token limit, 80% of the model's window in
  [the model's own tokens](compaction.md#how-yazi-knows-the-size), without a checkpoint handoff has
  the handoff forced: the current checkpoint is committed as a `turn_complete`
  boundary and a fresh episode starts. No tool call is needed. With a small
  window the instructions, the tools and the task can fill most of these 80%
  already. The episode then goes on until its own messages take 20% of the
  window. When the next request and its answer would not fit the window, 5% are
  enough. Otherwise every episode would end before the model has seen its first
  tool result
  (`TestAFullWindowDoesNotEndEveryEpisode` in `internal/app/scaled_sizes_test.go`).

Episode handoff still waits for a daemon-proven complete tool-result boundary,
and unresolved external actions still block switching. Cold diagnostics remain
available for testing the same canonical projection without changing runtime
state.

- Transcript entries and events are durable audit evidence.
- Attached SDD specs and revisioned task checkpoints are exact SQL authority.
  User instructions retain verbatim text and provenance.
- Search and artifacts discover evidence, not instructions or approvals.
- Episode context is a bounded reproducible projection, never authority.

Python calls daemon-owned typed methods and never opens SQLite. User-only
constraint and recovery operations are not agent tools. This is an internal
trust boundary, not protection against programs running as the same OS user.

## Invariants

Checkpoint writes compare an expected revision and current task owner/claim
generation in one transaction. Stale workers must reload and stop, not guess a
new revision. Each checkpoint mutation appends a revision event. Agent patches
cannot remove user constraints or grant approval. User recovery releases claims;
a later claim fences old workers.

Verified items carry evidence and workspace version; invalidated verification
remains distinguishable. Failed approaches, unresolved items, and next action
are explicit fields, not conclusions inferred from conversational recency.

A handoff atomically updates the checkpoint, completes the old episode, and
records its successor. Crashes expose either old or new authority, not a hybrid.
Episode state does not by itself prove an external operation completed.

## Protocol boundaries and external effects

A valid handoff has no incomplete tool exchange or unresolved external action.
The daemon derives this boundary after persisting the complete tool-result batch;
a model assertion is not proof.

Journal intent and a unique idempotency key before an external action starts.
Completed actions are not replayed. Interrupted started actions have an unknown
outcome: mark them uncertain and reconcile against external evidence. Never
automatically retry uncertain actions. SQLite cannot atomically transact with
an arbitrary external service. Failure is not proof no side effect occurred.

## Context and evidence

Cold diagnostics exclude prior transcript. They include spec/task IDs and
revisions, objective, verbatim instructions/constraints, checkpoint, and selected
evidence references. Missing evidence is explicit. Required authority is never
silently truncated: an oversized canonical document is projected by reference
(see above), which names what exists and how to fetch it rather than dropping it.
Optional local interactions are bounded and absent from cold diagnostics.

A bounded episode also carries the newest workspace-instructions notice
(AGENTS.md) explicitly. The notice is an ordinary user message before the
boundary, so without this the model would run an entire episode without the
project rules it was told to follow. Notices of changed notes from before the
boundary come along for the same reason
(`TestEpisodeCarriesHarnessNotices`). A projection with no user turn appends a
synthetic continuation turn, because every provider rejects a system-only
request - which is what a handoff committed at the last durable entry produced.

Serialization is deterministic for a fixed SQL snapshot and inputs. Byte caps
are hard bounds; token estimates are diagnostics, not exact provider tokenizers.

Evidence lookup is scoped to project/spec/task. Exact ID precedence never
bypasses scope, applicability, or status filters. Superseded evidence does not
silently become current. FTS5 is derived and rebuildable; there are no vectors.
Artifacts expose metadata and bounded ranges/previews. Missing content is
reported explicitly, never replaced with invented content.

## Delivery status

1. **Implemented:** task checkpoints, episode records, action records, scoped
   evidence discovery, and cold diagnostic APIs.
2. **Implemented:** provider context built from canonical authority plus only the
   active episode's messages for attached, claimed tasks.
3. **Implemented:** daemon-owned handoff after a complete durable tool-result
   batch. Unsupported or uncertain journaled actions block handoff.
4. **Implemented:** durable handoff requests and atomic checkpoint/completion/
   successor creation, with idempotent successor activation at the next provider
   boundary after a process restart.
5. **Ongoing:** broaden automatic side-effect journaling and cold-resume stress
   tests. Sessions outside bounded task mode continue to use compaction.

## Limitations

This milestone does not sandbox Python, provide distributed external
transactions, guarantee artifact retention, or validate claimed test results.
It does not automatically journal every shell, network, or MCP action. Therefore
only actions recorded in the task journal can block a handoff as unresolved;
provider protocol safety is still enforced for every handoff. User approvals
retain their separate SDD workflow. Isolated tests do not require production migration,
a daemon restart, or touching an existing session's compaction.

## SQL layout and current APIs

Migration `016_task_state.sql` adds:

- `task_checkpoints`: one versioned JSON document per `(spec_id, task_key)`.
  The daemon validates typed state and bounds before writing. `revision` is
  independent of the spec revision; an absent checkpoint reads as revision zero.
- `task_checkpoint_revisions`: immutable-by-API snapshots and mutation kinds,
  keyed by task and checkpoint revision.
- `task_episodes`: stable IDs, claim identity, state, checkpoint revision,
  boundary, next action, and successor ID. A partial unique index permits only
  one preparing or active episode per task.
- `task_actions`: a task-scoped permanent action ID serves as idempotency key;
  records intent, claim identity, description, status, and reconciliation evidence.
- `task_action_events`: append-only-by-API transition evidence. The current
  action status is a projection; reconciliation does not erase uncertainty.

Migration `017_evidence_search.sql` adds discovery eligibility fields to
`spec_evidence` and a derived external-content FTS5 index with maintenance
triggers. Rebuild uses authoritative evidence rows. Eligibility changes use a
trusted user Store method and append a spec revision event.

The Python `task` facade reads an attached owned task, proposes revision-checked
agent-field patches, prepares/inspects episodes, records action states, searches
scoped evidence, and constructs cold diagnostics. `task.context()` defaults to
`legacy` status; `task.context(mode="diagnostic")` builds read-only context.
`episodes` is explicitly rejected. This is an API-level experimental mode,
not a persisted production context setting.

A Python call may prepare or request completion, but cannot assert a safe
boundary. The session actor waits until every result in the assistant tool batch
is durable, then atomically completes the old episode, writes its checkpoint,
and prepares its successor. The next provider request activates the successor
and uses canonical task context plus only messages after its boundary entry.

Trusted `spec.user` RPC actions `append_instruction`, `reconcile_action`,
`supersede` and `set_evidence_state` are not dispatched to agents. Instruction append requires `checkpoint_revision`,
verbatim source text, and current-session user-message provenance. Reconciliation
requires the original action claim generation, `expected_status="uncertain"`,
and nonempty external evidence. The action key remains reserved after recovery.
Existing `release_task` remains the trusted claim recovery path.

The artifact range API is currently a Go domain API. It is not exposed through
the task host until a task-scoped artifact authorization mapping is available.
