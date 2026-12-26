# Refreshing model lists

Yazi asks each model provider for the exact list of models your account can use.
It stores that list, so a daemon start does not have to repeat the question. When
a provider adds or retires a model — or an old list is simply wrong — you can ask
again without restarting.

## Which providers are asked

The ones you have set up: every provider with a stored key or login, and every
provider of your own in `config.json` or from the web page. A provider without a
key is not asked and not shown. Command Code is the one whose list is public.

Most providers answer at `<their address>/models` in a shape yazi can read, whoever
they are. So a key for OpenRouter, xAI, Groq, Together AI, DeepSeek or Cerebras is
enough to see their models in `/model`: save it with `/login openrouter`, and the
list is there a moment later. Models that say they cannot hold a chat (embeddings,
speech, entries that only take batches) are left out.

A key is only ever sent to its own provider's address. The key of a search service
such as Exa is not sent anywhere for a model list, and neither is one for Azure
OpenAI, whose address belongs to a deployment and has no list of models to pick from.

Proof: `TestEverySetUpProviderIsAskedForItsModels` and
`TestAPinnedProvidersKeyFollowsItsAddress`
(`internal/app/provider_model_lists_test.go`),
`TestOpenRoutersListIsReadWithoutKnowingIt`
(`internal/catalog/loader/model_record_test.go`).

## How to run it

Type one of these in the input bar:

```
/refresh all          re-read every provider that has a stored key or login
/refresh openai       re-read only OpenAI's list (any provider name works)
```

A bare `/refresh` prints this usage line instead of starting a sweep: refreshing
every signed-in provider is a round of network calls, so it is something you
name on purpose.

The command asks the daemon to talk to the named providers right now. When the
pass ends, the daemon publishes a models-changed event to every attached client
(`internal/app/acp_live.go`, `publishModelsChanged`), so open lists re-read and
the model picker shows what changed.

A provider with no stored credential cannot be refreshed: `/refresh <provider>`
is refused by name. Add a key or login for it first (`/login <provider>`).

## What the cached list is for

A model list changes on the scale of weeks, so asking every provider on every
daemon start would be a round of pure network requests — and on an account that
has a rate limit, a startup pass is how you hit it with no warning. Instead Yazi
keeps each list it discovered for six hours and answers from that cache:

The cache is written when a refresh of yours succeeds (`/refresh <provider>` or
`/refresh all`; the write is `storeCatalogCache` in
`internal/app/catalog_cache.go`), by the daemon's fallback discovery pass for
stored credentials the startup plan did not ask
(`internal/app/catalog_cache.go`, `refreshProviderCatalog`), and by the
start-up discovery job itself: when a provider answers a start-up request, the
job in `cmd/yazi-runtime/provider_discovery.go` publishes the list to clients
and stores it (`app.StoreCatalogCache`). A list the daemon fetched once is
there on the next start, even if that start's own request fails or times out —
a provider whose start-up answer kept being lost no longer loses its models
until you run `/refresh`.

- **At start-up**, while a cached list is still fresh, the daemon does not ask
  that provider; it publishes the cached list and is ready sooner.
  When the cache is older than six hours, the daemon asks again, and a provider
  that does not answer keeps whatever list is already installed.
- **When you run `/refresh <provider>` or `/refresh all`**, the age of the cache does not matter: you asked,
  so it goes to the wire, one provider per stored credential, in parallel. Each
  provider runs at most one refresh at a time: asking again for the same
  provider while one is still running answers right away with the note
  `a model-list refresh for this provider is already running`
  (`TestModelsRefreshMayRunOneRefreshPerProvider`), and an `--offline` request
  is refused because the refresh's only work is that network round trip.

## When a provider does not answer

A failed `/refresh <provider>` never empties or rewrites your model list. The
list already installed stands — the older on-disk cache takes over only when
the live list is empty (regression `TestForcedModelsRefreshFailureKeepsTheLiveListWhenACacheExists`,
in `internal/app/models_refresh_test.go`). A provider that was already refused
minutes ago is not asked again right away: the failure window applies to a
`/refresh` too (`TestModelsRefreshRespectsTheCachedFailureWindow`), and only a
new key or login (`/login <provider>`) shortens it. The command
reports the provider under `failed` with a short, safe reason — deliberately:
a full transport error would carry request URLs, credentials, and headers.

A failed attempt is also remembered for a few minutes, and the daemon honours
that memory even when you run `/refresh` again right away: re-presenting the
same key inside the window would only spend the credential on the same refusal.
Your list is untouched by that memory; wait out the window, or sign in again
with `/login <provider>` — a fresh key or login is a different credential and is
asked immediately.

