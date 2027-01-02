# Client transports and the command contract

This page is a plan. It records the topology and the contract a third-party
client can rely on, the reconnect semantics that contract still owes, and the
conformance and benchmark work each new carrier must pass. Sections marked
**Today** describe code in this tree; sections marked **Proposed** are not
implemented and nothing enforces them yet.

The short version: there are two ports, not one. The daemon port carries the
framed `internal/protocol` envelope for local and trusted remote clients. The
bridge port carries the `/api` messages browsers and mobile apps use. Both sit
on one method registry in `internal/app`, which decides what a method may do;
the bridge's own allowlist (`bridgeMethods`) decides what a remote client may
reach at all. Neither is decided by the carrier a request arrived on.

## The two ports

**Today**, `internal/daemon` serves the local protocol over any
`net.Listener` (`ServeListener`, `daemon.go`) and dials any byte stream
(`DialWith`). Two carriers are registered: a Unix socket
(`transport_unix.go`, the default for the TUI and CLI) and loopback TCP with an
authentication token (`tcp.go`). The connection carries a versioned envelope
(`internal/protocol/protocol.go`: `Version = 2`, `KindRequest`, `KindResponse`,
`KindEvent`), a handshake with capability negotiation (`protocol/capabilities.go`),
event replay with generation/sequence cursors (`internal/daemon/replay`),
per-peer back-pressure and attachments (`internal/daemon/attachments`).

Access to the Unix socket is gated by the filesystem, not by peer credentials:
the runtime directory is created with mode 0700, and an existing one must be a
real directory owned by the current user that grants nothing to group or other
(`privateRuntimeDir` in `transport_unix.go`); the socket itself is chmod 0600. `SO_PEERCRED` supplies a PID only so a shutdown cause can
name the client that asked (`peerPID`, `peercred_linux.go`, `shutdown_cause.go`);
it is diagnostic, not an authorization gate.

The web chat is a separate port: `internal/remoteui` serves an authenticated
WebSocket at `/api`, forwards a fixed subset of methods (`bridgeMethods` in
`bridge.go`), attaches one session per socket, and authenticates with a device
cookie set by `/auth/pair`. It is a client of the daemon, not a second daemon:
`dialDaemon` calls `daemon.Dial(ctx, path)` on the Unix socket path. The
runtime listens on either that socket or TCP (`cmd/yazi-runtime/main.go`), and
`TCPAddress` has no JSON setting - endpoint startup sets it internally
(`json:"-"`, `internal/config/config.go`; `cmd/yazi-runtime/endpoint_daemon.go`).
The bridge therefore depends on the Unix carrier: a runtime serving TCP only
has no socket for it to dial. Conformance should state this topology instead of
assuming one carrier.

```mermaid
flowchart LR
  TUI["TUI / CLI"] -->|"protocol envelope<br/>Unix socket or TCP"| D["daemon.Server<br/>internal/daemon"]
  Bridge["/api bridge<br/>internal/remoteui"] -->|"daemon.Dial<br/>Unix socket"| D
  Web["web chat / mobile"] -->|"JSON over WebSocket"| Bridge
  D --> A["method registry<br/>internal/app"]
  A --> S["sessions, store, providers"]
```

Two different boundaries, deliberately:

- The **daemon port is a trusted surface**. It belongs to the user's own
  process, and the full method registry is reachable there.
- The **bridge port is the remote boundary**. The paired browser has the user's
  authority, but the bridge still exposes an explicit allowlist and narrowing
  handlers (`useSession`, `pendingRequestIn`, the prompt-parts validation).
  Some admin and client-only verbs are in it on purpose, because a paired
  browser is the user (`docs/remote.md`).

The rule that keeps this from fragmenting: a carrier moves bytes and
authenticates a peer. It does not decide what that peer may call, and it does
not get to reuse the daemon's trusted surface as a shortcut. Any new carrier of
the bridge reuses `bridgeMethods` and its handlers - never raw daemon dispatch,
never a generic `command.execute` passthrough. Exposure for plugins is
classified once in `internal/app` (see the `CLIENT_EXACT`, `USER_EXACT`,
`ADMIN_EXACT` and `INTERNAL_EXACT` tables the plugin API generator reads in
`scripts/generate-plugin-api.py`).

