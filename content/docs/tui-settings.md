# Terminal settings

`/settings` lists the preferences the terminal reads. This page documents the
rows this change adds; the rows it already had are documented beside the
features they drive (sandbox in [sandbox.md](sandbox.md), the theme and
fullscreen in [tui-completion.md](tui-completion.md), Mermaid in
[mermaid.md](mermaid.md)). The picture rows are documented both here and in
[reply-pictures.md](reply-pictures.md).

## Changes from another client

The preferences are the daemon's, shared by the terminal and the web chat.
After any write — a `/settings` row, the web chat's Settings, an image
approval that allows a site — the daemon tells every connected client that
the preferences changed (a `preferences_changed` event with no values in it),
and each client reads them again and applies them without writing anything
back.

The daemon sends the event after every successful write: `ui.preferences`
(which the terminal's rows and the web chat's Settings both go through), a
`/traces on|off|manual` change, and an image approval that added a site. A
read, a refused write, and an approval of a site that was already allowed
send nothing (`publishPreferencesChanged` in `internal/app/acp_live.go`;
pinned by `TestPreferenceWritesBroadcastPreferencesChanged` in
`internal/app`). The web chat receives it as a `preferences_changed` push
(`TestAPIBridgeRelaysPreferencesChanged` in `internal/remoteui`) and the
terminal as `EventPreferencesChanged` (`TestSessionlessHintsReachTheSubscriber`
in `internal/connection`, `TestIngestPreferencesChanged` in
`internal/tui2/host`).

In the web chat the Settings rows, the Mermaid switch, the picture mode and
allowed sites, and a shared transcript detail mode follow the change while
the page is open, with or without a conversation open. A read that was
already running when the change arrived is followed by one more read, and a
read never paints over a Settings change you are still saving
(`refresh` in `web/src/lib/settings.svelte.ts`, the `preferences_changed`
listener in `web/src/lib/detail.svelte.ts`; pinned by
`web/tests/preferences_live.test.ts`).

In the terminal the event re-runs the same `ui.preferences` read the launch
does and applies it at once: the completion menu size, the Mermaid switch, the
picture mode, whether the allowed sites are managed, the per-client detail
switch, how a session's cost is worded (Session cost below), and what `Enter`
does during a turn (Queue behavior below). A picture showing **Load from &lt;site&gt;** for a site that is now
allowed is fetched again by itself, once, without asking; turning the picture
mode to **On** does the same for every waiting picture, and pictures already
drawn stay drawn. This client's own stored detail mode (`tui_chat_detail`) is
restored at launch only, so a live read cannot undo a `Ctrl+O` whose own write
is still on its way. Nothing is written back (`reloadPrefs` in
`internal/tui2/app/root_events.go`, `refetchNowAllowed` in
`internal/tui2/app/root_pictures.go`; pinned by
`TestPreferencesChangedRefetchesPicturesOfANowAllowedSite`,
`TestPreferencesChangedToOnRefetchesEveryAskingPicture` and
`TestPreferencesChangedAppliesLiveWithoutRestoringTheDetailMode`).

## Notifications

The first row, **Notifications**, opens a page (Where notifications go, What raises them, When they
are held back) that edits the daemon's notification settings, the same ones the web UI's
Notifications tab edits. It is documented in [tui-notifications.md](tui-notifications.md).

## Storage

**Storage** opens a page that shows what takes up space in yazi, on this computer and on your other
machines, and deletes it from there. It is documented in [tui-storage.md](tui-storage.md).

## Detail mode per client (`chat_detail_per_client`)

A boolean row, `true` by default: each client owns the transcript's detail
mode — the overview / details / all level that `Ctrl+O` cycles and the Chat
detail row sets — and resumes it at its next launch.