Not every provider publishes a model list. One with no address to ask is
reported as failed with "does not publish a model list; the list already shown
stands"; Yazi's bundled list for it is already the complete answer.

That same fallback is what protects an expired cache: if a start-up request
times out or a stored key is refused, the models you already see stay put.

## When a live list carries something yazi cannot represent

A provider's list is read as it arrives, one model at a time, so one unexpected
entry never costs you the rest of the list.

The ChatGPT/Codex subscription (`openai-codex`) is the case that made this
matter. Its backend advertises, per model, the reasoning levels that model
accepts, and it added a level yazi had no name for (`ultra`). Because the whole
list used to be validated as one document, that single model made the entire
read fail, and the picker fell back to the three Codex models bundled with the
release - so a plan with newer models showed "nothing later".

What happens now:

- **A reasoning level yazi does not know is kept when the provider sends it
  verbatim.** The Codex backend takes the level as the value of
  `reasoning.effort` and sends an unfamiliar value through unchanged, so `ultra`
  is offered in the picker and a turn at `ultra` sends `"effort": "ultra"`.
  Nothing else changes: a level the model does not advertise is still refused.
- **A level that cannot be sent is dropped from that model only**, and the model
  stays selectable at the levels it does publish. The daemon logs it:
  `yazi: openai-codex/gpt-6.1-sol: reasoning level "ultra" skipped: ...`.
- **A model that cannot be represented at all is left out by name**, and its
  siblings are still published:
  `yazi: openai-codex/gpt-6.1-sol: model skipped: ...`.
- **A list where nothing survives is refused**, so the previous list - or the
  bundled one - keeps standing rather than the provider going empty.

The bundled catalog is unchanged by all of this: it is validated as a whole, so
a hand-edited catalog that invents a reasoning level is still rejected
(`TestNewRejectsAnUnknownReasoningLevel`). The change is about live provider
lists, where the provider is the authority on what it accepts.

Where this lives: `catalog.ReplaceProvider` and `newDiscovered` in
`internal/catalog/catalog.go` (the per-model validation and the log line),
`codex.CatalogProvider` in `internal/provider/codex/models.go` (the entry that
sets `ReasoningLevelsVerbatim`), and `reasoningFor` in
`internal/provider/codex/codex.go` (which sends the level unchanged). Proven by
`TestReplaceProviderDropsAnUnknownLevelAndKeepsTheModel`,
`TestReplaceProviderSkipsOneUnrepresentableModel`,
`TestReplaceProviderRefusesAListWhereNothingSurvives` and
`TestReplaceProviderKeepsAVerbatimLevelSelectable` in
`internal/catalog/catalog_test.go`, and by
`TestModelsKeepsALevelThisBuildHasNoNameFor` and
`TestCatalogProviderKeepsAnAdvertisedLevelSelectable` in
`internal/provider/codex/codex_test.go`.

## New ChatGPT/Codex models without a yazi update

The ChatGPT/Codex subscription (`openai-codex`) lists only the models that the
Codex CLI release yazi claims to be is allowed to use. yazi sends that release
as the `client_version` of the model list request and in its User-Agent. A
release fixed in yazi's code would hide every model Codex released after it,
as happened with `gpt-6.3-astra`, until yazi itself was updated.

So yazi looks the current Codex CLI release up itself:

- once a day it reads the `latest` release of the `@openai/codex` package from
  the npm registry (`https://registry.npmjs.org/@openai/codex/latest`). The
  request carries nothing about you or your account;
- it remembers the answer in `codex-client-version.json` in the state
  directory, so a restart within the day does not ask again;
- when the lookup fails (no network, registry down, an answer that is not a
  plain `X.Y.Z` release), it uses the last answer it had, or else the release
  built into yazi. It waits an hour before trying again, so a machine with no
  network does not pay the five-second timeout on every request;
- it never claims an older release than the one built into yazi;
- with `--offline` it never asks, and uses the built-in release.

