# Thinking replay with Anthropic (Claude) models

Claude models that think before they answer return that thinking to yazi as a
signed block. Yazi has to send the block back unchanged on the next request in
the same conversation, so the model keeps its train of thought and the service
can check that the block was not altered. This page explains what yazi sends
back and the error that used to break a long session.

## What yazi sends back

- A turn's thinking is sent back as a `thinking` block that carries the text
  yazi was shown and the signature that came with it.
- The block always has a `thinking` field. When the model kept no readable
  text for a thought (the service returned only a signature), the field is an
  empty string (`"thinking": ""`); the service rejects a block without it.
- Thinking the service chose to hide is sent back as a `redacted_thinking`
  block holding the encrypted data it arrived with (see "Limits" for a reply
  that mixes hidden and readable thinking).

You do not have to turn anything on: this is how every `anthropic` request is
built.

## The error this prevents

Before the fix, one turn whose thinking arrived with a signature and no text
broke the conversation for good. Every later request failed at once with:

```text
Provider error (HTTP 400): type=error; messages.535.content.0.thinking.thinking: Field required; type=invalid_request_error
```

The number after `messages.` is the position of the turn in the conversation,
so yours will differ. Retrying or typing "continue" did not help, because the
turn stays in the conversation's history and was sent back the same way each
time.

## A session that already shows this error

Update yazi and restart the daemon, then send your message again in the same
session. The turn behind this error was recorded correctly and only the way it
was sent back was at fault, so the fixed build sends it back in a form the
service accepts and you do not need a new session for it.

```sh
cd ~/Sources/yazi && go install ./cmd/... && yazi shutdown && yazi
```

Restarting the daemon interrupts running sessions and sub-agents, so do it
between tasks.

If the session then fails with a different HTTP 400 that names a `signature`
or a `redacted_thinking` block, it has run into the first limit below. That
turn cannot be repaired; start a new session.

## Limits

- This applies to the `anthropic` provider (API key or Claude subscription
  sign-in). Other providers replay their thinking in their own formats; for
  ChatGPT/Codex models see [Reasoning replay with ChatGPT/Codex
  models](codex-reasoning-replay.md).
- Yazi stores one thinking text and one signature per turn. When a single
  reply carries more than one thinking block, or a hidden block next to a
  readable one, their texts and signatures are joined into one, and the block
  yazi sends back no longer matches what the service signed. The service may
  refuse it, and this fix does not change that. The joining happens in
  `responseAccumulator.add` in `internal/session/turn_persist.go`; no test
  covers this case yet.
- A signature only fits the provider that produced it. Switching a session to
  Claude from another model is handled (see below), and switching from Claude
  to another provider is handled by that provider's own replay filter
  (`internal/provider/reasoning.go`, used by Codex, Google and Bedrock too):
  the turn's `response_reasoning` (the API family that issued the blob) decides
  first, then `response_provider`, then `response_model`, whether its reasoning
  is replayed at all.

## Switching a session to Claude from another model

A session can change models midway, for example from a ChatGPT/Codex model to
Claude. The turns the other model answered keep that model's reasoning blob in
the same place yazi keeps Claude's signature (Codex's encrypted reasoning, a
Gemini thought signature). yazi used to send those to Anthropic as `thinking`
blocks, and every later request in the session failed with:

```text
Provider error (HTTP 400): type=error; messages.12.content.0: Invalid
`signature` in `thinking` block; type=invalid_request_error
```

Now a thinking block is sent back only for a turn that Claude answered. yazi
knows which model answered a turn because it records the model that
Anthropic's `message_start` names (`response_model`). The other turns are sent
without their reasoning: their text and tool calls stay, and Claude accepts a
history whose earlier turns have no thinking blocks.

A session that already shows this error continues after you update yazi and
restart the daemon; there is nothing to clean up. A turn stored by an older
yazi that carries none of the identifying fields has its reasoning left out as
well. That costs one prompt-cache miss, nothing more.

The loss is one-time and bounded, but it is not the same for every provider. A
turn stored before `response_provider` existed from a Google or Bedrock model
has neither `response_provider` nor `response_model`: those streams never
stamped a model name, so there is nothing for the legacy model-prefix fallback
to match. Its thought signature or reasoning block is not replayed once - the
safe direction, because sending a blob the service cannot verify can fail the
whole conversation, while dropping it only loses that turn's reasoning.
Anthropic and Codex turns do carry `response_model`, so their legacy
model-prefix fallback still applies. Google and Bedrock streams now stamp
`response_model` on their finish event too, so a completed turn stored from
this version on is identified.

