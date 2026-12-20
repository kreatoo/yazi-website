# Reasoning replay with ChatGPT/Codex models

Reasoning models on the ChatGPT/Codex subscription (`openai-codex`), such as
`gpt-6.1-sol`, think before they answer. The service returns that thinking to
yazi as encrypted items, and yazi has to send them back unchanged on the next
request in the same conversation so the model keeps its train of thought.
This page explains how yazi does that and what to do with a session that broke
before the fix.

## What yazi sends back

- Every thinking item is sent back as its own item, in the order it arrived.
  One turn can produce several of them.
- Every thinking item carries a `summary` list. When the model kept no summary
  of its thinking, the list is empty (`"summary": []`); the service rejects an
  item without the field.
- The readable summary, when there is one, rides on the first item of the turn.

You do not have to turn anything on: this is how every `openai-codex` request
is built.

## The errors this prevents

Before the fix, two kinds of turn broke the conversation for good. Each later
request failed at once with HTTP 400, and retrying or typing "continue" did not
help, because the bad item stayed in the conversation's history:

- `Missing required parameter: 'input[N].summary'` - a turn whose thinking had
  no summary was sent back without the `summary` field.
- `invalid_encrypted_content` - a turn with several thinking items was sent
  back as one item holding all of them glued together, which the service
  cannot decrypt.

## A session that already shows one of these errors

Start a new session. Sessions recorded before the fix keep the malformed item
in their history, so they keep failing even after you update yazi. New sessions
are not affected. To pick up the fix, reinstall and restart the daemon:

```sh
cd ~/Sources/yazi && go install ./cmd/... && yazi shutdown && yazi
```

Restarting the daemon interrupts running sessions and sub-agents, so do it
between tasks.

## Limits

- This applies to the `openai-codex` provider only. Other providers replay
  their thinking in their own formats.
- yazi stores a turn's encrypted items in one field, separated by newlines.
  The encrypted data is base64, which never contains a newline, so the items
  split back apart exactly.

## Where this lives

- `internal/provider/codex/codex.go`: `buildRequest` sends one reasoning item
  per stored item, and `reasoningBlobs` splits the stored field.
- `internal/provider/codex/stream.go`: `reasoningSignature` adds the newline
  before every item after the first.
- Tests that fail without the fix, in `internal/provider/codex/codex_test.go`:
  `TestStreamReplaysEachReasoningItemSeparately`,
  `TestStreamReplaysEmptySummaryList` and
  `TestStreamJoinsReasoningBlobsWithTheSeparator`.
