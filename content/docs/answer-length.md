# How long an answer can be

A model has a limit for how much it writes in one answer. Thinking counts too. This page says
which limit yazi asks for, and what happens when an answer reaches it.

## The limit

yazi asks for as much as the model can write, up to 128,000 tokens. Before, it was 32,000 for
every model, and a model with a high thinking level could use all of that before it wrote a word.

There are two limits below that:

- **The space left in the context window.** Many providers count the chat and the answer together
  and refuse a request that is larger than the window. So yazi asks for no more than what is left,
  with a small margin. For the size of the chat it uses what the provider counted for the last
  answer. Without such a number (a new chat, right after a compaction, or after you changed the
  model) it uses twice its own estimate, because the estimate is often too low.
- **What the provider takes.** A provider can refuse the larger limit: the account cannot pay for
  that much output, or its rate limit counts the whole limit as used tokens. yazi then sends the
  request again with the old limit of 32,000. That covers HTTP 400, 402, 413 and 422, and a 429
  that names the request's size or the tokens per minute. If it works, yazi remembers it for this
  model until the daemon restarts, and writes one line that starts with `answer limit:` to the
  daemon log (`/logs`). A refusal because the chat and the limit together are over the window is
  not remembered: it is about this chat, not about the model. When the chat alone is too long, a
  smaller limit cannot help, and yazi [compacts the chat](compaction.md#when-the-provider-says-the-chat-is-too-long)
  instead.

An answer never gets less room than before: 32,000 tokens, or the model's own limit if that is
smaller. If yazi does not know the model's window, it stays at that number. There is nothing to
set. A compaction still starts at the same point as before; it keeps 32,000 tokens free.

## When an answer is cut off

If an answer still reaches the limit, the turn goes on:

1. Everything that arrived whole stays in the chat, and complete tool calls run. A tool call that
   was cut in the middle does not run and is not kept.
2. If there was nothing to run, or a tool call was lost, the model gets a short notice and
   continues from there. You see it as a dimmed row, with the limit that was asked for:

   ```
   ⚙ harness · answer cut off at 128000 tokens
   ```

   The notice also asks the model to open a new code block if the answer broke off inside one.
   Otherwise the rest of the code would show as plain text.

   Claude can also stop because the context window is full (`model_context_window_exceeded`). The row
   then says `answer cut off, context was full`, and yazi compacts the chat before the model goes on.

3. If three answers in a row are cut off and no tool ran in between, the turn stops as failed. The
   terminal and the web chat show the same sentence where a failed turn shows its reason:

   > The answer was cut off at the output limit 3 times in a row, so the turn was stopped. Ask for
   > smaller steps, or lower the thinking level.

Each cut answer is paid for in full and counts in the chat's usage. What you send while an answer
is being cut off goes out with the next request, after the notice.

Two places read such an answer as one: a parent that reads its subagent's result, and the text a
plugin gets at the end of a turn. Both get all parts, one after the other.

A goal (`/goal`) ends as failed when a turn stops this way, with the same sentence as its reason.
It does not try again by itself, because each try could cost three more full answers.

Example: "write the whole report into one file" at the highest thinking level can stop this way.
"Write the report one chapter per file" does not have to.

## When a reply stops short

Some replies look finished and are not. They carry no tool call, so a turn used to end on them
without a word. yazi's own turn loop now handles them like this. The dimmed row is what you see.

| The reply | What yazi does | The row |
|---|---|---|
| Nothing at all: no text, no thinking, no call | Sends the same request again, up to 4 times, after 1, 3, 8 and 15 seconds | `empty answer, asking again (1 of 4)` |
| Only thinking | Asks the model to go on, up to 2 times | `only thinking, asking to go on` |
| Broken off by the provider (`insufficient_system_resource`, `aborted`, `network_error`, a tool call the provider garbled) | Keeps the text, runs no call of it, asks the model to go on, up to 2 times | `answer interrupted (aborted), going on` |
| A tool call written as text instead of made | Never runs it. Asks for a real tool call, up to 2 times | `tool call written as text, asking again` or `... as thinking, ...` |
| A tool call whose arguments are not valid JSON | Runs no call of that reply, asks again, up to 2 times | `broken tool call, asking again` |

After that the turn fails, and the terminal and the web chat show one sentence that says why where
a failed turn shows its reason. All together, cut answers included, a turn makes at most 4 such
extra requests before tools run again. Every request counts in the chat's usage. Press stop (Esc)
to end a wait.

A provider's content filter or refusal (`content_filter`, `safety`, `refusal` and similar) fails
the turn at once, with the provider's word in the sentence. Nothing of that reply runs.

An interruption before anything arrived is a lost connection: it is retried as often as
**Request retries** says, without a row.

A notice that arrives while a prompt or a tool result still waits for its answer changes nothing
about that: only a turn that started from a notice can end on silence.

**Silence that is meant.** Claude sometimes says nothing on purpose after a tool result or a
notice; yazi takes that as the end at once. Any other model that stays empty about a notice alone
(a heartbeat, a finished background command) is asked 2 more times and then the turn just ends. A
subagent that ends this way without ever having written anything is reported to its parent as
failed.

**What counts as a written tool call.** The reply must end in the markup, outside a code block,
and name a tool that was offered: DeepSeek's DSML envelope, `<tool_call>`, `<function=name>`,
`<invoke name="...">` or `[Called tool name with {...}]`. One more case needs no name: a reply that
ends in two or more DSML closing tags with no opening tag, which is what is left when a gateway
takes the start of a call away. Text about such markup, quoted in backticks or a code block, ends
the turn as usual.

**Stop words from gateways.** Other names of a normal end (`eos`, `end_turn`, `max_tokens`) are read
as what they mean. A word yazi does not know changes nothing when the reply is whole: tool calls
with a name and valid arguments run, and an answer without a call ends the turn. With cut arguments,
or with nothing at all, it counts as an interruption.

**Other places.** A side question (`/btw`) and a compaction summary that the provider broke off
report an error instead of passing the part off as the whole. A goal counts a turn that failed
this way like any failed turn. Agents that run over ACP run their own loop: yazi does not ask them
again, but a refusal or their limit of requests (`max_turn_requests`) fails the turn. A plugin with
its own turn loop decides by itself; its decision request carries `fault` (`empty`, `thinking`,
`interrupted`, `text_call`, `broken_call`), `faults`, `extra`, `quiet` and `after_notice`; yazi
adds no wait and no empty-answer row for it, and
calls of an interrupted or broken reply are never handed to it.

**At some gateways.** Two parallel calls that arrive with the same index but different ids stay two
calls. An error object in a successful (200) reply is shown as the error it is. When a provider
asks to wait longer than 2 minutes, the turn fails and says how long.

## Limits

- Text counts as an answer that was cut, not as progress: a text that needs more than three full
  answers stops after the third. Say "go on" to get the rest.
- Thinking that was cut off stays visible in the chat, but it is not sent back to the model. It has
  no signature, and providers refuse a block without one.
- A side question (`/btw`) gets the larger limit, but an answer that is cut off there just ends.
- Codex (ChatGPT sign-in) does not take a limit from yazi, so only the second part of this page
  applies there. Agents that run over ACP use their own limit; when one stops at it, it is asked to
  go on in the same way, and the notice names no number.
- A plugin with its own turn loop decides by itself. Its decision request carries the answer with
  `finish_reason: "length"`. If it answers `call_model`, the model gets the notice; if it answers
  `finish`, the turn ends there.

## Where the code is

`internal/app/answer_room.go` works out the limit and `internal/session/cut_answer.go` holds the
rule for cut answers. Replies that stop short are in `internal/session/silent_stop.go`, stop words
in `internal/model/stop_reason.go`, and the tests in `internal/session/silent_stop_test.go`. The
tests are also `internal/app/answer_room_test.go`,
`internal/session/cut_answer_test.go`, `internal/context/answer_cut_test.go` and
`internal/acpbackend/answer_cut_test.go`.
