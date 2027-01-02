# Web chat commands

The web chat (the browser remote) accepts the same `/`-commands as the
terminal. Not every command can run from a browser, though: the web page holds
only a pairing token, so a command that reads files, spends credentials, or
touches the daemon's own installation has to stay terminal-only.

This page lists what each built-in slash command does in the web chat, and why
the rest stay out. The classification lives in one place in the code
(`internal/commands/commands.go`, the `webModes` table, covered by
`TestEveryBuiltinHasAWebMode` and `TestWebCommandsRunOnTheWeb`).

## Where an answer appears

A command's answer belongs to the conversation you typed it in. `/goal`,
`/session`, `/heartbeat` and the rest, plugin commands included, show theirs
above the message box of that conversation only. It stays there until you
dismiss it or run another command there, also when you look at other
conversations in between. `/new`, `/resume` and `/clone` show theirs in the
conversation they open.

If you switch away before an answer has arrived:

- **Web:** it waits in its conversation. A plugin command that answers with a
  prompt sends it there, and `/clone` then does not pull you into the copy.
- **Terminal:** nothing is written into the conversation you are in. The answer
  (or the error) is printed when you go back; a command's panel does not open.
  A plugin's prompt is sent to the conversation that asked.

An answer that is waiting lives in that page or terminal only: it is gone when
you reload or quit, and only the newest one per conversation is kept.

Tests: `web/tests/command_notice_browser.test.ts`,
`internal/tui2/app/command_answers_test.go`.

## Commands the daemon runs for the page (`action`)

These run inside the daemon through the same `commands.run` method the terminal
uses, so both clients see the same behaviour and only the result differs.

