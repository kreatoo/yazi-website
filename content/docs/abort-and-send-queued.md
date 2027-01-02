# Abort-and-send queue policy

The canonical implementation is `packages/coding-agent/src/core/agent-session.ts`
(`abortAndSendQueued`, `_forcedAllSteeringBatch`, and the session input pump).
The Go implementation follows that policy; no prior repository product requirement
was found that authorizes starting a follow-up-only queue on abort.

- Capture the currently queued user steering IDs at actor admission.
- Request cancellation even when there is no steering or no active turn.
- With steering, resume the scheduler and force those IDs into a single batch,
  in queue order. Do not change the configured steering mode. Later admissions
  are not part of that forced batch.
- Without steering, return false and leave retained follow-ups parked. A later
  prompt admission resumes scheduling. Queue edits alone do not resume it, with
  one exception: **Steer now** on a parked row means "send this", so it moves the
  row to the steering lane and sends it
  (`TestSteeringAParkedQueueSendsTheRow`, `internal/session/queue_later_test.go`).
- Mixed lanes deliver the forced steering batch first. Follow-ups then use their
  normal delivery policy; they are not added to the forced steering turn.
- Idle/empty and active/empty are successful abort-only operations, not errors.
- A parked follow-up lane does not make the session busy. `WaitForIdle` means
  "no turn is running and nothing is going to start one", so it returns while
  follow-ups are parked by an abort-only operation, and it returns again after
  the abort for a waiter that arrived during the cancelled turn. Callers that
  must not race a *later* delivery still hold their own gate: a prompt admission
  resumes the scheduler, which makes the session busy again.

The daemon owns the decision. `session.connection.abort_queued` returns a boolean.
`AbortAndSendQueuedResult` exposes it in Go. The error-only compatibility methods
intentionally ignore the boolean, like the interactive TS controller, which only
handles rejection. A stale streaming UI therefore does not show a spurious
"no queued work" error. Cancellation settles asynchronously; true means armed,
not completed. Provider errors arrive through turn events.

The actor checks request cancellation before mutation. If cancellation races an
already admitted operation, the caller can receive a context error even though
its operation took effect. This is not a transactional rollback promise. A closed
actor and daemon ownership/admission rejection remain errors. Late results from
an aborted generation cannot settle its successor.

TS also filters accepted agent messages and execution policies and has disposal,
restart, and scheduler pause leases. The Go actor queue has only user turn lanes;
it does not currently represent those additional TS action types or leases.
This change does not claim parity for unimplemented scheduler features.

Evidence: `internal/session/abort_queue_semantics_test.go`,
`internal/session/control_test.go`, and
`internal/app/connection_cancel_integration_test.go`. Historical live capture
artifacts and their mismatch report remain untouched; no successful matched
capture is implied by these tests.
