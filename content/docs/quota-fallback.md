# Quota fallback model

When the model a session runs on reaches its plan limit, the turn would end
with the provider's error. With a quota fallback model set, yazi can continue
the same turn on that model instead, either by asking you first or by switching
on its own.

> **Cost warning.** The fallback model is often a metered (pay per token) model.
> After a switch the session **stays on the fallback model** for every later
> turn until you change the model yourself with `/model`; yazi never switches
> back when your plan resets. Pick a fallback whose price you accept for a
> whole working session, or use **Ask first** so nothing moves without you.

## Settings

Two settings decide it, in `/settings` (TUI), Settings (web) or Home Manager:

- **On a spent plan** (`quota_fallback_mode`):
  - **Off** (`off`, the default): a spent plan ends the turn with the error, as
    before.
  - **Ask first** (`ask`): the turn waits and both clients ask
    `<model> reached its plan limit` with two answers, **Switch to `<fallback>`
    and continue** and **Stop**. Switching continues the same turn on the
    fallback model. Stop, cancelling the turn, or no answer within 30 minutes
    ends the turn with the error. See [Who can answer](#who-can-answer) for
    when yazi does not wait at all.
  - **Switch automatically** (`auto`): the session moves to the fallback model
    and the turn continues without asking.
- **Quota fallback model** (`quota_fallback_provider` and
  `quota_fallback_model`): the model to continue on. With no model set, the
  mode does nothing. The two keys are one choice: both name a model, or both
  are `""` (off). A pair with one empty half is refused when you save it, when
  the daemon loads `config.json`, and by the Home Manager module.

Example `config.json` preferences:

```json
{
  "preferences": {
    "quota_fallback_mode": "ask",
    "quota_fallback_provider": "opencode-go",
    "quota_fallback_model": "glm-5.3-flash"
  }
}
```

## When it switches

A subagent that was started on a [model you chose for subagents](subagents.md#the-model-for-subagents)
(a model, or Current) is not switched; it stops with the plan's message instead.

Only on a plan that is really spent, never on a passing rate limit:

- **ChatGPT plan** (`openai-codex`): the usage-limit refusal
  (`usage_limit_reached` and the other spent-plan codes).
- **Any provider that reports a spent balance or plan** as HTTP 402, or as a 429
  whose code or wording says so (OpenAI-compatible providers such as OpenCode Go,
  OpenRouter and Command Code, and Google API keys).
- **A 429 from Antigravity, OpenCode Go or a Claude plan sign-in** only when the
  plan window yazi reads for that account is at 100%. Yazi checks the windows it
  already knows (the same records the usage view shows). If they do not show a
  spent window it asks the account's usage endpoint through the same usage
  tracker the usage view uses, and waits at most 8 seconds for the answer. The
  answer is recorded there, so the usage view shows it too, and the tracker's
  limits apply: a second 429 a few seconds later (another turn, a subagent)
  reuses the recorded answer instead of asking the endpoint again, and an
  endpoint that is backing off after its own 429 is not asked at all.
  Which windows count is the usage view's own rule for the selected model
  (`usage.ModelWindows`): every window that covers the whole account, and the
  model's own per-model windows. For Antigravity's per-level quotas that is the
  level the session runs at (its effort, else medium): a spent Gemini 4
  Hydrogen *high* level does not move a session running Hydrogen at *medium*,
  and a spent Gemini 4 Hydrogen level does not move a session on Gemini 3 Flash.
  A per-minute 429 with the plan below 100% ends the turn as before.

The refusal can come when the request opens or as the first thing the stream
sends (ChatGPT reports a spent plan inside the stream). With a fallback set,
yazi reads the first event of the reply before the turn sees it, so both cases
switch before any text is shown.

It switches once per request.

### When it does not switch

Before asking or switching, yazi checks that the fallback model can actually
run, the same checks `/model` and a prompt make: the model catalog lists it,
its provider is available, and that provider has a key or login. If any check
fails, nothing is asked and nothing moves: the turn ends with the original
plan-limit error, the daemon log says why (`quota fallback for <session>:
<model> cannot be used (...)`), and a `quota-fallback` incident records it (readable through
`diagnostic.logs`, like the other incident rows). A fallback model the catalog does not
know, for example a pair Home Manager manages after the model was retired,
therefore shows up there instead of silently doing nothing. The incident is
recorded once per fallback pair and reason: later spent-plan turns that hit the
same problem only log it, so the incidents do not pile up. Changing the fallback
pair, or restarting the daemon, reports it again.

A fallback model that is the session's own model is ignored.

If you change the session's model (with `/model`, or another client does)
while the question is open, yazi keeps your choice: answering **Switch**
afterwards does not overwrite it, and the turn ends with the error.

### Who can answer

In **Ask first**, the question is only asked when someone can answer it:

- If no client (TUI or web) is attached to the session, or to one of its
  parent sessions, yazi does not wait: the turn ends at once with the
  plan-limit error, as with **Off**.
- When a client leaves while the question is open, yazi looks again for a
  client that can answer, the same way: on the asking session or one of its
  parents. Moving from the parent session to the subagent's session (a client
  that switches sessions attaches the new one before it leaves the old one)
  therefore keeps the question open. Only when no such client is left does the
  question close, and the turn ends with the error.
- In a subagent's session, the question shows only in the subagent's session:
  the parent's client cannot see or answer it. The parent session gets a note,
  `Subagent <name> waits for an answer in its session: <model> reached its plan
  limit. Open the subagent's session to answer; the question is not shown
  here`, and the subagent's progress line says it is waiting. When the question
  ends, a second note says how: `Subagent <name> no longer waits for an answer:
  answered Switch to <fallback> and continue` (or `answered Stop`, `the question
  was cancelled`, `nobody answered in time, so the question closed`, `every
  client that could answer left, so the question closed`).
- The question also goes out as a notification (category *Agent needs input*)
  when that category is turned on; see [Notifications](#notifications).

The question card names its asker apart from the title, as the web's card does:
the TUI dialog shows `Yazi asks` on its own highlighted line above the message,
and a question from a plugin or ACP agent shows `An extension asks` there. A
plugin cannot put `Yazi asks` in its title either: the daemon (and the TUI, for
an older daemon) removes a leading `Yazi asks` (any case, with or without a
colon) from the title of every question that does not carry the daemon's
origin.

The question is the same card plugins and ACP agents ask through
(`extension_ui_request`), so a client that attaches while it is open still
shows it, and an answer in one client closes it in the others. Yazi's own
question carries `"origin": "yazi"` on the request (on the
`extension_ui_request` event and on `extension.ui.pending` items); only the
daemon sets it. A plugin or ACP agent cannot: an `origin` or `source` key in a
plugin's or agent's payload is dropped, so a plugin cannot dress its question up
as yazi's.

## What changes

- The session moves to the fallback model (after you agree, in Ask first) and
  stays there for its next turns. Switch back with `/model` when the plan
  resets; yazi does not do it for you.
- Every switch, in Ask first and in Switch automatically, sends a notification
  (category *Usage limits*) naming both models, for example
  `opencode-go/go-model reached its plan limit` / `Continuing on
  commandcode/cc-model (quota fallback). The session stays on it, and may be
  billed for it, until you change the model.` It is only delivered once that
  category is turned on; see [Notifications](#notifications).
- The saved default model is not changed. A new session starts on the default
  again.
- An effort level the fallback model does not support is cleared, as with any
  model change.
- A row in the transcript says what happened, for example
  `google-antigravity/gemini-4-hydrogen reached its plan limit; continuing on
  opencode-go/glm-5.3-flash (quota fallback)`. The row is written before the
  model change is announced, so a client that refreshes on the announcement
  already sees it. The model chip and the footer repaint in both clients. The
  row is display-only; the model is not told.
- Usage and cost are recorded on the model that answered.
- If the fallback model fails too (it refuses the request or cannot be
  reached), the switch stays: the session is on the fallback model, the
  transcript row says so, and the turn ends with the **fallback model's**
  error, because that is the model the next turn will use. Fix it or pick
  another model with `/model`. The failure is also logged and recorded as a
  `quota-fallback` incident (`... failed to start after the switch: ...`), once
  per fallback pair and error, like an unusable pair.

## Notifications

Yazi sends two notifications for the quota fallback, through the same router
and the same per-output switches as every other notification:

| When | Category (row) | Example |
| --- | --- | --- |
| Ask first raises the question | *Agent needs input* (`agent_input`) | `<session>: opencode-go/go-model reached its plan limit` / `Switch to commandcode/cc-model and continue? Answer in the session.` |
| The session moved to the fallback model (Ask first or Switch automatically) | *Usage limits* (`usage_limits`, hint `90%, 100%, fallback`) | `<session>: opencode-go/go-model reached its plan limit` / `Continuing on commandcode/cc-model (quota fallback). ...` |

Out of the box only a [phone](notifications.md#phone) hears the first (*Agent
needs input* is on for it); the second is off everywhere. The question and the
transcript row still show in the clients. To get the others, turn the rows on
for the outputs you want:

- TUI: `/settings` -> *Notifications* -> under *What*, move to *Agent needs
  input* and *Usage limits* and press Space in each output column (Browser,
  Terminal, Phone, ntfy, Gotify). See [tui-notifications.md](tui-notifications.md).
- Web: Settings -> *Notifications* -> *What*, tick the same two rows. See
  [notifications.md](notifications.md).
- Home Manager: the notifications `matrix` option, rows `agent_input` and
  `usage_limits`.

*Usage limits* also fires when a plan window reaches 90% and 100%
([usage.md](usage.md#the-usage-limits-notification)); its hint in both clients
reads `90%, 100%, fallback` for that reason. *Agent needs input* also covers
subagents and ACP agents waiting for an answer.

Summaries, titles and other background requests are not moved: only a
session's own turns are.

## What proves it

The code is in `internal/app/quota_fallback.go`; `sessionProvider.Stream` in
`internal/app/session_settings.go` opens every turn request through it. The
tests are in `internal/app/quota_fallback_test.go` unless named otherwise.

- Switching and not switching:
  `TestQuotaFallbackContinuesTheTurnOnTheFallbackModel`,
  `TestQuotaFallbackOffKeepsTheError`,
  `TestQuotaFallbackLeavesAPassingRateLimitAlone`,
  `TestQuotaFallbackSwitchesWhenThePlanWindowIsSpent`,
  `TestQuotaFallbackSwitchesOnPaymentRequired` (HTTP 402),
  `TestQuotaFallbackLeavesASpentChatGPTPlan` (a real `openai-codex` session
  whose backend answers `usage_limit_reached`),
  `TestQuotaFallbackCatchesASpentPlanInsideTheStream`.
- The usage tracker and the window rule:
  `TestQuotaFallbackReadsThePlanThroughTheUsageTracker` (two spent-plan checks
  ask the usage endpoint once, and the answer is recorded),
  `TestQuotaFallbackPassingRateLimitDoesNotRefetchThePlan`,
  `TestQuotaWindowsExhaustedFollowsTheUsageModelRule` (account-wide windows,
  the level the model runs at, per-minute windows).
- Ask first: `TestQuotaFallbackAskSwitchesWhenTheUserAgrees`,
  `TestQuotaFallbackAskStopsWhenTheUserDeclines`,
  `TestQuotaFallbackAskTimesOut`,
  `TestQuotaFallbackAskRefusesAtOnceWithoutAClient`,
  `TestQuotaFallbackAskInASubagentTellsTheParent`,
  `TestQuotaFallbackAskSurvivesGoingFromTheParentToTheSubagent` (the question
  stays open, and the parent is told how it ended),
  `TestQuotaFallbackAskClosesWhenEveryClientLeaves`,
  `TestQuotaFallbackAutoDoesNotAsk`.
- Yazi's origin: `TestQuotaFallbackAskIsMarkedAsYazis`;
  `TestPluginQuestionsCannotClaimYaziOrigin` and
  `TestPluginPromptPayloadDropsOriginClaims` in
  `internal/app/extension_ui_origin_test.go` (a plugin title starting with
  `Yazi asks` loses it); `TestYaziQuestionNamesYaziAsTheAsker` and
  `TestExtensionQuestionClaimingYaziInItsTitleIsNotYazis` in
  `internal/tui2/app/approval_test.go` (the asker line, and a plugin dialog
  that never renders as Yazi's).
- Checks before switching: `TestQuotaFallbackNeedsAUsableFallbackCredential`,
  `TestQuotaFallbackPairTheCatalogLacksIsReported`,
  `TestQuotaFallbackUnusablePairIsReportedOnce`.
- The switch itself: `TestQuotaFallbackKeepsAModelChosenDuringTheQuestion`,
  `TestSwitchToQuotaFallbackRefusesAMovedSession`,
  `TestSwitchToQuotaFallbackRetriesALostCompareAndSet`,
  `TestQuotaFallbackPublishesTheNoticeBeforeSettingsChanged`,
  `TestQuotaFallbackThatFailsToOpenKeepsTheSwitch` (and records the incident).
- Notifications: `TestQuotaFallbackAskNotifiesTheUser`,
  `TestQuotaFallbackSwitchNotifiesTheUser`.
- The wrapped streams keep the provider's liveness and reasoning family (so the
  watchdog and the stored `response_reasoning` still work):
  `TestPeekedStreamForwardsOptionalCapabilities`,
  `TestQuotaFallbackStreamsKeepOptionalCapabilities`.
- The settings: `TestReadQuotaFallbackSettings`; `TestQuotaFallbackPairWrite`
  and `TestEffectivePreferencesRefuseAHalfManagedQuotaFallbackPair` in
  `internal/app/managed_preferences_test.go`;
  `TestValidateManagedQuotaFallbackPair` and
  `TestValidateManagedQuotaFallbackPairRefusesAnEmptyHalf` in
  `internal/uiprefs/schema_test.go`; `TestManagedPreferencesValidateAtLoad` in
  `internal/config/preferences_managed_test.go`;
  `TestAPIBridgeSettingsGetReadsTheQuotaFallbackRows` in
  `internal/remoteui/api_web_test.go` (the web settings read); the
  `quota-fallback-half` and `quota-fallback-half-empty` cases in
  `nix/hm-contract/refused.nix` (checked by
  `checks.<linux>.home-manager-contract`).