- **On (the default):** the terminal keeps its mode as its own. `Ctrl+O` and
  the Chat detail row apply the new mode live and write it as this
  terminal's own `tui_chat_detail` UI preference, and the launch applies
  that value (falling back to `details` when nothing is stored yet) instead
  of the shared `chat_detail`, so the terminal resumes where it was left.
  Nothing is written to `chat_detail`, and a value the daemon has stored for
  it (or that another client changes) is ignored from boot onwards. The
  panel shows the local mode, not the stored shared one, so what you see is
  what the terminal does. (Independent of this setting, `Ctrl+O` inside the
  side view sets the side view's detail too, the same way it always set the
  main transcript's.)
- **Off (opt-in):** the shared behaviour. The launch applies the shared
  `chat_detail` value, the Chat detail row writes it through
  `ui.preferences`, and the web UI and other clients read and write the same
  setting. `Ctrl+O` stays live-only in this mode, exactly as it was before
  the per-client switch existed.

The preference itself is still stored daemon-side (it is a normal UI
preference, validated by `internal/uiprefs`), so the choice survives a
restart. The launch reader is `chatDetailPerClient` and
`tuiChatDetailPreference` in `cmd/yazi-runtime/interactive.go` (per-client
is on unless a successful read carries an explicit `false`); the settings
reader is `loadPrefs` (`internal/tui2/app/root_events.go`); the row lives in
the settings table in `internal/tui2/app/commands_settings.go`, pinned by
`TestSettingsRowDetailModePerClient`, `TestChatDetailRowCyclesLocallyWhenPerClient`,
`TestChatDetailRowWritesWhenShared`, `TestSetChatDetailModePersistsTUIChatDetail`
and `TestRootIsADetailModeHost`
(`internal/tui2/app/settings_detail_test.go`). The launch side is pinned by
`TestChatDetailPerClientLaunchReader`, `TestTUIChatDetailLaunchReader` and
`TestLaunchAppliesTUIChatDetail`
(`cmd/yazi-runtime/interactive_perclient_test.go`), and the schema side by
`TestChatDetailPerClientValidates` and `TestTUIChatDetailValidates`
(`internal/uiprefs/schema_test.go`).

## Live thinking (`live_thinking`)

Off by default. On, a thought is shown in full while the model writes it, in the terminal and on the
web. It is one setting for both.

- **Terminal:** it changes Collapsed mode only, which otherwise hides thoughts. The thought goes away
  when the answer or a tool call follows, or when you stop the turn. Details and Expanded always show
  thoughts.
- **Web:** without it, the line under the chat shows the last two lines of the thought. A finished
  thought stays until the answer or its tool call shows, then it folds into the usual **Thought** line
  in Collapsed. In Details it stays open
  while the tools it called run, until the next thought starts or the answer is there. A click folds it.

Turn it on in `/settings` › **Live thinking**, or on the web under Settings › Conversation. A model or
provider that does not send its thoughts has nothing to show.

Code: `hidesThinking` in `internal/tui2/app/transcript/model.go` and
`web/src/ui/conversation/LiveThought.svelte`. Tests: `TestLiveThinkingShowsTheOpenThoughtInCollapsed`,
`TestLiveThinkingMeasuresWhatItPaints` and `web/tests/ui_live_thinking.test.ts`.

## `tui_chat_detail`

The terminal client's own last transcript detail mode — one of
`overview`, `details`, `all`, `details` by default — written by every
terminal mode change (`Ctrl+O`, the `/settings` Chat detail row) and applied
at launch while `chat_detail_per_client` is on. It is the terminal's
answer to the same per-client question the web page answers from its
`localStorage`, so a browser collapsing its transcript can never collapse a
terminal, and a terminal cycling its mode can never collapse a browser. Its
validation lives beside the other preferences (`internal/uiprefs/schema.go`,
pinned by `TestTUIChatDetailValidates`), and a failed write surfaces as a
status notice rather than being dropped, because a lost write would make the
next launch resume from a mode the user did not leave behind.

## Idle subagents (`rlm_idle_timeout`)

A subagent that has sat idle for longer than the configured timeout is
auto-suspended: the daemon releases its runtime — actor, Python kernel and
sandbox — exactly as a manual `session.suspend` does, through the same path.
Nothing else goes: the identity, history and place in the session tree stay,
and a message to the child or a parent wake revives it on the next turn
exactly as a manual suspend does today. The parent is not told, because it has
nothing to do about it: it heard when the child finished. A pending approval or work the child
is still running always blocks the sweep, so a subagent is never suspended
under the user.

A background process counts as such work. A subagent that starts one with
`bash(..., background=True)` and ends its turn to wait for it stays awake until
the process ends, however long that takes. It then gets the notice
`[background processes completed]`, answers it, and the idle time starts from
there. This holds here, in a sandbox and on an SSH endpoint.

- **Only the command itself counts.** `npm run dev &` ends at once, because the
  shell returns, so leave out the `&` when you use `background=True`.
- **A process that never ends**, such as a development server, keeps its
  subagent awake for good. The parent hears about it through the
  [time limits](subagents.md#time-limits) it gave the subagent, and
  `await rlm.stop("worker")` ends both. A limit of `"forever"` never tells
  anyone.
- **An endpoint that cannot be reached** leaves open whether the process still
  runs, so the subagent stays awake for up to 24 hours. It hears about the
  silence after 30 minutes.

If yazi, the sandbox or the endpoint goes away before the process ends, the
subagent is told that the process
[was lost](subagents.md#when-a-background-process-is-lost). A lost process no
longer keeps it awake.

`TestSubagentIsKeptUntilItsProcessEnds` runs this with a real process
(`internal/app/agent_idle_processes_test.go`).

The default is `30m`. Three surfaces set it:

- the `agents.idle_timeout` key in `config.json` — the base default, a Go
  duration string such as `"30m"` or `"5m"`. The daemon refuses to start on
  a value that is not a duration, `"0"` or `"off"`: a timeout that silently
  failed to parse would suspend (or never suspend) on something the operator
  never chose.
- the **Subagent idle** row in `/settings` — shows the effective value and
  stores the `rlm_idle_timeout` UI preference through the same
  `ui.preferences` write the max-depth surface uses: your stored preference
  first, else the `agents.idle_timeout` key from `config.json`, else `30m`
  (`TestUIPreferencesAnswerOverlaysTheConfiguredIdleTimeout`). A stored
  preference overrides the config key globally, mirroring how
  `rlm_max_depth` overrides `agents.max_depth`.
- the `settings.agents.idle_timeout` option of the Home Manager module
  ([home-manager.md](home-manager.md)) — writes the same `config.json` key
  at activation time.

Two operational notes: `agents.idle_timeout` in `config.json` is read at daemon start, so a change there applies after the daemon restarts (the `/settings` row and the preference are live), and the Home Manager module writes the key into `config.json`, so the module and the daemon binary ship together - a module newer than the daemon would hand the old binary a key it refuses.

`"0"` (or `"off"`) disables the sweep everywhere: those two spellings are
legal in all three places and mean "never auto-suspend". The settings row
refuses anything the daemon would refuse — the error names the preference
and nothing is written, because a stored value the daemon fell back from
would enforce something the row never showed.

The load-time refusal is pinned by `TestAgentPolicyValidation` and
`TestAgentIdleTimeoutLoad` (`internal/config/config_test.go`), the preference
forms by `TestIdleTimeoutPreference` (`internal/uiprefs/schema_test.go`), and
the row by `TestSettingsRowSubagentIdle`,
`TestSettingsRowSubagentIdleShowsStoredValue` and
`TestSubagentIdleRowWritesAndRefusesGarbage`
(`internal/tui2/app/commands_settings_test.go`). The suspension the timeout
triggers is the existing `session.suspend` path; its own behaviour is covered
by the suspend tests in `internal/app` and `internal/session`.

## Default model (`default_provider` + `default_model`)

The **Default model** row is the pair new conversations start on. One row owns
both keys, because the daemon stores them as one atomic pair and refuses a
write that carries only one of them (`internal/app/ui_preferences.go`): the
settings table declares the extra key on the row's spec (`extraKeys`), so the
parity check counts `default_model` as covered by the same row.

Selecting the row opens a choice menu. **Choose a model…** opens the same
model picker `/model` opens (`newModelPanel` in
`internal/tui2/app/model_panel.go`); confirming a model in it writes
`default_provider` and `default_model` together in one `ui.preferences` batch,
exactly the shape the web chat's Settings > Model row writes
(`web/src/lib/settings.svelte.ts`). **Clear (use config default)** empties both
keys in one write, so new conversations fall back to config.json's
provider/model. While the pair is managed by home-manager the menu never
opens at all: the row answers with the daemon's managed-preference refusal
(see [Managed keys](#managed-keys-home-manager)). The row shows the stored pair as `provider/model`, or
`not set` while nothing is stored. A pair the catalog does not carry is
refused by the daemon with the reason.

A new session reads the pair at creation (`uiprefs.DefaultModelPair` in
`internal/uiprefs/schema.go`, resolved in
`internal/app/session_create_defaults.go`); an explicit provider or model on
the session create request overrides it, and a pair naming a model that has
since fallen out of the catalog falls back to the daemon's own choice. The row
is pinned by `TestSettingsRowDefaultModelShowsPair`,
`TestDefaultModelRowOpensThePickerAndWritesBothKeys` and
`TestDefaultModelRowClearWritesAnEmptyBatch`
(`internal/tui2/app/commands_settings_test.go`).

## Quota fallback model (`quota_fallback_provider` + `quota_fallback_model`)

The **Quota fallback model** row follows **Default model**, with **On a spent
plan** between them, and works the same way: one row owns both keys,
**Choose a model…** opens the `/model` picker and writes the pair in one
batch, and **Off** empties both keys in one write. When the session's model
reaches its plan limit, the daemon continues the turn on this model
(`internal/app/quota_fallback.go`); with **Off** (the default) the turn stops
with the error. The daemon refuses a write that carries only one half, or a
pair the catalog does not carry (`handleUIPreferences` in
`internal/app/ui_preferences.go`); a pair set in `config.json` preferences or
home-manager must name both halves, both a model or both `""`, which the configuration load checks
(`uiprefs.ValidateManagedQuotaFallbackPair`, called from
`internal/config/config.go`). Pinned by
`TestSettingsRowQuotaFallbackFollowsDefaultModel`,
`TestQuotaFallbackRowWritesBothKeysAndOffClearsBoth` and
`TestModelPairPickerWritesTheRowsOwnPair` (the picker writes the fallback
keys, never the default pair).

## On a spent plan (`quota_fallback_mode`)

The **On a spent plan** row sits right before **Quota fallback model** and
cycles **Off** / **Ask first** / **Switch automatically**, stored as `off`
(the default) / `ask` / `auto`: stop with the error, ask before switching to
the quota fallback model, or switch to it automatically. It is independent
of the pair; a missing pair reads as off. Pinned by
`TestSettingsRowQuotaFallbackModeCyclesLabels`.

With **Ask first**, the question opens as a dialog titled
`<model> reached its plan limit` with `Yazi asks` on its own highlighted line
above the message (an extension's question says `An extension asks` there),
and the transcript line after an answer reads `Yazi question answered: …` (or
`… answered in another client`, `… timed out`). Only a request the daemon
itself marks with origin `yazi` is named this way; an extension cannot claim
it by putting `"source": "yazi"` in its payload, and a leading `Yazi asks` in
an extension's title is removed. Pinned by
`TestYaziQuestionNamesYaziAsTheAsker`,
`TestExtensionQuestionClaimingYaziInItsTitleIsNotYazis`,
`TestExtensionQuestionWithoutYaziOriginIsNotNamedYazi`,
`TestYaziQuestionSettledElsewhereEchoesYazi`
(`internal/tui2/app/approval_test.go`) and
`TestDaemonExtensionRequestOriginComesFromTheRequestNotThePayload`
(`internal/tui2/host/daemon_test.go`).

After the switch, the model change row (`… reached its plan limit; continuing
on … (quota fallback)`) is a plain notice line, the same live and after a
resume. Pinned by `TestModelChangeNoticeRendersTheSameLiveAndRestored`
(`internal/tui2/app/queue_notice_test.go`) and
`TestModelChangeNoticeRestoresAsThePlainNoticeItIsLive`
(`internal/tui2/host/daemon_test.go`).

## Subagent depth (`rlm_max_depth`)

How many levels subagents may nest, `0` to `8` on the row (the same range the
web chat's stepper offers), `0` refusing every subagent. The row is a prompt
rather than a cycle list; it stops at `8` before anything is sent, and the
daemon's schema keeps the wider `0`-`64` the `/rlm-max-depth` command
enforces for the running session: a depth stored above `8` is still what the
daemon enforces, the row shows it as-is, and submitting that same value again
changes nothing, so a display is never refused by its own row - type a smaller
number to lower it. The stored preference overrides `agents.max_depth` in
`config.json` the same way `rlm_idle_timeout` overrides `agents.idle_timeout`
(`runtimePreferences` in `internal/app/runtime_settings.go`); `/rlm-max-depth
N --global` writes the same preference from the command.

Pinned by `TestSettingsRowSubagentDepth` and
`TestSubagentDepthRowWritesANumberAndRefuses`
(`internal/tui2/app/commands_settings_test.go`).

## Curio ports and TLS pair (`curio_ports`, `curio_tls_cert`, `curio_tls_key`)

The serving policy a curio listener draws from. **Curio ports** takes the
`min-max` range the preference stores (default `44175-44199`, at most 1024
ports, the web chat's own port `44174` must stay outside - the daemon's
refusal names the rule, and the row surfaces it with nothing written).
**Curio TLS pair** asks for the certificate path and then the key path, each
prefilled with the stored value, and writes both in one batch: a half pair is
refused with the daemon's "must be set together" sentence before anything is
stored, because the daemon itself only validates the pair when a curio is
created (`TLSPair` in `internal/uiprefs/schema.go`, `curioConfig` in
`internal/app/curio_host.go`) - a row that could store one path alone would
silently break every curio created afterwards. Clearing both paths is the way
back to plain HTTP. What the policy does is documented in
[curios.md](curios.md#settings). The rows are pinned by
`TestCurioPortsRowWritesAndRefuses`, `TestCurioTLSPairRowWritesBothPathsTogether`
and `TestCurioTLSPairRowShowsTheStoredState`
(`internal/tui2/app/commands_settings_test.go`); the web chat has no row for
these keys by decision (`internal/surfaces/surfaces.go`, the curio note).

## Pictures in replies (`load_images_in_replies`, `image_hosts`)

Two rows decide whether an OpenUI `Image` or `ImageGallery` in a reply shows
its real picture. What the pictures look like, the daemon's limits and the
privacy reasons are in [Pictures in replies](reply-pictures.md).

| Row | Key | Values | What it does |
| --- | --- | --- | --- |
| **Load images in replies** | `load_images_in_replies` | `ask` (default), `on`, `off` | Ask loads a site's pictures after you allow that site, on loads every site, off fetches nothing and keeps the framed tiles. The row's hint reads "Ask: load a site's pictures after you allow it". |
| **Allowed image sites** | `image_hosts` | a comma-separated list, empty by default | The sites whose pictures load without asking. The row shows `None`, `1 site` or `N sites`; selecting it clears the list at once, without a confirmation. |

A site joins the list when you press **Load from &lt;site&gt;** on one of its
pictures; there is no row for typing one in. Clearing the list does not
remove pictures already drawn; new ones ask again. The mode applies to the
running terminal at once and at the next launch
(`SetLoadImagesInReplies` in `internal/tui2/app/root_pictures.go`,
`loadPrefs` in `internal/tui2/app/root_events.go`). The web chat has the same
two rows under Settings › Conversation, and both clients store the same
daemon preference.

Both keys can be managed by home-manager (see
[Managed keys](#managed-keys-home-manager)). While `image_hosts` is managed,
the daemon refuses to add a site, so pictures from other sites show the plain
tile instead of **Load from**.

Pinned by `TestSettingsCarriesALoadImagesRow`, `TestLoadImagesAppliesLive`,
`TestBootPreferencesApplyLoadImages`, `TestAllowedImageSitesRow` and
`TestManagedSitesShowThePlainTile` (`internal/tui2/app/picture_test.go`), and
on the daemon by `TestLoadImagesInRepliesPreferenceValidates` and
`TestImageHostsPreferenceValidates` (`internal/uiprefs/schema_test.go`).

## Preferences with no terminal row: `profile_name`, `profile_picture`

The web chat's profile (display name and avatar) is stored as two UI
preferences, described in [remote.md](remote.md#profile-profile_name-profile_picture).
`/settings` lists only the rows in `settingOrder`
(`internal/tui2/app/commands_settings.go`) and the terminal reads preferences
by name, so these keys are neither shown nor written by it; the avatar is a
data URL of up to 48 KiB and is deliberately not something a terminal row
could display.

## Managed keys (home-manager)

Some rows may show a value you cannot change from the terminal: keys set in
home-manager's `pinned` block is **managed** by config.json. A managed
row answers with the configuration's value, and writing it is refused with
`preference "<key>" is managed by config.json (home-manager); change it there
and reload` - nothing is stored, and the panel returns to the previous value.
The refusal is not a loss: your own saved value for that key stays in the
daemon's store, and when the key is removed from the home-manager
configuration (and `/reload` runs), it is your value again. Which keys are
managed is in the `ui.preferences` answer as the `managed` list.

The terminal shows the lock, not just the daemon's refusal. The `/settings`
rows whose key is in that list show the configuration's value with a
`· managed` tag, and the row's description ends with *Managed by
home-manager in config.json; change it there and reload.* Selecting such a row
opens nothing: the panel answers with the daemon's own sentence
(`preference "<key>" is managed by config.json (home-manager); change it there
and reload`) and writes nothing. The two keys that are not preferences never
paint as rows: the `managed` list itself, and the `notifications` settings
object that rides the same read while the notification settings are managed -
that one is what makes the **Notifications** row below say `open · managed`.
The **Default model** row follows the same rule: while `default_provider` and
`default_model` are managed it shows the managed pair tagged `· managed`, and
the choice menu (and with it **Clear**) is never offered, because the pair
lives in config.json now. The pair is all-or-nothing everywhere: a
configuration that manages only one of the two keys fails the daemon's load
naming both (`default_provider and default_model must be managed together`),
home-manager refuses a half-set pair at evaluation, and the daemon refuses to
merge a managed half with a half the user still has stored
(`uiprefs.ValidateManagedDefaultPair`, `internal/uiprefs/schema.go`;
`effectivePreferences`, `internal/app/ui_preferences.go`) - a merged pair of
one managed and one stored half would start new sessions on a combination
nobody chose.

Two writes outside this panel carry the same refusal, and one write only
half. `/traces on`, `/traces off` and `/traces manual` write the `traces`
preference; while it is managed they answer with the sentence above, name the
key, and change nothing. A model pick in `/model` also writes the current
session's own model (`session.settings`), and that half is never refused:
while the default pair is managed the pick switches the session you are in,
the saved-default batch of the same write is skipped, and the answer carries a
`note` field saying so in one sentence, naming the keys: *the session model
changed, but the saved default pair (default_provider, default_model) is
managed by config.json (home-manager) and was not updated; change it there and
reload*. The refusal half is the daemon's own door
(`internal/app/traces_live.go`, and `managedDefaultNote` +
`TestSessionSettingsModelWriteSwitchesTheSessionWhileThePairIsManaged` for the
note, `internal/app/managed_preferences_test.go`).

Pinned by `TestManagedKeysNeverPaintAsPreferenceRows`,
`TestManagedSettingRowRefusesWithTheDaemonsSentence` and
`TestDefaultModelManagedRowShowsThePairAndNoClear`
(`internal/tui2/app/managed_tui_test.go`), and on the daemon by
`TestManagedPreferenceWinsLocksAndReleases`, `TestDefaultModelPairClear` and
`TestManagedPreferencesReload` (`internal/app/managed_preferences_test.go`).

## Queue behavior (`queue_behavior`)

What `Enter` does with a message you type while a turn is running. The row sits
right before **Steering mode** and **Follow-up mode** and cycles two values:

- **Queue** (`queue`, the default) — `Enter` queues the message for after the
  turn, `Ctrl+Enter` sends it into the running turn.
- **Steer** (`steer`) — the other way round.

A change applies to the next key press, here and in every other open client. The
two rows below it only say how several waiting messages are handed over: one at a
time or all together. What happens with images, slash commands, external agents
and a turn that just ended is in
[Queue behavior: queue or steer](tui-queue-and-selection.md#queue-behavior-queue-or-steer).

Pinned by `TestSettingsRowQueueBehavior`,
`TestQueueBehaviorLaunchReadAndAnotherClientsChange` and
`TestQueueBehaviorDecidesTheLaneOfBothKeys`
(`internal/tui2/app/queue_behavior_test.go`).

## Session cost (`cost_display`)

How a session's cost reads in the terminal: the footer's cost segment, the
session picker's cost column and the header's facts line for the highlighted
session. The wording is `usage.SessionCost` (`internal/usage/format.go`), the
one rule the web chat mirrors too, over the session's billed spend, its plan
calls priced at API prices, and how much of it ran on a subscription. Three
values, in the row's cycle order:

- **Cost** (`cost`) — the money alone: the billed spend plus the plan calls at
  API prices, `$12.34`.
- **Cost + plan** (`cost_plan`) — that same total with ` (plan)` after it,
  `$12.34 (plan)`.
- **Plan** (`plan`, the default) — today's wording: `plan` when every call ran
  on a subscription, `$X + plan` (X the billed money) when some did, and the
  billed money alone otherwise.

A session with no plan calls shows its billed money in every mode, and a
partial spend (only some responses priced) keeps its `+` lower-bound mark on
the money it shows (`$3.82+`, `$3.82+ (plan)`, `$0.42+ + plan`). The footer keeps its four-decimal form under a cent, and the plan calls'
API price stays in the header's `At API prices: $Y` detail in every mode.

The preference is the daemon's `cost_display` UI preference, so the web chat
reads the same value. The terminal applies a change live in all three ways the
row can arrive: its own **Session cost** row, the launch read, and a change
made in another client (a `preferences_changed` re-read) — the footer, the
session list and the header re-word at once. The stored mode is an atomic on
`Root` because the row applies its write from a settings-effect goroutine while
the loop paints from it.

Pinned by `TestSettingsRowSessionCost`, `TestCostDisplaySettingAppliesLive`,
`TestCostDisplayLiveWriteIsRaceFreeAgainstThePaint` (run with `-race`),
`TestCostDisplayLaunchReadAndAnotherClientsChangeApplyLive` and
`TestCostDisplayWordsEverySurface` and
`TestFooterCostDisplayKeepsSubCentAndPartialForms` (`internal/tui2/app/cost_display_test.go`).
