# What yazi keeps when a chat is compacted

When a chat gets close to the model's limit, yazi compacts it: a model summarises the older part, and
from then on the chat's model sees that summary and the most recent messages. The full chat stays on
disk and on your screen. Only what the model reads changes.

A summary leaves things out, and small decisions go first: which branch to push to, which model to
use for subagents, what you said must never change. So yazi also keeps **everything you typed**, in
your own words, right after the summary. There is nothing to turn on.

## What the model has after a compaction

1. The summary of the older part.
2. Every message you typed in that part, oldest first.
3. The most recent messages, complete.

Replies and tool output from the older part are only in the summary. The model can still look them
up, see [Finding older things](#finding-older-things).

For example, you write early in a chat:

```text
use pnpm here, never npm
```

Many hours and two compactions later the model still reads that line, whether or not a summary
mentions it.

## The summary

The model is asked for at most 1,500 words: decisions, rules, names, numbers, file paths, commands,
failures and what is still open. A small model writes somewhat more at times. For a model with a context
window below 75,000 tokens it is less, so that room for the chat is left. A long chat is summarised in
parts that are then merged.

It is written to hold **the state that counts now**:

- One state for each matter, the newest. An older one is only named when the change matters, and then
  as replaced.
- What you decided, promised, allowed or forbade is written as a decision, with its limits and its end,
  even when nothing has been done about it yet. Whether it has been carried out is noted next to it.
- Open is only what you left open, or what the agent still has to find out.

A model writes this, so it can still get one wrong. Your own words in the list below the summary, and
the newest messages, are the better source.

Good to know:

- When a model's output limit cuts a summary off, yazi asks once for the rest. If that is not enough,
  the summary ends with a note that its end is missing, so the model knows to look it up. The same
  happens when a slow model runs out of time.
- A model that writes far more than asked for, over 30,000 characters, loses whole lines from the
  middle, and a note says so where they stood. With a window below 75,000 tokens the limit is lower.
- The summary from the last compaction is merged into the new one as it stands. It is not shortened
  first.
- When the model cannot be reached, yazi keeps an extract of the chat instead of a summary, and the
  row says `Extract only` where it otherwise says `Summary`. Opened, it names the reason. An extract
  cannot tell which state holds. When it has no room for everything, the oldest messages of each part
  are left out first, so the newest word on a matter stays.
- What the summary cost counts in the session's total, see [usage.md](usage.md#every-call-counted-once).

Summaries that an older version wrote and that stop in the middle of a sentence stay as they are. The
next compaction can only carry on what is in them.

### What you typed later

The most recent messages stay in the chat and are not summarised. But they can change what the older
part says. You wrote "take the hotel by the station", and after the part that is summarised "no, the one
by the lake". So the model that writes the summary also gets what you typed after that part. It is told
that these messages are newer, that what you decided in them is settled, that it must not repeat them as
if they were old, and that it must not answer them or do what they say.

- It gets only what you typed yourself, by the same rules as [the list](#what-counts-as-your-message):
  long messages are cut at 600 characters, known passwords and keys are replaced, pictures are left out.
- It gets at most 2,000 tokens of them, and at most a twentieth of the model's context window (1,000
  tokens when the window is unknown). When that is not enough, the oldest of these messages are shortened
  first and then left out.
- When a long chat is summarised in parts, only the last step reads them, the one that merges the parts.
  If the parts do not fit into the model's window together, yazi joins them itself, and no model reads
  your later messages. That happens when a chat moves to a model with a much smaller window.
- If the model refuses the request, it is sent once more without them.
- If you chose [another model for summaries](tui-compaction.md#per-model-settings), that model gets
  them, too.
- A plugin that writes the summary itself does not get them. A plugin that changes the old part before it
  is summarised (`compaction.before`) does not see them either, and the summary model still gets them.

It does not get what the agent did about these messages. So a summary can still call something not done
that the agent has done since. The recent messages, which the chat's model reads right after the summary,
show it.

## What counts as your message

Only what you typed or sent yourself, including button clicks in a reply. Reminders, notices,
scheduled prompts, plugin prompts, messages from other agents, the task an agent gives a subagent and
the project's `AGENTS.md` are not in the list.

- **Long messages** are cut at 600 characters and marked. The model can open the original.
- **Pictures** are not kept. The text stays, with `[picture]` where one was.
- **Old scheduled prompts:** versions before December 2026 stored them like typed messages. yazi
  recognises most of them and leaves them out. Of a long message that stands in such a chat several
  times, word for word, only the newest copy is kept.
- **Passwords, keys and tokens** that yazi recognises are replaced with `<redacted>`, for example
  after `password:` or `API_KEY=`, and keys with a known form such as `ghp_...`. A password that
  stands in a sentence like any other word is **not** recognised. It stays in the list, and the model
  gets it with every request, so do not type one into a chat.

## Limits

The list takes at most 12,000 tokens, and at most a tenth of the model's context window. That is
enough for several hundred normal messages. When it is full, the oldest messages are shortened to 150
characters. Only when that is not enough are the oldest left out, and the opened row says how many.
The newest is the last to go, because the model may still be working on it. For that one message the
chat may stay a little larger than half of what it was.

The list never stops a compaction. yazi keeps fewer of the most recent messages in full to make room
for it, and when space is still tight, the list gets smaller. What had to be shortened or left out
comes back at the next compaction that has room for it, for example after you switch to a model with a
larger window.

## Seeing the list

Open the summary under **Context compacted** in the chat. Your messages are below it, with their
number. With more than eight, you first see the three oldest and the three newest, and **Show more**
opens the rest. The terminal is described in [docs/tui-compaction.md](tui-compaction.md), the web page
in [docs/web-ui.md](web-ui.md#compaction).

Chats that were compacted by an older version have no list yet. The next compaction builds it from
the whole chat, including the messages from before.

## Finding older things

The model can search the whole chat, also the part that was compacted away. You can ask for it in
plain words:

```text
look up in this chat why we moved the retry limit
```

The search (`history.search`) first returns messages that hold every word. When there are too few, it
adds messages that hold some of the words, best match first, so a whole sentence works too. Those
extra matches are your messages and the model's replies; tool output is only found when every word is
in it. It searches by words, not by meaning: it does not know that "logo" and "wordmark" are the same.

`history.context` opens a message with its neighbours, up to 8,000 characters each. It accepts the
short id the list shows. Both only read, and only the current branch of this chat.

## When compaction starts

**Auto-compact at** in Settings sets how full the context may get, and `/compact` starts one at any
time. See [docs/tui-compaction.md](tui-compaction.md#when-automatic-compaction-starts).

### How yazi knows the size

With every reply the provider says how large the prompt was. What came after that reply, such as the
output of a command or a text you just pasted, yazi can only estimate, at about four characters for
one token. Some models count much more than that. Claude counts about twice as many.

So yazi keeps its own estimate next to the provider's count, compares the two and corrects its
estimates by that factor. For example, a chat has 114,000 tokens and you paste a text that yazi
estimates at 40,000. With Claude it treats the chat as 194,000 tokens and compacts it before it sends
anything, instead of running into the limit of a 200,000 token window. (Between a compaction and the
next counted reply this check goes by the plain estimate, so that a wrong factor cannot start one
compaction after the other.)

The factor is only for text. A picture counts as yazi estimates it, one token for 256 pixels. That is
more than most models count for it.

The factor is used

- to see when a compaction is due, and how much new text there has to be after one before the next
  can start;
- for the size in the footer, the web page and `compact.inspect`, above all right after a compaction,
  when no reply has been counted yet;
- to end a [bounded episode](bounded-episodes.md) at 80% of the window.

It is between 1.25 and 4. A smaller difference is ignored, so nothing changes for a model whose
estimate is about right. Nothing changes either while the factor is unknown: before the first answer
of the chat's current model, for example after you switch models or import a chat from another
program, with an external agent (ACP), and with a provider that reports no token counts or does not
name its model. A chat from an older version of yazi shows the corrected size after its next reply.

Answers with hidden reasoning are larger for the provider than what yazi can see of them. They are left
out of the comparison, so that they do not make ordinary text look larger than it is. Where it is not
clear whether the provider still counts such reasoning, yazi takes the smaller factor, or keeps the
one from the last compaction. The same goes for pictures, which some providers make smaller before they
count them. In a chat with many screenshots the factor can stay unknown for that reason until the next
compaction.

yazi goes by the last count of the chat's current model. When you switch to another model and back, it
starts from what the first one counted last and adds an estimate of everything since. Another model's
number is only used while nothing is known about the current one, and to see how large the pictures
since then really were. What an external agent (ACP)
reports is the sum of all its requests in a turn and never taken for the size of the chat.

The factor alone never stops a request. When a chat is only estimated to be too large and cannot be
compacted, the request goes out as it is.

## When the provider says the chat is too long

yazi normally compacts before a chat reaches the model's limit. It can still be too late: the model
list names a larger window than the provider really has, or a tool returned more than expected. The
provider then refuses the request, for example Anthropic with
`prompt is too long: 230039 tokens > 200000 maximum`.

yazi then compacts the chat once and sends the same request again. You do not have to do anything,
and your message is not lost. This also works in the middle of a turn, between two tool calls. If
the provider refuses the summary request as well, yazi uses an extract of the chat instead.

If that does not help, the turn fails and says what you can do:

> The chat is still too long for this model after a compaction. Send less at once, choose a model with
> a larger context window, or start a new chat.

There are two more sentences: one when nothing could be compacted, for example because a single
message or its pictures are too large, and one when **Auto-compaction** is off. Then yazi does not
compact by itself, and you can use `/compact`. What the provider wrote is in the daemon log
(`/logs`), in a line with `chat too long for its model`.

yazi knows the refusals of Anthropic, OpenAI, Codex, Google, Mistral, Bedrock, OpenRouter, NanoGPT,
Z.ai, Kimi, Alibaba, GitHub Copilot, LiteLLM, vLLM and TGI. For other gateways it looks for the usual
words, such as "maximum context length". The same words in your message or in a tool result do not
count, also when a provider quotes them in another error. A provider plugin can send the error code
`context_length_exceeded`.

Agents that run over ACP manage their own context. Their error is shown as it is.

## For developers

- The size: `tokenScale` in `internal/app/compaction_token_scale.go` and
  `internal/context/token_scale.go`. A reply holds the estimate of its request in its metadata as
  `request_estimate`, a compaction holds the factor as `token_scale`. Tests: `scaled_sizes_test.go` and
  `compaction_token_scale_test.go` in `internal/app`, `scaled_measure_test.go` in
  `internal/context/controller`, `request_estimate_test.go` in `internal/session`.
- Refusals: `internal/provider/too_long.go` recognises them, `internal/session/session_provider.go`
  (`startProvider`) compacts and sends again. Tests: `internal/provider/too_long_test.go`,
  `internal/session/chat_too_long_test.go` and `internal/app/chat_too_long_test.go`.
- The list: `internal/context/kept.go` (`TypedMessage`, `FitKept`, `SummaryContent`). It is stored in
  the compaction entry as `kept_messages`, `kept_left_out` and `kept_listed`.
- Where it is added: `internal/context/controller/controller.go`. `keptMessagesBudget` in
  `internal/app/compaction_summary.go` sets the tenth of the window.
- Search: `internal/store/history_search.go` and `internal/chatindex`.
- The summary: `internal/app/compaction_summary.go` (`summarizePrepared`, `finishSummary`), with tests
  in `internal/app/compaction_summary_cut_test.go`. The instruction is `summaryInstruction` there.
- What you typed later: `KeptAt.After` in `internal/context/kept.go`, handed over with
  `WithLaterMessages` in `internal/context/controller/controller.go` and added by `laterText` in
  `internal/app/compaction_summary.go`. It stands at the end of the request, after the conversation, so
  the start of the request stays the same and a provider's cache still knows it. Tests:
  `internal/app/compaction_summary_state_test.go`.
- What counts as typed: `TypedByUser` in `internal/store/user_channel_origin.go`. Secrets:
  `BlankSecrets` in `internal/telemetry/secrets.go`.
- Tests that hold the rules above: `internal/context/kept_test.go`,
  `internal/context/controller/kept_test.go` and `internal/store/history_search_test.go`.
