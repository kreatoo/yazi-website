# OpenDesign

yazi can use the models of an [OpenDesign](https://open-design.ai) account and
show how much of its plan is used.

## Sign in

In the terminal type `/login opendesign`; in the web UI open Settings ›
Providers and choose **Sign in** next to OpenDesign. yazi shows a link and a
short code. Open the link in any browser, check that it shows the same code and
confirm. yazi notices by itself and loads the models.

An API key works too: choose **Add key** instead, or set it before yazi starts:

```sh
export OPENDESIGN_API_KEY=...
```

OpenDesign may refuse to show the limits to a key alone. The Usage page then says
*Sign in with the browser to see limits*; the models work either way.

Several accounts work as with every other provider, see [Accounts](accounts.md).
A browser sign-in never replaces a key you added.

If you had added OpenDesign yourself as a custom provider with the id
`opendesign`, the built-in one takes its place. yazi ignores the old entry, says
so in its log, and goes on using the key and the default model you had.

## Models

The model picker lists the chat models the account may call; image, video and
audio models are left out. **It also lists models your plan does not cover.**
OpenDesign charges those to the wallet, not to the plan.

yazi knows the context window, the answer limit and the thinking levels of the
common models (`internal/catalog/loader/opendesign.go`). For any other model it
uses what OpenDesign states and guesses nothing. A dated version such as
`deepseek-v4.1-flash-1017` counts as the model it is a version of.

## Limits and costs

The Usage page has one card per account with the plan's windows, usually **5h**
and **Week**: how much is used and when it starts again. They also feed the
warning below the message box, the usage notification and the
[quota fallback model](quota-fallback.md). yazi asks for them only while a Usage
page is open.

| The card says | It means |
|---|---|
| Sign in with the browser to see limits | the API key may not read them |
| Sign-in needs renewal | another workspace is active in OpenDesign than when you signed in; sign in again |
| Sign-in rejected | OpenDesign no longer accepts the sign-in |
| OpenDesign plan required | the account has no plan |

Costs are counted in dollars at list prices, as for OpenCode Go. A model whose
price yazi does not know has none.

## Where the keys go

They are stored in yazi's own `auth.json`. A browser sign-in gives two: one for
the models, sent only to `amr-link.open-design.ai`, and one for the limits, sent
only to `amr-api.open-design.ai`. Neither follows a redirect. yazi does not read
the login of other OpenDesign apps.

Code: `internal/auth/opendesign` (the sign-in), `internal/app/opendesign_device.go`,
`internal/usage/opendesign.go` (the limits), `internal/provider/compat` (the
requests). `TestOpenDesignSecretsNeverLeaveAllowedSurfaces` and
`TestOpenDesignProviderIsUsableBySessions` hold the last section.
