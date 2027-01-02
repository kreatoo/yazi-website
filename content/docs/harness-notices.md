# Harness notices

When the harness moves a session forward on its own, it does not type into the
composer. A subagent that finished, a background process that exited, a goal
that continues, a message another agent sent, a heartbeat that fired: these
are prompts the harness queues so the model keeps working, but none of them is
something you wrote. They are stored as *harness notices* and render
differently from your own messages in every client.

The daemon creates notices through two calls in internal/session/session.go:
`SubmitNotice` for harness text (wakes, goal continuations, sandbox and spec
notices) and `SubmitNoticeMessage` for a prompt relayed on someone else's
behalf — an agent message (`agent.send`), a heartbeat beat and any other
scheduled job. A heartbeat
still runs the whole prompt path (input hook, credential and permission
checks); only its stored entry is a notice, and the notice's headline names
the beat and its schedule (`every 5m`, or `at <time>` for a one-shot), so
there is no separate "♥ Heartbeat prompt" marker any more.

## What you see

A notice renders as one compact, dimmed row that names its source, for
example:

    ⚙ harness · subagent completed: w-paste-n finished
    ⚙ harness · agent message from img-daemon: tests pass on the branch
    ⚙ harness · heartbeat: nightly check · every 30m

The headline is the notice's tag plus its own first line. In the terminal
transcript, how much body you see under the headline follows the detail mode
you cycle with the expand key (app.tools.expand, Ctrl+O by default):

- Collapsed: the headline alone.
- Details: the headline, plus a "… N more lines" row when the body says more
  than the headline covers. Clicking the notice expands that one notice to the
  full text the model received, exactly as it was submitted — blank lines and
  indentation included; clicking again folds it back. A notice whose body the
  headline already says in full shows no fold row and is not clickable.
- Expanded: the full body of every notice, without the fold row.

Switching modes re-lays out the notices already on screen, not only new ones.
Nothing is lost in any mode — the full prompt is always one click away in
Details mode, and the model always receives the text unchanged.

Your own messages keep their usual chat bubble. A harness notice is never
painted as one, so you can always tell what you typed from what the harness
queued on your behalf. Notices also stay out of the surfaces that list your
words: they never name a session, and they never appear in the fork and rewind
pickers or the composer's prompt recall.

## While a notice waits in the queue

A notice queued while a turn is running waits in the session's queue like a
message you send mid-turn, and the queue panel shows it the same way the
transcript will: one dimmed row with the cog, `⚙ harness · <label>`, never as
text you typed. For example, a heartbeat beat queued behind a long turn reads

    1  ⚙ harness · heartbeat: nightly check · every 30m

The daemon sends the notice's origin and label with each queued row
(`origin` and `label` on the queue item; both are absent on a row you typed),
so the panel never guesses from the text. You can still edit or remove the
row; an edited notice becomes your own message, as described below. The
web chat's edit box is multi-line and keeps the text exactly as queued: line
breaks and indents survive, Enter saves, a shifted Enter adds a line (on a
phone Enter adds a line and **Save** saves), and saving without a change sends
nothing (`queueEditKey` and `queueEditOutcome` in `web/src/lib/queueview.ts`).

The label is the one the stored notice gets when the row is delivered, so the
queue and the transcript name a notice the same way. The daemon attaches it
everywhere a queue row leaves it: the `queue_changed` event, the session
snapshot, a queue edit's answer, and the snapshot of a session whose runtime
has not started yet, which rebuilds the rows from the saved queue
(`queued.item` and `QueueItemFromStored` in `internal/session/queue.go`;
pinned by `TestQueuedNoticeRowsCarryOriginAndLabel` and
`TestQueueItemFromStoredLabelsNoticeRows` in `internal/session`, and
`TestColdSnapshotQueueCarriesNoticeOrigin` in `internal/app`). The terminal
receives the same two fields on its queue rows (`QueueItem` in
`internal/tui2/host/client.go`, `TestDaemonQueueCarriesNoticeOrigin`).

In the terminal this is the dimmed queue block above the prompt: a notice row
reads `⚙ harness · <label>` where a row you typed reads `Follow-up: <text>`,
and a row without a label shows the first line of the notice. A queue edit's
answer keeps the two fields, so changing one row never turns the notices into
your own rows. Browsing to a notice with `Alt+Up` loads its text into the
editor as before (`queuedNoticeLabel` and `queueLines` in
`internal/tui2/app/queue.go`; pinned by `TestQueuedHarnessNoticeReadsAsHarness`
and `TestQueueMutateReplyKeepsNoticeOrigin`).

In the web chat this is the queue panel above the composer
(`web/src/ui/composer/QueuePanel.svelte`, `queueRowView` in
`web/src/lib/queueview.ts`; pinned by `web/tests/queue_harness.test.ts`). A row
with an origin the page does not know yet is still painted as harness work,
and a row without a label shows the notice's bracketed tag or first line.

