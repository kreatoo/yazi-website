# Goals

A goal is a task that yazi keeps working on by itself. When a turn ends and the goal is not done,
yazi queues the next step. Each chat has at most one goal, and a goal belongs to that chat only.

```
/goal make every test in this folder pass
/goal                      show the goal and its state
/goal edit <new text>      change the text
/goal pause
/goal resume
/goal clear
```

Setting a goal starts working on it at once. Setting a new one replaces the old one, with its
counts.

## States

| State | What it means |
|---|---|
| active | yazi continues it after each turn, and waits while its subagents or background commands run |
| paused | nothing is started until you resume it |
| completed | the agent said it is done |
| budget limited | the token, time or step budget is used up |
| failed | it failed too often, or several turns in a row did no work |
| cancelled | autonomous mode was turned off |

A completed goal goes away with your next message in that chat, from any client. A notice, a
heartbeat or another agent's message does not remove it, and neither does a message that is
refused. A failed, paused or budget limited goal stays until you clear or replace it.

A goal whose token budget is used up does not resume; yazi says so. Set the goal again to start
over.

## Editing

`/goal edit` changes the text and nothing else: the state, the budgets, what was used so far and
the start time stay.

- A step that waits in the queue gets the new text. There are never two.
- A running turn is not stopped. The next step carries the new text.
- A paused goal stays paused and starts nothing.
- If the goal was cleared meanwhile, the edit fails; it does not bring the goal back.
- In a chat without a goal, `/goal edit ...` sets a new goal with the whole text, "edit" included.

## Why it stopped

A stopped goal keeps a reason. Web and terminal say it with these sentences, word for word.

| LastReason | Sentence |
|---|---|
| token_budget_exhausted | Token budget used up: {used} of {budget}. |
| time_budget_exhausted | Time budget used up: {used} of {budget}. |
| continuation_budget_exhausted | Step budget used up: {used} of {budget}. |
| retries_exhausted | Stopped after several failed tries. |
| terminal_failure | Stopped by an error. |
| empty_continuation_valve | Stopped: several steps in a row did no work. |
| scheduler_failure | The next step could not be started. |

An unknown reason of a failed goal reads "Stopped by an error.". Every other reason
(`goal_active`, `pending_work`, `retryable_failure`, `aborted`, `completed`, `goal_inactive`) has
no sentence.

Tokens and steps have a comma every three digits, whatever the locale ("200,000 of 200,000").
Time is in whole minutes, rounded down: "45 s" under a minute, then "12 min", "1 h", "1 h 5 min".

For a `failed` or `budget_limited` goal with a `LastError`, the error follows the sentence after
one space: as it came, on one line, cut at 200 characters with "…". The reason word itself is never
shown.

## In the web

A chat with a goal shows it in a bar above the message box. A chat without one has no bar, and
every open page shows the same goal.

- The bar names the state (Goal, Goal paused, Goal out of budget, Goal failed, Goal done, or
  Goal off when autonomous mode was turned off) and the start of the text. Press the text to read
  all of it and why the goal stopped. Press it again, or Escape, to close it.
- The buttons pause or resume, edit, and delete. A goal whose budget is used up has no resume
  button; set the goal again with `/goal`.
- Edit changes the text in the bar. Enter saves and Shift+Enter makes a new line. On a phone Enter
  makes the new line and Save saves. Escape cancels. If the goal is deleted while you edit, your
  text moves to the message box.
- Delete asks first, in the bar.
- A finished goal reads "Goal done" until you send your next message.
- On a phone the bar steps aside while a permission or question card waits for your answer.

The code is in `web/src/ui/composer/GoalBar.svelte` and `web/src/lib/goal.svelte.ts`; the tests
are `web/tests/goalbar_browser.test.ts` and `web/tests/goal.test.ts`.

## In the terminal

A chat with a goal shows one row right above the message box: the state, the text cut to the
width, and the key that reaches the row.

```
 ◎ Goal · Make the checkout tests pass on CI: round invoice totals…       Alt+g
```

The states read Goal, Goal paused, Goal out of budget, Goal failed, Goal done and Goal off (the
cancelled state).

Press Alt+G (Option+G on a Mac) to use the row. `/goal` alone does the same and also opens the
whole text.

| Key | What it does |
|---|---|
| Left, Right, Tab | choose Pause or Resume, Edit, Delete, or, left of them, the text |
| Enter | apply the choice; on the text, open or close the whole text and why it stopped |
| Esc | close what is open, then leave the row |

No letter acts on the goal. Typing leaves the row and writes your message as usual.

- A finished goal offers Delete only. A goal that is out of budget or off has no Resume.
- Delete asks in the row first, with Cancel chosen.
- Edit puts the goal's text into the message box, where Enter saves and Esc cancels. Your draft
  comes back afterwards. Nothing typed there is sent as a message, and saving an unchanged text
  writes nothing.
- If the goal is deleted or replaced elsewhere while you edit, the edit ends and what you typed
  stays in the message box, after your draft.
- A refused action says why under the row. An action chosen for a goal that another has replaced
  meanwhile is refused.
- While a permission or question card waits, the row is hidden.

The key is `app.goal.focus` in [the keybindings](keybindings.md). The code is in
`internal/tui2/app/goal.go` and `goal_view.go`; the tests are in `goal_test.go` next to them.

## For clients

The daemon methods are `goal.get`, `goal.set`, `goal.edit` (`session_id`, `objective`),
`goal.pause`, `goal.resume` and `goal.clear`. A chat's snapshot carries its goal, and every change
is published as a `goal_update` event with the goal, or with `goal_cleared` when it is gone.

A goal keeps its `CreatedAt` for as long as it is that goal; a goal set over it has a later one.
`goal.edit`, `goal.clear`, `goal.pause` and `goal.resume` take an optional `created_at` (that time
in milliseconds) and refuse with "the goal was replaced meanwhile" when it is another goal now.

The code is in `internal/app/goal_runtime.go`, `internal/app/goal_edit.go` and
`internal/goalcontroller`. The tests of editing are in `internal/app/goal_edit_test.go`.
