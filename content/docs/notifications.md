# Notifications

<!-- BEGIN push-outputs (owner: internal/notify/push) -->
## Push outputs: ntfy and Gotify

Package `internal/notify/push`. Both outputs implement `notify.PushOutput` and run in the
daemon, once per event; the router has already applied category, matrix, away, quiet hours and
rate limit, resolved the token from the credential file, and emptied the body for "Titles only".

### ntfy

`POST <server>/<topic>` (a base path in the server URL is kept). The body is the message text;
metadata travels in the headers documented at <https://docs.ntfy.sh/publish/>:

| Header | Value |
| --- | --- |
| `Title` | the notification title (non-ASCII is RFC 2047 encoded, as ntfy documents) |
| `Priority` | `high` for sandbox / blocked / needs input / failed, `default` otherwise and for tests |
| `Tags` | one emoji tag per category (`lock`, `raised_hand`, `speech_balloon`, `white_check_mark`, `x`, `warning` for usage limits; `bell` for a test) |
| `Click` | the web UI link, only when it is an absolute http(s) URL |
| `Authorization` | `Bearer <token>` only when an access token is configured |

### Gotify

`POST <server>/message`, JSON `{title, message, priority, extras}`
(<https://gotify.net/docs/pushmsg>). The application token goes in the `X-Gotify-Key` header,
never the `?token=` query parameter (query strings end up in server and proxy logs). `priority` is
8 for the urgent categories and 5 otherwise; a link becomes
`extras["client::notification"].click.url` (<https://gotify.net/docs/msgextras>).

### Titles only

The router sends an empty body. Gotify refuses an empty `message` and ntfy shows "triggered"
for one, so the output writes a **fixed sentence** for the kind of event instead, plus the
**session name** on its own line when the title does not already contain it. For example, a
sandbox request in the session "billing" arrives as:

```text
billing: needs access
A sandbox permission request is waiting. Open the session to allow or deny it.
```

| Event | Message |
|---|---|
| Sandbox prompt | A sandbox permission request is waiting. Open the session to allow or deny it. |
| Agent is blocked | An agent is blocked and waiting for you. Open the session to unblock it. |
| Agent needs input | An agent is asking for your input. Open the session to answer. |
| Agent finished a task | An agent finished its task. |
| Turn finished | The agent finished its turn. |
| Turn failed | The turn stopped with an error. Open the session for details. |
| Spec waiting for review | A spec is waiting for your review. Open the session to review it. |
| Usage limit (90% or 100% of a plan window) | A plan is near or at its usage limit. Open yazi to see your usage. |
| The test button | If you can read this, Gotify (or ntfy) notifications from yazi work. |

These sentences are fixed text (`pushSummaries` in `internal/notify/push/client.go`, held to the
category list by `TestEveryCategoryHasAPushSummary`). Nothing from the conversation, the
requested permission or the error is ever added.

With **Titles only off**, the message is [what the notification says](#what-a-notification-says),
including the beginning of the agent's last answer when a turn finishes. It goes through the ntfy
or Gotify server **in the clear**: whoever runs that server can read it, and so can anyone who
guesses an unprotected ntfy topic.

Two things still travel with a "Titles only" push, so know them before you turn it on:

- **The click link.** When the web UI is running, the push carries a link to it. That link holds
  the web UI's address (often a LAN address) and the session and request id, and the ntfy or
  Gotify server sees it. It never holds the pairing code. Turn the web UI off, or use a server you
  run yourself, if that matters to you.
- **A public ntfy.sh topic is a shared name, not a login.** Anyone who guesses the topic can read
  your notifications. Use a long random topic, for example the output of `openssl rand -hex 12`
  prefixed with `yazi-`, and never a short or guessable word. A self-hosted ntfy with an access
  token does not have this problem.

### The topic is required when ntfy is on

An ntfy output sends to `POST <server>/<topic>`, so an output that is enabled
without a topic has no destination and never delivers. Both ways of turning
ntfy on refuse it: the settings page refuses to save an enabled ntfy without
a topic (`ntfy needs a topic before it can be turned on`), and a
configuration seed (home-manager's `pinned.notifications`) that
enables ntfy without a topic fails the daemon's load with
`outputs.ntfy.topic is required when the ntfy output is enabled`
(`notify.ValidateSettingsJSON`, `internal/notify/settings.go`) — which
matters because a managed settings page is locked, so a seed that loaded
would leave you nowhere to fix it. Disabled ntfy needs no topic, and a
managed settings object is never silently repaired: a malformed value still
fails the load instead of being rewritten (the seed rule and the interactive
patch each keep their own check). Pinned by
`TestValidateSettingsJSONRefusesAnEnabledNtfyWithoutATopic`
(`internal/notify/settings_test.go`).

### Safety

- **Token only to its own host.** Redirects are never followed (`CheckRedirect` returns
  `http.ErrUseLastResponse`), because net/http replays `Authorization` on a redirect. A 3xx
  is reported as `ntfy: server redirected (307); set the server to its final address`.
- **Safe errors.** An error is a fixed phrase: `ntfy: server returned 401`,
  `gotify: request timed out`, `ntfy: could not reach the server`,
  `gotify: the server's TLS certificate was not accepted`, `ntfy: no topic configured`. It never
  holds the URL, a header, the token or any of the response body (the response is read through a
  16 KiB limit and thrown away).
- **Bounded.** Each send has a 10 s timeout (or the caller's earlier deadline); a timeout or
  cancellation unwraps to the context error.
- **Plain http.** `http://` servers are accepted (a LAN Gotify is common) but the token then
  crosses the network unencrypted; use https for anything off your machine.
- A message over ntfy's 4096-byte limit would become an attachment, so the body is cut at
  3500 bytes on a rune boundary.

- **The server address is the owner's choice, so private and loopback addresses are allowed.**
  Pointing Gotify at a server on your own network or `127.0.0.1` is the point of self-hosting, so
  the daemon does not try to block them. That is safe because only you can set it: the settings
  methods are user-only (an agent cannot call them, and neither can a plugin unless it holds the
  `unsafe` grant, which gives it everything; the web bridge lists them explicitly), the address must be http(s) with no embedded credentials, the token is sent only
  to that host, and redirects are never followed. An agent's `notify()` can only change the
  *text* of a message, never where it goes. Tests: `TestSettingsPutValidation`,
  `TestNotifySendIsNotAuditedAndIsPluginSafeHostWrite`.

Registration (internal/app/notify_output.go, `defaultPushOutputs`):
`push.NewNtfy()` and `push.NewGotify()` replace the two `notify.Unavailable` entries.
<!-- END push-outputs -->

<!-- BEGIN phone (owner: internal/notify/webpush, internal/app/notify_phone.go) -->
## Phone

The **Phone** output reaches the [yazi Lite](#turning-it-on) Android app while it is closed, by
[Web Push](https://www.rfc-editor.org/rfc/rfc8030). yazi sends the message itself: there is no
server of ours, no account and nothing to configure.

### Turning it on

Allow notifications in yazi Lite on a phone that is paired with this computer. The app gets an
address from a push service (Google Play services where the phone has them, otherwise a
[UnifiedPush](https://unifiedpush.org) app such as ntfy) and hands it to yazi. Settings →
Notifications then shows **1 phone** with a **Send test** button; the terminal page shows the same
and tests it with `t`.

A fresh installation tells a phone about everything that needs you or is done: every row of the
table except *Usage limits*. Untick rows in the **Phone** column to hear less. "Only when I'm
away" and quiet hours apply as for the other outputs, and, like ntfy, a phone stays silent while
you are active in a browser or terminal.

The phone also hears of a **question** that waits for your answer (a permission dialog of an ACP
agent, a plugin's confirm), under *Agent needs input*. The other outputs do not announce those
questions.

### Permissions with no window open

**A request stays open for up to a day when a phone is told about it.** With the *Sandbox prompt*
row ticked for the phone, a permission asked while no terminal or browser shows the chat waits for
you: open the chat from the notification and allow or deny it, and the agent goes on with your
answer. Without such a phone the request is dropped at once, as before.
[What exactly is kept, and when it ends](sandbox.md#no-window-open-the-request-waits-for-your-phone).

While you are [active](#when-a-client-counts-as-active) in a terminal or browser the phone stays
silent, as for all news: the window you are using tells you. If the request is still unanswered when you are away, the phone is told
then, once. It is not told if you had that chat on screen in the meantime, unless you then closed
its last window while the agent was still waiting for your answer.

### What leaves your computer

The message holds an event id, the kind of news, the id of the chat, the chat's name and
[what happened](#what-a-notification-says), so the phone can say which chat and what without
asking your computer. It is encrypted for that phone
([RFC 8291](https://www.rfc-editor.org/rfc/rfc8291)), so the push service cannot read it, and
padded to one size, so its length tells nothing. The service does learn that your computer sent a
message to that phone, when, and from which network address.

There is no "hide details" switch for the phone: what a locked screen shows is up to the app and
Android's notification settings.

The decrypted message is JSON, padded with spaces:

```json
{"id":"ntf_5f0c…","kind":"turn_finished","session":"8b1e…","title":"billing",
 "text":"I fixed the invoice export. All 212 tests pass."}
```

`title` (the chat's name, at most 80 characters) and `text` (plain text, at most 300) are left
out when there is nothing to say, as for the usage limits, which belong to no chat.

### Limits and safety

- yazi keeps one address per paired device, with the device under Settings → Devices. Signing the
  device out ends it, and no list or answer shows the address to anyone.
- It sends only to `https` addresses a paired device gave it, never to an address on your own
  computer or network (Tailscale and other private ranges included, any address inside a network
  this computer is on, also a public IPv6 one, and also when a public name leads there), and
  follows no redirect. A push server at home, such as a self-hosted ntfy reached only
  inside your network, therefore does not work for this output.
- At most 30 messages an hour per phone. "Done" and other news stop at 20 of them; the other 10
  are kept for what needs you (permissions, questions, spec reviews, a blocked agent and a failed
  turn), so that finished turns cannot crowd it out. Ten is enough for that in an hour, and 20
  news covers ten messages of yours that each set work going. A later message about a chat
  replaces one the phone has not received yet, but news never replaces a question. A service that answers "too many" is left alone for the
  time it names. A push app that has not connected to its server yet (a UnifiedPush server such as
  ntfy answers 507) is asked again after a few seconds and once more a minute later; if it still is
  not, **Send test** says to open the app once and check its network permission. An address it no longer knows (404 or 410) is forgotten, and the app registers a
  new one the next time it is opened.
- yazi signs what it sends with a key of its own, made on first use in the state directory
  (`web-push-key`, mode 0600).

### Where the code and tests are

| Claim | Code | Proof |
| --- | --- | --- |
| Encryption and signature as the RFCs say | `internal/notify/webpush` | `TestEncryptsAsTheExampleOfRFC8291`, `TestSendPostsWhatAPushServiceTakes`, `TestKeyIsMadeOnceAndKeptPrivate` |
| One size for every message, cut rather than dropped | `internal/app/notify_phone.go`, `internal/notify/webpush` | `TestPhonePayloadIsOneSizeAndNeverTooLong`, `TestEveryMessageHasOneLength` |
| News does not replace a question | `internal/app/notify_phone.go` | `TestPhoneNewsDoesNotReplaceAQuestion` |
| Public addresses only, no redirects, limits | `internal/notify/webpush` | `TestNeighboursAreNotConnectedTo`, `TestPublicAddresses`, `TestValidateRefusesWhatShouldNotBeKept`, `TestSendFollowsNothingAndStaysOutside`, `TestSendForgetsWaitsAndLimits` |
| A device's own address only; gone with the device | `internal/remoteui/api_push.go` | `TestPushAddressIsTheDevicesOwn` |
| What is said, settings, questions, gone addresses | `internal/app/notify_phone.go` | `TestPhoneHearsWhichChatIsDone`, `TestPhoneFollowsTheNotificationSettings`, `TestPhoneHearsOfAQuestion`, `TestPhoneAddressThatIsGoneIsForgotten` |

The app registers through three bridge entries: `push.key` (the key to register with, and
whether this device has an address), `push.put` (`endpoint`, `p256dh`, `auth`) and `push.remove`.
Each acts on the paired device that asks and on no other.
<!-- END phone -->

<!-- BEGIN web-ui (owner: web/, internal/remoteui) -->
## The web UI

The web chat has two parts: the **Notifications** page in Settings, and the
browser itself as an output.

### Hide chat details

A title can still say what a chat is about: the session's name, and for a question the
question's title. With **Hide chat details** on (`hide_details`, off by default, per output)
none of that leaves your machine. The title is `yazi` and the message is only the fixed
sentence for the kind of event from the table above, without the session name:

```text
yazi
A sandbox permission request is waiting. Open the session to allow or deny it.
```

The click link is still sent, as described above: it holds the session and request id, not
their names. The test button is unchanged.

```json
{"notifications": {"outputs": {"ntfy": {"enabled": true, "topic": "yazi-…", "hide_details": true}}}}
```

With home-manager it is `hideDetails = true;` on the output.

### The settings page

Settings → Notifications has the same three sections as the terminal's
`/settings` page, with the same names and the same rules:

- **Where.** *This browser*, *Terminal*, *[Phone](#phone)*, *ntfy* and *Gotify*. ntfy and Gotify have a
  server, a token and **Send test**. The token is write-only: type it and press
  **Save** (or Enter); the field then shows "Stored · never shown" and a **Remove**
  button. Nothing ever sends it back to the page. If the server address starts with
  `http://` and a token is set or being typed, a line under it says "Plain HTTP: the
  token is sent unencrypted". **Titles only** (on by default) keeps message text off
  your phone; **Hide chat details** also keeps chat names and questions off it. With Titles only
  off, the text, the beginning of the agent's answer included, goes through that server in the
  clear.
- **What.** A table of events by output. The rows and columns are whatever the daemon
  lists, so an event added later shows up in every client without a page update. An
  output that is off gets a dashed column: its choices are kept but cannot be changed
  until you turn the output on again. Out of the box only *Sandbox prompt* is on for
  Browser and Terminal, and every row but *Usage limits* for Phone. A row can carry a short hint from the daemon next to its
  label: *Usage limits* says `90%, 100%, fallback`, when it fires: a plan window
  at 90% and at 100%, and a switch to the [quota fallback model](quota-fallback.md) (`Category.Hint`,
  `internal/notify/settings.go`).
- **When.** *Only when I'm away*, *Quiet hours* (sandbox prompts still notify) and
  *Agent notifications* (at most N an hour, per session). When the quiet-hours time
  zone is set, it is shown after the two times as plain text, as the terminal shows
  it. It cannot be edited on the page: it is set through home-manager
  (`pinned.notifications.quietHours.tz`), and otherwise the daemon's own
  zone applies (`notifyTZReason`, `internal/surfaces/objects.go`; pinned by
  `the quiet-hours row shows the zone as plain text when one is set, and nothing when empty`
  in `web/tests/notifysettings.test.ts`).

Changes are saved the moment you make them; if the daemon refuses one, the row goes
back and shows the daemon's reason. A change made in another browser or in the terminal
appears on its own. A field you are still typing in when yazi stops is saved once yazi is
back; closing the tab before that loses it.

While home-manager pins the notification settings
(`preferences.notifications` in `config.json`), the whole page is **managed**:
`notifications.settings.get` answers with a `managed` flag
(`internal/app/notify_hub.go`), the page shows a *Managed by home-manager*
banner with the way out — change them in home-manager, then run `/reload` or
restart the daemon — and every control locks. A write is refused with the
daemon's sentence (`notification settings are managed by config.json
(home-manager); change them there and reload`) before it leaves the browser
(`web/src/lib/notifysettings.svelte.ts`). **Send test** stays allowed while
the settings are managed, so the configured outputs can still be checked. The
push tokens are set through `secrets.notifications.<output>` while
the object is managed, because the page cannot write them either. Removing
`preferences.notifications` from the configuration and running `/reload`
hands the settings straight back: the hub drops the snapshot it cached from
the managed object (`notifyHub.current`, `internal/app/notify_hub.go`), `get`
stops reporting `managed: true` in the same reload, and your own saved
settings apply again. Pinned by `web/tests/managedlock.test.ts` and
`TestNotificationsManagedRemovedByReloadRestoresDefaults`
(`internal/app/managed_notifications_test.go`); the home-manager side is
[home-manager.md](home-manager.md).

On a phone (the Settings dialog's own phone layout, 600 px and narrower) the table
becomes one card per event with a chip for each output that is on. Tap ntfy or Gotify
to open its own screen with the fields; the back arrow returns. All targets are at
least 40 px tall. A chip that is off keeps an outline and a label you can read (at
least 3:1 and 4.5:1 against the card).

### This browser

The browser shows a system notification only while you are not
[active](#when-a-client-counts-as-active) in its tab.

| State | What you see | What happens |
| --- | --- | --- |
| Permission not asked yet (HTTPS or `localhost`) | **Allow notifications** button | The browser's own prompt appears only when you press that button. Nothing else asks. |
| Allowed | "Allowed" and **Send test** | A system notification while the tab is in the background, or has had no input for two minutes. Clicking it focuses the tab and opens the session (a sandbox request shows its prompt there). |
| Blocked | "Blocked" | Change it in the browser's site settings. Alerts stay in the tab. |
| Plain HTTP (a LAN address, not `localhost`) | "In-tab only" | Browsers refuse system notifications without HTTPS. You get a toast, a count in the tab title (`(2) yazi`) and a short sound. For your phone, use ntfy. |

If you are active in the tab, an event gets only a toast with an **Open** button. Each tab
has its own id (kept for the life of the tab), so two open tabs never both notify for
one event: the daemon picks one.

### Links from ntfy and Gotify

A push notification's click opens `<web address>/#session=<session id>`, with
`&request=<sandbox request id>` when it is about a sandbox request. The page reads that
fragment when it loads and whenever it changes, takes it off the address bar, opens the
session as soon as the connection is up and, for a sandbox request, scrolls its prompt
into view. A pairing link (`#pair=`) is never touched by this: it is read first, and a
fragment that contains `pair=` is ignored here. Proof: `web/tests/notify_runtime.test.ts`
(`#session=`, `#pair=` and malformed-fragment tests) and `web/tests/notify.test.ts`
(`parseOpenLink`).

### How the page tells the daemon you are here

The page reports to the daemon, with `notifications.presence`, whether you are
[active](#when-a-client-counts-as-active) in the tab, how long it has had no input
(`idle_ms`), which session it shows, and that it is still open: on every change, when
you switch session, after the connection is re-made, every 20 seconds, at your first
input after a quiet spell, and, as the tab is closed, "not active". Nothing is sent
per key press or mouse move. The daemon forgets a tab after 75 seconds of silence, so
a closed or crashed tab stops counting by itself. This is what "Only when I'm away"
is judged on.

### The bridge

The settings page reaches the daemon only through four narrow entries in the web bridge
(`internal/remoteui/api_notifications.go`): `notifications.settings.get`,
`notifications.settings.put`, `notifications.test`, `notifications.presence`. Each
rebuilds the request from named fields and refuses anything else. The `kind` of a
presence report is set by the bridge (always `web`), so a page cannot pose as a
terminal. A `notification` event is delivered only to the socket whose last presence
named the event's target tab; the settings broadcast reaches every tab.

### Where the code and tests are

| Claim | Proof |
| --- | --- |
| Rules for which tab shows an event, and how | `web/src/lib/notify.ts`, `web/tests/notify.test.ts` |
| Presence reports, click, toast, badge, "permission only from Allow" | `web/src/lib/notify.svelte.ts`, `web/tests/notify_runtime.test.ts`, `web/tests/ui_notifications.test.ts` |
| Active only for two minutes after real input, in a real browser | `web/tests/presence_idle_browser.test.ts` |
| Settings model, patches, state words | `web/src/lib/notifysettings.ts`, `web/tests/notifysettings.test.ts` |
| Live update from the broadcast, tokens never kept | `web/src/lib/notifysettings.svelte.ts`, `web/tests/notify_runtime.test.ts` |
| The page and its phone layout | `web/src/ui/settings/NotificationsSection.svelte`, `web/tests/ui_notifications.test.ts` |
| The bridge | `internal/remoteui/api_notifications_test.go` |
<!-- END web-ui -->

<!-- BEGIN router (owner: internal/app/notify_*.go) -->
## The router: what is sent, where, and when

The daemon decides once per event; clients only show what it targets at them. Code:
`internal/app/notify_settings.go` (settings model, validation), `notify_router.go` (the pure
routing policy, presence, rate limit, quiet hours), `notify_hub.go` (delivery, methods, hooks).
Tests: `internal/app/notify_test.go`.

### Events

| Category id | Shown as | Raised by |
| --- | --- | --- |
| `sandbox` | Sandbox prompt | a sandbox access request (once per pending request; a subagent's request is reported under its root session's name) |
| `agent_blocked`, `agent_input`, `agent_done` | Agent is blocked / needs input / finished a task | the agent's `notify()` (kinds `blocker`, `input`, `done`; `info` shares the *finished a task* row; see below) |
| `spec_review` | Spec waiting for your review | the agent moves a spec into review, or edits a requirement of a spec already in review (off until you turn it on, except for [Phone](#phone); once per revision, bursts coalesced for two minutes, 12 an hour per session tree; see `docs/spec-driven-development.md`) |
| `turn_finished`, `turn_failed` | Turn finished / Turn failed | the end of a top-level session's turn (not a subagent's, not a cancelled or silent turn). *Finished* is only told for your own messages: see [below](#when-a-finished-turn-is-told) |
| `usage_limits` | Usage limits (hint `90%, 100%, fallback`) | a plan window (ChatGPT, Claude or Antigravity) reaching 90% and then 100%, once each per window until it resets, remembered across daemon restarts; per-minute API limits never raise it. Also every switch to the [quota fallback model](quota-fallback.md). Off in every output until you turn it on, Phone included. Not tied to a session, so a push click opens the web UI without one (`notifyHub.clickURL`). See [usage.md](usage.md#the-usage-limits-notification) (`internal/notify/usage_limits.go`, `TestUsageLimitTrackerFiresOncePerCrossingPerWindow`, `TestUsageLimitsCategoryIsOffByDefault`) |

The daemon sends the list to clients (`notifications.settings.get` -> `catalog`), so a category
added later appears in every client.

### What a notification says

| Event | Text |
|---|---|
| Turn finished | the beginning of the agent's answer; `Done.` when it has nothing to read |
| Work finished | the beginning of the newest answer |
| Turn failed | why, in the words the chat shows (browser, ntfy and Gotify say `The turn stopped with an error:` first) |
| Agent needs input | the question |
| Sandbox prompt | `Needs access:` what it wants and why |
| `notify()` (blocked, input, done) | the agent's title, then its message |
| Spec waiting for review | on the phone `To review:` the spec's title, then how many requirements are to approve |
| Usage limits | the plan and how far, then when it resets |

An answer is told as plain text: no markdown signs, links by their words, and code blocks,
tables, drawings and reasoning written into the answer (`<think>`) left out (`…` marks the gap
after a colon). An answer that is only a drawing
is told by its title. It holds whole sentences where they fit into 300 characters, and is
otherwise cut with `…`. Nothing is removed from it that the chat itself shows.

The browser and desktop notifications carry the same text. The phone's is
[encrypted](#what-leaves-your-computer); ntfy and Gotify get it only with
[Titles only](#titles-only) off and **Hide chat details** off. Code: `internal/app/notify_text.go`;
tests: `TestNotifyReadable`, `TestAFinishedTurnSaysWhatWasAnswered`,
`TestWorkFinishedSaysTheNewestAnswer`, `TestAFailedTurnSaysWhy`, `TestPhoneHearsWhatIsAskedFor`.

### When a finished turn is told

"Turn finished" means **your** work is done, in every output (browser, terminal, phone, ntfy,
Gotify):

- You are told when a turn ends that your message started. A message you send or steer into a
  turn that was already running makes that turn yours.
- Turns yazi starts by itself end in silence: a subagent's report, a message from another agent,
  a background command that ended, a heartbeat or a scheduled prompt, a note after a reload.
- If your message's work goes on after that turn, you are told **once more** when it has all come
  to rest and the last turn has ended. So you hear at most twice for one message. Work that goes on
  means: subagents or background commands still running, their reports (or another agent's
  message) read in a later turn, an active goal, a permission you answer, or the chat carrying on
  after a sandbox restart. A heartbeat, a scheduled prompt or a note about settings is not.

For example: you write "build it and test it with two subagents". The first ring comes when the
agent has handed out the work and ends its turn. The subagents report, the agent reads each report
in a turn of its own, silently, and when the last one is read and nothing is running you hear once
that the work is finished.

A goal you set or resume with `/goal` is your work too: its turns are silent, and you are told once
when it stops. A **failed** turn is always told, also one yazi started; no "finished" follows it.
Permission prompts, questions, spec reviews and the agent's `notify()` are unchanged.

What this does not cover:

- Background commands count from your newest message on: one an earlier message started is not
  waited for once you have sent another, so a server that runs for ever does not stop later news.
  One your newest message started and that never ends does: then there is no second ring.
  Subagents still at work count whichever message started them.
- Cancelling the turn, stopping the chat or editing a message drops the second ring.
- It is kept in memory: after yazi restarts there is no second ring for work from before.
- A prompt a plugin sends is not your message. Neither is a button such as approving a spec, so
  the work that follows it ends in silence.
- The second ring comes a few seconds after everything has stopped. A report or an agent's message
  that arrives in those seconds counts, whoever sent it.

In the daemon log a turn that was not told says `result=skipped reason=not_the_users_turn`.
Proof: `internal/app/notify_turn.go`, `internal/app/notify_turn_test.go`,
`internal/session/turn_from_user_test.go`.

### Defaults

Fresh install: *Browser*, *Terminal* and *Phone* are on, ntfy and Gotify off. For Browser and
Terminal only the **Sandbox prompt** row is ticked; for [Phone](#phone), which says nothing until
one registers, every row but *Usage limits*. "Only when I'm away" is on, quiet hours are
off, agents may send 6 notifications an hour per session. A cell counts only when its output is
on (a dashed cell in the table). Proved by `TestNotifyDefaultsAreSandboxOnBrowserAndTerminal`.

### Who is told: "only when I'm away"

Each yazi client (browser tab, terminal) reports `notifications.presence` whenever its
activity changes and every 20 seconds; the daemon forgets a client after 75 seconds of silence.
While any client is [active](#when-a-client-counts-as-active):

- ntfy, Gotify and Phone stay silent.
- Browser and Terminal stay silent too, except for a **sandbox prompt on a session nobody active
  is looking at**: the active client then shows it (an in-app toast, or a system notification if
  its window is not focused). A prompt on the session you are watching is never sent.

When you are away, exactly one browser tab and one terminal receive each event: the most
recently seen one (ties by client id). Proved by `TestElectionPicksExactlyOneClientPerOutput`,
`TestAwayOnlySuppressesEverythingWhileTheUserIsActive`, `TestSandboxAwayRuleDependsOnTheSessionBeingWatched`.

### When a client counts as active

A browser tab or a terminal counts as active only when both are true:

- **It is in front.** The tab is visible and focused; the terminal has focus. A terminal that does
  not report focus is judged on input alone.
- **You used it in the last 2 minutes.** In the browser: you moved or pressed the mouse or
  trackpad, typed, scrolled with the wheel or touched the screen. In a terminal: a key, the mouse
  or a paste. Coming back to the window counts too, and so does starting the terminal.

A window left open and focused stops counting two minutes after your last input, and says so
within 20 seconds. Your next input makes it count again at once. What the page does by itself, such
as scrolling a streaming answer or loading again after an update, is not input.

Two limits: the page cannot see what you type or click inside an embedded frame (a curio, a
plugin's web view), and the terminal cannot see what you type in your external editor
(`$EDITOR`). A long stretch of only that counts as away.

The two minutes are `INPUT_WINDOW_MS` (`web/src/lib/notify.ts`) and `presenceInputWindow`
(`internal/tui2/app/notify_presence.go`).

### A turn that ended just after you left

With "Only when I'm away" on, the phone, ntfy and Gotify stay silent while you are active. If you
left the desk a minute before a turn ended, you would not hear of it. So such a turn (finished,
failed, or "Work finished") is kept and told **once**, as soon as no browser tab or terminal is
active any more. It is dropped instead when:

- you give any input in any tab or terminal after the turn ended: you were there,
- a newer turn of that chat starts, also one yazi starts by itself,
- you stop or delete the chat, or move to another branch.

Quiet hours still hold it back at that point. Only the newest 64 are kept, in memory, so a restart
of yazi forgets them. Browser and terminal notifications are not sent later. A page or terminal
from before this rule only says "active" or not; while one of those is active, nothing is kept.

The log shows the turn twice: `skipped=…phone=user_active` when it ended, and
`output=phone result=delivered` when it was told. Proof: `internal/app/notify_held_test.go`.

### Quiet hours

Off by default. Between *start* and *end* (24 hour `HH:MM`, wrapping midnight when start is
later than end, read in the chosen time zone or the daemon's own) everything except sandbox
prompts is held back, not queued. Proved by `TestQuietHoursAcrossMidnightAndInTheUsersZone`.
*Usage limits* is not a sandbox prompt, so quiet hours hold it back too, and with "only when
I'm away" on it is not sent while you are active in any client (`decideNotification`,
`internal/app/notify_router.go`).

### The agent's `notify()`

```python
result = await notify("Need the staging password", "Deploy is waiting on it.", kind="input")
# {"delivered": [], "skipped": {"browser": "category_off", ...}, "event_id": "ntf_..."}
```

`kind` is `blocker` (default), `input`, `done` or `info`; `info` counts as *Agent finished a
task*. The title is at most 120 characters and the message at most 600; longer text raises
instead of being cut. By default the three agent rows are off, so `delivered` is usually empty:
that is normal. It is for the moments you must be told, never for routine progress. The agent's
prompt says so in one line (`notifyPromptSection`, `TestSystemPromptTellsTheAgentAboutNotify`).

The call is the host method `notify.send`, which takes no session id from the caller: a kernel
speaks for its own session (a different id is refused), and a plugin may only notify for a
session it is bound to - one the daemon dispatched session-scoped work to it for - and needs
`sessions:write` (`TestKernelNotifyCannotSpeakForAnotherSession`,
`TestPluginNotifyNeedsABoundSession`, `TestPluginNotifyThroughTheHostDispatcher`). Titles and
messages are never written to the plugin audit log (`TestNotifySendIsNotAuditedAndIsPluginSafeHostWrite`).

### Limits that keep a runaway agent quiet

| Limit | Value | Where it is checked |
| --- | --- | --- |
| `notify()` per session | `agent_rate_per_hour` (default 6) | `notifySend`, `TestNotifySendRefusesPastTheRateLimitWithAClearError` |
| `notify()` per root session and all its subagents | 3 x the per-session rate | `TestAgentRateLimitCoversTheWholeSessionTree` |
| `notify()` per plugin, across all its sessions | the per-session rate | `TestPluginNotifyRateLimitCannotBeSidestepped` |
| Sandbox prompts per root session | 30 an hour, including a request asked again after it was denied | `TestSandboxNotificationsAreLimitedPerRootSession` |
| *Send test* | 10 an hour per output | `TestNotificationsTestIsThrottledPerOutput` |
| Clients reporting presence | 32 per kind; a new id past the cap is refused (not evicting a real one) | `TestPresenceIsKeyedByKindAndCapped` |

Every refusal is logged with the session id. Text from a plugin gets the title prefix
`[<plugin id>] ` added by the daemon (`TestPluginNotificationTitlesAreAttributed`), so a plugin
cannot pass its message off as the session's own agent.

Changing the ntfy or Gotify server address while a token is stored needs the token typed again
(or removed): a stored token is never sent to a different server on its own
(`TestChangingTheServerNeedsTheTokenAgain`).

### Agent rate limit

`notify.send` accepts at most `agent_rate_per_hour` calls per session in any sliding
hour; a plugin is also limited in total, so naming many sessions does not multiply its budget
(`TestPluginNotifyRateLimitCannotBeSidestepped`). Past it the call fails with `rate_limited` and says how long to wait; the attempt is
logged with the session id. Proved by `TestNotifySendRefusesPastTheRateLimitWithAClearError`.

### Settings and tokens

One object stored by the daemon (`notifications.settings.get`/`put`). `put` is a patch: send only
what changed. A token is **write-only**: `outputs.ntfy.token` stores it and `clear_token` removes
it; reads show only `token_set`. Tokens live in `notifications-credentials.json` (mode 0600) in
the state directory, never in the settings, logs, events or errors. Proved by
`TestTokensAreWriteOnly`. A configuration file may not carry a top-level
`token_set` row at all: the field is derived from the credential file, and
`notify.ValidateSettingsJSON` (`internal/notify/settings.go`) refuses it in
every value, so a secret-shaped row cannot hide in a managed settings object.

When home-manager manages the settings object
(`pinned.notifications` in the [Home Manager module](home-manager.md#pinned-preferences)),
`get` reports `managed: true` and `put` is refused as a whole: the panel shows
the configuration's values and no stored row can change them. Push tokens are
not part of the managed object either; set them from Nix with
`secrets.notifications.ntfy` / `.gotify`, which are read at
activation and merged into the credential file under its own lock. Proved by
`TestNotificationsManagedByConfig` and `TestNixTokenFileMergeShapeIsReadable`.

### What the log shows

Every outcome is one line with the session id, for example
`notify: session=<id> category=sandbox event=ntf_... output=ntfy result=skipped reason=user_active`.
Reasons: `output_off`, `category_off`, `user_active`, `quiet_hours`, `no_client`,
`not_configured`, `rate_limited`, `not_the_users_turn`
([a turn yazi started](#when-a-finished-turn-is-told)), and `result=failed` with a safe error.

### Push click link

When the web UI is running, a push notification links to `<web UI address>/#session=<id>` (and
`&request=<id>` for a sandbox prompt). The pairing code is never part of the link.
<!-- END router -->

<!-- BEGIN tui (owner: internal/tui2) -->
## The terminal UI

The TUI is a client like the web page: it reports whether you are looking at it, shows the
notifications the router addresses to it, and edits the same settings from `/settings` →
**Notifications** (or `/settings notifications`). Full guide: [tui-notifications.md](tui-notifications.md).

- **Terminal output.** The terminal's own notification escape, chosen from its environment: OSC 99
  for kitty, OSC 9 for iTerm2, WezTerm and Ghostty, OSC 777 for rxvt-unicode, foot and mintty;
  wrapped for tmux (`set -g allow-passthrough on`). When the terminal has none and you are on your
  own machine (not over SSH): `osascript` on macOS, `notify-send` on Linux, started with arguments
  and never through a shell. It stays quiet while you are
  [active](#when-a-client-counts-as-active) in the terminal and puts a line in the status row
  instead. Send test ignores this.
- **Presence.** `notifications.presence` with a stable client id, every change and every 20
  seconds, `active: false` on quit.
- **Settings page.** Where / What / When as in the web page; the matrix rows come from the
  daemon's catalog; tokens are typed masked and never shown again; a plain `http://` server with a
  token shows the same warning as the web page; a change made elsewhere repaints the open page.

Code: `internal/tui2/app/termnotify`, `internal/tui2/app/notify_root.go`, `notify_presence.go`,
`commands_notifications.go`, `internal/tui2/app/panels/notifications.go`. Tests are listed in
[tui-notifications.md](tui-notifications.md#where-the-code-and-the-tests-are).
<!-- END tui -->
