# Computer Use

Computer Use lets the agent drive macOS applications the way you would: look at
the screen, click, type, scroll, and press keys. It is an **optional** capability
built on the official ChatGPT Computer Use adapter, and it only exists on macOS.

## What it needs

Yazi does not ship the adapter. It uses the copy that the official ChatGPT
desktop app installs into your data directory:

```text
~/.local/share/yazi/official-chatgpt/ChatGPT.app/Contents/Resources/cua_node/bin/node
~/.local/share/yazi/codex-computer-use-mcp/node_modules/codex-computer-use-mcp/dist/mcp-server.js
```

The paths are built from your home directory and are not affected by
`XDG_DATA_HOME` (`installedComputerUsePaths` in `cmd/yazi-runtime/main.go`), so
they are `~/.local/share/yazi/...` even on a machine where the installer put
yazi itself somewhere else. The `official-chatgpt` directory is a complete
application bundle, so it is large. It is not part of yazi's own install and
yazi never writes to it; the adapter's own state goes to
`<state>/codex-computer-use` and its audit log to
`<state>/computer-use-audit.jsonl`.

When both files are present and the adapter starts, a session's tool registry
gets ten tools (`computer_list_apps`, `computer_get_app_state`, `computer_click`,
`computer_perform_secondary_action`, `computer_set_value`,
`computer_select_text`, `computer_scroll`, `computer_drag`, `computer_press_key`,
`computer_type_text`). They are not advertised to the model as direct tools: the
model reaches them through `computer_use` inside `ipython`, like every other
harness capability (`runtime/python/src/yazi_kernel/computer_use.py`).

Every call needs the `host.computer_use` permission for `host`, so the first one
asks you. Approve it with `request_access` or from the permission prompt; a
session-scoped grant is enough.

## Deleting it, and getting it back

Computer Use is optional in the strong sense: **no session needs it to start.**

Delete `~/.local/share/yazi/official-chatgpt` whenever you want the space back.
Sessions keep working; they simply have no `computer_use` tools. Nothing needs a
daemon restart in either direction, because the paths are checked again on every
activation rather than once at daemon start (`Service.startComputerUse` in
`internal/app/session_runtime.go`, `computeruse.CheckInstalled` in
`internal/tool/computeruse/tool.go`).

A session that starts without the adapter says so once, in two places:

- one log line naming the session and the missing file
  (`yazi: computer use (<session>): official Computer Use adapter is not
  installed: <path>: ...; this session runs without the computer_use tools`);
- one "Computer Use unavailable" notification in that session, on the same
  degraded-capability channel the sandbox uses for git hooks it cannot offer: a
  warning the client paints now, plus one durable entry in the session's
  transcript naming the path that is gone and how to restore it
  (`Service.noteComputerUseUnavailable` in `internal/app/session_runtime.go`;
  the git guard's equivalent is `notifyUserTitled` in
  `internal/app/sandbox_git_guard_tools.go`).

A file that is present but does not work — a truncated bundle, an adapter that
crashes on start, one that does not answer `tools/list` with the ten tools — is a
different case and says so: the session is told the adapter is installed but did
not start, with the error, rather than being sent to reinstall it.

The notice is per session, not per activation, so a session whose runtime is
rebuilt does not accumulate copies. Restoring the adapter clears it: the next
activation picks the tools up and the session is told again only if the adapter
disappears a second time. A notice that could not be written is not remembered as
delivered — the next activation tries again — and deleting the session clears the
marker with it.

To restore it, put the two files back where the paths above point. In practice
that means reinstalling the official ChatGPT desktop app's Computer Use support
files into `~/.local/share/yazi/official-chatgpt` and
`~/.local/share/yazi/codex-computer-use-mcp` — the same layout the app creates.

The tools come back the next time a session builds its runtime: a session that
was stopped and woken again, one whose sandbox settings rebuilt it, or any
session after the next daemon start. A session whose runtime is already running
keeps the tool set it started with — `/reload` does not rebuild an idle
session's runtime, so it is not the way to pick the adapter up.

## Limits

- macOS only. On Linux and Windows the capability is off; the daemon reports no
  adapter at all and no session is affected.
- The adapter is a separate process per session, started over MCP with a 20
  second startup timeout and a 3 minute per-call timeout.
- Screen contents go to the model. Treat a session with Computer Use approved
  like a screen share.
- Audit records for calls land in `<state>/computer-use-audit.jsonl`.

## What proves it

`TestActivationWithoutComputerUseAdapterStillStarts`,
`TestRestoredComputerUseAdapterIsPickedUpOnTheNextActivation`,
`TestComputerUseNoticeIsRecordedOncePerSession`,
`TestDeletingASessionForgetsItsComputerUseNotice`,
`TestFailedComputerUseNoticeIsRetriedOnTheNextActivation`, and
`TestComputerUseNoticeDistinguishesABrokenAdapterFromAMissingOne` in
`internal/app/computer_use_optional_test.go` pin the behaviour: a session starts
with the adapter missing and no tools, the loss is reported once with the path
(both to the log and to the client), restoring the file brings the tools back on
the next activation and losing it again is reported again, a deleted session's
marker does not outlive it, a notice that could not be written is retried instead
of being remembered as delivered, and a present-but-broken adapter is not
described as a reinstall case.

`TestNewReportsAMissingAdapterAsNotInstalled` in
`internal/tool/computeruse/tool_test.go` and
`TestInstalledComputerUsePathsDoesNotDependOnTheFilesExisting` in
`cmd/yazi-runtime/computer_use_paths_test.go` pin the two lower halves: the
runtime reports a missing adapter as a state rather than a failure, and the
daemon-start snapshot keeps reporting the paths when the files are gone, so the
per-activation check is what decides.