## The contract

**Proposed**: publish this as the stable client contract. The framing stays
per-carrier; the commands and events do not.

| Concern | Daemon protocol (`internal/protocol`) | Bridge `/api` (`internal/remoteui`) |
| --- | --- | --- |
| Request | `{version, kind:"request", id, method, payload}` | `{id, method, params}` |
| Reply | `{version, kind:"response", id, payload, error}` | `{id, result}` or `{id, error}` |
| Event | `{version, kind:"event", method, payload}` | `{event, payload}` |
| Request id | opaque string | echoes the raw JSON id |
| Error | `{code, message, data}` | daemon codes preserved, plus local ones |
| Auth | filesystem permissions, or handshake token | device cookie, plus Origin |
| Framing | 4-byte big-endian length prefix, then JSON | JSON text or binary over WebSocket |

Wire rules to pin down rather than leave to the reader:

- The daemon frame length is **big-endian** and the codec enforces a maximum
  (`protocol/codec.go`). A response carries `payload` or `error`, not both.
- The bridge accepts newline-delimited text or binary requests and echoes the
  request's raw JSON id (`bridge.go`). The web client's numeric ids
  (`web/src/lib/client.ts`) are a convention, not a contract.
- Replies may arrive out of order and are correlated by id only.
- Transport-level failures need their own error codes, distinct from daemon
  codes, so a client can tell "the daemon refused" from "the carrier lost it".