| Command | What it does in the web chat |
| --- | --- |
| `/share` | Publishes this conversation as a secret GitHub gist with the daemon's stored GitHub credential and answers with the gist URL as a notice. It is the same handler the terminal's `/share` calls (`internal/app/command_run.go:runShare`); without a stored credential it answers "GitHub credential required; use /login github". |
| `/refresh <provider>` | Re-reads that provider's model list from the provider itself and answers with one line: each refreshed provider with its model count, each failure with a safe reason. `all` covers every provider with a stored credential. A bare `/refresh` is refused with the usage line, exactly as in the terminal — a sweep costs a round of provider calls and should not start from a typo. Each provider bounds its own request (30 seconds), providers run in parallel, and the web call itself is budgeted at ten minutes like every durable command (the daemon keeps the work running even if the page is closed), so the answer arrives in time. |
| `/spec [list\|status\|show <id>\|...]` | The same spec actions the terminal allows: `list`, `status`, `show`, `create`, `attach`, `detach`, `review`, `approve`, `release`. Reads answer with the spec as text; mutations go through the same command path the terminal uses. A repeated approval is a no-op because the spec store refuses a transition a revision has already had, not because of a client receipt. Approving is your decision, and the web user is the user — the web allows exactly what the terminal allows. Specs are scoped to the session's own project directory. |
| `/refine [instructions]` | Reviews the continual-harness notes for this session and shows the proposal as text. `/refine apply` then applies the proposal the last review produced (the daemon remembers it per session; a failed apply keeps it, so you can run `/refine apply` again without repeating the review), and `/refine undo` rolls back the newest record this session applied — or a record you name. `--global` follows the terminal rule: only an explicit `--global` on the review authorises global edits. |
| `/preview <file>` | Shows a file: its code outline for known source files, its text otherwise, capped at the first 64 KiB with a truncation note. The path resolves against the session's working directory, and the real path (after following symlinks) must stay inside that directory. Sessions on a remote execution endpoint are refused: the preview reads the machine the daemon runs on, and the session's files live elsewhere. From a `$HOME`-rooted session, credential directories (`~/.ssh`, `~/.aws`, the daemon's own stores — the same guard `session.create` applies to a workspace) are refused too. Binary files and directories are refused. A hard link inside the project to a file outside it is one shape these checks cannot see; a parent directory re-pointed between the check and the read is the other — the file is re-verified when it is opened, but the parent directories above it are not re-checked. |

## Commands the page handles itself (`page`)

These do not need the daemon; the page opens the matching control:

`/model`, `/sandbox`, `/settings`, `/acp`, `/endpoint`, `/resume`, `/help`,
`/new`, `/theme`, `/hotkeys`, `/copy`, `/export`, `/fork`, `/tree`, `/btw`,
`/back`, `/revert`, `/scoped-models`, `/agents.md`, `/curios`, `/login`,
`/logout`, `/mcp`, `/plugins`, `/remote`, `/usage`, and `/speed` — `/usage` opens
the Usage page (plan limits and token totals, see [usage.md](usage.md)) as the
sidebar's Usage row does, and on a phone closes the drawer; `/settings storage`,
`/settings notifications` and `/settings endpoints` open that section, as in the
terminal; `/speed` toggles the
page's own usage-bar tok/s readout, a browser-local preference. `/back`
leaves the side conversation the way the terminal's does: it closes the
right-hand column's side panel and says so, and when no side conversation is
open it refuses honestly ("back: no side conversation is open"). `/revert`
retracts the last turn and **replaces the composer's draft with the retracted
prompt** — what the terminal's `/revert` does, not an append to whatever was
typed there (the same three refusals the Revert button's own guard makes: no
conversation, a turn still running, or nothing to revert;
`web/src/lib/turn.ts`, pinned by the revert tests in
`web/tests/history.test.ts`). A prompt the agent never answered (a failed or
stopped turn) can be reverted too, on purpose: see
[Reverting a turn](tui-revert.md#a-prompt-the-agent-never-answered). `/agents.md` (the
project-instructions dialog, formerly spelled `/workspace-context`; the old
spelling still works as an alias and the daemon's method names are unchanged)
opens the read-only view of the instruction files the session's model
receives. `/sandbox` with no argument opens the sandbox picker; with arguments
it answers a pending access request the way the terminal does
(`/sandbox allow <id> [once|session|project|global]`,
`/sandbox deny <id> [scope] [comment]`, `/sandbox requests`), through the same
`sandbox.requests.resolve` call as the approval card — see
[sandbox.md](sandbox.md).

## Commands the web chat does not offer (`terminal`)

These need a real terminal, an external upload, a daemon update, or credentials
on the machine, so the web refuses them:

`/quit`, `/exit`, `/fullscreen`, `/import`, `/traces`, `/update`, `/nightly`.

Everything else the daemon can carry out alone (for example `/name`, `/goal`,
`/compact`, `/context`, `/logs`) already ran through the same daemon path and
is unaffected by this page's classification.

## Stopping and messaging a subagent

A subagent is a child conversation a session started. In the web chat, the
Subagents tree (see [The web UI](web-ui.md#activity-strip-and-subagents)) lists
them; clicking one opens its panel in the right-hand column, which has a Stop
and a Message control. Both work through the conversation you are reading, so
the page never switches to the child.

- **Stop** sends `session.subagent.abort` with `{"session_id": "<parent>",
  "agent_id": "<child>"}` and answers `{"cancelled": true}` when a turn was
  cancelled, or `{"cancelled": false}` when the subagent had none running.
- **Message** sends the bridge's `session.subagent.prompt` with
  `{"session_id": "<parent>", "agent_id": "<child>", "prompt": "..."}`, and it
  takes the same optional fields as a session prompt (`mode`, `parts`,
  `request_id`). The message is admitted to the child; the parent stays the
  conversation on screen.
- **Detail** sends `agents.view.detail` with the same `{"session_id": "<parent>",
  "agent_id": "<child>"}` and answers `{"task", "recent_tools", "output_tps"}`
  for the panel (see [agents.md](agents.md#the-roster-is-cheap-one-agents-detail-is-a-separate-call)).
  The roster (`agents.view.list`) no longer carries those three fields.
- Every control refuses an `agent_id` that is not a subagent of the named
  session (`agent_id is not a subagent of session_id`). A fork is not a subagent, so
  it is refused too.

Proof: `internal/remoteui/subagent_test.go`
(`TestSubagentStopAndMessageKeepTheParentAttached`,
`TestSubagentControlsRefuseANonSubagent`, `TestAgentsViewDetailKeepsTheParentAttached`) and `internal/app/subagent_control_test.go`.
