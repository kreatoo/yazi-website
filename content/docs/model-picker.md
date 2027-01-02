# Model picker order

`/model` opens a list of the models yazi can run. In the main list the order is
deliberate:

1. **The session's current model.** This is the model you used last in this
   session; it always leads the list, even if another session has used a
   different model more recently.
2. **Your favorites**, in the order you starred them, marked `★`.
3. **The recent history.** The ten most recently used models across sessions,
   newest first. The list is stored in the `recent_models` UI preference, so it
   survives a restart.
4. **Configured providers, then pinned models.** Models whose provider has a
   stored login come before the rest; Prime Inference models are pinned next.
5. **All other models** from A to Z, by provider and then by name.

Typing in the search box filters the list but keeps the same order: among
matches, favorites lead, then the recent history, then configured and pinned
entries, and only then match quality. The current model breaks a tie at the end. A
filtered list therefore favours what you used before over a technically closer
match.

The `scoped` tab keeps the session's own model list in the order the session
recorded it; the current model is selected there too when it is present.

Above the models, the **Subagents** row chooses the model subagents run on; see
[The model for subagents](subagents.md#the-model-for-subagents).

## Favorites and recent models

Press `Ctrl+F` on a model in `/model` to star it, and again to take the star
away. In the web chat, click the star at the end of a model's row in the model
menu, or press `Ctrl+F` there. Example: open `/model`, type `glm`, press
`Ctrl+F`; from now on that model is at the top.

The web menu shows the same order in sections: **Favorites**, **Recent** (the
model in use and the last ones you used, five at most), then each provider from
A to Z. A model is listed once. The Subagents list is ordered the same way.

Both clients share the stars and the history. A model counts as used when you
pick it for a chat and when you send a message to it, from the terminal, the
web chat or a phone; what a plugin does is not counted. A starred model that
its provider no longer offers is not shown, and comes back with its star if the
provider lists it again. Rebind the terminal's key as `app.model.favorite`
([keybindings](keybindings.md)); home-manager can set the list with
`pinned.favorite_models`, and the stars are then read-only.

The history is written by `noteModelUsed` (`internal/app/recent_models.go`),
pinned by `TestPickingAModelMakesItTheLastUsed` and
`TestSendingAMessageMakesItsModelTheLastUsed`; the orders by
`TestFavoritesLeadThePickerInTheOrderTheyWereStarred`,
`web/tests/ui_composer_modelmenu.test.ts` and
`web/tests/modelfavorites_browser.test.ts`.

## The footer names the model by its full identity

The footer's model segment (and the `/model` panel's header line) is the
model's full identity — `provider/model-id`, with the reasoning effort after a
colon: `nanogpt/z.ai/glm-5.3-flash:medium` — not the catalog's display name.
The effort suffix is omitted when the model has none, and a narrow footer
shortens the segment from the left.

The panel's rows keep the catalog display name and the trailing provider
label, the way they always did; only the footer names the full identity. The
footer name is `modelView.key` plus the effort in
`internal/tui2/app/root_view.go`; the row layout is the name column plus
`modelProviderLabel` in `internal/tui2/app/model_panel.go`. Both are pinned by
`TestFooterShowsTheFullModelIdentity` and
`TestModelPanelRowsKeepTheDisplayNameAndTheProviderLabel`
(`internal/tui2/app/model_identity_test.go`).

## When the saved default is managed

If `config.json` (home-manager) manages the saved default provider/model pair,
a `/model` switch or a picker confirm changes only the session's live model.
The status line then says so, in the daemon's own sentence: *"the session model
changed, but the saved default pair (default_provider, default_model) is
managed by config.json (home-manager) and was not updated; change it there and
reload"*. The model flow never writes the managed pair itself — change the pair
in `config.json` and reload. The web chat behaves the same: picking a model in the composer's
model menu switches the open conversation, and the daemon's sentence shows
under the composer as a status line (not an error); the page never writes the
pair itself (`web/src/lib/modelswitch.ts`). Pinned by
`TestModelSwitchWhileTheDefaultIsManagedSaysSo`
(`internal/tui2/app/model_effort_test.go`) and
`web/tests/model_managed_note.test.ts`.

## The effort each model remembers

Reasoning models show an effort level next to the model name, and `Left`/`Right`
move it. Two behaviours make the level stick:

- **The level you pick is the level you get.** Picking a model and changing its
  effort applies both in one step: the model switch happens first and the
  effort is written right after it, so the daemon's model switch — which resets
  the session's stored reasoning — can no longer wipe the level you just chose.
  Before, the first effort change after picking a model silently arrived at the
  previous level, and only a second change stuck.
- **Each recently used model remembers the effort it was last confirmed with.**
  The list is the `model_efforts` UI preference, kept to ten entries like
  `recent_models`. The panel opens every remembered model at its own level, and
  confirming a model without touching the effort reuses it, so switching
  between two models that run at different levels does not drag one level over
  to the other. A model with no memory yet behaves as before: the session
  resolves its own level.

Example: you run `openai/gpt-5` at `high` and `deepseek/deepseek-v4.1` at
`low`. Open `/model`, see `gpt-5` already showing `high` and the DeepSeek row
showing `low`, pick either, press Enter, and the effort travels with the model
— no re-adjusting after every switch. Change the level with `←`/`→` when you
want a different one; the change applies at once and is remembered.

