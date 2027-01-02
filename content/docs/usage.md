# Usage: plan limits and token totals

The **Usage** page answers two questions in one place, in the terminal and in the
browser:

- **How close am I to my plan's limits?** The ChatGPT, Claude, Antigravity and
  OpenCode Go plans, and the per-minute rate limits of the OpenAI and Anthropic API
  keys.
- **How much have I used with yazi?** Tokens and cost per provider for today, this
  week, this month or all time, with a chart of the last 30 days, a table per model
  and the sessions that used the most.

It reads only what yazi already has or what the provider tells it about your own
account. Nothing is fetched in the background: the page asks the providers' usage
endpoints only while it is open.

## Opening it

| Where | How |
| --- | --- |
| Terminal | Type `/usage`, or click the limit chip in the footer when it shows (only while the selected model is at a limit). |
| Web, sidebar | The **Usage** row under **New chat**. It took the place of the old **Plugins & skills** row, which only opened Settings › Plugins; plugins are still in Settings › Plugins and in the command palette (⌘K / Ctrl+K, *Plugins*). |
| Web, anywhere | Type `/usage` in the composer, pick **Usage** in the command palette, or click the limit chip in the composer's meta row. |

On a phone the page is the full-screen main view and the drawer closes, as for the
Specs page.

Proof: `/usage` is a built-in command, `web` mode `page` (`internal/commands/commands.go`,
`Usage` and `webModes`); the terminal opens the page in `Commands.usageOpen`
(`internal/tui2/app/commands_usage.go`, `TestUsageCommandOpensThePageWithAViewRead` in
`internal/tui2/app/usage_page_test.go`) and the web in `SlashStore` (`web/src/lib/slash.svelte.ts`,
`case 'usage'`; `/usage opens the page and puts the phone drawer away` in
`web/tests/usage_store.test.ts`). The sidebar row is in `web/src/ui/sidebar/Sidebar.svelte`
(`openUsage`), the palette entry is `action:usage` in `web/src/lib/palette.ts`. The row
replacing *Plugins & skills* and plugins staying reachable are pinned by
`the sidebar row "Usage" replaces "Plugins & skills" and puts the phone drawer away` and
`plugins stay reachable: Settings › Plugins and the palette's Plugins entry`
(`web/tests/ui_usage.test.ts`).

### Keys in the terminal

