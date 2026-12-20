# In-place runtime reload

This is the client half of `/reload`. The daemon half - what `runtime.reload`
stages, what it refuses, and what it cannot roll back - is
[runtime-reload.md](runtime-reload.md); read the two together, because the split
between them is the whole contract.

`/reload` uses the existing daemon and attachment. It does not restart the Go
process, the terminal, or the Python executable, and it does not detach the
session. The draft stays in the editor while the call is in flight.

## What the client does

`/reload` is one RPC: `runtime.reload` with an empty payload
(`internal/tui2/app/commands_misc.go`, `Commands.reload`). The daemon's answer
carries a `Summary` the TUI prints as-is, so the message a user reads is the
daemon's own account of what applied - including `Deferred` ("a session is still
working, so plugins and settings will reload as soon as it finishes") and
`Warnings`.

On success the TUI re-reads the plugin command registry (`Commands.Refresh` →
`commands.list`), which is the only client-side state a reload can change. It
does **not** re-read keybindings, themes, or the model catalog: keybindings are
loaded and installed once at startup (`cmd/yazi-runtime/interactive.go`,
`Root.SetKeybindings`), and a theme change is `/theme`, not `/reload`. Restart
the client for those.

## What the daemon does, in the order that matters

Three things apply before the idle gate, in this order: MCP settings are
reconciled (`mcpControl.ReloadSettings`, which only touches a connection whose
configuration changed), then the plugin generation is swapped - a plugin is a
subprocess whose work is bounded by a lease, so the new generation is published
and the old one drains behind the sessions still using it. Everything else -
providers, tool policy, skills and prompts - waits for idle work, because a
running turn reads it without a lock. That is why a reload can report
`Reloaded: ["mcp", "extensions"]` with `Deferred: true`: those halves applied
and the rest is queued.

The knowledge snapshot (skills, prompt templates, context discovery) is staged
and published under its own lock; a discovery failure or a cancellation before
publication keeps the old snapshot, and a cancellation after publication does
not undo it.

## What it cannot do

This is not a transaction across daemon and UI resources. If the daemon commits
and the response is lost, or the follow-up `commands.list` fails, the runtime is
already updated: retry `/reload`, and do not assume a rollback across RPC. The
UI reports the failure instead of reporting success.

Environment variables, the daemon socket path, the sandbox backend's process
identity, and an executable upgrade remain process-start concerns; use a real
restart for those. Terminal ownership, attachment identity, and the editor draft
are never replaced by a reload.

Reload cannot roll back third-party side effects: a staged plugin process, a
shutdown hook, or an MCP connection may already have acted.
