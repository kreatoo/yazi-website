# Permission grants

Sandbox decisions are typed grants stored in `sandbox-permissions.json` in the
state directory. The scopes (`once`, `session`, `project`, `global`), the
comparison order between them, and what each sandbox backend can enforce are in
the [sandbox contract](sandbox.md#permissions). This page covers what happens to
a stored grant over its life.

## When grants are swept

- A `once` grant is spent by the action it authorized and is also swept at the
  prompt boundary. A `once` row that survives a daemon restart is dropped at
  startup, because turn identities are process-local (`PurgeOnce`).
- A `session` grant is deleted with its session (`DeleteSessionGrants`, called
  from the delete path in `service_handle.go`, which retries once and logs a
  failure). At daemon start the same rows are pruned again:
  `pruneMissingSessionGrants` (`internal/app/grant_sweep.go`, called from `New`
  in `internal/app/service_new.go`) deletes every session-scoped grant whose
  session is not in this daemon's store. That heals a grant a failed delete-time
  cleanup left behind, so a later session reusing the id cannot inherit it.
- `project` and `global` grants are the user's standing policy and are never
  swept.

## Why the sweep can be skipped

The permission file is keyed by the state directory, and a grant carries no
database identity to attribute it by. Two daemons may share one state directory
but use different databases (`YAZI_DB_PATH`); the second daemon's sessions are
not in this daemon's store, so pruning "unknown" sessions would delete the other
daemon's live grants. While another daemon appears to be live in the state
directory the sweep does nothing and reports:

```
prune permission grants of deleted sessions: another daemon is live in the state directory; its session grants were not swept
```

`anotherDaemonLiveIn` (`internal/app/grant_sweep.go`) decides. A daemon proves
ownership of its state directory with the socket lock it takes before it opens
its store (`claimLocalLock`, `internal/daemon/transport_unix.go`), so another
daemon is present when either

- a unix socket in the directory accepts a connection (a 250 ms dial), or
- a `<name>.lock` file answers `EWOULDBLOCK` to a non-blocking exclusive
  flock, because its holder is still alive. Any other flock failure (an
  interrupted call, a filesystem that does not support locks) proves nothing
  either way and does not block the sweep.

Two locks are skipped even when they are held. This daemon's own socket lock
is skipped, whatever spelling its path was given in: `YAZI_SOCKET_PATH` accepts a relative path, so the daemon's own socket path
is resolved against its working directory (`resolvedSocketPath`,
`internal/app/grant_sweep.go`) before the comparison — a daemon started inside
the state directory with the default socket spelled as `daemon-v2.sock` owns
the same lock file the scan looks at. The credential store's write lock
(`auth.json.lock`) is skipped too: it is not a socket ownership mark, and the
daemon holds it only while it rewrites `auth.json`, so a startup token refresh
running beside the sweep must not read as a neighbour. A stale socket or an
unlocked `.lock`
left by a crashed daemon does not block the sweep; the next start finds no live
neighbour and sweeps normally. A daemon whose socket lives outside the shared
directory is not detected, and that setup keeps relying on the delete-time
cleanup, as it did before the startup sweep existed.

`TestGrantSweepSkipsAnotherDaemonsSessionsInASharedStateDir`,
`TestAnotherDaemonLiveInDetectsASocketAndAHeldLock` and
`TestAnotherDaemonLiveInResolvesARelativeOwnSocket`
(`internal/app/grant_sweep_shared_state_test.go`) cover the skip, the sweep once
the neighbour is gone, both ownership marks, and the relative socket spelling.