This is `claudeSigned` and the `response_model` stamp in `eventStream.Next`,
both in `internal/provider/anthropic/anthropic.go`. Proven by
`TestForeignReasoningSignaturesAreNotReplayed` and
`TestStreamStampsTheAnsweringModel` in
`internal/provider/anthropic/foreign_signature_test.go`.

## The block is bound to a different conversation

Newer Claude models (Claude version 5.1 and later: Fable, Mythos, Opus, Sonnet
and Haiku) sign each thinking block with the conversation prefix it was
produced under: the system prompt, the tools, and every earlier message. When
any of that changes later in a session, the block no longer fits its prefix and
the API answers HTTP 400:

```text
Provider error (HTTP 400): ... messages.5.content.0: Invalid `signature` in
`thinking` block. The block is bound to a different conversation. Remove the
block, or set `thinking.block_binding.prefix_mismatch_behavior` to "drop_block".
```

Yazi's requests do change the prefix: compaction rewrites the history into a
summary plus retained turns, and the system prompt carries pieces that move
during a session (the endpoint list, skills; the harness state only at a
compaction). So on those
models yazi asks the API to drop a block whose prefix no longer matches
instead of failing the turn: every request sends
`thinking.block_binding.prefix_mismatch_behavior: "drop_block"` together with
the `thinking-binding-controls-2026-08-01` beta header. The request succeeds
and the model answers without the reasoning of that block (and of the blocks
after it). When nothing changed, `drop_block` does nothing and nothing is lost.

The cost when a block is dropped: its reasoning is gone for that request and
the prompt cache misses from that block on, so the model may spend more output
tokens reasoning afresh. An append-only integration (never changing `system`,
`tools` or earlier messages) avoids the drop; yazi's compaction and system
prompt do not, by design.

Two cases have no `drop_block` to send:

- **Thinking off on a model that can turn it off** (for example Haiku 5.5):
  the API takes `block_binding` only with adaptive thinking, so the thinking
  blocks are left out of the history sent for that request. The stored history
  is not changed.
- **An Anthropic-compatible endpoint (a proxy) that does not know the field**:
  it answers HTTP 400 "Extra inputs are not permitted". yazi remembers that on
  the client, sends that request once more without the field and the beta, and
  leaves both out for that client. A 400 that says the block is bound to a
  different conversation is not retried.

Models that do not run the prefix check (Claude Opus 5, Sonnet 5, Fable 5,
Opus 4.8 and older) keep their thinking settings and get neither the field nor
the beta: some endpoints reject it for them. A model that cannot turn thinking
off (Sonnet 5.5, Opus 5.5, Fable, Mythos) stays adaptive with the binding when
you ask for thinking off.

A session that already shows this error continues after you update yazi and
restart the daemon: the next request sends the binding and the API drops the
blocks whose prefix no longer matches.

That is `preservedThinkingModel`, `thinkingBlockBinding`, the `thinking` switch
and `withoutThinkingBlocks` in `internal/provider/anthropic/anthropic.go`.
Proven by `TestPreservedThinkingModelsAskToDropMismatchedBlocks`,
`TestPreservedThinkingWithoutALevelStillAsksForDropBlock`,
`TestPreservedModelThatCannotDisableThinkingKeepsTheBinding`,
`TestThinkingOffOnAPreservedModelLeavesHistoryBlocksOut`,
`TestEndpointRefusingBlockBindingIsRetriedWithoutItAndRemembered`,
`TestBlockBindingRefusedOnlyForTheBindingErrors` and
`TestPreservedThinkingModel` in
`internal/provider/anthropic/thinking_binding_test.go`.

## Where this lives

- `internal/provider/anthropic/anthropic.go`: `Stream` builds the `thinking`
  block, and the `Thinking` field of `contentBlock` is a pointer so an empty
  text is still written. `claudeSigned` decides whether a stored turn is
  Claude's, and the stream stamps `response_reasoning`/`response_model` (the
  latter through `internal/session/turn_persist.go`) for `ReasoningFrom` in
  `internal/provider/reasoning.go`.
- The test that fails without the fix, in
  `internal/provider/anthropic/anthropic_test.go`:
  `TestReplaysSignedThinkingWithEmptyText`. `TestReplaysSignedAndRedactedThinking`
  covers the block with text and the hidden block.
