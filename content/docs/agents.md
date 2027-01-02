# Workspace context (`/agents.md`)

The command was named `/workspace-context` before it was renamed to
`/agents.md`, after the instruction file it shows. The old name still works as
a hidden alias: Yazi accepts `/workspace-context` (and `/workspace-context
reload`) exactly as before. The terminal offers only `/agents.md` in its
completion menu and `/help`; the web's palette also matches the old spelling
(suggesting the same `/agents.md` row) because it resolves aliases.

Yazi reads the instruction files it finds for your project (the first
`AGENTS.md`, `CLAUDE.md`, or `GEMINI.md` in each directory from the filesystem
root down to the session's working directory) and gives them to the model as a
"workspace instructions" block. The block rides the transcript as a durable
entry keyed by a digest line:

```
Workspace instructions (current). These supersede earlier workspace
instructions. ...

[workspace-context:c3a8ec5050d6138c]
```

That block is **model input, not a chat message**. It is never rendered in the
transcript as a user bubble, never listed in the fork/tree pickers, never used
to name a session, and never exported as conversation — with one exception for a
compacted session, described under "Where it is hidden" below. See
`internal/app/context_notice.go` (the append) and
`internal/model/context_notice.go` (`IsContextNotice` for the shape and
`IsDaemonContextNotice` for a stored payload — the hide predicate every reader
uses).

## What `/agents.md` shows

Because the block is hidden from the transcript, `/agents.md` is the way
to read what the model actually received:

- **marker** — the `[workspace-context:<hash>]` digest line the instructions on
  disk end with. It changes whenever an instruction file changes.
- **cwd** — the directory the files were discovered from.
- **files** — each file's path and its full content.
- **staleness** — `project_stale` and `user_stale` answer, per layer, whether
  the files on disk differ from what the model currently has (see "When the
  rules load" below). The TUI uses them for its status-line hint; they are
  computed from the files and the session's context, never by polling. A read
  of the session's context that fails (a compaction entry the projection cannot
  decode, say) is answered as an error, never as a staleness verdict: a failed
  read carries no answer about what the model has, and claiming "changed" would
  light the TUI's hint with no file on disk touched
  (`TestWorkspaceContextStaleReadDoesNotClaimChangedWhenTheBranchFails`,
  internal/app/user_context_test.go). The four staleness fields are optional in
  the method's result schema, so a strict client written against the reply
  before they existed still validates
  (`TestWorkspaceContextStalenessResultFieldsAreOptional`,
  internal/pluginapi/api_test.go).

The TUI opens this as a panel; the web chat opens it as a dialog (type
`/agents.md` in the composer). The TUI panel is a full-screen page
(the frame's width and most of its height, scrolling with PgUp/PgDn), because
context files run past a dialog's width. `/agents.md show` prints the same
read into the transcript as plain text — the marker, the discovery directory
and every file's path and full content, followed by the "AGENTS.md changed"
hint when a layer on disk differs from what the model has — for when the
full-screen page is more than needed or the source has to be copied out of
the terminal. All three forms call the daemon's read-only
`session.workspace_context` method, which never appends to the transcript.

When context-file discovery is disabled (`NoContextFiles` in the daemon
configuration), the command says so and shows no files and no marker, exactly
like the notice builder that appends nothing (`internal/app/workspace_context.go`,
`TestWorkspaceContextDisabledAndMissingSession`).

The workspace context covers the project chain only; user-level files from the
global context directories live in the system prompt (`/system-prompt` shows
that) and are not part of this block or its marker.

## When the rules load

The two layers load at different times, and a file change does not reach the
model immediately:

- **Session start.** The first prompt sets both layers: the user-level files
  (`~/.config/yazi-agent/AGENTS.md` and the other global context directories)
  are snapshotted into the system prompt, and the project chain is appended as
  the first workspace-instructions notice.
- **After a compaction.** A compaction replaces the summarized history — the
  notice included — with its summary, so the rules are re-set as part of it.
  The project notice is re-appended (or carried by the kept tail if the
  compaction retained it) before the next request goes out, and the user-level
  snapshot is re-read into the system prompt. This is also the only moment a
  mid-session file change is applied on its own: a changed `AGENTS.md` waits
  for the next compaction, and tool batches never append notices (one
  append-only block per tool batch would grow the window).
- **On demand, with `/agents.md reload`.** The TUI subcommand (and the
  `session.workspace_context_reload` daemon method behind it) re-reads both
  layers once, outside a compaction: it refreshes the frozen user-level
  snapshot and appends the current project notice when its digest differs from
  what the model has. When nothing changed it says so and appends nothing. It
  refuses while the session is running a turn — run it again when the session
  is idle — and it answers an error when the append it tried was refused twice
  (the branch head moved underneath it): a refused append is retried once at
  the fresh leaf, and a reload that landed nothing never says "re-set"
  (`TestWorkspaceContextReloadRetriesARefusedAppendAtTheFreshLeaf` and
  `TestWorkspaceContextReloadReportsARefusedAppend`, internal/app/
  user_context_test.go). The command takes two arguments, `show` and `reload`; any
  other argument opens the panel, the way the command behaved before it
  learned subcommands. The argument menu offers `show` first —
  `/agents.md <tab>` completes it — and `reload` second, so
  `/agents.md r<tab>` narrows to `reload`. The TUI runs them as
  `/agents.md show` and `/agents.md reload`; the web chat's
  `/agents.md` dialog carries the reload as a Reload button, which
  calls the same daemon method through the web bridge
  (`sessionWorkspaceContextReload` in internal/remoteui/
  api_workspace_context.go,
  `TestAPIBridgeSessionWorkspaceContextReloadRelaysTheCall` in
  bridge_workspace_context_test.go).

Because the user-level layer lives in the system prompt, whose opening tokens
the provider caches across requests, the snapshot is frozen per session: a
mid-session edit of a user-level file does not rewrite the cached prefix. It
reaches the model at the next compaction or reload, like the project layer.

While a file on disk differs from what the model has, the TUI shows a status
line hint: "AGENTS.md changed; applies after the next compaction or
/agents.md reload". The files are re-read at most once a minute across
idle turn ends (and immediately after a compaction or a
`/agents.md reload`), not on every repaint and not after every turn
end; between reads the last answer is kept on the status row, so a change made
just after a read is noticed at the next one. The hint clears after a reload
or a compaction re-set the rules. Both staleness answers are the same fields the
read-only `session.workspace_context` method returns (`project_stale`,
`user_stale`).

What proves this: `TestFirstRequestCarriesTheProjectNoticeOnce`,
`TestDispatchCompactionCarriesTheProjectNoticeIntoTheNextRequest`,
`TestCheckpointCompactionCarriesTheProjectNoticeIntoTheNextRequest` and
`TestNoticeInsideACompactionsRetainedTailIsNotReAppended`
(internal/app/context_notice_compaction_test.go),
`TestContextNoticeAppendsOnlyAtSessionStart` and
`TestContextNoticeReappearsAfterCompaction` (internal/app/context_notice_test.go),
`TestContextBoundaryAfterToolsNeverAppendsANotice` (internal/app/
context_boundary_test.go), `TestUserContextIsFrozenPerSession` and
`TestWorkspaceContextReloadReSetsBothLayers` and
`TestWorkspaceContextStalenessFields` (internal/app/user_context_test.go),
`TestWorkspaceContextReloadCommandCallsTheMethod`,
`TestAgentsMDShowPrintsTheEffectiveSource`, `TestAgentsMDArgumentsComplete`,
`TestWorkspaceContextUnknownArgumentOpensThePanel` and
`TestWorkspaceStaleHintLifecycle` (internal/tui2/app/
commands_workspace_test.go), `TestTurnEndIssuesOneRoundTrip` and
`TestTurnEndKeepsTheStalenessHintWithoutARoundTrip` (internal/tui2/app/
turnend_rpc_test.go).

## Where it is hidden, and what proves it

| Surface | Proof |
|---|---|
| TUI restore/resume, load-older pages | `TestDecodeEntriesHidesWorkspaceContextNotice` (internal/tui2/host/restore_notice_test.go) |
| TUI live transcript | `TestTreePanelsKeepAUserLookalikeAndHideTheRealNotice` (internal/tui2/app/context_notice_tree_test.go) and the message_start projection skip (internal/tui2/host/daemon.go) |
| Web transcript and live patches | web/tests/protocol.test.ts (notice payload does not normalize to a `user` entry) |
| Web history/fork/tree rows | web/tests/historyrows.test.ts |
| Fork/tree pickers (daemon rows) | `TestHistoryLabelSkipsTheWorkspaceContextNotice` (internal/app/session_history_test.go) |
| /tree rewind candidates (tree projection) | `TestTreeEntriesHideTheWorkspaceContextNotice`, `TestTreeEntriesHideAMarkedNotice`, `TestTreeEntriesKeepQuotingEntries`, `TestTreeEntriesKeepAUserMessageThatStartsWithTheNoticePrefix`, `TestTreeEntriesKeepAMetadataCarryingLookalike` (internal/store/treeops_notice_test.go) |
| Derived session names / roster previews | `TestBranchPreviewNameSkipsTheWorkspaceContextNotice`, past `TestBranchPreviewKeepsAUserLookalikeVisible` (internal/store/branch_preview_notice_test.go) |
| Exports (MD/JSONL/HTML/JSON) | `TestExportDropsWorkspaceContextNotices` (internal/export/export_notice_test.go) |
| Exports of a compacted session | `TestExportKeepsNoticeACompactionNames`, `TestExportKeepsEveryNoticeWhenACompactionIsUnreadable` and `TestExportStillDropsAnUnreferencedNoticeBesideAReadableCompaction` (internal/export/export_compaction_notice_test.go); the export -> import -> load round trip in `TestExportedCompactedSessionImportsAndLoads` and the id-remap case in `TestReimportRemapsTheIdsACompactionPayloadNames` (internal/importer) |

One exception: a notice a compaction names is kept in the export. A compaction
payload records the entry its summary ends at (`compacted_through`) and any
messages it retains verbatim, and that boundary is usually the notice that
precedes the first retained user turn. Dropping it would leave the compaction
pointing at an entry the file does not contain: the import would succeed and
loading the session would then fail. So the export keeps exactly the notices a
compaction names, and drops the rest. If the export meets a compaction it cannot
read at all — written by a newer version, or corrupt — it keeps *every* notice,
because it cannot know which ids that payload names.

Importing has the mirror rule. When the session id already exists in the target
store, the importer gives every entry a new id, and it rewrites the ids inside a
compaction payload (`compacted_through`, `retained_entry_ids`) to match. Without
that, importing the same file twice produced a copy that could not be opened:
its compaction still named the first copy's entries. An id the file never
contained is left as it is, so a genuinely broken compaction still reports
itself instead of being quietly rewritten.

## Why a message you can see stays visible

Two rules decide whether a message is the daemon's notice, and both are worth
knowing when a message of yours looks like one.

**The digest decides; the metadata field only vetoes.** Besides the prefix and
the marker line, a notice written today carries a small metadata field,
`yazi_context_notice` (value `workspace_context`). That field is a hint the
daemon writes about who authored the entry: a value other than
`workspace_context` marks the entry as *not* a notice, but its presence never
hides anything on its own. What hides a message is the digest line: the
`[workspace-context:<hash>]` at the end of the body has to be the hash of the
text the body carries. A message you type that quotes a notice — the same
opening line, a marker-shaped string, a body that is not that marker's hash —
fails the check and stays in your transcript, in `/tree`, and in exports. The
same rule is what keeps the daemon's own notice hidden: it hashes the *whole*
instruction text and reads the *last* marker line, so an `AGENTS.md` that itself
quotes `[workspace-context:deadbeefdeadbeef]` still verifies, and the notice it
belongs to still never appears as a bubble. The session name derived from a
session's first message follows the same digest rule for a notice written before
the metadata field existed (`internal/store/preview.go`,
`TestBranchPreviewKeepsAUserLookalikeVisible`).

**Importing a session file never carries that field.** The field is the daemon's
claim about authorship, and a file you import was not written by the daemon, so
`/import <file>` (and `session.import`, and `yazi --resume <file>`) removes
`metadata.yazi_context_notice` from every imported message. Everything else in
the payload is stored byte for byte, and the entry itself is kept. An imported
conversation therefore cannot hide one of its messages from you: after the import
the digest is the only thing that can classify a message as a notice.

What proves it: `TestIsDaemonContextNoticeDigestDecidesNotTheMetadata` and
`TestIsDaemonContextNoticeVerifiesTheTrailingMarker` (internal/model/
context_notice_test.go), `TestImportStripsTheContextNoticeMarker` and
`TestStripContextNoticeMarkerLeavesOtherPayloadsAlone`
(internal/importer/importer_test.go),
`TestTreeEntriesKeepAUserMessageThatStartsWithTheNoticePrefix`,
`TestTreeEntriesKeepAMetadataCarryingLookalike` and
`TestTreeEntriesHideAMarkedNotice` (internal/store/treeops_notice_test.go).

The notice is still model input: providers receive the instructions text, and
ACP agents receive it once as a labelled block
(`internal/acpbackend/context.go`). Hiding it from the user does not change what
the model follows.

## The roster is cheap; one agent's detail is a separate call

`agents.view.list` returns one row per session, and reads nothing from message
payloads: a row carries the session's state, counts, cost and the preview the
store keeps, never its first prompt, its tool calls or its output rate. Those
need the transcript, and on a store with thousands of sessions and gigabytes of
tool output, reading them for every row made the roster take tens of seconds,
which broke the agents list in the terminal and the sidebar's parent links in
the web UI. The roster's cost is the one it had before they were added.

A row has `pending_question: true` while the session has a question waiting for the user
(`extension.ui.pending` lists it), so a client learns of it without following the session.

The web's subagent panel asks for one agent at a time with `agents.view.detail`:

```json
{"session_id": "<parent conversation>", "agent_id": "<subagent>"}
```

and gets

```json
{"task": "fix the parser",
 "recent_tools": [{"name": "read", "summary": "parser.go", "status": "success"}],
 "output_tps": 200}
```

- `task`: the agent's first prompt, trimmed to 280 characters. It is the first
  user message that is not a workspace notice, so it is `""` until a prompt has
  been sent.
- `recent_tools`: up to three of the newest tool calls on the agent's active
  branch, newest first, `[]` when there are none. The summary is the file path the
  call names (`path` or `file_path`), at most 120 characters, and is empty for a
  tool that names none or whose path looks like a credential. Commands, queries
  and bodies are never sent. Status is `pending` until the call has a result,
  then `success` or `error`.
- `output_tps`: the output tokens per second of the newest call that has a rate, `0`
  when there is none. `session.connection.stats` carries the same `output_tps`, and
  the average of the branch in its `usage`.

The call checks the edge the way `session.subagent.abort` does: `agent_id` must be
a subagent (at any depth) of `session_id`, and anything else, including the
session itself, a fork or an unrelated session, is a `bad_request`. It is
client-only, so a plugin cannot call it. The web bridge sends it through the
parent, so the browser stays on the conversation it is reading.

The read is bounded for one agent, whatever its transcript holds. It climbs at
most 64 entries from the active leaf (a call older than that is not listed) and
reads no payload while climbing. It parses only the assistant messages that can
hold the newest three calls, and from a tool result only its call id and error
flag. A message over 1 MiB, or past 8 MiB parsed in total, is skipped: a result
that is too large to read counts as `success` rather than `pending`, and a
too-large assistant message shows no calls.

Proof: `internal/store/session_detail_test.go`, `internal/app/agents_view_detail_test.go`
(`TestAgentsViewListReadsNoMessagePayloads` fails if the roster reads payloads
again), and `TestAgentsViewDetailKeepsTheParentAttached` in
`internal/remoteui/subagent_test.go`.
