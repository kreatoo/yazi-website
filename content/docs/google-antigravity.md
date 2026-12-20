# Gemini through a Google Antigravity sign-in

The `google-antigravity` provider runs Gemini models on the quota of a Google
account's Antigravity / Gemini plan, the way Google's own Antigravity tools do.
It signs in with Google in the browser instead of an API key and talks to
Google's Cloud Code Assist service (`cloudcode-pa.googleapis.com`).

If you have a Gemini API key from Google AI Studio, the plain `google`
provider is the supported route and needs none of this.

> **Read this first.** This provider uses the sign-in that Google issues to its
> own Antigravity clients. Using it from another program is outside what Google
> intends for that sign-in, and Google may limit or suspend accounts that do.
> Use an account you are prepared to lose access to.

## Signing in

In the terminal:

```text
/login google-antigravity
```

In the web chat, pick **Google (Gemini / Antigravity OAuth)** in the sign-in
panel. Either way a Google page opens; approve it and the browser hands the
sign-in back to yazi on `http://localhost:51121/oauth-callback`. If that port is
taken, the panel says so and accepts the code pasted from the browser instead.

After sign-in yazi stores, in its `auth.json`:

- the access and refresh tokens (the access token is renewed on its own when it
  is about to expire),
- the account's Cloud Code project, plan tier and email.

If the project lookup fails at sign-in, it is logged and tried again on the
first request (`exchangeOAuthCode` in `internal/app/oauth_callback_server.go`).

## Models

The model list comes from the account itself
(`v1internal:fetchAvailableModels`), so it shows what your plan includes. yazi
offers only the Gemini chat models from it. It leaves out:

- models the plan does not include (`"disabled": true` in the list, such as the
  paid Pro models on a free account),
- image-generation and transcription models, which cannot run a chat turn,
- entries with no display name, which are internal to Google's clients (tab
  completion, routing targets such as `gemini-3.8-flash-tiered`).

The list also names one model under several ids: legacy aliases
(`gemini-2.5-flash` is listed as "Gemini 3.5 Flash Lite") and routing copies
(`gemini-4-hydrogen-tiered-high` next to `gemini-4-hydrogen-high`). yazi offers
one id per name, so the picker shows each model once. It keeps the id the
response points Google's clients at (`defaultAgentModelId`, `agentModelSorts`,
`commandModelIds` and the like), else one that is not a `tiered` copy, else the
shortest (`dedupeGeminiModels`).

Before the first list arrives, a short built-in list stands in
(`runtime/catalog/catalog.json`).

### Models published once per thinking level

Google publishes some models once per thinking level, as separate ids:
`gemini-4-hydrogen-low`, `-medium`, `-high` and `-xhigh`. The level is part of
the id, so a separate effort setting on top of it means nothing. The response's
`groupedModels` says which ids belong together. yazi offers them as one model,
`gemini-4-hydrogen` ("Gemini 4 Hydrogen"), whose effort levels are those
suffixes (`groupThinkingVariants`). A turn at effort `high` runs
`gemini-4-hydrogen-high`. With no effort set, or one the model does not have,
it runs `medium`, the default the picker shows (`resolveWireModel`). A session
already pinned to a per-level id such as `gemini-4-hydrogen-high` keeps sending
that id.

Which ids are grouped is known from the bundled list and from every live list
this daemon fetched. A group Google adds later is known once the daemon has
fetched the list again (at start-up when the cached list is older than six
hours, or with `/refresh google-antigravity`).

Other models take the usual thinking levels (low, medium, high).

Example, from the command line:

```sh
yazi --provider google-antigravity --model gemini-3-flash
```

## Limits

- yazi sends the OAuth token only to `*.googleapis.com`. A `base_url` set for
  this provider must be an `https://*.googleapis.com` address or a loopback
  address (`googleAntigravityBaseURL` in `internal/app/antigravity_signin.go`).
- Redirects are refused, so the token never follows one to another host.
- A rejected token (HTTP 401) marks the sign-in stale. Run
  `/login google-antigravity` again.
- This is a small implementation of the protocol. It sends the request fields
  the service needs for chat, tools and thinking, and nothing that
  Antigravity-specific features (credits, cascades, web search) would need.

## What proves it

- `TestStreamEnvelopeAndSSEUnwrap`, `TestModelsDropDisabledAndNonChatModels`,
  `TestModelsOfferOneModelPerNameAndLevelsAsEffort`, `TestDedupeWithoutAHint`,
  `TestStreamSendsThePerLevelModelForTheEffort`
  (`internal/provider/googleantigravity`).
- `TestGoogleAntigravityExchangeAndProviderStream`
  (`internal/app/antigravity_signin_test.go`).
- `TestPinnedSubscriptionIsNotDiscoveredAsACompatibleGateway`
  (`cmd/yazi-runtime`): starting with `--provider google-antigravity` never
  sends the token to the configured `base_url`.
- Checked by hand against the live service: model list, streaming, thinking
  levels, parallel tool calls, and tool results such as `42`.