The level memory is `loadModelPanelData`/`newModelPanelState` and the confirm
path in `model_panel.go`'s `key`, with the write in `Commands.recordModelEffort`
(`internal/tui2/app/commands_misc.go`). The ordered model-plus-effort effect is
`Commands.setModelEffort` in the same file, pinned by
`TestTheEffortChangeSurvivesTheModelSwitch`; the memory is pinned by
`TestModelPanelOpensAtTheRememberedEffort`,
`TestPickingAModelWithoutTouchingEffortReusesTheRememberedEffort` and
`TestConfirmingAModelRemembersItsEffort` (`internal/tui2/app/model_effort_test.go`).

## The /effort menu follows the model

`/effort` opens a selector over the effort levels the session's CURRENT model
supports — the same `selectableLevels` the picker's effort squares come from —
so a model that advertises `off/low/medium/high` offers exactly those four
rows and never `minimal`, `xhigh` or `max`. The highlight starts on the level
in effect (the session's stored reasoning), so `Enter` re-applies what the
session already runs instead of dropping it to the first row. When the current
model supports no reasoning levels at all, `/effort` reports that —
`Model p/plain supports no reasoning effort levels` — instead of offering the
generic list, every row of which the daemon would refuse. A model the catalog
does not carry (a custom id, or an ACP agent's own model value) answers
nothing about support, so there the generic ladder is still offered rather
than a claim that the model has none.

The catalog read is `Commands.currentModelLevels` and the panel is
`Commands.reasoningPanel` (`internal/tui2/app/commands_misc.go`), pinned by
`TestEffortMenuListsOnlyTheCurrentModelsLevels`,
`TestEffortMenuOpensOnTheLevelInEffect`,
`TestEffortOnAModelWithoutLevelsReportsIt` and
`TestEffortMenuFallsBackWhenTheCatalogLacksTheModel`
(`internal/tui2/app/reasoning_panel_test.go`).

## Picking a model that is not signed in

Choosing a model does not need a credential. `/model` -> Enter on an Anthropic
model on a machine with no Anthropic key switches the session to it and says
`Model: anthropic/claude-fable-5-1`; the picker closes and the header shows the
new model. The picker marks such a row `require sign in`, so you can see what
will need a login before you pick it.

The credential is needed for the first prompt, not for the switch. Sending one
to a provider that has no key or login is refused before any request is made,
and the refusal names the fix:

```
No API key or login for provider "anthropic". Add one with /login anthropic before sending.
```

That message appears in the transcript, where it stays, and the draft comes
back to the composer so nothing is lost. The same refusal covers every provider
that takes a credential - `openai`, `anthropic`, `google`, `mistral`,
`opencode-go`, `opendesign`, `nanogpt`, `openai-codex` and the rest - and the message always
names that provider. An ACP agent is different: it is refused when you pick it,
with `... is not connected; connect it with /acp <agent> or /acp connect
<agent>`, because the agent's own CLI owns its login.

To fix a refusal, run `/login <provider>` (or export the provider's API key, for
example `ANTHROPIC_API_KEY`) and send the message again; the restored draft is
already in the composer.

The switch is `Commands.setModel` in `internal/tui2/app/commands_misc.go`; the
refusal is `ensurePromptCredential` in `internal/app/service_handle.go`; the
transcript half is `sendFailed` in `internal/tui2/app/root_events.go`, pinned by
`TestFailedSendPutsTheActionableErrorInTheTranscript`, and the per-provider
table by `TestPromptRefusesEveryProviderWithoutACredential` in
`internal/app/prompt_credential_test.go`.

## Sending an image

An image (a pasted screenshot, a dragged file, or an image a tool returned) can
only go to a model that accepts image input. When the session's model does not,
yazi refuses the message before anything is sent and says what you can do:

```
image routing: model mistral/devstral-medium-latest does not support images; switch the
session to an image-capable model with /models (for example mistral/mistral-medium-2604,
mistral/mistral-small-latest, mistral/mistral-large-latest), or send the message without
the image
```

The examples are image-capable models of the same provider, so they work with the
login you already have; when that provider has none, the message only points at
`/models`. The text comes from `noImageModelError` in `internal/imageroute/route.go`
(`TestNoFallbackIsActionable`). The refusal happens before the message is stored
(`refuseImagesBeforeStore` in `internal/app/session_settings.go`), so the
composer keeps the draft and a failed send leaves nothing behind. Images
already in the conversation follow a different rule: on a model that cannot
display them they are replaced with
`[image omitted: this model does not display images]` in the request instead
of refusing every later turn — see
[Pasting images](pasting-images.md#images-already-in-the-conversation).

Whether a model takes images comes from the provider's own model list. For the
ChatGPT login (`openai-codex`) that is the `input_modalities` field of each model;
a list without the field is read as text and image (`CatalogProvider` in
`internal/provider/codex/models.go`,
`TestCatalogProviderCarriesImageInput`). Before this was read, every
`openai-codex` model was treated as text-only and a pasted screenshot was refused.
A model list stored by an older yazi can still say text-only for up to six hours;
`/refresh openai-codex` re-reads it now (see [Refreshing model lists](model-refresh.md)).