The bridge had no version exchange until `bridge.hello`: the web page ships
with the daemon, so it never needed one, but a client with its own release
cycle does. **Today** the first event on every socket is
`{"event":"bridge.hello","payload":{"contract_version":1,"methods":[...]}}` -
the contract version and the sorted list of methods this bridge forwards. It
also carries `capabilities` and, in bytes,
`"limits":{"frame":16777216,"upload":10485760,"upload_unpacked":52428800}`
([File sizes](remote.md#file-sizes)); a client reads absent limits as 8 MiB a
frame, 4 MiB a file and no gzip.
`bridgeContractVersion` bumps only for a breaking change (a removed method, a
changed frame shape, a renamed event), never for an addition, and a client that
does not understand the version must refuse loudly rather than half-work. The
daemon's own `protocol.Version` is deliberately absent: a bridge client never
speaks the daemon protocol.

Method params and results should be published as generated schemas from the
same tables that already generate the plugin API, with size limits and error
codes included.

## Command outcomes and retries

Classify outcomes by **dispatch**, not by error string:

- **refused before dispatch**: nothing ran; retrying (even with a new id) is safe.
- **dispatched, known**: the reply carries the result or the error.
- **dispatched, unknown**: the connection dropped, a timeout fired, or a bridge
  error arrived after dispatch.

`ErrReconnecting` lands in the unknown bucket - and can also mean the request
was never written. `Client.reconnect` in `internal/daemon/daemon.go` fails every
in-flight request at reconnect, with the comment *"Requests in flight have an
ambiguous outcome and must not be replayed"*. A reconnect snapshot is not proof
either way: it shows the session at that cursor, and the original request may
still be in flight.

Unknown is not only a reconnect condition: a daemon error reply can follow a
committed mutation, because the handler runs before the receipt is finished
(`internal/app/service_handle.go`). Without a receipt, an error reply means
"check the state", not "nothing happened".

**Today**, `command.execute` is the one mutating path with a receipt
(`internal/store/receipts.go`, `BeginCommand`/`FinishCommand`): keyed by
client and command id, carrying a request digest, persisted in SQLite, refusing
the same id with a different payload (`ErrReceiptConflict`), with an
in-progress lease and bounded terminal pruning.

**Proposed**: the same receipt for `session.prompt`, with these decisions
settled first.

### 1. Atomic admission

Today `command.execute` runs the handler and then finishes the receipt
(`internal/app/service_handle.go`), while the queue row commits inside the
session actor (`internal/store/session_queue.go`). A crash or lost reply
between those points double-enqueues on retry, and lease takeover fences only
the receipt write.

The receipt completion and the queue insert must commit in **one store
transaction**, with the receipt's lease owner or generation checked inside it,
so a stale owner cannot enqueue. The receipt becomes terminal at
*acceptance* - when the queue row is durable - not when the turn ends. Its
result is an admission id minted in that same transaction: a queue id can be
reused, and the transcript entry id is minted at delivery, not at acceptance
(`persistBatch` in `internal/session/session_run.go`), so neither is one. If
the queued prompt is later deleted, the receipt still answers with the
admission id and an outcome that says so.

### 2. A stable, authenticated principal

The receipt key is `(authenticated caller, session_id, request_id)`. The caller
is the device id derived from the bridge's device cookie, or the daemon peer
identity for the local port. It is **not** the `ClientID` in the request
payload that `command.execute` trusts today, not the per-socket bridge id, and
not the connection-local `daemon.PeerID` - none of those survives a reconnect.
Threading the authenticated identity through to the admission transaction is a
prerequisite, not a detail.

How the daemon trusts that principal is part of the contract. The bridge is a
local client on the trusted daemon port, and it is the authority on the device
identity it asserts - the daemon cannot independently verify which browser the
bridge serves. On the local port, every client of one Unix socket shares the
user principal, and every client of one TCP listener shares the token principal:
`request_id` uniqueness is guaranteed per principal, not per client instance.
Use UUIDs, and document that consequence instead of implying more.

### 3. Receipt semantics beyond the happy path

- Same id, same normalized digest: replay the stored result.
- Same id, different digest: conflict error, never execute.
- In progress: a defined reply. A lease expiry may re-run the same digest only
  if the first attempt did not commit; expired lease alone must not re-enqueue.
- Retention: terminal receipts are pruned in bounded batches
  (`HotReceiptPruneBatch`), which is not a hard expiry. An expired key that is
  still present replays; a pruned one is a new command. Document the guarantee
  window: deduplication is guaranteed inside it and best-effort outside it, so
  reconcile from the snapshot first.
- Restarts: receipts are SQLite, so they survive; the atomic admission
  transaction is what makes the guarantee true across a crash. Say exactly
  which cases are guaranteed and which fall back to reconciliation.
- The digest is computed over the normalized request before any mutable hook
  can rewrite the input.

### Conformance cases

1. Accept the prompt, drop the reply, reconnect, retry the same id: original
   result, and **exactly one durable admission** - asserted as an admission,
   not as "one row remains", since rows can be consumed or removed.
2. Same id, different prompt: conflict, nothing enqueued.
3. Another device using the same id: independent.
4. Daemon restart between acceptance and retry: original result.
5. Lost before dispatch: retry runs exactly once.
6. Two overlapping retries: one admission.
7. A stale owner after lease takeover cannot enqueue.
8. Crash on each side of the admission commit: either no admission or one,
   never two.

## Implementation scope: prompt receipts

This section was the design frozen before the code changed. Phases 1 to 5
below are now **implemented**; phase 6 (the web page and SDK sending a
`request_id`) is not started. The status of each phase is listed under
"Phases", with the code and the tests that prove it. The user-facing rules are
in "Sending a prompt exactly once" in [plugin-api.md](plugin-api.md).

### Today's path, end to end

1. `session.prompt` (`internal/app/service_handle.go`) decodes `PromptRequest`,
   runs the plugin `input` hook, checks the credential, applies permission
   reloads, validates images and ensures the context notice.
2. `actor.SubmitMessage` (`internal/session/session.go`) sends a `submit`
   command to the session actor.
3. The actor (`internal/session/session_run.go`) assigns `queueID++`, merges
   into the last lane row when it can (`combineQueuedInternal`), then
   `persistQueue` rewrites the waiting rows through `SaveSessionQueue`
   (`internal/store/session_queue.go`) in one transaction.
4. The reply is `{"accepted": true}`. Nothing names the admission. `queueID` is
   the maximum id loaded at actor start and keeps incrementing while that actor
   lives, so ids are reused after the actor is recreated, not merely after a
   row is consumed.

### Decisions to settle

**1. The principal is bridge-owned.**

- The bridge rebuilds the prompt params from the fields it allows (as every
  seat does) and stamps the device id it authenticated from the cookie,
  discarding any client-supplied value.
- The daemon accepts a principal only from a non-plugin caller:
  `callingPlugin(ctx)` must be empty, and that includes `command.execute`
  re-entry. A plugin never asserts a device id.
- A plugin-originated prompt is keyed under its plugin peer, never under the
  shared local-user principal.
- Local clients (TUI, CLI) share one principal: the daemon is already per-user
  (a 0600 socket in a 0700 directory).
- The daemon cannot verify the device id - the bridge is a trusted local
  process on the trusted daemon port - and the trust model is documented, not
  removed.
- The receipt key is frozen before the `input` hook runs.

**2. Storage: a dedicated table, not `command_receipts`.**

`command_receipts` has a primary key that omits `command_type`, and
`command.execute` accepts arbitrary client ids, so a concatenated key is not a
namespace. Add `prompt_admissions` (`principal`, `session_id`, `request_id`,
`digest`, `admission_id`, `state`, `result`, `created_at`, `updated_at`) and
reuse the pruning *logic*, not the table. Retention is a documented minimum that
holds across both the hot prune and the maintenance prune.

**3. Atomic admission, with no visible in-progress state.**

```go
type AdmissionOutcome int

const (
	// AdmissionFresh means this call wrote the receipt and the queue rows.
	AdmissionFresh AdmissionOutcome = iota
	// AdmissionReplay means an earlier call committed; nothing was written.
	AdmissionReplay
)

// AdmitQueuedPrompt persists the waiting queue and the admission receipt in
// one transaction. It returns AdmissionReplay, unchanged, for an existing
// receipt, and AdmissionFresh only when it wrote both the receipt and the rows.
func (s *Store) AdmitQueuedPrompt(ctx context.Context, step PromptStep, waiting []QueuedMessage) (PromptStep, AdmissionOutcome, error)
```

The store contract, not just the signature:

- In one transaction: prune; look the receipt up by
  `(principal, session_id, request_id)`; if it exists, return it and write
  nothing (a digest mismatch is `ErrReceiptConflict`); otherwise insert it
  already **terminal** (result `{"accepted": true, "admission_id": "..."}`),
  delete the non-active queue rows, and insert the waiting rows.
- A lookup distinguishes miss, replay, digest conflict and read failure. A read
  failure is returned, never treated as a miss: a miss would let preflight run
  again and admit twice.
- An empty waiting snapshot is an invalid argument, never a success receipt: a
  fresh outcome must name a row it wrote.
- Retention applies to lookup and commit alike, so a replay is found exactly as
  long as a commit would be.
- The outcome is fresh commit versus replay, not a boolean "ok".

The effect and the receipt commit together, so no `in_progress` row is ever
visible on this path. The earlier plan's lease-takeover requirement is dropped
for prompts: the receipt is an immutable record of acceptance, not a lease on
the work.

The digest is computed over the wire request **before** the `input` hook, as
`command.execute` digests what arrived, so a retry matches even if a hook is
not deterministic. A hook that changes identical input is a bug to report.

**4. Receipt lookup runs before mutable preflight.**

In the `session.prompt` handler: validate the session id and content, confirm
the caller may use that session, then look up the receipt. A terminal receipt
returns its result without running the `input` hook, the credential check, the
permission reload, the once-grant deletion or the context notice. The write
transaction rechecks, and that recheck is the guarantee; the early read is only
an optimization.

A concurrent pair of misses must not both run the mutable preflight: a second
one could clear one-time permissions granted after the first, or fail after the
first committed. An in-process single-flight keyed by the receipt key
serializes them: the waiter rechecks the receipt and returns it, so the
once-grant deletion and the context notice run once, for the winning admission.
The transaction recheck stays the guarantee for anything the single-flight does
not cover.

The destination is frozen too: the `input` hook can rewrite `session_id`, so the
handler validates after the hook and then uses one `destination` value for
authorization, the receipt key and the queue write. It never re-reads
`req.SessionID`.

A receipt never authorizes a session: authorization happens first and is about
the caller, not the id.

**5. The actor publishes state only on a fresh commit.**

The `submit` case stages the merge or append without installing it, calls
`AdmitQueuedPrompt` with the resulting waiting queue, and only on a fresh
commit installs the lane, advances `queueID`, unparks work and emits
`queue_changed`. A replay, a conflict or a rollback does none of those.

A prompt carrying a request id is not merged, and a keyed row is never merged
into: `combineQueuedInternal` is skipped when either side carries an admission.
The marker is persisted on the queue row (`QueuedMessage` gains it), because
recovery coalesces queued work by text prefix after a restart
(`internal/session/queue.go`), and the live and recovery paths must honor it the
same way. One admission is one row.

The receipt records acceptance, not the row's later disposition: delivering,
merging or deleting the row does not change the answer.

`stop` cancels registered admissions and clears the queue before closing the
actor, and the ordering is a rule, not only a test: the admission transaction
re-checks that the session is still live and refuses if the stop committed
first. A request already in preflight when stop starts either commits before
the stop transaction - and stop then clears its row - or is refused. The
receipt still records acceptance when the row was cleared, and the teardown
pass must not resurrect an admission.

**6. Threading.** `PromptRequest.RequestID` (optional) and the bridge-stamped
principal; `SubmitMessage` takes an admission value; the `submit` command
carries it to the actor.

**7. Result shape.** `{"accepted": true, "admission_id": "..."}` - additive.

### Failure matrix and tests

| Case | Expected |
| --- | --- |
| Same id and digest, reply lost, retry | stored result, exactly one durable admission |
| Same id, different digest | conflict error, no lane mutation |
| Retry after a daemon restart | stored result |
| Retry after the row was delivered or removed | stored result; assert the admission, not a surviving row |
| Crash before commit | no receipt, no row; a retry admits once |
| Crash after commit | receipt and row; a retry replays |
| Overlapping retries | one transaction wins, the other reads the receipt |
| Rollback midway through the queue rewrite | no partial queue, no receipt |
| Cancellation after commit, before the reply | retry replays |
| stop then submit, submit then stop | defined both ways; no resurrected admission |
| stop while a request is in preflight | committed before stop or refused; never a resurrected row |
| Replay or conflict against a parked queue | no lane change, no unpark, no event |
| Unkeyed submit after a keyed tail | no merge into the keyed row |
| Queue payload is valid JSON but not a `model.Message` | refused before admission; no receipt |
| No request id | today's behaviour, unchanged |

### Phases

1. Freeze the semantics in this section: namespace, principal, replay.
2. Store: the table, its pruning, `AdmitQueuedPrompt`, the queue's no-merge
   marker (a migration), and unit tests on a temp database.
3. Actor: staged commit and publication, with `-race` tests.
4. App: preflight ordering and authorization, with tests.
5. Bridge: param rebuild, device stamp, and a `prompt_receipts` capability in
   `bridge.hello`.
6. Client adoption gated on that capability: an old daemon ignores unknown
   fields silently, and the Go SDK sends prompts through `command.execute`
   without an inner request id.

Status:

- **Phases 2 and 3 - done.** `prompt_admissions` (migration
  `031_prompt_admissions.sql`), the `queue_revision` fence and the persisted
  `no_merge` marker (`032_queue_revision_no_merge.sql`), and `AdmitQueuedPrompt`
  and `LookupPromptAdmission` in `internal/store/prompt_admissions.go`. Every
  `session_queue` writer bumps `sessions.queue_revision` in its own
  transaction, and an admission given a stale revision is refused with
  `ErrQueueChanged`, so a retry cannot resurrect a row a stop cleared. The
  actor (`submit` in `internal/session/session_run.go`) installs the lane only
  on a fresh commit. Tests: `internal/store/prompt_admissions_test.go`,
  `internal/session/prompt_admission_test.go`.
- **Phase 4 - done.** In the `session.prompt` handler
  (`internal/app/service_handle.go`, helpers in
  `internal/app/prompt_admission_flight.go`) the daemon first rejects a
  `request_id` or `client_id` longer than 256 bytes, and a `client_id` from a
  non-plugin caller that starts with the reserved `plugin:` peer prefix, then
  freezes the caller principal and the
  request digest, and then looks the receipt up before running the input hook,
  the credential check, the permission reload, the once-grant deletion or the
  context notice. A replay returns `{"accepted": true, "admission_id": "..."}`
  immediately; the same id with a different request returns the store's
  conflict error and enqueues nothing; a read error is returned rather than
  treated as a miss. Concurrent misses for one `(principal, session_id,
  request_id)` are serialized in-process: one caller runs the preflight and the
  others re-read the receipt when it finishes, so the mutable preflight runs
  once. The early lookup is keyed by the session id on the wire; if the input
  hook rewrites `session_id` it simply misses, and the admission transaction's
  recheck still guarantees one admission. Proven by
  `TestPromptReplaySkipsInputHookAndOnceGrantDeletion`,
  `TestPromptRequestIDDigestConflictEnqueuesNothing`,
  `TestPromptRequestIDIsCappedAt256Bytes`,
  `TestPromptClientIDCannotNameAPluginPrincipal`,
  `TestPromptClientIDIsCappedAt256Bytes`,
  `TestConcurrentKeyedPromptsShareOneAdmission` (run with `-race`) and
  `TestPromptFlightSerializesOneKey` in `internal/app/prompt_admission_test.go`.
  A stop that lands during preflight wins: the prompt's admission context is
  created before the input hook and registered under the session id on the
  wire (and again under the destination when the hook rewrites it), the
  credential check, permission reload, image gate and context notice run on
  it, and an explicit `session.stop` or `session.cancel` cancels it, so the
  handler never starts a new runtime after the stop cleared the queue.
  Waiters in the single-flight take the leader's recorded outcome (same digest:
  the leader's admission id; different digest: a receipt conflict) instead of
  re-reading the receipt, so a hook that rewrote `session_id` does not make
  them run the preflight again; a later retry looks the receipt up under the
  destination before any mutable step. Clearing the queue of a session that
  was already deleted stays a no-op success. Proven by
  `TestStopDuringInputHookPreventsAdmission`,
  `TestConcurrentKeyedPromptsAfterSessionRewriteShareOneFlight` and
  `TestPromptRetryAfterSessionRewriteSkipsMutablePreflight` in
  `internal/app/prompt_admission_test.go`, and
  `TestClearSessionQueueOfADeletedSessionSucceeds` in
  `internal/store/prompt_admissions_test.go`.
  Known gap: a receipt conflict and a moved queue reach the client as plain
  error text, as `command.execute`'s conflicts do; there is no stable error
  code a client can branch on yet.
- **Phase 5 - done.** The web bridge owns the prompt principal: `session.prompt`
  rebuilds `client_id` from the device cookie it authenticated (a
  browser-supplied value is discarded, and the field is dropped when no device
  id is present), and accepts `request_id` only as a non-empty string of at
  most 256 bytes, refusing any other shape before it attaches the socket
  (`promptIdentity` in `internal/remoteui/session.go`). `bridge.hello` lists
  `"capabilities": ["create_receipts", "prompt_receipts"]` so a page can tell
  the support is there; adding a capability does not bump the contract version.
  `create_receipts` says `session.create` takes `request_id` the same way: the
  same device asking again gets the same chat, while the first call still runs
  and after a daemon restart; the same id with other parameters is refused, a
  create that failed can be tried again with it, and a chat deleted meanwhile is
  not made again. A bridge without it refuses the field, so a client sends it
  only when the capability is listed (`createOnce` in
  `internal/app/session_create_receipt.go`).
  `internal/remoteui/prompt_receipts_test.go` proves the stamp, the forwarding
  of a 256-byte `request_id`, and that a malformed one is refused with no
  prompt call and no attachment.
- **Phase 6 - not started.** The web page does not send `request_id` yet.

### Out of scope

- SSE and its attachment rules.
- Verifying the bridge's device assertion at the daemon.
- Queue mutations (`queue.remove`, `queue.replace`, and friends).

## Cursors and attachments

A cursor and an attachment have different jobs and must not be conflated:

- A **cursor** (`replay.Cursor{Generation, Sequence}`) is a position in the
  event feed. It has a lossless encoding, a generation reset invalidates it
  (`Ring.Reset`), and an evicted or future sequence must produce a defined
  reset rather than silently skipping. The snapshot -> replay -> live handoff
  must be gap-free, and pushes that are live-only must be documented as such,
  because they will be absent after a reconnect.
- An **attachment** (`internal/daemon/attachments`, live state in
  `internal/app/attachments_live.go`) is ownership: who is watching a session,
  with which snapshot, under a quota, with an ownership check (`ErrNotOwner`,
  `ErrStale` meaning "snapshot required").

A cursor is two integers with no authority. It never identifies a device and
never authorizes a call.

### SSE + POST rules (proposed)

- The GET event stream owns the attachment. It is keyed by
  `(authenticated device, session_id)` - never by a socket or a client-supplied
  id - and the response names the stream generation. On the first version this
  codebase had, an attachment was minted by the first call that needed one
  (`internal/remoteui/session.go`); SSE must not copy that, because a POST is
  not allowed to conjure the stream it should be joining.
- A POST resolves the attachment by the same pair. No live attachment is
  `409`, and the client must open the stream first. A POST never accepts an
  attachment id or a cursor as authority.
- Takeover is atomic, and a stale reconnect is not a takeover. A GET that
  presents the current generation's `Last-Event-ID` after the old stream is
  gone resumes the same attachment. A GET without that cursor, or while the old
  stream is still live, starts a new generation: the old stream's writers,
  backend detach and delivery are fenced by generation, it receives a
  best-effort final notice, and it cannot reclaim ownership. A reconnect from
  an old generation is refused with a notice telling it to resume from its
  cursor or take a snapshot. A disconnect of the old connection must not detach
  the replacement.
- Each admitted POST is pinned to the generation it was admitted under; a
  takeover does not retarget it.
- Stream registration and POST admission are fenced against device
  revocation, and revocation itself stops delivery and detaches the attachment
  exactly once, so a revoked device can neither race a request in nor keep
  reading.
- The reconnect gap is defined: replay starts strictly after the browser's
  `Last-Event-ID`, never from the old writer's progress. Events in between
  replay from the ring, or the client is told to take a fresh snapshot. A POST
  admitted before the reconnect keeps its receipt outcome.
- Both routes go through the same device authentication, the same
  `bridgeMethods` allowlist and the same narrowing handlers as the WebSocket.
- Origin and CSRF: same-site is not same-origin. `EventSource` cannot set
  headers, so a same-origin GET may carry no `Origin`. The cookie is required;
  if `Origin` is present it must match `Host` (`sameOrigin`, `devices.go`). An
  Origin-less GET is accepted only with same-origin evidence a page cannot
  forge: a `Sec-Fetch-Site` of `same-origin`/`none`, or a short-lived stream
  token minted by a POST that carried `Origin`. Native clients send neither and
  use the token. POSTs require a matching `Origin` or an explicit CSRF token
  header, and the methods that skip the attachment check (sessionless reads such
  as `session.list` or `models.list`) are an explicit list derived from the
  bridge's method table, never an ad-hoc exception.

Conformance: overlapping GET and POST resolve to one attachment; a valid
cursor with no stream is refused; a cursor from another device cannot widen
access;
takeover fences the old writers; revocation during a POST; a GET without
`Origin` follows the documented policy; a POST without `Origin` and without a
token is refused.

## Carriers

| Carrier | Framing | Peer identity | Status |
| --- | --- | --- | --- |
| Unix socket | daemon envelope | filesystem (private dir, 0600 socket); PID diagnostic | Today |
| Loopback TCP | daemon envelope | handshake token (`authenticatedHandler`) | Today |
| TLS over TCP | daemon envelope | token, plus certificate | Proposed |
| stdio | daemon envelope | the process that started us | Proposed |
| WebSocket `/api` | bridge messages | device cookie + Origin | Today |
| SSE + POST | bridge messages | device cookie (+ Origin rule) | Proposed |
| WebTransport (HTTP/3) | bridge messages | device cookie + TLS | Proposed, benchmark-gated |

stdio has requirements the Unix socket hides. **Today** no daemon path calls
`CloseWrite` (only the sandbox proxy does), the only deadline in use is the
write deadline (`deadlineWriter`, `daemon.go`), and reads are cancelled through
the context between reads (`readFull(ctx, ...)`, `protocol/codec.go`) - an
already-blocked `Read` is not interrupted by cancellation. So an stdio adapter
that returns a no-op from `SetWriteDeadline` silently removes the stalled-peer
protection and a blocked write can hang forever, while a blocked read needs the
conn closed to unblock. Its conformance cases: the peer stops reading stdout,
the peer leaves stdin open during shutdown (an editor does exactly this), and a
call is cancelled while a read is blocked.

## Conformance suite

One table-driven suite per carrier, asserting the contract - not the carrier's
internals - so a new carrier is a row, not a test file. Cases come from the
sections above: framing round-trip, id correlation, dispatch-aware outcomes,
receipt retry and conflict, cursor resume and generation reset, attachment
ownership and takeover, back-pressure, and per-carrier security cases (an
admin or client-only verb judged by the bridge's actual allowlist, Origin and
cookie behaviour, peer identity).

**Today** `internal/daemon/transport_conformance_test.go` is the first
instance: a carrier table with Unix and TCP rows, and cases for the request/reply
round-trip, concurrent id correlation, handler errors arriving as protocol
errors, pending calls failing on peer disconnect, and handshake semantics
declared per row (the TCP listener refuses a request before the handshake; the
Unix socket requires none, because the filesystem authenticated the peer). The
bridge's carrier suite does not exist yet; `bridge.hello` is its first contract
case.

Existing tests that cover part of it: `transport_unix_test.go`, `tcp_test.go`,
`resume_test.go`, `backpressure_test.go`, `peer_filter_test.go` in
`internal/daemon`; `attachment_recovery_test.go`, `reconnect_regression_test.go`
in `internal/connection`; the bridge tests in `internal/remoteui`. Run the
daemon and bridge suites with `-race`.

## Acceptance benchmark

This is a separate acceptance section, not part of the contract.

**Safety first.** Pin `YAZI_CONFIG`, `YAZI_STATE_DIR`, `YAZI_SOCKET_PATH` and
`YAZI_DB_PATH`, and print the resolved paths before launching. An inherited
`YAZI_DB_PATH` overrides the database derived from `YAZI_STATE_DIR`
(`internal/config/config.go`), so setting only the state dir can point the run
at the real database. Never run this against the live daemon.

**Clocks, reported separately:**

- abort acknowledged by the daemon,
- matching terminal event received,
- active turn exit (the session actor keeps serving after an abort),
- worker shutdown,
- queue disposition.

The UI clears its busy state on acknowledgement (`web/src/lib/chat.svelte.ts`),
so acknowledgement alone is exactly the "fast event, slow turn" lie this
benchmark exists to catch.

**Controls.** Impair only the browser link, never the daemon's local stream.
Fix the workload and the abort trigger. Use matched batching for every carrier.
Report medians, tails and misses, not means.

**Matrix.** RTT and packet loss varied independently, e.g. RTT {0, 50, 150} ms
x loss {0, 0.5%, 2%}, against WebSocket as the baseline.

**Carriers.** WebSocket, WebTransport on one ordered stream, and WebTransport
with a separate control stream. Today the session feed is one ordered topic
(`EventSession`, `internal/app/session_projection_events.go`), so the split is a
design change, not a flag: per-topic streams need per-stream sequencing and a
documented merge rule before they can be called the same event contract.

**Hypothesis.** With the output stream stalled by loss, a cancellation event on
an independent stream reaches the client sooner than the same event behind the
busy stream. If it does not, do not ship WebTransport for smoothness.

## Order of work

1. Write the contract down (this page), settle the bridge version gap.
2. Conformance fixtures for the carriers that exist: Unix, TCP, WebSocket.
3. Thread the authenticated principal, then atomic prompt receipts.
4. SSE + POST with the attachment rules.
5. TLS and stdio, each with its conformance rows.
6. WebTransport only if the benchmark shows an independent-stream win.

## Risks

- **Auth drift per carrier.** Every carrier re-implements authentication; a
  mistake widens exposure. Mitigation: one authorization table, the bridge's
  existing allowlist, and the same security cases in every carrier suite.
- **Two framings.** The daemon envelope and the bridge messages can diverge.
  The mapping table is where they stay honest, and `bridge.hello` is the
  mechanism.
- **Receipt growth.** A receipt per prompt is far more rows than a receipt per
  user command. Measure before shipping.
- **SSE takeover races.** Old GET still open, new GET superseding, POST arriving
  between them. The generation rules and their tests are the answer; do not
  leave it to timing.
- **Dependencies.** HTTP/3 in Go means `quic-go`, which changes `vendorHash` in
  `flake.nix`. TLS on the daemon port means certificate trust on the phone
  before pairing.
