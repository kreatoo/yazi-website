# In-place runtime reload

This is the daemon half of `/reload`; the client half - what the TUI sends and
what it re-reads afterwards - is [interactive-reload.md](interactive-reload.md).

`/reload` uses the existing daemon and attachment. It does not restart the Go
process, terminal, or Python executable. It *does* swap the plugin generation:
the new set is published immediately and the old one drains behind the sessions
still using it, so a reload never truncates a turn (`docs/plugins.md`, "Current
limits"). The draft remains in its editor while the call is in flight, and the
answer's `Summary` is what the user reads.

Keybindings are **not** part of a reload. `keybindings.json` is read once at
startup (`cmd/yazi-runtime/interactive.go`, `loadKeybindings` →
`Root.SetKeybindings`); restart the client to apply a change. Themes are applied
by `/theme`, not by `/reload`.

## Transaction boundaries

The daemon and client are separate transactions. If the daemon commits and the
RPC response is lost, or the follow-up `commands.list` fails, the runtime may
already be updated. Retry `/reload`; do not assume rollback across RPC. The
client reports the failure instead of reporting complete success.

Extension subprocess initialization and shutdown can have external side effects
and cannot be undone by restoring Go pointers. Reload cannot roll back
third-party extension side effects.

Terminal ownership, attachment identity, and the editor draft are not replaced.
Environment variables, daemon socket paths, and executable upgrades remain
process-start concerns; use a real restart when changing those.

## Daemon staging and lifecycle

The reload has parts with different gates. **MCP settings** are reconciled first
(only a changed, added, removed or disabled connection is reset), then the
**plugin generation** is swapped unconditionally. The **settings half** -
providers, knowledge, tool policy - is refused while a turn is active, work is
queued, an independent operation (retry, compaction, branch summary) is running,
or an OAuth flow is still waiting on its exchange; the answer then carries
`Deferred: true` and the daemon retries it every two seconds until the work ends.
A *finished* OAuth flow does not count, so a successful `/login` no longer defers
every later `/reload` for the life of the daemon. Idle actors and Python kernels
remain attached. Externally owned MCP runtimes cannot be replaced. A reload
reconciles MCP settings without disturbing a connection whose configuration did
not change: it keeps its live client and its `Connected` catalog state, and only
a changed, added, removed or disabled connection is disconnected and reset.
The daemon validates settings, credentials, policy and knowledge, then constructs
the new provider/MCP/extension generation. New extensions complete initialization
before publication. Catalog responses do not include credential contents.

Managed settings follow the disk file on a reload: config.json's `preferences`
object (the home-manager [pinned preferences](home-manager.md#pinned-preferences))
and its `sandbox_permissions` / `sandbox_permissions_exclusive` are re-read into
the live service and the live permission store, so a value or rule the
configuration changed applies without a restart (`runtime_reload.go`,
`SetManaged`).

For each attached session, the old extension generation receives
`session_shutdown` with `reason: "reload"`; the new generation receives
`session_start` with the same reason. A post-publication start-hook error is
reported as a committed reload with limitations, not a complete rollback.

`skills.reload` and `context.reload` are separate methods that re-discover the
knowledge snapshot on their own (`Coordinator.ReloadContext`); `runtime.reload`
stages the same discovery into a *new* coordinator and publishes it with the rest
of the settings, so a client that only wants new skills does not have to reload
settings. The TUI's `/reload` calls `runtime.reload` and nothing else.

Config loading can import legacy settings on disk. Staged extension processes
can also perform external actions. These effects cannot be rolled back even
when staging fails. Shutdown hooks may themselves have external effects.

## Managed restart

`runtime.prepare_restart` is what a managed update calls before it asks the
daemon to shut down: it records the resident sessions in
`<state_dir>/restart-manifest.json` and then refuses every method except
`protocol.handshake` so no new work starts while the process is replaced.

The refusal is a lease, not a latch. `runtime.cancel_restart` clears it, and it
expires on its own after 60 seconds, so an update whose shutdown RPC fails or
times out cannot leave the daemon alive, holding its socket and answering
`runtime_busy` forever. A second `runtime.prepare_restart` while one is pending
is refused rather than rewriting the manifest the pending update will shut down
with.

On the next start, a session whose recorded working directory no longer exists is
dropped from the manifest and recorded as a `restore-dropped` incident instead of
failing to restore on every start; a directory that exists but fails to restore
is still reported as a failure.
