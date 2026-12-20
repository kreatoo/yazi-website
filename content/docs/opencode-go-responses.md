# OpenCode Go models served through the Responses API

OpenCode Go serves each model through one API. Most of its models, such as
`kimi-k3` and `glm-5.3`, speak OpenAI chat completions. A few are served through
the OpenAI Responses API instead, among them `subq-savant-1.4-free`,
`muse-ember-1.1-free`, `grok-4.7`, `gpt-6-luna`, `gpt-5.6-luna` and the
`muse-spark-*-contributor` models. OpenCode's model list says which one a
model uses in its `recommended_api` field:

```sh
curl -s https://opencode.ai/inference/go/v1/models \
  | jq -r '.data[] | select(.recommended_api == "responses") | .id'
```

yazi calls those models through the Responses API (`/responses`) and every
other OpenCode Go model through chat completions (`/chat/completions`). Both use
the same OpenCode Go key, base address and `x-opencode-session` header. There is
nothing to turn on.

## The error this prevents

yazi used to send every OpenCode Go model through chat completions. For a
Responses model OpenCode converts that request into a Responses call, and the
conversion breaks every tool result that is not empty. The first turn after a
tool call then failed with:

```text
Provider error (HTTP 400): Upstream request failed: [validation_error]
Validation failed: input/5/output: must be string; input/5/output: must be
array; input/5/output: must match a schema in anyOf
```

A new session worked until its first tool call. After that the session stayed
broken, because every later request sends the same tool result again.

## Recovering a session that shows the error

Update yazi. The next turn in the broken session goes through the Responses API
and succeeds. You do not need to start a new session.

yazi learns which models use Responses from OpenCode's model list, which it
caches for up to six hours (see [Model refresh](model-refresh.md)). A list
cached by an older yazi is read again on the first start after the update
instead of waiting out those six hours, because the cache format version was
raised with this change (`cacheVersion` in `internal/catalog/loader/loader.go`).
The read takes about a second and runs in the background, so a prompt sent the
instant the daemon starts (for example `yazi -c -p ...` straight after the
update) can still take the old route once and show the error; send it again.
If that read fails (offline, or OpenCode is down), yazi keeps using the old
list until a later read succeeds; run `/refresh` once OpenCode answers again.
Without any cached list, yazi falls back to its bundled catalog, which already
marks the models named above.

## Limits

- The route is chosen per model at request time, from the model's `api` in the
  catalog (`openai-responses`). A model OpenCode adds later is routed correctly
  as soon as a refresh reads it.
- Only OpenCode Go reads `recommended_api`. Other OpenAI-compatible providers
  keep chat completions for every model.
- Models OpenCode serves through Anthropic Messages or Gemini (for example
  `claude-haiku-5-5`, `qwen4-max`, `gemini-4-argon`) still go through chat
  completions and OpenCode's conversion.

The routing is `compat.Config.Responses` in `internal/provider/compat/compat.go`.
It is fed by `responsesModels` in `internal/app/provider_responses.go`, and
discovery keeps the API in `internal/catalog/loader/discovery.go`
(`keepResponses`). `TestOpenCodeGoResponsesModelsReachTheResponsesAPI`,
`TestOpenCodeGoRoutesResponsesModelsToTheResponsesAPI` and
`TestOpenCodeGoDiscoveryKeepsTheRecommendedResponsesAPI` prove it.

## Context window and automatic compaction

OpenCode's model list states a model's limits as
`"limit": {"context": 4194304, "output": 4194304}` rather than the
`context_length` and `max_tokens` fields other OpenAI-compatible lists use.
yazi reads both shapes (`context_length`/`max_tokens` win when a record has
both). Before it read `limit`, a model such as SubQ Savant had no known
context window, and yazi turns automatic compaction off for a model whose
window is unknown. A long session then grew until the provider refused it:

```text
Provider error (HTTP 400): The input messages plus max_tokens exceed
subq-savant-1.4-free's context window of 4194304 tokens. Shorten the messages
or lower max_tokens.; code=context_length_exceeded
```

With the window known, compaction runs before the session reaches the limit.
A session that already shows the error is over the limit: run `/compact` once,
and if that fails too, start a new session. Either way it compacts on its own
from then on. The model list cached by an older
yazi is read again on the first start after the update (`cacheVersion` 3).
`TestOpenCodeGoDiscoveryReadsTheLimitObject` covers the parsing.
