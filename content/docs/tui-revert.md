# Reverting a turn (`/revert`)

`/revert` retracts the conversation's last turn: the active leaf moves back
below the tail user message (`session.branch`, the same call the `/tree`
rewind uses), and the prompt that turn carried returns to the composer draft,
replacing what is typed there. Nothing is deleted - the retracted turn
stays in the session's tree, and `/tree` can still reach it; `/revert` only
moves where the conversation continues.

The web chat's composer has the same command with the same semantics
(`revertLastTurn` in `web/src/lib/turn.ts`); the terminal retracts through the
same path the tree's Enter uses (`rewindBranch` in
`internal/tui2/app/commands_panels.go`), so the two surfaces cannot drift.

## The three refusals

`/revert` refuses exactly what the web page's refuses, with the same sentences:

- **No conversation is open** - there is no session attached, so there is
  nothing to retract.
- **A running turn** - `revert: wait for the running turn to settle first`.
  The daemon refuses a branch move while a turn is running anyway
  ("cannot navigate the tree while a turn is running"); the command checks
  first so the message you read is the reason, not a transport error.
- **No turn to revert** - the active branch carries no user message (a fresh
  session, or a branch that never got a prompt).

## What counts as the last turn

The tail user message of the active branch - the last prompt on the path the
active leaf sits on, not the last user-role row the projection happens to
hold. A workspace-context notice the daemon appended (the workspace
instructions row) is not a turn: the search skips it, exactly as the web does
by never mapping the notice into its transcript
(`internal/model/context_notice.go`, `web/src/lib/protocol.ts`).

### A prompt the agent never answered

`/revert` also retracts a prompt that got no answer: the turn failed, was
stopped, or the provider returned an error. That is the most common reason to
revert at all - take the prompt back, fix it, and send it again - so it is
allowed on purpose, in the terminal and in the web alike.

The tree is different: `/tree`'s Enter refuses to rewind onto an unanswered
tail (`treeUnansweredUser` in `internal/tui2/app/commands_panels.go`), because
someone browsing the tree who presses Enter there and sends again gets an
identical unanswered copy next to the old one in the tree's `[user]` list. With
`/revert` that copy is the point: the resent prompt (usually edited) starts a
new branch below the previous answer, the conversation shows it once, and the
unanswered original stays reachable in `/tree` as a side branch.

Pinned by `TestRevertRetractsAnUnansweredTail`
(`internal/tui2/app/commands_revert_test.go`) and the web's
"revertLastTurn retracts a prompt the agent never answered"
(`web/tests/history.test.ts`).

## Where the retracted text goes

The branch result carries the entry's editor payload, and the composer is
refilled with it (`sessionDraftMsg` handled in
`internal/tui2/app/root.go`) - the same refill a `/tree` rewind does, not a
new path. The retracted prompt REPLACES the composer draft on both surfaces -
the same rule the web seat follows - so nothing is lost and nothing is
duplicated: what you retract is what you can edit and send again. When the
checkpoint is already the active leaf nothing moves, and then a draft you
typed is kept; only an empty composer, or one still holding the untouched
text of an earlier rewind, takes the payload again. The web replaces its
draft the same way (`draftInbox.prefill` in `web/src/lib/turn.ts`), so the two
seats behave alike.

Pinned by `TestRevertRefusesLikeTheWeb`, `TestRevertRewindsTheTailTurn`,
`TestRevertSkipsContextNotices` and `TestTreeEnterAndRevertShareTheRewind`
(`internal/tui2/app/commands_revert_test.go`), and by
`TestEveryTUICommandIsDispatched` (`internal/tui2/app/surfaces_parity_test.go`).