## Where they live

A notice is stored with the turn it starts as a `custom_message` entry
(`customType` `system_notice`), tagged with its origin and its compact label,
so the terminal and the web chat can paint it without guessing from the text.
The origins are:

| origin           | what queued it                                   | label                                   |
|------------------|--------------------------------------------------|-----------------------------------------|
| `automatic_wake` | a subagent or background process completion, or a [lost process](subagents.md#when-a-background-process-is-lost) | `subagent completed: w-paste-n finished` |
| `agent_message`  | a message from another agent (`agent.send`)      | `agent message from <sender>: <line>`   |
| `heartbeat`      | a heartbeat beat                                 | `heartbeat: <label> · every 30m`        |
| `scheduled`      | another scheduled job (`jobs.add`)               | `scheduled: <line> · every 1h`          |
| `harness`        | everything else the harness queues               | the bracketed tag plus its first line   |

One notice is not queued and starts no turn: `notes: …` (origin `harness`) tells the
model which of its notes changed, and the daemon writes it just before a request that is made
anyway. See [How the agent learns about a
change](refinement.md#how-the-agent-learns-about-a-change).

The same goes for `answer cut off at …`: the turn that was cut off goes on with it. See
[How long an answer can be](answer-length.md#when-an-answer-is-cut-off). A chat that does
not wait for a background process reads the notice that it was lost in the same way.

Agent messages queued back to back still combine into one turn, as before;
the combined notice names every sender (`agent messages from a, b: …`, at
most three names and a `+N`). A notice combines only with a notice of the
same origin, never with a message you typed. An agent message keeps its
delivery metadata (the `yazi_agent_message_id` and `yazi_agent_message`
details) in the notice payload's `metadata` field.

The model receives exactly what it did when these prompts were user
messages: a user turn with the same text and the same message metadata. Only
the stored entry and how the clients paint it changed. A notice queued before
a daemon restart keeps its origin and label after it. A queued notice you edit
or replace before it is delivered becomes your own message: it is stored as a
user message, without the agent's headline or delivery details.

Clients paint every daemon-stored notice as harness output, whatever its
origin — an origin a newer daemon adds still paints as a harness row, never as
a chat bubble.

The label quotes the notice's own first line, with every agent- or
user-chosen name — a subagent's name, an agent message's sender, a heartbeat's
label — capped and stripped of control and bidi-override characters, so a
hostile name cannot spend the headline's budget or fake harness wording.
Sessions recorded by older builds have no such tag; those clients recognise
the known wake openings — `[subagent completed]`,
`[background process completed]`, `[background processes completed]` and the
combined form — and paint them the same way.

## Who wrote a user-channel row

Current builds store what the harness queues as notices, but some model
input is still a user message: a heartbeat whose prompt a hook gave content
parts (a notice carries text only), and the wakes, relayed agent messages
(`[agent message from …]`) and beats that builds before notices stored in the
user channel. The daemon decides once who wrote each user-channel row, and
both clients read that answer:

- `tree.projection` gives every user-channel row an `origin`: `user` (you
  typed it), `agent` (a relayed agent message) or `harness` (a wake, notice or
  beat). A stored notice (`custom_message` of type `system_notice`, whatever
  its own notice origin) is `harness`. Other rows have no `origin`, and a
  client that gets a user message without one (an older daemon) treats it as
  yours.
- `session.history` lists only the `user` rows, so the `/fork` pickers and the
  web's Fork… and History tree… never offer a relay or a notice. The clients
  show the rows they get and do not filter them again.

The daemon reads a stored user message in this order:

1. A relay id in the metadata (`yazi_agent_message_id`) means `agent`.
2. An explicit `yazi_origin` metadata value is taken as stored. The daemon
   stamps `user` on every prompt a client sends through `session.prompt`, and
   `harness` on a heartbeat or scheduled prompt that has to stay a user
   message; a plugin's prompt is not stamped, and a prompt stored as a notice
   needs no stamp.
3. A row with neither — one an older build stored — is judged by its first
   line: a known harness tag (`store.HarnessNoticePrefixes`, the same list that
   keeps a notice from naming a session) means `harness`, or `agent` for the
   relay tags; anything else is `user`.

So a message you type today that opens with `[system notice]` stays yours
everywhere. The queue honours the same stamp: a typed prompt that opens with a
wake tag such as `[subagent completed]` is stored as your message — never
turned into a system notice, merged with a real wake or another typed prompt,
or coalesced by restart recovery — and editing or replacing a queued prompt
you typed keeps its stamp. Editing or replacing a queued *notice* drops the
notice's metadata instead (see above): the result is a plain user message.
The tests are `TestTypedWakeTagStaysAUserMessage`,
`TestTypedWakeTagIsNeverMergedWithAWake`, `TestQueueEditKeepsTheTypedOrigin`
and `TestRecoveryDoesNotCoalesceTypedWakeTags` in internal/session. The same
text in a session recorded before the stamp existed cannot be told apart from
a real notice and is treated as one.

The code is `store.UserMessageOrigin` (`internal/store/user_channel_origin.go`),
`TreeEntries` (`internal/store/treeops.go`), `historyRows`
(`internal/app/session_history.go`) and `promptOrigin`
(`internal/app/user_channel_origin.go`). The tests are
`TestTreeEntriesMarkTheOriginOfUserChannelRows` (internal/store),
`TestSessionHistoryListsOnlyTheUsersOwnMessages`,
`TestTreeProjectionMarksTheOriginOfUserChannelRows` and
`TestSessionPromptStampsTheOrigin` (internal/app), and
`TestUserChannelRowsFromTheDaemonStayOutOfTreeUserAndFork` (internal/tui2/app).

## Keeping a detail mode per client

Each client owns its transcript detail mode by default
(**chat_detail_per_client**, a boolean UI preference whose default is
`true`): a terminal at `all` stays `all` across launches, while the phone in
your hand keeps its own `overview`, and neither client's change reaches the
other. The web page keeps its mode in `localStorage`; the terminal keeps
its mode as its own **`tui_chat_detail`** UI preference (`overview`,
`details` or `all`, `details` by default), which every terminal mode change
— `Ctrl+O` and the `/settings` Chat detail row — writes and which the launch
applies in place of the shared value. Neither client reads or writes the
shared `chat_detail` value while the switch is on, so a browser collapsing
its transcript can no longer collapse a terminal, and a terminal cycling its
mode can no longer collapse a browser.

To go back to one shared mode for every client, turn the switch off — a row
in the terminal's settings panel (`/settings`), or one write from any client
(the web chat has no row for it yet; it picks the preference up from the same
settings read):

```
settings.set {"values": {"chat_detail_per_client": false}}   # web chat
ui.preferences {"name": "chat_detail_per_client", "value": false}   # terminal API
```

With it `false`, the shared switch behaves exactly as it always has: the
terminal launch applies the stored `chat_detail` value, the Chat detail row
writes it, and the web chat adopts it on load and writes its changes through
`settings.set`. The preference is read and written through the ordinary
settings path — `settings.get` and `settings.set` from the web chat,
`ui.preferences` from the terminal — and is validated as a boolean, like
`tui_chat_detail`'s three-value enum beside it. A client that cannot read the
switch (a failed read, an answer without the key) stays per-client: the
default is the default, not something a botched read can quietly undo.
A terminal starts per-client before its preferences arrive, so a `Ctrl+O` in
the first moments after launch is already this terminal's own
(`TestRootStartsPerClient`); the web page does the same while its settings read
is in flight.

Upgrading from a version without the switch: the old shared `chat_detail` value
is **not** carried into the per-client modes. Each terminal starts at
`details` and each browser at whatever its own `localStorage` already held,
then keeps whatever you set from there. That is deliberate — the shared value
was usually the last browser's collapse, which is what made terminals open
collapsed — but it means a terminal user who had chosen `overview` or `all`
sets it once more with `Ctrl+O`.

## Limits

- Outside the per-client switch above, the transcript's detail mode is the
  only global switch, and it governs notices together with everything else on
  the transcript; there is no notice-specific setting. Outside Collapsed and
  Expanded mode, expanding one notice is per-notice, not global.
- A message you type that opens with one of the wake prefixes is still your
  message and keeps its chat bubble, in every client and across restores: the
  trusted harness style is reserved for rows the daemon stored as notices
  (a `custom_message` payload), and nothing else is restyled. A wake an older
  build persisted in the user channel restores as a user entry in the
  transcript; the tree's [user] filter and the fork pickers still leave it
  out (see "Who wrote a user-channel row").
- Agent messages, heartbeat beats and scheduled jobs queued by an older build
  are stored as user messages and keep restoring as such (with the same
  exception for the tree and fork pickers); only prompts queued by a build
  with notices are notices.
- A subagent's task — the prompt its parent passed to `agent.spawn` — is the
  child session's own first user message, not a notice: it is what the child
  is for, and the child's fork, rewind and tree pickers anchor on it. Prompts
  that arrive through `session.prompt` from a client (the terminal, the web
  chat, the CLI, an ACP client, a plugin) are user messages too: the daemon
  cannot tell those apart from typing.

The behaviour is pinned by `TestHarnessNotice*` in
`internal/tui2/app/transcript` and `notice.test.ts` in `web/tests`; the
storage half is `harnessNoticeLabel`/`harnessNoticeOrigin` in
`internal/session/queue.go` and `noticeLabel`/`noticeOrigin` in
`internal/session/notice.go`, exercised by
`TestAutomaticWakeNoticeCarriesOriginAndLabel` and the tests in
`internal/session/relayed_notice_test.go`.