There is nothing to turn on. A model Codex releases shows in the picker
within a day, after the next model refresh (`/refresh` makes it immediate once
the day's lookup has happened). To check which release yazi claims, read
`codex-client-version.json`.

A newer release can bring a model that needs a request shape yazi does not
send yet. That model fails when you pick it, and the rest of the subscription
keeps working.

This is `codex.VersionSource` in `internal/provider/codex/version.go`, wired in
`codexProvider` (`internal/app/codex_signin.go`). Proven by
`TestVersionSourceFollowsTheLatestRelease`, `TestVersionSourceFallsBack`,
`TestVersionSourceNeverGoesBelowTheCompiledRelease` and
`TestModelsSendsTheConfiguredClientVersion` in
`internal/provider/codex/version_test.go`, and by
`TestCodexCatalogClaimsTheLatestCodexRelease` in
`internal/app/codex_version_test.go`.

## The Claude subscription's Claude Code identity

A Claude Pro or Max plan (signed in with `/login anthropic`) is usable only from
Claude Code. A subscription request therefore identifies as Claude Code, with
the User-Agent `claude-cli/<release>`. Without that identity Anthropic answers
429 while the plan still has quota, because the usage is not attributed to the
plan. Requests made with an Anthropic API key never send this identity.

The release is kept current the same way as the ChatGPT one above, but
separately: the two subscriptions change on their own schedules, and neither
lookup affects the other.

- Once a day yazi reads the `latest` release of `@anthropic-ai/claude-code` from
  the npm registry (`https://registry.npmjs.org/@anthropic-ai/claude-code/latest`).
  The request carries nothing about you or your account.
- The answer is kept in `claude-code-version.json` in the state directory, so a
  restart within the day does not ask again.
- When the lookup fails, yazi uses the last answer it had, or else the release
  built into yazi, and waits an hour before trying again. It also ignores any
  answer that is not a plain `X.Y.Z` release.
- It never claims an older release than the one built into yazi.
- With `--offline` it never asks.

There is nothing to turn on. To see which release yazi claims, read
`claude-code-version.json`.

Only the release number follows Claude Code. The other Claude Code headers yazi
sends (`anthropic-beta`, `x-app`) stay as they are in the code. If Anthropic
starts checking those against the release, they need a yazi update.

This is `anthropic.VersionSource` in `internal/provider/anthropic/version.go`,
used for the User-Agent in `internal/provider/anthropic/anthropic.go` and
wired in `internal/app/service_new.go`, `provider_credentials.go` and
`provider_host_stream.go`. Proven by
`TestClaudeCodeVersionFollowsTheLatestRelease`,
`TestClaudeCodeVersionFallsBack`,
`TestClaudeCodeVersionNeverGoesBelowTheCompiledRelease`,
`TestClaudeCodeVersionIsSafeForConcurrentUse` and
`TestSubscriptionUserAgentUsesTheConfiguredRelease` in
`internal/provider/anthropic/version_test.go`, and by
`TestClaudeSubscriptionClaimsTheLatestClaudeCodeRelease` in
`internal/app/claude_code_version_test.go`.

## Where this lives

- The command wraps the daemon method `models.refresh`
  (`docs/plugin-api.json`, daemon transport, `sessions:write` scope).
- Handler: `internal/app/models_refresh.go` (`handleModelsRefresh`), walking its
  providers through the forced refresh in `internal/app/catalog_cache.go`
  (`refreshProviderCatalogForced`).
- The six-hour cache and its start-up use:
  `internal/app/catalog_cache.go` (`CatalogCacheFresh`, `modelCatalogTTL`) and
  `cmd/yazi-runtime/provider_discovery.go` (`runDiscoveryJob`).
- Proven by `TestForcedModelsRefreshBypassesAFreshCache`,
  `TestForcedModelsRefreshFailureKeepsThePublishedList`,
  `TestModelsRefreshReportsAProviderWithNoModelList`,
  `TestModelsRefreshAllCoversStoredCredentialsOnly`, and
  `TestFreshCatalogCacheSkipsStartupDiscovery` (all in
  `internal/app/models_refresh_test.go`; a bad
  `--offline` request is refused by `TestModelsRefreshRefusesOffline`, a
  concurrent refresh by `TestModelsRefreshMayRunOneRefreshPerProvider`, and the
  fall-back rule by
  `TestForcedModelsRefreshFailureKeepsTheLiveListWhenACacheExists`).

`/refresh` is a terminal-only command in the web chat's classification table
(`internal/commands/commands.go`): the wait it implies is a deadline only a
terminal session can afford today.

### A note on plugins

A plugin runs the same refresh through the generated Python facade
(`ctx.models.refresh()`), or the raw `models.refresh` host call. Without a
provider name it refreshes every provider that holds a stored credential, the
same sweep as `/refresh all`. The answer carries `refreshed`, `failed`, `models` (the count the
provider now lists) and `errors`; a plugin that wants the models themselves
reads `models.list` afterwards.
