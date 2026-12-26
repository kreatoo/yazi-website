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
rule for cut answers. The tests are `internal/app/answer_room_test.go`,
`internal/session/cut_answer_test.go`, `internal/context/answer_cut_test.go` and
`internal/acpbackend/answer_cut_test.go`.