| Key | Does |
| --- | --- |
| Up / Down | move between the account cards, the model rows and the top sessions |
| Home / End | first / last row |
| Left / Right | change the period: Today · Week · Month · All time |
| s | switch the scope between *All workspaces* and *This workspace* |
| Enter | on a top session, close the page and open that session (**Deleted chats** opens nothing); on a model row in a terminal narrower than 74 columns, open or fold its details |
| r | refresh now (asks the endpoints again, see [Refresh rules](#refresh-rules)) |
| Esc | close the page |

Proof: `Usage.HandleKey` and `Usage.activate` in `internal/tui2/app/panels/usage.go`
(`usageWide = 74`); `TestUsageKeys` and `TestUsageEnterOpensASession` in
`internal/tui2/app/panels/usage_test.go`.

The web page has the same controls as buttons: the period and scope chips above
Totals, a **Refresh** button in the page header, and a click on a top session
(`web/src/ui/usage/UsagePage.svelte`).

## What the page shows

The page has three sections, with the same words in both clients.

```text
Usage

Limits
› ChatGPT plan                                                              now
    5h              ━━━━━━━━━━━━━━━─────────         62%  resets 15:40
    Week            ━━━━━━━━━━──────────────         41%  resets Mon 09:00
    Credits         1,840 left
  OpenAI API key  managed                                             2 min ago
    Requests/min    ━───────────────────────  4,812 left  of 5,000
    Tokens/min      ━━━━━───────────────────  1.62M left  of 2M
  Claude plan                                                               now
    5h              ━━━━━━━━━━━━━━━━━━━━━───         86%  resets 14:20
    7d              ━━━━━━━━━━━━━───────────         54%  resets Fri 08:00
    7d Opus         ━━━━━━━━━━━━━━━━━───────         71%  resets Fri 08:00
    7d Sonnet       ━━━━━━──────────────────         23%  resets Fri 08:00
  Anthropic API key                                                   ⠋ Loading
    Requests/min    ────────────────────────           …
  Antigravity                                                               now
    Gemini 3 Pro    ━━━━━━━━━━━─────────────         47%  resets 18:05
  Google API key                                                      1 min ago
    Limits          Not reported
    Last refusal    14:02 · retry in 38s

Totals   Today · Week · Month · All time   All workspaces · This workspace
  10.31M tokens · $8.28 · 410 calls · cache hit 79%
  ▬ Input 1.48M   ▬ Output 410k   ▬ Reasoning 230k
  ▬ Cache read 7.62M   ▬ Cache write 570k
  Provider                Tokens      Cost
  ChatGPT plan             2.14M      plan
  OpenAI API key           1.42M     $3.18
  ...
  Total                   10.31M     $8.28

Statistics   last 30 days
  Tokens per day  (a stacked column chart, one colour per kind of token)
  Model               Calls   Input  Output Cache rd   Cost  TTFT  tok/s
  gpt-5.1-codex          84    260k     90k    1.73M   plan  1.9s     74
  ...
  Top sessions
  Fix provider retries          yazi                 3.12M   $1.94
  ...
  ↑↓ move · ←→ period · s scope · Enter open session · r refresh · Esc close
```

This is the terminal page at 80 columns painted from the test fixture
(`usageFixture` in `internal/tui2/app/panels/usage_fixture_test.go`; a few rows are cut
here). `TestUsagePageMatchesTheMockupAt80` and `TestUsagePageMatchesTheMockupAt40`
(`internal/tui2/app/panels/usage_test.go`) hold the page to the approved mockup at 80
and 40 columns; at 40 the rows stack, the chart lies on its side for the last 14 days
and each model row folds. A label or value longer than the mockup's columns widens its
column instead of being cut (`TestUsageLongLabelsAndValuesFit`), and in fullscreen mode
the page takes the header picture's place with it, so iTerm2 and sixel terminals paint
its first columns (`TestAFullScreenPageReleasesTheHeaderPicture` in
`internal/tui2/app/usage_logo_test.go`). The web page draws the same answer
(`the page draws Limits, Totals and Statistics from the answer, in the contract's words`,
`web/tests/ui_usage.test.ts`).

- **Limits** - one card per account (below), each with how old its values are.
- **Totals** - for the chosen period and scope: all tokens, the billed cost, the number
  of calls, the cache hit rate, the five kinds of token, and one row per provider.
- **Statistics** - tokens per day for the last 30 days, a table per model (calls, tokens
  by kind, cost, median time to first token, median output tokens per second) and the
  five sessions that used the most tokens. The tok/s medians are the rate samples the
  footer shows: they include thinking a provider reports outside its output count, such
  as Gemini's `thoughtsTokenCount` (see [footer-statistics.md](footer-statistics.md)).

Every word and number format on the page comes from one place, the daemon's answer and
the tables in `internal/usage/report.go` (`StateLabels`, `PeriodLabels`,
`TokenKindLabels`, `ChipFor`, `ResetLabel`) and `internal/usage/format.go`, so the two
clients cannot word the same state differently.

## Where the numbers come from

There are two sources for limits, and one for totals:

1. **Reply headers.** Every reply from a provider already carries rate-limit headers.
   yazi reads them from the response it has anyway, so this costs no request at all.
   The provider clients for `openai`, `anthropic`, `google` and the ChatGPT sign-in
   (`openai-codex`) are built with a transport that looks at each reply and hands it
   back unchanged (`usageCaptureTransport` in `internal/app/usage_capture.go`; pinned by
   `TestUsageHeadersAreCapturedFromTheReplyWithNoExtraRequest` in
   `internal/app/usage_get_test.go`). Custom providers are not read.
2. **Usage endpoints.** Five accounts have numbers no header carries: weekly
   windows, credits, per-model quotas and OpenCode Go's rolling, weekly and monthly
   windows and OpenDesign's plan windows. yazi asks their usage endpoints, one
   request each (or two reads for OpenDesign), but only while a Usage page is open
   (`internal/usage/endpoints.go`, `internal/usage/opendesign.go`); OpenCode Go and
   OpenDesign have no headers at all, so their endpoints are the only source.
3. **yazi's own records.** Totals and Statistics are computed from the usage row yazi
   writes for every provider call (`usage_events` in the session store;
   `Store.UsageReport` in `internal/store/usage_report.go`).

### Per account

| Card | What it shows | From |
| --- | --- | --- |
| **ChatGPT plan** (the ChatGPT sign-in, provider `openai-codex`) | The 5-hour and weekly windows as % used with their reset time, one row per window of each **per-model limit** (`GPT-5.3-Codex-Spark 5h`, `GPT-5.3-Codex-Spark Week`), and the **credit balance** | Headers `x-codex-primary-*` and `x-codex-secondary-*` on every reply (`-used-percent`, `-window-minutes`, `-reset-at` in unix seconds, else `-reset-after-seconds`), and the same set for each per-model limit, `x-<limit>-primary-*` / `x-<limit>-secondary-*` with its name in `x-<limit>-limit-name`. The endpoint `GET https://chatgpt.com/backend-api/wham/usage`: `rate_limit.primary_window` / `secondary_window`, `additional_rate_limits` (each `metered_feature`, `limit_name` and its own `rate_limit` windows) and `credits` (`has_credits`, `unlimited`, `balance`). |
| **OpenAI API key** | **Requests/min** and **Tokens/min**, shown as what is left: `4,812 left of 5,000` | Headers `x-ratelimit-limit-*`, `x-ratelimit-remaining-*` and `x-ratelimit-reset-*` for `requests` and `tokens` (the reset is a duration such as `6m0s`). No endpoint. |
| **Claude plan** (an Anthropic sign-in token) | The 5-hour and 7-day windows; with the page open also **7d Opus** and **7d Sonnet** | Headers `anthropic-ratelimit-unified-5h-utilization` / `-5h-reset` and `-7d-utilization` / `-7d-reset` (a fraction, 0.26 is 26%). The endpoint `GET https://api.anthropic.com/api/oauth/usage`: `five_hour`, `seven_day`, `seven_day_opus`, `seven_day_sonnet` (a percent, with `resets_at`). |
| **Anthropic API key** | **Requests/min**, **Input/min**, **Output/min** as what is left | Headers `anthropic-ratelimit-{requests,input-tokens,output-tokens}-{limit,remaining,reset}` (the reset is an RFC 3339 time). No endpoint. |
| **Antigravity** (the Google Antigravity sign-in) | One row per model with a quota, as % used, with its reset time | The endpoint `POST <Antigravity endpoint>/v1internal:fetchAvailableModels` with your project: each model's `quotaInfo.remainingFraction` and `resetTime`. Google reports what is **left**; yazi shows what is **used** (1 − remaining). A quota with a reset time and no fraction is used up. No headers. |
| **Google API key** | **Limits · Not reported**, and the last time Google refused a call with its retry time: `Last refusal 14:02 · retry in 38s` | Google sends no limit headers. A `429` reply's `Retry-After` header, or the `retryDelay` of the body's `google.rpc.RetryInfo`, becomes the refusal (at most a week). |
| **OpenCode Go** (provider `opencode-go`) | **5h**, **Week** and **Month** windows, as % used with their reset times; a rate-limited window reads `100%` | The endpoint `GET https://opencode.ai/zen/go/v1/usage` with the stored `opencode-go` key: `usage.rolling`, `usage.weekly` and `usage.monthly`, each with `status` (`ok`, `rate-limited`, or omitted as `ok`), `percent` (0–100) and `resetsAt` (RFC 3339). A `rate-limited` window reads as 100% used whatever `percent` says (even when it is absent or lower). A missing, null or malformed window is skipped on its own; an unknown status or a missing or malformed percent skips that window; a malformed or wrong-typed `resetsAt` drops only the reset; an answer with no readable window at all is **Unexpected answer** and keeps the old values. No headers. |
| **OpenDesign** (provider `opendesign`) | **5h** and **Week** windows (labels follow `durationSeconds`), as % used with their reset times; one card per yazi account | `GET https://amr-api.open-design.ai/api/v1/workspaces/current` then `GET .../workspaces/<id>/billing/preflight` (with a `?modelId=` fallback when the first read has no usable window). A browser-signed account uses the stored control key and its stored workspace/member; an API-key account tries the same reads with the key as bearer. Each window needs positive integer `durationSeconds`, digit-string `usedCredits`/`limitCredits`/`remainingCredits` with `limit > 0` and `remaining <= limit`, and a null or valid `resetsAt`; a bad window is dropped, and no readable window is **Unexpected answer**, never `0%`. No headers. |

Proof: the header families and their units are in `ParseReply` and its helpers in
`internal/usage/headers.go`, tested with recorded header sets, missing and malformed
values included, by `TestParseReplyWindows`, `TestParseReplyWithoutRelevantHeaders`,
`TestParseReplyGoogleRefusal` and `TestParseReplyCapsRetryAfter`
(`internal/usage/headers_test.go`). The endpoints and their shapes are in
`ChatGPTEndpoint`, `ClaudeEndpoint`, `AntigravityEndpoint` and `OpenCodeGoEndpoint`
(`internal/usage/endpoints.go`), tested by `TestChatGPTEndpointFetch`,
`TestChatGPTUsageShapes`, `TestClaudeEndpointFetch`, `TestAntigravityEndpointFetch`,
`TestOpenCodeGoEndpointFetch`, `TestOpenCodeGoRecordedShapes`
(`internal/usage/endpoints_test.go`) and `TestOpenDesignEndpointBrowserWindowsAndLabels`,
`TestOpenDesignEndpointFallsBackToModelScopedPreflight`,
`TestOpenDesignEndpointAPIKeyAcceptedAndRefused`,
`TestOpenDesignEndpointBadAnswersAndHostGuard` (`internal/usage/opendesign_test.go`). The Google refusal's body is read only on a 429,
at most 64 KiB, and put back so the provider still reads the whole body
(`usageRefusalPeek`, `internal/app/usage_capture.go`).

**OpenCode Go's 401, 403 and unreadable answers.** A `401` or `403` whose body is
OpenCode's own JSON error (`AuthError` for a missing or unknown key, `EntitlementError`
for no OpenCode Go plan) is an `AbsentError`. With no earlier numbers the account is left
out of the Usage page. Once the card has numbers, it keeps them and
reads **Unavailable** with **Sign-in rejected** (401) or **OpenCode Go plan required**
(403). A non-JSON 401/403 — an HTML proxy or WAF page, plain text or another JSON error
— is **Unexpected answer** and keeps the old values too. An unreadable `200` (malformed
JSON, no `usage` object, or no readable window) is also **Unexpected answer** and never
wipes good data; a wrong-typed or malformed `resetsAt` drops only the reset. The fixed
phrase, never a URL, token, response body or server message, is all a client sees.
Proof: `OpenCodeGoEndpoint.Fetch`, `isOpenCodeGoErrorBody`, `AbsentError` and
`parseOpenCodeGoUsage` (`internal/usage/endpoints.go`), `usageTracker.finishFetch`
(`internal/app/usage_state.go`); `TestOpenCodeGoEndpointAbsentStatuses`,
`TestOpenCodeGoRecordedShapes` and `TestOpenCodeGoBadResetDropsOnlyTheReset`
(`internal/usage/endpoints_test.go`); `TestOpenCodeGoAbsentStatusesLeaveTheAccountOut`,
`TestOpenCodeGoRejectedAfterAnswerKeepsWindowsUnavailable` and
`TestOpenCodeGoMissingAndMalformedWindows` (`internal/app/usage_get_test.go`).

**OpenDesign's 401, 403 and API-key refusal.** A browser-signed account signs in
with a control key: a `401` reads **Sign-in rejected**, a `403` reads
**OpenDesign plan required**, an active workspace/member identity different
from sign-in reads **Sign-in needs renewal** (signing in again refreshes it),
and an unreadable answer is **Unexpected answer**. An API-key account asks the
same two reads; a `401` or
`403` reads **Sign in with the browser to see limits** and is not asked again
until the key changes or yazi restarts. The card exists only while an
`opendesign` credential is stored or `OPENDESIGN_API_KEY` is set; yazi never reads
`~/.amr/config.json`. Proof: `OpenDesignEndpoint` and `parseOpenDesignPreflight`
(`internal/usage/opendesign.go`), `Service.usageFetcher` and
`Service.openDesignAPIKeyRefused` (`internal/app/usage_get.go`,
`internal/app/opendesign.go`); `TestOpenDesignEndpointBrowserAuthReasonsAndIdentity`
(`internal/usage/opendesign_test.go`) and the OpenDesign tests in
`internal/app/opendesign_device_test.go`.

**OpenCode Go's dollar allowance is not read.** OpenCode Go chat replies carry no usage
windows in headers, and the inference API adds `usage.opencode.allowance` (a dollar
amount toward the monthly limit) to the final usage object. It has no window id, used
percent or reset time, so it cannot fill a window row, and yazi's provider code does not
parse it (`internal/provider/openai/openai.go` and `internal/provider/codex/stream.go`
read only the token counts; see the note in `internal/usage/endpoints.go`). The card's three windows come only from the
usage endpoint (`TestOpenCodeGoUsageEndpointThroughTheDaemon`, `internal/app/usage_get_test.go`).

**Per-model windows.** Some ChatGPT plans have extra caps for one model, each with its
own 5-hour and weekly window. yazi shows them on the ChatGPT card after the plan's own
windows, named "<limit name> <window>" and sorted by name. Each window's id is
`model:<metered feature>/<slot>` (for example `model:codex_bengalfox/primary`): the
metered feature is the backend's own id for the limit, while the limit name is only
display text, so a renamed model keeps its window, its chip and the notifications
already sent for it. A reply's `x-codex-bengalfox-*` headers and the endpoint's
`metered_feature: "codex_bengalfox"` name the same window, so the newer value wins as
for any other window; when a reply spells one family two ways (`x-codex-bengalfox-*`
and `x-codex_bengalfox-*`), the first in alphabetical order is read, on every reply.
They count for the footer chip and the "Usage limits" notification like the 5-hour and
weekly windows. A limit name and an Antigravity model name are server text: escape
sequences and control characters are removed, a name is cut so the whole label fits 64
characters, an id longer than 128 bytes is dropped, and a card shows at most 32
per-model windows (yazi looks at no more than 128 entries of the endpoint's list, and
reads no per-model headers from a reply with more than 256 `x-` headers or more than
64 KiB of headers). Proof: `chatGPTModelWindows` and `codexHeaderWindows`
(`internal/usage/endpoints.go`, `internal/usage/headers.go`), tested by
`TestChatGPTUsageModelLimits`, `TestParseReplyCodexModelLimitFamilies`,
`TestCodexFamilyCollisionIsDeterministic`, `TestChatGPTModelEntriesAreCapped` and
`TestCodexModelFamiliesAreBounded`; the field names follow codex-rs
(`codex-rs/codex-backend-openapi-models/src/models/additional_rate_limit_details.rs`).

**ChatGPT window ids follow the slot.** Every ChatGPT window, the plan's own and a
per-model one, is keyed by the slot the backend reports it in, `primary` or
`secondary`; the label says its length (`5h`, `Week`, `2h`, or `Primary`/`Secondary`
when the length is not given). The reply headers may leave the length out while the
endpoint always gives it, so an id built from the length would show one window twice.
Proof: `codexWindow` (`internal/usage/headers.go`), tested by
`TestCodexHeaderAndEndpointShareIDs` with and without the length on either side.

**Per-minute caps.** A ChatGPT window shorter than an hour (`1m`) is a per-minute cap:
it is shown with its used share but never raises the footer chip or the "Usage limits"
notification (`Window.CountsForLimits`, `internal/usage/report.go`;
`TestCodexSubHourWindowsAreRate`, `TestChipCountsOnlyHourLongWindows`).

**The usage requests identify as the chat requests do.** The ChatGPT and Claude usage
endpoints are asked with the same sign-in token as the chat requests, so they carry the
same client identity at the same version: the ChatGPT request sends the Codex
provider's `User-Agent` and `originator`, the Claude request the Claude Code
`User-Agent` a Claude plan chat request sends. The version is the one yazi looks up
once a day for the chat requests (the Codex CLI and Claude Code releases), or the
release built into yazi when that lookup has no answer. Proof:
`TestUsageRequestsIdentifyAsTheProvider` (`internal/usage/endpoints_test.go`) captures a
chat request and a usage request and compares them. The OpenCode Go request sends the
same `User-Agent: yazi` its chat requests send (`OpenCodeGoEndpoint.Fetch` in
`internal/usage/endpoints.go`; `internal/provider/compat/compat.go`).

A value that is missing, malformed or out of range is dropped on its own and never
turns into an error; a percent is clamped to 0-100. A percent worked out from a fraction
(Antigravity's remaining share, Claude's utilization headers) is rounded to a millionth
of a percent before anything rounds it down, so a remaining 0.9 reads 10% used, not 9%
(`percent` in `internal/usage/headers.go`; `TestFractionPercentsFloorToTheIntendedValue`
in `internal/usage/fraction_percent_test.go` checks all 101 two-digit fractions). When the endpoint and the headers
both report a window, the newer value wins (`usageTracker.windowsLocked`,
`internal/app/usage_state.go`). A window whose reset time has passed reads 0%: it is a
new window (`Window.Effective`, `internal/usage/report.go`).

**Which accounts appear.** Only accounts with something to show are listed. A plan with
no sign-in is left out, and so is any account with no windows, credits or refusal yet
(for example before its first reply or endpoint answer). A signed-in plan that is
still **Loading** stays listed, and an **Unavailable** account stays listed with its
reason (and any windows it still knows). The list can therefore be empty; when no
account is left, neither client draws the Limits section — no heading and no blank
lines — while Totals and Statistics still appear. An API-key card appears only while a
key is set. The Anthropic credential decides between the two Anthropic cards: a Claude
sign-in token is the Claude plan, any other key is the Anthropic API key. Sign in or
change a key in **Settings › Providers** (the terminal's `/login` opens the same
providers panel). Proof: `usageAccountShown` and `Service.usageReport` in
`internal/app/usage_get.go`; `TestUsageAccountHidingRuleEveryState`,
`TestUsageEndpointIsFetchedOnlyFromAnOpenView` and
`TestOpenCodeGoAbsentStatusesLeaveTheAccountOut` (`internal/app/usage_get_test.go`);
the terminal's `TestUsageEmptyAccountsHaveNoLimitsSection` and
`TestUsageMixedAccountsWithOpenCodeGo` (`internal/tui2/app/panels/usage_test.go`); the
web's `no accounts: the Limits heading and section are not drawn; Totals still is` and
`a not-signed-in card from an old daemon is harmless and offers no Sign in; a loading
card a skeleton; the managed tag` (`web/tests/ui_usage.test.ts`). For the headers,
`TestUsageCaptureTransportPicksTheAccount` (the account is chosen from which header
the request carried, `Authorization` or `x-api-key`, never from its value).
Settings › Providers is `ProvidersSection.svelte` in `web/src/ui/settings/`, opened by
`/login` from `web/src/lib/slash.svelte.ts`; the terminal `/login` panel is
`internal/tui2/app/commands_login.go`.

### Card states

| The card says | Meaning |
| --- | --- |
| `now`, `2 min ago`, `3 h ago` | Fresh: the values shown are the newest yazi has, read that long ago. |
| `Limits · Not reported` | Fresh, and the provider has reported no limit yet: a listed account with credits or a refusal but no window (an account with nothing at all is left out). |
| `Loading` | A usage endpoint is being asked and nothing is known yet. |
| `Unavailable` and a short reason | The endpoint failed or answered something yazi cannot read. Windows already known stay on the card under the reason. |
| `Rate limited · next try 14:32` | A 429 back-off is running: a note under the windows when the card has values, or the reason when it has none. See [When an endpoint answers 429](#when-an-endpoint-answers-429). |
| `Not signed in` | A plan with no sign-in. A current daemon leaves it out; an older daemon can still send it, and both clients show the words with no **Sign in** button. |
| `managed` (a tag next to the name) | The key comes from the installation, not from `/login`: the `api_key` in `config.json` (home-manager) or `--api-key` for the configured provider, or `OPENAI_API_KEY` when the configured provider is `openai`. |

The reasons are fixed phrases, with one timed exception: **Network error** (also a
timeout), **Unexpected answer** (an unknown shape, an unreadable 200, a non-OpenCode
401/403, a redirect or a body over 1 MiB), **Sign-in needs renewal**, **Sign-in
rejected**, **OpenCode Go plan required** (OpenCode Go's JSON-error 401/403 on a card
that already has numbers), **OpenDesign plan required** and **Sign in with the browser
to see limits** (OpenDesign's browser and API-key refusals), **Quota endpoint returned 404** (other non-2xx statuses) and
the 429 line `Rate limited · next try 14:32` as the reason of a card with no values
(see [When an endpoint answers 429](#when-an-endpoint-answers-429)). They never contain
a URL, a header value, a token, a response body or a server message. Proof: `FetchError`
and `StatusReason` (`internal/usage/endpoints.go`), `TestEndpointErrorsAreFixedPhrases`,
`TestUsageEndpointFailureIsUnavailableWithAFixedReason`,
`TestOpenCodeGoEndpointAbsentStatuses` (`internal/usage/endpoints_test.go`),
`TestOpenCodeGoRejectedAfterAnswerKeepsWindowsUnavailable` and
`TestUsageRateLimitRetryAfterBacksOffAndNotes` (`internal/app/usage_get_test.go`); the
card wording `TestUsageCardStates` and `TestUsageNoteBelowWindowsAt80And40`
(`internal/tui2/app/panels/usage_test.go`) and
`loading, unavailable, not signed in and "Not reported" say so in the contract's words`
(`web/tests/usage.test.ts`). `managed` is `pinnedAPIKey`
(`internal/app/provider_credentials.go`) read by `Service.usageCredentials`;
`OPENAI_API_KEY` is copied into the configured key only for the `openai` family
(`internal/config/config.go`); `TestUsageHeadersSurviveARuntimeReload` checks a
config.json key reads `managed`.

**The endpoints are undocumented.** `wham/usage`, `/api/oauth/usage`,
`fetchAvailableModels` and OpenCode Go's `/zen/go/v1/usage` are what the providers' own
clients use, not public APIs, and the `anthropic-ratelimit-unified-*` headers are
undocumented too. They can change or
disappear without notice. When one does, its card says **Unavailable** with a reason,
the header values (if any) stay, and nothing else breaks: there is no error dialog.
The sources each parser follows are named at the top of `internal/usage/headers.go` and
`internal/usage/endpoints.go`.

## Refresh rules

- **Headers:** read on every reply, at no extra request. A client with the page or the
  chip showing gets the new values without reopening anything.
- **Endpoints:** asked only by a read that comes from an open Usage page (`usage.get`
  with `view: true`). An answer is reused for **60 seconds**. The refresh key (`r`, or the
  web **Refresh** button) ignores that, but one account is still asked at most once
  every **10 seconds**. Each request has a **20 second** deadline, and only **one fetch
  per account** runs at a time. `usage.get` never waits for a provider: it answers at
  once and the card shows *Loading* until the fetch lands. OpenCode Go follows the same
  rules: it is asked with the stored `opencode-go` key, only while a view is open, with
  one request in flight, 60 s reuse, a 10 s refresh gap and a 20 s deadline
  (`TestOpenCodeGoUsageEndpointThroughTheDaemon`, `internal/app/usage_get_test.go`;
  `TestOpenCodeGoEndpointBodyLimitAndContext`, `internal/usage/endpoints_test.go`).
  OpenDesign follows the same view-only rules with a 15 s timeout per
  control-plane request inside the 20 s fetch deadline; it asks once per account
  and tries the `?modelId=` preflight only when the first read has no window
  (`TestOpenDesignUsageBrowserWindowsChipAndFallback`,
  `TestOpenDesignUsageAPIKeyAcceptedRefusedAndNotAskedAgain`,
  `internal/app/opendesign_device_test.go`). A
  429 from any endpoint overrides the 60 s and 10 s rules: that account is not asked
  again until its next-try time (see [When an endpoint answers 429](#when-an-endpoint-answers-429)).
- **While the page is open** both clients read again every 60 seconds and on every
  hint; the timer stops when the page closes.
- **The hint:** after a reply changed a record, a fetch finished or a usage row was
  written, the daemon broadcasts `usage_changed` (no payload), at most once every **2
  seconds**; a burst becomes one hint now and one trailing hint.
- **The chip** reads `usage.get` without `view`, naming the selected model, on
  connect, on every hint and whenever the selected model changes: header records and
  cached endpoint answers only, no request to a provider and no database query. With
  no model selected (no session yet) it reads nothing and shows nothing.
- **No background polling.** With no Usage page open, no endpoint is ever asked.

Proof: `usage.EndpointTTL` and `usage.HintInterval` (`internal/usage/report.go`);
`usageRefreshGap`, `usageFetchTimeout`, `usageTracker.startFetch` and
`usageTracker.changed` (`internal/app/usage_state.go`); `Service.usageReport`
(`internal/app/usage_get.go`). Tests: `TestUsageEndpointIsFetchedOnlyFromAnOpenView`
(no request without a view, one in flight, 60 s reuse, the 10 s refresh gap),
`TestUsageEndpointFetchHasADeadline`, `TestUsageChangedIsCoalesced`
(`internal/app/usage_get_test.go`); the clients' minute timer and hint:
`TestUsagePageRereadsEveryMinuteOnlyWhileOpen`, `TestUsageChangedRereadsAnOpenPage`,
`TestUsageChangedEventReadsTheChip` (`internal/tui2/app/usage_page_test.go`) and
`every 60 s while open; the timer stops and nothing is sent once the page is left`,
`usage_changed with the page closed reads the chip with no view, with no conversation open`
(`web/tests/usage_store.test.ts`); the web bridge relays the hint:
`TestAPIBridgeRelaysUsageChanged` (`internal/remoteui/api_usage_test.go`).

### When an endpoint answers 429

Anthropic's `/api/oauth/usage` rate-limits per account, so Claude Code sessions on the
same account share the cap, and asking too often would keep the Claude card down for
those sessions too ([anthropics/claude-code#31021](https://github.com/anthropics/claude-code/issues/31021),
[#77477](https://github.com/anthropics/claude-code/issues/77477)). yazi therefore
backs off instead of retrying.

- **After a 429 from any usage endpoint** — ChatGPT, Claude, Antigravity or OpenCode
  Go — that account is not asked again before its next-try time. A readable positive
  `Retry-After` (seconds or an HTTP date) is clamped to **30 seconds–15 minutes**;
  when it is missing, zero or unreadable the wait per account goes **2, 4, 8, 15 and
  15 minutes** for consecutive 429s. A good answer resets the wait to the first step.
  Once the next-try time has passed the account may be asked again.
- **Every way of asking is blocked during the back-off:** the open page's view read,
  a manual refresh (`r` in the terminal, the web **Refresh** button) and the re-read
  a `usage_changed` hint triggers all go through `usageTracker.startFetch`, which
  makes no request before the next-try time. (The chip's read without `view` never
  asks a provider anyway.)
- **Reply headers keep updating the windows meanwhile:** a reply's headers still
  update that account's windows during the back-off, at no endpoint request.
- **The card.** With values — windows from an answer or headers, credits or a last
  refusal — it stays **Fresh** and shows one dim note below the windows,
  `Rate limited · next try 14:32` (the daemon's local time, formatted like a reset
  time), with no **Unavailable** reason. With no values it reads **Unavailable** with
  that same line as its reason and no note, so the two never repeat each other.
- **Not kept across a restart.** The back-off and its step count live in the running
  daemon's memory only; a daemon restart forgets them, so the next open view may ask
  again at once.

Proof: `FetchError.RateLimited` and `FetchError.RetryAfter`, `rateLimitError` and
`sendStatus` (`internal/usage/endpoints.go`); `usageRateLimitWait`, `usageRateLimitDelay`,
`usageTracker.startFetch` and `usageTracker.finishFetch` (`internal/app/usage_state.go`);
`usageRateLimitedNote`, `usageAccountHasValues` and `Service.usageReport`
(`internal/app/usage_get.go`). Tests: `TestEndpoint429CarriesRetryAfter`
(`internal/usage/endpoints_test.go`); `TestUsageRateLimitRetryAfterBacksOffAndNotes`,
`TestUsageRateLimitKeepsValuesFreshAndNotes`, `TestUsageRateLimitKeepsHeaderValuesFresh`,
`TestUsageRateLimitBacksOffExponentiallyAndResetsOnSuccess` and
`TestUsageRateLimitClampsRetryAfter` (`internal/app/usage_get_test.go`); the terminal
note `TestUsageNoteBelowWindowsAt80And40`, `TestUsageNoteAbsentIsHarmless` and
`TestUsageNoteCleansControlCharacters` (`internal/tui2/app/panels/usage_test.go`); the
web `loading, unavailable, not signed in and "Not reported" say so in the contract's
words`, `a 429 note sits after the windows (or Not reported) and before Credits and
Last refusal, in the daemon's exact words` and `a rate-limited unavailable card puts
the words in Reason and has no note to repeat them` (`web/tests/usage.test.ts`), and
`the page draws Limits, Totals and Statistics from the answer, in the contract's
words` and `a note line sits after the windows and before Credits/Last refusal, and on
an unavailable card with no values` (`web/tests/ui_usage.test.ts`). The back-off lives
on `usageRecord` in `usageTracker.records` (`internal/app/usage_state.go`), not in a
state file.

### Reading it yourself

`usage.get` is a daemon method for you (the user) only: plugins cannot call it, and
the web page reaches it through one bridge entry that passes only the six named
fields (`view`, `refresh`, `period`, `workspace`, `provider`, `model`, `reasoning`). From a shell, through `yazi rpc`
(it reads one JSON-RPC request per line; when its input ends it stops reading but waits
for every call it already sent to answer before it exits, and Ctrl-C still cancels them -
`TestRPCAnswersCallsStillRunningAtEndOfInput` and
`TestRPCCancelStillCancelsCallsAfterEndOfInput` in `cmd/yazi-runtime/automation_eof_test.go`):

```sh
# The chip's read for the selected model: limits only, no provider request, no totals.
# "chip" is set only while a plan window that stops this model is at its limit.
echo '{"jsonrpc":"2.0","id":1,"method":"usage.get","params":{"provider":"google-antigravity","model":"gemini-3-flash"}}' | yazi rpc

# A model with one quota per thinking level also names the level it runs.
echo '{"jsonrpc":"2.0","id":1,"method":"usage.get","params":{"provider":"google-antigravity","model":"gemini-4-hydrogen","reasoning":"high"}}' | yazi rpc

# Without provider and model, "chip" is the old any-account chip (80% or more).
echo '{"jsonrpc":"2.0","id":1,"method":"usage.get","params":{}}' | yazi rpc

# What the open page reads: totals and statistics for this week, all workspaces.
# Note: view:true may start an endpoint fetch for each signed-in plan.
echo '{"jsonrpc":"2.0","id":1,"method":"usage.get","params":{"view":true,"period":"week"}}' | yazi rpc
```

The answer is `{accounts, chip, totals, statistics, generated_at}`; `accounts` is `[]`
when no account has anything to show, and `totals` and `statistics` are `null` without
`view`. The shape is `Report` in `internal/usage/report.go`, frozen by
`TestReportJSONShapeIsFrozen`; `TestUsageAccountHidingRuleEveryState` checks the empty
answer. Proof of the
access rules: `TestUsageGetIsUserOnly` (`internal/app/usage_get_test.go`, the generated
`docs/plugin-api.json` lists it `user-only`), `TestUsageGetIsOneDispatchEntry`,
`TestUsageGetForwardsTheNamedFieldsAndNoSession` and `TestUsageGetRefusesUnknownKeys`
(`internal/remoteui/api_usage_test.go`), `TestUsageGetRefusesUnknownFieldsAndBadValues`.

## Privacy and security

- **A sign-in token goes only to its own host.** Before a token is sent, the endpoint
  URL must be `https://chatgpt.com`, `https://api.anthropic.com`, an `https` host under
  `googleapis.com`, or `https://opencode.ai`, or a loopback address (for tests and local
  proxies). A URL with credentials, a query or a fragment is refused. The OpenCode Go
  key therefore goes only to `https://opencode.ai`: its base is not configurable in
  production (`openCodeGoUsageBase`, `internal/app/usage_get.go`), and a foreign,
  plain-`http` or credential-bearing base is refused before the key is even read
  (`allowedBase`, `OpenCodeGoEndpoint.Fetch`, `internal/usage/endpoints.go`;
  `TestEndpointRefusesForeignHosts`, `TestEndpointDefaultURLs`,
  `TestOpenCodeGoEndpointRefusesForeignHosts`, `TestOpenCodeGoEndpointDefaultURL`).
- **No redirects.** net/http would replay the `Authorization` header on a redirect, so
  every endpoint request refuses all of them and reads as *Unexpected answer*
  (`sendStatus`; `TestEndpointRefusesRedirects`, `TestOpenCodeGoEndpointRefusesRedirects`).
- **Bounded.** One request, no retries, a 1 MiB body limit (`maxEndpointBody`;
  `TestEndpointBodyLimit`, `TestOpenCodeGoEndpointBodyLimitAndContext`), a 20 s deadline,
  and a cancelled context stops it (`TestEndpointRespectsContext`).
- **Nothing sensitive is logged or returned.** A failed fetch logs one line with the
  account id and the fixed phrase (`usageTracker.finishFetch`,
  `internal/app/usage_state.go`); the answer carries only the fixed phrase
  (`TestUsageEndpointFailureIsUnavailableWithAFixedReason` checks the URL, the body, a
  response header and the token are absent). An OpenCode Go JSON-error `401` or `403`
  with no prior answer is an `AbsentError` that logs no line; once a card has numbers it
  keeps them and its fixed reason (`Sign-in rejected` or `OpenCode Go plan required`) is
  what reaches the client — never the URL, token, body or server message
  (`TestOpenCodeGoEndpointAbsentStatuses` and
  `TestOpenCodeGoRejectedAfterAnswerKeepsWindowsUnavailable` check those are absent).
  A broken credential file is logged once, without its contents (`usageCredentials`).
- **Provider text is cleaned.** Antigravity's model names are the only server text that
  reaches the page: terminal escape sequences, control and invisible characters are
  removed, names are cut to 64 characters, ids to 128 bytes, and at most 32 models are
  kept (`cleanLabel`, `parseAntigravityModels`; `TestAntigravityModelsAreSanitised`). The
  terminal cleans every string again before painting (`TestUsagePageCleansControlCharacters`,
  `TestUsageChipCleansControlCharacters`).
- **The security review** (spec task V6) also pinned: a token is read under the runtime
  gate so a concurrent reload cannot race it (`TestUsageFetchTokenWaitsForTheRuntimeGate`,
  `TestUsageDelayedFetchVersusReload`); a reset time beyond the year 9999 is dropped
  instead of breaking every answer (`TestUsageResetBeyondYear9999IsDropped`,
  `TestParseReplyDropsUnmarshalableResets`, `TestEndpointsDropUnmarshalableResets`); the
  number formats survive extreme values (`TestFormatExtremes`); a daemon that fails to
  start stops its usage worker (`TestFailedNewStopsTheUsageTracker`); migration 035 stays
  fast with many forks (`TestMigration035BackfillPlanIsIndexed`).

## The footer chip

The chip tells you that **the model you have selected cannot answer right now**
because one of its plan limits is used up. It shows only then: a full limit of a
model you are not using (an Antigravity Gemini quota while you run Claude) shows
nothing. It appears in the terminal's footer, after the subagent counters, and in
the web composer's meta row. Clicking it opens the Usage page.

In the terminal footer:

```text
● 0 · ◐ 0 · ○ 300 · Antigravity Gemini 3 Flash 100% until Sat 18:02
● 0 · ◐ 0 · ○ 300
```

The first line is a session on Antigravity's Gemini 3 Flash with that quota used up;
the second is any other moment.

- **Which limits count for a model.** Every plan window of the selected model's
  provider that covers the whole account (the 5-hour, weekly, 7-day and month
  windows, and OpenCode Go's `5h`, `Week` and `Month`) stops every model of it. A
  per-model quota stops only its own model: Antigravity's quotas match by model id,
  ChatGPT's per-model limits by their name (`GPT-5.3-Codex-Spark 5h` stops
  `gpt-5.3-codex-spark`). **Per-minute API limits never raise the chip**; they are
  on the page only.
- **Thinking levels with their own quota.** Antigravity runs some models as one
  quota per level: `gemini-4-hydrogen` is `Gemini 4 Hydrogen (High)`,
  `(Medium)`, `(Low)` and `(XHigh)` on the Usage page. Only the quota of the level
  the session runs counts, the one in the footer (`:high`); with no level, the
  model's medium quota counts, like the provider does. Changing the level reads
  the chip again.
- **Only at the limit.** The chip shows at **100%**, in the error colour, and names
  the reset time: `Claude 5h 100% until 14:20`, `OpenCode Go Month 100% until Dec 31`.
  The page still shows every window's share, and the "Usage limits" notification
  still warns at 80%.
- `+N` says how many other windows that stop the same model are full too:
  `ChatGPT 5h 100% until 15:00 +1`.
- A window whose reset time has passed no longer counts. A plan you are not signed in
  to never shows.
- The selected model and its thinking level are the open session's; on the web
  landing page they are the composer's pick. Changing the model reads the chip again at once, wherever it was
  changed: a terminal attached to the same session follows a switch made in the web
  chat, and the other way round.
- Both clients show the daemon's own text, so they say the same thing. The one
  difference: on a terminal footer too narrow for it, ` until 14:20` is dropped first.

Limits of the matching:

- ChatGPT reports a per-model limit under a billing name (`codex_bengalfox`), so it
  can only match by its display name. When that name is not the model id written
  with spaces (`Codex Spark` for `gpt-5.3-codex-spark`), a full per-model limit
  shows no chip; the plan's own `5h` and `Week` windows still do.
- Antigravity lists some models more than once under one name (routing copies such
  as `gemini-3-flash-tiered`). Every quota with the selected model's name counts for
  it, so a full copy shows the chip even if the copy has a quota of its own.

The clients send the selected model as `provider`, `model` and `reasoning` in
`usage.get`; the
daemon then words the chip with `ChipForModel`. A request without them gets the older
any-account chip (`ChipFor`: any plan window at 80% or more), which the clients no
longer use.

Proof: `ChipForModel` and `windowStopsModel` (`internal/usage/report.go`) with
`TestChipForModelOnlyForTheSelectedModelsProvider`, `TestChipForModelWaitsForTheLimit`,
`TestWindowStopsModel`, `TestChipForModelCountsTheQuotaOfTheLevelItRuns` and
`TestRequestValidatesTheSelectedModel`
(`internal/usage/chip_model_test.go`); `ChipFor` with `TestChipThresholds`,
`TestChipIgnoresPerMinuteLimits`, `TestChipPicksHighestAndCountsOthers` and
`TestOpenCodeGoChipThresholds` (`internal/usage/report_test.go`); the terminal:
`Status.limitChipText` (`internal/tui2/app/root_status.go`) and the tests in
`internal/tui2/app/usage_page_test.go`; the web: `web/src/ui/composer/UsageChip.svelte`,
the seat in `web/src/lib/usage.svelte.ts` and `web/tests/usage_store.test.ts`,
`web/tests/ui_usage.test.ts`, `web/tests/usage.test.ts`.

## Totals and statistics

### Kinds of token

The five kinds never overlap, so they add up to the total:

- **Input** excludes cache reads and cache writes.
- **Output** excludes reasoning; **Reasoning** is shown on its own.
- **Cache read** and **Cache write** are the cached input.
- **Cache hit** is cache read ÷ all input (input + cache read + cache write); `—` when
  there was no input.

Proof: `TokenKinds` and `Kinds.CacheHit` (`internal/usage/report.go`),
`TestCacheHitIsCacheReadOverAllInput`; the SQL kinds `usageKindOutput` and friends in
`internal/store/usage_report.go`; `TestUsageReportTotalsPerKindProviderAndPeriod`
(`internal/store/usage_report_test.go`).

### Cost and "plan"

Cost is what yazi priced per token. A call made on a subscription (the ChatGPT sign-in,
the Antigravity sign-in, or Anthropic with a Claude sign-in token) costs nothing extra,
so its cost reads **plan** and it adds $0 to the total. A provider or model row reads
**plan** when every one of its calls was on a plan.

**OpenCode Go calls are billed in dollars, everywhere.** Its Limits card is still a plan
card — its `5h`, `Week` and `Month` windows raise the chip and notify like any other
plan window (`AccountInfo.Plan` in `internal/usage/report.go`) — but its calls are never
marked **plan**: they bill at catalog prices in *By provider*, per-model rows, sessions,
the footer, `/context` and the context panel. yazi cannot tell which OpenCode Go calls
fell inside the plan, so it does not mark any of them free (`AccountInfo.CostsPlan` is
false for `opencode-go`; `usagePlanCall` in `internal/app/usage_get.go` excludes it).
Proof: `TestOpenCodeGoCallIsBilledInDollarsAndCardStillRaisesChip` and
`TestUsagePlanIsRecordedAtWriteTime` (`internal/app/usage_get_test.go`);
`TestAccountOrderMatchesTheMockup` (`internal/usage/report_test.go`) checks `Plan` true
and `CostsPlan` false for `opencode-go`.

Whether a call was on a plan is recorded with the call (`Service.usagePlanCall`,
`internal/app/usage_get.go`; `TestUsagePlanIsRecordedAtWriteTime`). Rows from before
this feature are decided by provider when the store is upgraded (migration 035):
`openai-codex` and `google-antigravity` rows are plan; an old `anthropic` row cannot tell
a sign-in from a key and stays billed (`internal/store/migrations/035_usage_report.sql`;
`TestMigration035BackfillsPlanAndCopies`). The Claude plan and the Anthropic API key are
separate rows in *By provider* (`TestUsageReportAnthropicPlanAndBilledAreTwoAccounts`).
OpenCode Go rows are billed in dollars, and custom providers get a row each, under their
display name.

**OpenDesign calls are billed in dollars too.** Its Limits card is a plan card and
its windows raise the chip and notify like OpenCode Go's, but its calls are never
marked **plan** (`usagePlanCallFor` excludes it; `quotaPlanAccount` maps it to the
OpenDesign card). A model is priced only when yazi's catalog already knows the
same model id's list price from another provider; an unknown price stays
unpriced rather than guessed.

The same rule holds wherever yazi shows one session's cost, not only on this page. Each
usage row still stores what the call would cost at API prices (the catalog price, since
every answer is priced when it is recorded); for a plan call that number is shown apart,
never added to the money:

| Calls in the session | Cost shown | API price of the plan calls |
| --- | --- | --- |
| none on a plan | `$0.42` (as before) | - |
| some on a plan | `$0.42 + plan` (the $0.42 is the billed calls only) | `At API prices: $3.40` |
| all on a plan | `plan` | `At API prices: $3.40` |

Where: the terminal footer and the session picker's cost column show the first column;
the picker's header shows both for the highlighted session (the footer has no room for
details). The web's context-ring panel under the composer shows *Cost this session* with the API price as
its hover title and as a dim line under it. `/context` prints `Total: plan` or
`Total: $1.5000 + plan` (by default; see [Session cost](#session-cost)) and an
`At API prices:` line. The roster totals count billed
money only. See [footer-statistics.md](footer-statistics.md#sessions-on-a-plan).
Proof: `UsageSummary.Plan` and `SessionCost` (`internal/store/usage.go`;
`TestPlanRowsAreNotBilledInEverySummary` in `internal/store/usage_plan_cost_test.go`),
`plan` and `plan_cost_micros` on `ConnectionStats` (`internal/app/connection_live.go`),
`TestPlanCallsAreNotBilledOnAnySessionSurface` (`internal/app/usage_plan_cost_test.go`:
connection stats, roster, roster totals, `/context`); the shared wording rule
`usage.SessionCost` (`internal/usage/format.go`) and the terminal's `apiPrices`
(`internal/tui2/app/root_status.go`), `TestFooterCostSaysPlan`,
`TestSessionPickerCostSaysPlan`, `TestSessionMetaCarriesThePlan`
(`internal/tui2/app/plan_cost_test.go`) and `TestProjectExtrasCarriesThePlan`
(`internal/tui2/host/plan_cost_test.go`); the web's `costText` and `apiPriceText`
(`web/src/lib/usagereading.ts`) with `web/tests/usagereading_plan.test.ts`.

### How a request is priced

yazi multiplies the tokens the provider reported by the prices in its model catalog.
Every request to the model is priced on its own:

| Tokens | Price |
| --- | --- |
| Input | the model's input price |
| Output, reasoning included | the output price |
| Cache read | the cache-read price |
| Cache write | the price for storing a prompt for the time it was stored. Claude takes 2 times the input price for an hour, which is what yazi asks for, and 1.25 times for 5 minutes. See "How long the cache lives" below. |

**How long the cache lives.** A provider that keeps your chat in its cache reads it again for
a fraction of the price. Some do that on their own. Others, Claude for one, have to be asked
in every request, and they offer a choice of how long.

yazi learns which it is from the provider, not from a list of names:

- When the provider's model list says how long a cache can live and what that costs, yazi
  goes by it. OpenRouter, NanoGPT and OpenCode Go publish this.
- When the list says that the cache works by itself, or says nothing, the request stays as it is.
- Anthropic's list says nothing, but its API has a place in the request for the time. So
  yazi names one, there and at every service that speaks the same API.

yazi asks for **an hour** wherever that is offered. Storing for an hour costs more than for 5
minutes, but after a longer pause (you read an answer, a build runs) the chat does not have to
be stored again. Where an hour is not one of the choices, yazi takes the longest one below it.

A service can refuse the time, or list an hour and not deliver it. Then yazi sends the same
request again at once without it. When that works, yazi leaves it out for that model: for a
day when the service named it as the reason, for an hour when it only said something like
"temporarily unavailable". You see nothing of it but the price.

To change the time, set `PI_CACHE_RETENTION` in the environment the daemon starts with. It
applies to every provider that has to be asked:

| `PI_CACHE_RETENTION` | The cache lives |
| --- | --- |
| not set | an hour, or the longest time below it |
| `short` | the shortest time offered (Claude: 5 minutes) |
| `long` | the longest time offered (Claude: an hour) |
| `none` | not at all, where yazi would have to ask for it |

Limits:

- OpenCode Go lists 30 minutes and 12 hours for some GPT models. yazi leaves them at the
  provider's own 30 minutes, also with `long`.
- Claude through Amazon Bedrock has no cache yet: yazi does not ask for it there.
- A model your NanoGPT subscription covers is not asked for a cache: NanoGPT bills a request
  that asks for one outside the subscription.

Proof: `TestRecordedModelListsStateTheirCache`
(`internal/catalog/loader/published_prices_test.go`, with the providers' own answers),
`TestPreferredLifetime` (`internal/catalog/prompt_cache_test.go`),
`TestALearnedCacheReachesTheRequest` (`internal/app/learned_cache_test.go`),
`TestRefusedCacheLifetimeIsLeftOutAndRemembered`
(`internal/provider/anthropic/cache_lifetime_test.go`) and
`TestRefusedMarkerIsLeftOutAndRemembered` (`internal/provider/openai/prompt_cache_test.go`).

**Long prompts can cost more.** Some models have a second price list for requests with a
long prompt. Claude Haiku 5.5 is one: when the prompt is over 100,000 tokens, everything
in that request costs five times as much, the answer too. The prompt is all of its input:
fresh input, cache reads and cache writes together. Exactly 100,000 tokens still pay the
normal price. Requests before and after the long one keep their own price.

| Claude Haiku 5.5, dollars per million tokens | Input | Output | Cache read | Cache write, 5 min | Cache write, 1 hour |
| --- | --- | --- | --- | --- | --- |
| prompt up to 100,000 tokens | 0.10 | 0.50 | 0.01 | 0.125 | 0.20 |
| prompt over 100,000 tokens | 0.50 | 2.50 | 0.05 | 0.625 | 1.00 |

**The price is fixed when the answer is recorded.** yazi stores the cost next to the
tokens and never works it out again. When a price in the catalog changes or is corrected,
new answers use the new price and old ones keep the cost they were stored with. So
sessions from before this section was written still show the old numbers: cache writes at
$0, long Haiku 5.5 prompts at the normal price, and Sonnet 5.5 cache reads at twice their
price.

**Prices for your own models.** A catalog of your own (`custom_catalog` in `config.json`,
the path of a JSON file) can state the same prices. All of them are optional, in dollars
per million tokens:

```json
{
  "version": 1,
  "providers": [
    {
      "id": "my-gateway",
      "name": "My Gateway",
      "models": [
        {
          "id": "big-model",
          "name": "Big Model",
          "features": { "tools": true, "images": false, "reasoning": false, "streaming": true },
          "context_window": 1000000,
          "cost": {
            "input_per_million": 2,
            "output_per_million": 6,
            "cache_read_per_million": 0.5,
            "cache_write_per_million": 2.5,
            "cache_write_1h_per_million": 4,
            "long_prompt": [
              { "over_tokens": 200000, "input_per_million": 4, "output_per_million": 12 }
            ]
          }
        }
      ]
    }
  ]
}
```

`long_prompt` can have several steps, the lowest limit first. A price that a step leaves
out stays the normal one: in the example, cache reads cost 0.5 at every length. A catalog
without the new fields works as before, with one price for every length; cache writes then
cost what other input costs. A yazi from before these fields refuses a catalog that has them.

When the provider's own model list states a price, that one counts, and yours fills in what
the list leaves out.

**What is still not exact:**

- A model without a cache-write price counts its cache writes at the input price.
- Only Claude Haiku 5.5 has long-prompt prices in yazi's own catalog, and yazi does not read
  them from the providers' lists. Other models that cost more for long prompts are counted at
  their normal price.
- An agent such as Codex (see [acp.md](acp.md)) reports one sum for a whole turn, not each
  request. When yazi has to estimate its cost, it uses the normal prices and leaves cache
  writes out.
- A provider that comes from a plugin cannot say which cache writes live an hour, so they
  count at the 5-minute price.
- Prices that depend on more than tokens are not known to yazi: Anthropic's extra charge
  for US-only processing, discounts, or your own contract.
- The price line in the terminal's `/model` list shows the normal prices only.

Proof: `usageCostMicros` (`internal/app/usage_cost.go`) and `Cost.ForPrompt`
(`internal/catalog/catalog.go`); `TestUsageCostFollowsThePromptLength`,
`TestEachRequestIsPricedByItsOwnPrompt`, `TestCacheWritesAreBilled`,
`TestOldCatalogKeepsItsOnePrice` and `TestACPTurnIsNotPricedAsOneLongPrompt`
(`internal/app/usage_cost_test.go`); `TestCacheWritesCostWhatTheirLifetimeCosts`
(`internal/app/learned_cache_test.go`); `TestBundledClaudePricesAreThePublishedOnes`
(`internal/catalog/loader/claude_prices_test.go`) pins the Claude prices to
[Anthropic's price page](https://platform.claude.com/docs/en/about-claude/pricing).

### Session cost

The **Session cost** setting decides how yazi words one session's cost, in the
terminal footer, its session list and header, the web composer's usage card and
the `/context` command (the same words on both clients). It has three choices:

| Choice | Stored value | A session with $0.42 billed and $3.40 of plan calls at API prices | A session only on a plan |
| --- | --- | --- | --- |
| Cost | `cost` | `$3.82` | `$3.40` |
| Cost + plan | `cost_plan` | `$3.82 (plan)` | `$3.40 (plan)` |
| Plan (default) | `plan` | `$0.42 + plan` | `plan` |

`cost` and `cost_plan` show the money alone: the billed calls plus the plan
calls at API prices. `plan`, the default and today's wording, names the money
only when some calls were billed (`$0.42 + plan`) and says `plan` when every
call ran on a subscription. A session with no plan calls shows the billed
money in every mode.

**Limits:** a plan call the model catalog has no price for contributes nothing
to the total, so a session of such calls reads `$0.00` (`$0.0000` in
`/context`) in `cost` and `cost_plan` even though it ran on a plan. The **Top sessions** list on the
Usage page does not follow the setting: its rows carry only whether every call
was on a plan, not the plan calls' API price, so they keep `plan` / `$X`.

Change it in the terminal with `/settings` (the **Session cost** row, under
**Theme**) and in the browser in Settings › Appearance; each client writes the same daemon
preference, so both follow. A home-manager installation pins it with
`pinned.cost_display` (`"plan"`, `"cost"` or `"cost_plan"`,
[Pinned preferences](home-manager.md#pinned-preferences)), which locks the
row in both clients while it is set.

Proof: `usage.SessionCost` (`internal/usage/format.go`), whose vectors are the
`session_cost` rows of `internal/usage/testdata/format_vectors.json`
(`TestFormatVectors` in `internal/usage/format_test.go`; the web checks the
same file); the preference is `cost_display` in `internal/uiprefs/schema.go`
(`TestCostDisplayPreferenceValidates`). The daemon stores it like any UI
preference and the web writes it through `settings.set`
(`TestAPIBridgeSettingsGet` and
`TestAPIBridgeSettingsSetCarriesTheNewRows`, `internal/remoteui/api_web_test.go`).
`/context` words its `Total:` line with the same rule
(`TestContextCostLineFollowsCostDisplay`, `internal/app/usage_plan_cost_test.go`); the
terminal's surfaces are pinned by `TestCostDisplayWordsEverySurface` and the live
updates by `TestCostDisplayLaunchReadAndAnotherClientsChangeApplyLive`
(`internal/tui2/app/cost_display_test.go`), the web's by `web/tests/cost_display.test.ts`
and `web/tests/usagereading_plan.test.ts`.

### Every call counted once

- **Subagents.** A subagent's calls belong to the subagent's own session and are never
  copied into its parent, so the totals count them once. In **Top sessions** a
  subagent is never listed alone: its tokens are folded into its root session. A fork
  is a root of its own. (`usageTopSessionsSQL`, `internal/store/usage_report.go`;
  `TestUsageReportCountsSubagentsOnceAndFoldsThemIntoTheRoot`,
  `TestUsageReportTopSessionsLimitAndForkIsARoot`.)
- **Requests outside the chat.** Every request that writes a summary counts, with the
  model and the account that served it: when a chat is compacted, when you leave a
  branch with a summary, and when a chat is handed to another agent. So do yazi's
  automatic reviews of a chat ([refinement.md](refinement.md)) and side questions. A
  request whose answer was cut off, or whose compaction was stopped, counts too. They are in the session's total cost
  in the session list and on the Usage page. The line under the transcript leaves them
  out, because it describes the answers on your branch. Versions before December 2026
  did not record them, and those calls cannot be added later. For plugins: `usage.latest`
  can return such a request, which has no `EntryID`. (`recordSummaryUsage`,
  `internal/app/compaction_usage.go`; `TestACompactionCountsInTheSessionsUsage`,
  `TestEverySummaryRequestIsCounted`,
  `TestReviewsAndSideQuestionsCountInTheSessionsUsage`.)
- **Forked copies.** Compacting into a fork copies the source's usage rows, so the
  fork's own meter keeps reading the same numbers. The report uses the stricter rule:
  a copied row counts **only when its original row is gone**, and then only once, as the
  copy with the smallest id, so a call copied into several forks still counts once. While
  the original exists, every copy is ignored. (The predicates `usageCountedRow` and
  `usageCountedAnywhere`, `internal/store/usage_report.go`;
  `TestUsageReportCountsCompactForkCopiesOnce`. Older copies are found by migration 035.)
- **Deleted chats.** What a chat or a subagent cost stays when you delete it: the totals,
  the chart and the models show the same as before, also for one folder or one account. A
  deleted subagent still counts for its chat. In **Top sessions** all deleted chats are one
  row, "Deleted chats", because their names are gone; it opens nothing. The cost in the
  agents view is about the chats that are there, so that number does get smaller. Chats
  that a version before this one deleted are not counted. (`deleted_usage`,
  `internal/store/migrations/042_storage.sql`; `TestUsageKeepsItsSums`.)

### Periods, days and scope

- **Today, Week, Month** start at local midnight on the daemon's machine; a week starts
  on **Monday**. **All time** has no start. (`Period.Since`, `internal/usage/report.go`;
  `TestPeriodSinceFollowsLocalTime`, `TestUsageReportLocalDayAndWeekBoundaries`.)
- The **chart** is always the last **30 local days**, ending today, whatever period is
  picked; a day with a clock change keeps its real length. It follows the scope.
  (`usageDayStarts`, `usageDays`; `TestUsageReportDaysModelsAndSessions`.)
- **Scope**: *All workspaces*, or *This workspace*, which is the working folder of the
  session on screen (exact match on the session's folder). The scope applies to
  Totals and Statistics, never to Limits. With no folder to scope to, *This workspace*
  is off (web) or says so (terminal). (`Request.Workspace`, `internal/usage/report.go`;
  `This workspace is off with no folder to scope to`, `web/tests/ui_usage.test.ts`.)
- **By model** shows at most 50 models by tokens; the medians are taken over the calls
  that measured them, `—` when none did (`TestUsageReportMedians`,
  `TestUsageReportModelsAreCappedAtMaxModels`). **Top sessions** shows five,
  and the row of the deleted chats if there is one.

### Number formats

| Value | Format | Examples |
| --- | --- | --- |
| Tokens | as is under 1,000, then `k`, `M`, `B` | `999`, `410k`, `1.48M` |
| Cost | `plan`, `<$0.01`, else dollars | `$8.28` |
| Left / limit, credits | thousands separators under a million, then compact | `4,812`, `1.62M`, `2M` |
| Percent | rounded down | `79%` |
| Cache hit | rounded | `79%`, `—` |
| Time to first token | seconds, one decimal | `1.9s` |
| Age | | `now`, `2 min ago`, `2 h ago`, `1 d ago` |
| Reset | local time | `15:40`, `Mon 09:00`, `Dec 21 09:00` |

The rules are in `internal/usage/format.go` and `ResetLabel` (`internal/usage/report.go`).
Both clients test against the same file, `internal/usage/testdata/format_vectors.json`:
Go in `TestFormatVectors` (`internal/usage/format_test.go`), the web in
`every vector of format_vectors.json formats the way Go does` (`web/tests/usage.test.ts`).

## The Usage limits notification

**Usage limits** is a notification category, **off by default** in every output. Turned
on, it tells you once when a plan window reaches **90%** and once when it reaches
**100%**, and not again for that window until it resets:

```text
Claude 5h at 90%          Resets 14:20
Claude 5h limit reached   Resets 14:20
```

- Only plan windows of an hour or longer notify; per-minute limits (including a
  per-model window shorter than an hour) never do. OpenCode Go's `5h`, `Week` and `Month`
  windows qualify: a 5h crossing sends `OpenCode Go 5h at 90%` and then
  `OpenCode Go 5h limit reached`, each with its reset time.
- Everything that crossed in one reply or one usage fetch is **one** notification: with
  several windows it names the highest crossing and adds "(+N more)", for example
  `ChatGPT GPT-5.3-Codex-Spark 5h limit reached (+3 more)`.
- At most **6 usage-limits notifications an hour** are sent. A crossing over that cap is
  still remembered (it will not fire later either), logged in the daemon log, and shown
  on the Usage page.
- The memory of what already fired is saved in `usage-limits.json` in the state
  directory, so a daemon restart does not repeat a notification. A reset time that moves
  by up to 15 minutes is the same window; after the reset the next crossing notifies
  again.
- The memory is bounded: a window not seen for 8 days is forgotten, and each account
  keeps at most 64 windows (a new one replaces the least recently seen). A provider that
  names a new per-model window on every reply therefore cannot grow the file without
  limit; the cost of forgetting is at most one repeated notification.
- It goes through the same router as every other category, so the usual rules apply.
  It is not a sandbox prompt: **quiet hours hold it back**, and with **Only when I'm
  away** on, it is not sent anywhere while you are active in any yazi client.
- On ntfy it carries the `warning` tag at the default priority.

Turn it on:

- **Terminal:** `/settings notifications`, move to the **Usage limits** row (its hint
  reads `90%, 100%, fallback`) and press Space on each output column you want.
- **Web:** Settings › Notifications, the **Usage limits** row, tick the outputs.
- **home-manager:**

  ```nix
  programs.yazi-agent.pinned.notifications = {
    matrix.usage_limits = { browser = true; terminal = true; ntfy = true; };
  };
  ```

  (This manages the whole notifications object; see
  [Pinned preferences](home-manager.md#pinned-preferences).)

Proof: the category `CategoryUsageLimits` with its hint (`internal/notify/settings.go`;
`TestUsageLimitsCategoryIsInTheCatalogWithItsHint`, `TestUsageLimitsCategoryIsOffByDefault`,
`TestValidateSettingsJSONAcceptsTheUsageLimitsRow`); the firing memory
`UsageLimitTracker` and the text `UsageLimitMessage` (`internal/notify/usage_limits.go`;
`TestUsageLimitTrackerFiresOncePerCrossingPerWindow`,
`TestUsageLimitTrackerFiresAgainAfterTheWindowResets`,
`TestUsageLimitTrackerPersistsAcrossARestart`, `TestUsageLimitMessage`); the daemon call
`usageTracker.checkLimits` and `Service.notifyUsageLimit`
(`internal/app/usage_state.go`, `internal/app/usage_get.go`;
`TestUsageLimitNotificationsFireOncePerCrossing`, `TestOpenCodeGoNotificationThresholds`);
the bounds (one notification per reply,
the hourly cap, the per-account memory cap, hour-long windows only)
`TestUsageLimitNotificationsAreBounded`, `TestUsageLimitNotificationsSkipSubHourWindows`
(`internal/app/usage_get_test.go`) and `UsageEntryIdle`, `UsageMaxEntriesPerAccount`
(`internal/notify/usage_limits.go`); quiet hours and away are the router's
general rules for every category but `sandbox` (`decideNotification`,
`internal/app/notify_router.go`); the ntfy tag `TestNtfyUsageLimitsIsAWarningAtTheDefaultPriority`
(`internal/notify/push/push_test.go`); the rows in both clients
`TestNotificationsShowTheCategoryHint` (`internal/tui2/app/panels/notifications_test.go`) and
`the usage_limits row renders its catalog hint next to the label` (`web/tests/notifysettings.test.ts`);
home-manager's category list `notifyCategories` (`nix/home-manager.nix`) and the parity row
`Rows["usage_limits"]` (`internal/surfaces/objects.go`).

## Limits

- **Not read yet:** the per-model `additional_rate_limits` of ChatGPT's `wham/usage`,
  the `x-codex-credits-*` headers (credits come from the endpoint) and the other
  `x-codex-<name>-*` header families. Only the primary and secondary windows are shown
  (`codexHeaderWindows`, `parseChatGPTUsage`). OpenCode Go's `usage.opencode.allowance`
  in chat replies is not read: it is a dollar amount toward the monthly limit with no
  window id, used percent or reset time (`parseOpenCodeGoUsage` and the note at the top
  of `internal/usage/endpoints.go`).
- **Copied client versions.** The ChatGPT and Claude endpoints expect the official
  clients' identity, so `internal/usage/endpoints.go` sends copied version strings
  (`codexClientVersion`, `claudeCodeRelease`). They must be kept in step with the
  provider packages; if a provider starts refusing an old version, the card turns
  *Unavailable*.
- **Antigravity has no fallback.** The provider tries another endpoint when one fails;
  the usage fetch asks only one (the endpoint saved with the sign-in, else the daily
  endpoint) and does not retry (`AntigravityEndpoint.Fetch`, `Service.googleAntigravityToken`
  in `internal/app/antigravity_signin.go`).
- **Headers only after a reply.** After a daemon start a sign-in has nothing to show
  until that account's first reply or (for the plans) its endpoint answer, so its card
  is left out; a listed account with credits or a refusal but no window yet still reads
  *Not reported*. Custom providers report no limits.
- **Upgrade cost.** The first start after the upgrade runs migration 035 once: it adds
  two columns and two indexes and marks old forked copies. On a store with 100,000 usage
  rows and 999 forks it took about 1.8 seconds (spec V6 evidence; it took over three
  minutes before `TestMigration035BackfillPlanIsIndexed` pinned the indexed plan).
- **Report cost.** Measured on a store with 100,000 usage rows: *Today* about 58 ms,
  *All time* about 1 s, the 30-day chart about 46 ms. Today, Week, Month and the chart
  read a time range of `usage_events_completed_idx` instead of scanning the table
  (`TestUsageReportQueriesUseTheTimeIndex`); *All time* reads every row by nature, and
  only while the page is open.
- **Local time is the daemon's.** Day and week boundaries and reset labels follow the
  time zone of the machine the daemon runs on, not the browser's.
