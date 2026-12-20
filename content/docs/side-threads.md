# Side threads (/btw)

`/btw <question>` asks a side question: a question about the conversation that
never joins it. The question and its answer live in the daemon's **side-thread
store**, not in the conversation's context, so the model never sees a side
exchange as part of the next turn and the answer survives every client that
asked it.

```
/btw why did the build fail before the retry fix?
```

## What you see

The exchange is a user question and an assistant answer, like any other chat:

- The **question** is yours, word for word.
- The **answer** is the model's reply. It gets the session's system prompt and
  the conversation so far as its context (plus the earlier turns of the same
  side thread) but no tools, so a side question cannot run commands or edit
  files. The system prompt is what teaches the model the reply conventions, so
  a side answer that offers choices draws them as buttons the way a main turn
  does (`sideAnswer` in `internal/app/side_threads.go`,
  `TestSideThreadAnswerCarriesTheSessionSystemPrompt`). Before it was sent, a
  model such as SubQ Savant answered with a plain list instead.

In the terminal the exchange opens on its own side view; Escape returns to
the main conversation (a bare `/btw` opens the view; an empty `/btw` while it
is open only prints its usage). In the web chat the threads live in the
right-hand column: a question starts a thread, a follow-up typed in the thread panel's box
continues it, and a failed turn can be retried from the thread's row. A
`/btw` typed in the page composer starts a new thread there. `/back` is the
way back in both clients: in the terminal it returns from the side view, and
in the web chat it closes the right-hand column's side panel and tells you
so. With no side conversation open, `/back` refuses honestly instead of
doing nothing (`web/src/lib/slash.svelte.ts`, `internal/tui2/app/commands.go`,
pinned by the `/back` tests in `web/tests/slash.test.ts`).

The thread panel's box takes keys like the page composer: Enter asks, Shift+Enter
starts a new line (on a phone Enter is the new line and the send button asks).
A button the model drew inside a side answer acts on that side thread, not
on the main conversation: a "send this" button asks it in the thread, and a
"fill in" button puts its text in the thread panel's box. If the thread is still
answering, a "send this" button's text waits in the box instead. The terminal
side view already behaves this way, because it shares the main composer.
`web/tests/sidethreads_composer.test.ts` pins both.

## Where the exchange lives

Every side exchange — synchronous `/btw` and the `side.threads.ask` path alike
— is stored by the daemon under one side thread, titled by the question. The
daemon owns the answer, so it survives the page or terminal that asked.

A client that asks through the synchronous `session.side_question` method
also gets **one bookkeeping row** on the main branch for the completed
exchange, written so clients can classify it as ordinary chat rather than a
harness notice: a `ui` entry whose payload carries `kind: "side_question"`,
`origin: "chat"`, and a `side_question` object with the `thread_id`,
`turn_id`, `question` and `answer`. The web chat renders that row as the
question in a user bubble with the answer under it; the terminal shows side
exchanges in its side view instead, so the row has no terminal projection. The
row is not model input, so it costs no context window. The
`side.threads.ask` path — what both current clients use — writes no
bookkeeping row; it stores the exchange on the thread alone.

A failed question stores a **failed turn** on its thread (with the provider's
error) instead of a bookkeeping row, so the exchange is retryable with
`side.threads.retry` and the main branch stays clean.

## Wire contract

| Method | Carries |
| --- | --- |
| `session.side_question` | `session_id`, `question`, optional `thread_id`; returns `question`, `answer`, `thread_id`, `turn_id`. A named thread continues; the thread's stored turns are the answer's context and a client's `previous` replay is ignored for it. |
| `side.threads.list` | Every thread of the session with its turns (`question`, `answer`, `error`, `status`, `created_at`). |
| `side.threads.ask` | `session_id`, `question`, optional `thread_id`; returns `thread_id`, `turn_id`. The answer streams as `side_text` pushes and settles as `side_settled`. |
| `side.threads.retry` | `session_id`, `turn_id`; re-answers a failed turn. |

The plugin API documents `session.side_question` and the side-thread methods
(`docs/plugin-api.md`, `docs/plugin-api.json`).

Proof: `TestSideQuestionPublishesTheExchangeToTheSideThreads`,
`TestSideQuestionContinuesTheNamedThread` and
`TestSideQuestionFailureLeavesARetryableTurn` in
`internal/app/side_question_publication_test.go`.

See also: [the side conversation view in the terminal UI](tui-side-conversation.md) — how `/btw` paints the stored threads beside the transcript.
