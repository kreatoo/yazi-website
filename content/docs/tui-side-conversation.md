# The side conversation (`/btw`)

`/btw <question>` asks the running model a one-off question on top of the
session's active branch. The answer never enters the main conversation; it
lives in a **side conversation** that takes over the transcript area until you
return. A bare `/btw` opens the side view without asking anything.

## What the side view shows

The side view paints like the main conversation: your question as a chat
bubble, the answer as ordinary Markdown prose below it, and one quiet status
row of its own. The hint line reads, for example:

```
side conversation · thread 2/3 · nanogpt follow-ups · ←→ threads · Esc to return
```

The line belongs to the open side view. If you leave while an answer is still on
its way, the answer is kept in its thread and the line does not come back.
Switching to another session closes the side view.

- `Esc` returns to the main conversation, and so does `←` once you are on
  the first thread. The main conversation keeps its own
  scroll position and the side view keeps its, so a reader who comes back
  finds the place they left.
- The side view scrolls like the main one: `PgUp`/`PgDn`, `Home`/`End` in
  fullscreen, the mouse wheel and a dragged edge everywhere else. (`PgUp` used
  to update the offset without moving the frame; the scroll machinery now
  reads whichever transcript is on screen.)
- `Ctrl+O` cycles the transcript detail mode here exactly as in the main view.
- Sending text while the side view is open asks another question; the
  conversation keeps its place at the tail.

## Side threads

The daemon keeps every `/btw` exchange as a **side thread** of the session
(`side.threads.list`). While the side view is open:

- The view opens on the session's most recent thread. `→` walks older,
  `←` walks back toward the first — but only while the composer is empty and
  no menu is open; the moment you type, the arrows are the caret's again.
  `←` on the first thread is the way out of the side view: the reader walked
  in from the main conversation, so walking left walks back out — no Escape
  needed. `→` on the last thread stays on it. Each thread shows
  all of its exchanges — question and answer pairs — in order; a turn that is
  still running shows its answer so far and a `still answering` marker.
- Typing a new `/btw` question **continues the thread on screen**: the
  question is asked in that thread (`side.threads.ask` with the thread's id),
  so the model sees the earlier exchanges of the thread it is answering in.
  With no thread selected, the question starts a new one.
- `/btw` with no question opens the side view on the session's most recent
  thread.
- A second question is refused while the previous one is still answering —
  the daemon answers a thread's turns in order, and the hint line says so
  instead of stacking a refusal.

## Recalling messages into the composer

`Up` on an empty composer drops the previously sent message into the draft,
cycling back through earlier messages; `Down` walks forward again and past the
newest back to an empty draft. The recall list is what this session sent —
prompts and `/btw` questions alike — so a keyboard user can revisit and edit a
question. (In a multi-line draft `Up`/`Down` move the caret, as they always
did.) The side view's thread switching therefore uses the horizontal arrows —
and only when the composer is empty and no menu is open, so `←`/`→` keep
their caret meaning the moment you type.

## Where the code lives

The side view is `internal/tui2/app/side.go` with the open/close and scroll
swap in `root.go` (`SideQuestion`, `CloseSide`, `enterSideView`,
`leaveSideView`), the thread keys in `root_key.go`, and the side-aware scroll
helpers in `scroll_follow.go`. The daemon side is
`internal/app/side_threads.go`. The view and the scroll are pinned by
`TestSideViewScrollsLikeTheMainTranscript` and
`TestSideViewRemembersTheReaderPlace`
(`internal/tui2/app/side_scroll_test.go` and `side_threads_test.go`), the
thread switch and the continuation by `TestSideThreadsSwitchWithLeftRight` and
`TestSideAskContinuesTheSelectedThread`, and the recall by
`TestComposerArrowKeysRecallSentMessages` and
`TestSideQuestionEntersComposerRecall`.

See also: [side threads in the daemon](side-threads.md) — the stored `/btw` threads this view reads and the methods that write them.
