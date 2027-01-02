# The web UI

This page describes the web chat as it is laid out now: the sidebar, the
header, the new-chat view, the composer, the subagent tree, the right-hand
column, the transcript and Settings. It says what each part does and names the
file that makes it work, so you can check a claim against the code.

Open it with `/remote` (see [Remote execution](remote.md)). The screens below
are the same in a desktop browser and on a phone, except that the sidebar
becomes a drawer on a narrow screen.

## Layout at a glance

- **Left: the sidebar.** Navigation, your workspaces and their conversations,
  and the footer with Settings.
- **Middle: the conversation.** The header, the transcript, the activity strip,
  and the composer under them. Before the first message, this is the new-chat
  view.
- **Right: one panel at a time.** Side threads (`/btw`), a curio, or a subagent.
  Opening one closes the others.

Where this lives: `web/src/ui/Shell.svelte` (the three columns),
`web/src/ui/sidebar/`, `web/src/ui/Session.svelte` with `ui/header/`,
`ui/conversation/`, `ui/newchat/` and `ui/composer/` (the middle column),
`ui/panels/` (the right-hand column) and `ui/settings/`. Colours and sizes come
from `web/src/ui/ui.css` and `web/src/yz-tokens.css`. Tests: `web/tests/ui_*.test.ts`.

## Sidebar

### Top row

- **Hide sidebar** and **Search** sit at the left of the row. Search opens the
  command palette (below).
- **Back** and **Forward** step through the conversations you opened in this
  tab, the way browser buttons do. They are disabled when there is nowhere to
  go. Their history is kept per browser, so a reload keeps it but another
  browser does not see it.
- When the sidebar is hidden, the header repeats the same controls.
- On a phone you can also **swipe to the right** anywhere on the page to open
  the sidebar, and swipe to the left to close it. A sideways stroke that starts
  in a text field or on something that scrolls sideways (a code block, a wide
  table) stays with that element (`web/src/lib/swipe.ts`, wired in
  `ui/Shell.svelte`; tests: `web/tests/ui_swipe.test.ts`).

Where this lives: `web/src/ui/sidebar/Sidebar.svelte` (the top row, Back and
Forward), `web/src/ui/header/SessionHeader.svelte` (the header's copies of
them), `web/src/lib/nav.svelte.ts`. Tests: `web/tests/ui_sidebar.test.ts`.

### Search and commands (⌘K / Ctrl+K)

Press **⌘K** on macOS or **Ctrl+K** on Linux and Windows, or click the search
button at the top of the sidebar (or in the header while the sidebar is hidden),
to open one search box from anywhere, even while you are typing a message. It
finds:

- **Conversations**, by title or workspace. With nothing typed it lists the
  most recent ones. Subagent runs show only when your search matches them.
- **Settings**: each section and the main settings, by name or a common word
  for them. Type "dark mode", "avatar" or "ssh", press Enter, and Settings opens
  on that setting.
- **Actions**: switch the theme, hide or show the sidebar, open side threads,
  keyboard shortcuts, the Specs page and the **Usage** page.
- **New chat**. Type a message and choose **Start "…"** to begin a new
  conversation with it right away, in the current workspace. On a **New chat in
  <workspace>** row, Ctrl+Enter (⌘↵ on macOS) starts your text in that workspace
  instead. A message the daemon refuses leaves no empty conversation behind; the
  palette stays open and says why. A palette start uses the daemon's default
  model and sandbox, not the picks in the new-chat composer.

Arrow keys select, Enter opens, Esc (or the shortcut again) closes and puts the
keyboard back where it was.

Where this lives: `web/src/ui/palette/Palette.svelte`, `web/src/lib/palette.ts`
(the rows and the ranking), `web/src/lib/startchat.ts` (Start "…"),
`web/src/lib/settingsfocus.ts`. Tests: `web/tests/ui_palette.test.ts`.

### New chat, Usage and Specs

- **New chat** opens the new-chat view. The shortcut is ⌥N on a Mac, Alt+N
  elsewhere. It is in `conversation.new` in `web/src/lib/keys.ts`.
- **Usage** opens the Usage page in the main area: plan limits, token totals and
  statistics (see [Usage](#usage) below and [usage.md](usage.md)). It took the
  place of the old **Plugins & skills** row, which only opened Settings on the
  Plugins tab; plugins are still in Settings › Plugins and in the command palette
  (*Plugins*). On a phone the row also closes the drawer. Pinned by
  `the sidebar row "Usage" replaces "Plugins & skills" and puts the phone drawer away`
  and `plugins stay reachable: Settings › Plugins and the palette's Plugins entry`
  (`web/tests/ui_usage.test.ts`).
- **Specs** opens the Specs page (see [Specs](#specs)).

### Workspaces

- The list has one grouping: **workspace** (a folder). A workspace's name is
  its folder name. You cannot rename a workspace.
- Hover a workspace to show two quiet buttons. **+** starts a new chat in that
  folder. **⋯** opens the workspace context (the instruction files the model
  receives, see [Workspace context](agents.md)).
- Every workspace starts open, with its conversations nested under its header.
  Click the header to fold it. Your choice for each workspace is remembered in
  this browser. A workspace shows its newest few conversations, then a
  **Show N more** row.
- **Sort** (the icon next to the Workspaces label) toggles between *recent* and
  *name*. Your choice is remembered in this browser.
- Search filters the sessions by name. While you search, every row unfolds.

Where this lives: `web/src/ui/sidebar/WorkspaceRow.svelte` (the folder header,
`+` and `⋯`, folding), `web/src/ui/sidebar/WorkspaceList.svelte` (sort, Show N
more), `web/src/lib/rail.ts` (the grouping). Tests: `web/tests/ui_sidebar.test.ts`,
`web/tests/rail.test.ts`.

### Row glyphs

Each conversation row can show one of these in its leading slot:

| Glyph | Meaning |
|---|---|
| Spinner | The conversation has a turn running. |
| Amber ring | The conversation is waiting for your approval. |
| Small grey dot | Idle. |

There is no unread marker: a busy agent flashed between it and the spinner.

A **cloud** on a workspace or a row means the work runs on a remote endpoint.
Hover it to see the endpoint's name. A local conversation shows no extra
glyph, only its age.

Where this lives: `web/src/ui/sidebar/SessionRow.svelte` (the glyphs),
`web/src/ui/sidebar/WorkspaceRow.svelte` (the cloud and endpoint status).
Tests: `web/tests/ui_sidebar.test.ts`.

### Footer

- The line under your name reads **Connected**, **Connecting…** or
  **Disconnected**, following the page's connection to the daemon.
- When yazi is not running, for example after `yazi shutdown`, the page says
  "yazi is not running. Open yazi to go on." and comes back by itself once it is,
  as you left it: open windows and what you typed in them stay. After an update of
  the web chat it loads anew, but only once nothing typed is left in a field (you
  sent it or closed it). A lost network connection does not say this: the page
  only shows that it is disconnected.
  A settings field you were in is saved, and a desktop menu command or a clicked
  notification runs, once yazi is back; a closed tab forgets them.
  An open terminal starts yazi again itself; until it is up, what you do there
  answers "yazi is starting again".
- The gear opens **Settings**. The keyboard shortcuts dialog is in Settings
  too, and it also opens with `?` outside a text field.
- Your **name and picture** show next to the gear. Set them in Settings ›
  Appearance › Profile (see [Appearance](#appearance)); without them the foot
  shows `yazi` and its initial.

Where this lives: `web/src/ui/sidebar/Sidebar.svelte` (footer and status text),
`web/src/ui/sidebar/Avatar.svelte` (the picture and initial),
`web/src/lib/profile.svelte.ts`, `web/src/ui/settings/ShortcutsDialog.svelte`.
Tests: `web/tests/ui_profile.test.ts`.

## Header

The header sits above the conversation. It shows the title, and on the right the
actions for the open conversation.

- **Title.** Click the title, or press **F2**, to rename the conversation.
  **Enter** saves, **Escape** cancels, and an empty name is refused with a
  message. The workspace name appears before the title as a quiet crumb.
- **Curios** (globe). Shows a count when the session has curios open. See
  [Curios](#curios) below.
- **Side threads.** Opens the side threads panel in
  the right-hand column. It shows a dot when a side answer arrived while the
  panel was closed.
- **⋯ (session actions).** Rename (F2), Fork…, History tree…, Workspace
  context…, Export transcript, and Delete….
  Fork… and History tree… list the messages you wrote, from the daemon's
  `session.history`. Another agent's message relayed into the conversation
  and a harness wake or notice are not listed: the daemon leaves them out
  (see [harness-notices.md](harness-notices.md#who-wrote-a-user-channel-row)),
  and the page shows the rows it gets without filtering them again
  (`web/src/lib/historyrows.ts`, `web/tests/historyrows.test.ts`).

### Delete

Delete asks twice. The first press on **Delete…** swaps the item to **Delete
permanently**, with the line "Can't be undone." Pressing Cancel leaves the
conversation alone. On a phone these buttons are 40 px tall.

Deleting the conversation you have open closes it and takes the row out of the
sidebar, so you land on the new-chat view; deleting any other row just removes
it. A deleted conversation's subagent sessions go with it, in one tree the daemon
removes. The TUI's session roster does the same thing (`Ctrl+X` twice on a row,
`docs/keybindings.md` › Removing a session): the open conversation can be
deleted there too, and the terminal then opens a fresh conversation in the same
folder and says `Deleted <name>`, which is the terminal's version of this
landing view. A refusal is shown as the daemon's message in both, and neither
client moves in that case.

Where this lives: `web/src/ui/header/SessionHeader.svelte` (title, F2 and rename),
`web/src/lib/sessiontitle.svelte.ts` (the rename rules),
`web/src/ui/header/SessionMenu.svelte` (⋯ items and the two-step delete),
`web/src/ui/header/CuriosButton.svelte`, `web/src/ui/header/SideThreadsButton.svelte`.
Tests: `web/tests/ui_header.test.ts`.

## New chat view

Press **New chat** (or ⌥N) to open it. Nothing is created until you send the
first message.

- **Heading.** The folder name is the large heading, and its path sits below it
  in a small pill. This is the folder the first message starts in.
- **Folder chip.** The folder is chosen from the chip in the composer's meta
  row. It lists your recent workspaces, with a search box, and a **Browse…**
  row at the bottom.
- **Browse…** opens a folder browser in the same menu, over the folders of the
  machine the daemon runs on (not of the browser's machine, so it works when
  the daemon is on a server). It starts at the daemon user's home. The top
  field takes a typed or pasted path (Enter goes there); the path below it is
  clickable segments; **Up** and the folder rows move around, and a repository
  folder wears a branch glyph and a link to a folder a link glyph. The filter
  narrows the current folder as you type, **Show hidden** adds dot folders (at
  most 500 folders are listed), and **Use this folder** starts the new chat
  there, with the same check as a typed path. Only folder names cross: never
  file names, sizes or contents. A folder that cannot be read says so in one
  line.
  Keys: ↑/↓ move, Enter or → opens, ← or Backspace on an empty filter goes up,
  Esc clears the filter and then closes the browser.
- **Type a path…** replaces Browse… when the endpoint chip names a remote
  endpoint (its folders are on that machine, which the daemon cannot list) or
  the daemon is too old to have `fs.browse`. It takes an absolute path (for
  example `/Users/you/project`). The page refuses a relative path before you
  send. The daemon checks the folder itself when the first message creates the
  session, so a folder it cannot use is refused then.
- **Remote workspaces** show a cloud and the endpoint's name.
- **Endpoint** and **sandbox** chips sit in the same meta row. They apply to the
  first message.
- **Suggestion pills** (Review my uncommitted diff, Explain a failing test, Map
  this codebase) fill the draft. They do not send it, and text you already typed
  stays.
- The new-chat background (Orbit by default) sits behind this view. See
  [Settings › Appearance](#appearance). The frosted composer blurs the
  background behind it, and the meta-row chips carry a soft halo so they stay
  readable as the background moves.
- On a phone (narrower than 480px) the model chip keeps the model's name in
  smaller text (the effort word moves into the menu), and the row under the
  composer stays on one line: its chips use smaller text and a long label
  shortens instead of wrapping (`ui/composer/modelmenu.css`,
  `ui/composer/MetaRow.svelte`; tests: `web/tests/ui_composer_phone.test.ts`).
- On a phone the heading, composer and suggestions are centred like on a wider
  screen, with the orbit behind the composer (`ui/newchat/NewChat.svelte`;
  tests: `web/tests/ui_newchat.test.ts`).
- If the daemon refuses the first message (for example, the provider has no key
  or login), the conversation that message created is deleted, so no empty row is
  left in the sidebar. Your text stays in the draft, the workspace, endpoint, and
  model choices are kept, and the refusal is shown above the composer. A
  conversation that already existed, or one that received any message, is never
  deleted. Code: `web/src/lib/firstsend.ts` (`sendFromLanding`), called by
`ui/composer/Composer.svelte` (`deliver`). Tests: `web/tests/firstsend.test.ts`.

Not available: there is no *Clone repository*, no *Open folder* browser, and no
*No folder* choice. A session needs a folder, so a new chat always has one.

Where this lives: `web/src/ui/newchat/NewChat.svelte` (heading and path),
`web/src/ui/composer/WorkspaceMenu.svelte` (folder chip, recent list, Type a
path…), `web/src/lib/workspace.svelte.ts` (`typedFolder`, the browser-side
check), `web/src/ui/newchat/NewChatSuggestions.svelte` (pills), `web/src/lib/newchat.ts`.
Tests: `web/tests/ui_newchat.test.ts`.

## Composer

The composer is one line when empty and grows as you type, up to a limit, then
scrolls.

- **Attach an image** (the + button) adds an image. You can also paste or drop one. See
  [Pasting images](pasting-images.md).
- **Send** submits. While a turn runs, the composer shows **Stop** and **Send**
  together.
- While a turn runs, a message can wait for the turn's end (**queue**) or go into
  the turn at its next step (**steer**):

  | Queue behavior | Enter and the send button | ⌘Enter (Ctrl+Enter on other systems) |
  | --- | --- | --- |
  | **Queue** (default) | queue | steer |
  | **Steer** | steer | queue |

- **Shift+Enter** starts a new line.

The choice is **Queue behavior** in Settings > Conversation. The terminal and
every browser share it, and an open page follows a change at once. The send
button's tooltip, the placeholder and the shortcuts list (`?`) always say what
the keys do now. On a phone the Enter key makes a new line and the send button
submits, so **Steer** is the way to steer from a phone.

How it works in the less obvious cases is the same as in the terminal and is
listed in [Queue behavior](tui-queue-and-selection.md#queue-behavior-queue-or-steer).

The shortcuts are defined in `web/src/lib/keys.ts` (`composer.send`,
`composer.steer`, `composer.newline`), the lanes in
`web/src/lib/queuebehavior.ts`. Tests: `web/tests/queue_behavior.test.ts`.

**Effort.** When the model you picked can reason at several levels, the model
menu (click the model name in the composer) has an effort slider at the bottom,
under **Model** and **Agent**. The levels are the model's own, lowest to highest; the
current one is named above the track and the chip shows it too. Click a step or
anywhere on the track, or drag the knob: the new level is applied when you let
go, and the menu stays open. With the slider focused, ←/→ change the level, Home
and End jump to the ends, and ↑/↓ move between it and the rows above. The arrow at the right
resets to the model's default level. If the daemon refuses the change, the
slider returns to the previous level and says why. Before the first message of
a new conversation the choice is kept and applied when the conversation starts.
Models without reasoning levels, and external agents (ACP), show no slider
(`web/src/ui/composer/EffortSlider.svelte`, the step logic in
`web/src/lib/modelmenu.ts`; tests: `web/tests/ui_composer_effort.test.ts`).

### Meta row

The row under the composer has two sides.

- **Left.** The workspace (on the new-chat view), the **git branch** (shown when
  the daemon reports one for the workspace; a label only, since the daemon has
  no branch switcher), the **endpoint** the work runs on,
  and the **sandbox** mode.
- **Right.** The **usage chip**, shown only while a plan window that stops the
  model the composer has selected, at its thinking level, is at its limit (for example `Antigravity
  Gemini 3 Flash 100% until Sat 18:02`; it opens the Usage page, see
  [usage.md](usage.md#the-footer-chip)). The selected model is the seat's pair —
  the open conversation's model, or on the new-chat view the composer's pick
  (or the daemon's suggestion while the seat is untouched) — which the model
  seats publish for the chip's reads (`web/src/ui/composer/ModelMenu.svelte`,
  `web/src/ui/composer/AcpModelMenu.svelte`, the store's `seat` in
  `web/src/lib/usage.svelte.ts`), so a full window of a model you are not using
  never shows. Below it, the **detail mode** control (Collapsed, Details,
  Expanded), the **tok/s** reading of the last call, and the **context ring**.
  While the chip shows on a narrow composer, the chips on the left keep only
  their icons.

Hover the ring to open its panel. It shows the context used (tokens and a
percentage), then the same readings as the terminal's footer: *Cache hit* (`↺`, the tokens
read from the cache and their share of the prompt), *Input this session* (`↑`, the prompt
read afresh, including what was written to the cache), output, the speed of the last call and
the average, and cost. Those figures are not repeated in the
row. *Cost this session* reads, by default, `plan` when every call ran on a
subscription and `$X + plan` when some did (X is the billed calls only; Settings
› Appearance › Session cost changes this, see [usage.md](usage.md#session-cost)); for such a session the
plan calls' API price, `At API prices: $Y`, is the line's hover title and a dim
line under it (`costText` and `apiPriceText` in `web/src/lib/usagereading.ts`;
`web/tests/usagereading_plan.test.ts`; see
[footer-statistics.md](footer-statistics.md#sessions-on-a-plan)).

The tok/s reading is hidden when you turn it off with `/speed` (see
[Web chat commands](web-commands.md)).

On the new-chat view the chips on the left read in the bright text colour, over
the background; in an open conversation they use the quieter tone of the rest
of the row. The workspace, endpoint and sandbox menus stay inside the window:
when there is no room below (or above, in a conversation), a menu opens on the
side with more room, and if neither side has enough it gets shorter and scrolls
(`web/src/ui/composer/fitmenu.ts`, tested in `web/tests/ui_composer_fitmenu.test.ts`).

While a tool runs, the line above the composer says what it is doing. A Python
cell reads **Running Python** with the command it runs under it (a cell that
only shells out shows its shell command), never its raw arguments
(`web/src/lib/liveline.ts`, `web/tests/liveline_readable.test.ts`).

Where this lives: `web/src/ui/composer/Composer.svelte` (input, Stop and Send,
Enter behaviour), `web/src/ui/composer/MetaRow.svelte` (the row, endpoint and
sandbox chips), `web/src/ui/composer/UsageChip.svelte` (the usage chip),
`web/src/ui/composer/UsageReading.svelte` (detail mode, tok/s,
branch, the context ring), `web/src/ui/composer/EndpointMenu.svelte`,
`web/src/ui/composer/SandboxMenu.svelte`. Keys: `web/src/lib/keys.ts`.
Tests: `web/tests/ui_composer_meta.test.ts`, `web/tests/ui_composer_keys.test.ts`,
`web/tests/composer_prefill.test.ts`.

## Activity strip and subagents

While a turn runs, a strip sits above the composer. It says what the turn is
waiting for, and has two pills.

- **Subagents** shows the counts of running, idle and inactive agents. Clicking
  it opens the subagent tree.
- **Queued** shows how many messages wait. Clicking it opens the queue, where
  you can edit, remove or save a message before it is sent. Every follow-up
  row you queued yourself (a message waiting for the turn's end) also carries
  a **Steer now** button, which moves that message into the running turn at
  its next step — the same change the terminal's `Alt+I` makes, sent through
  the daemon so every attached client sees it. The move does not rewrite the
  message: a follow-up that carries a pasted image keeps the image. Rows the
  harness queued (the ⚙ rows, such as a `subagent completed` notice) carry no
  button and the oldest-follow-up pick skips them. The button is disabled
  while no turn runs; a message that already steers has a **Steer** tag and
  leaves the list at the turn's next step; the others wait for the turn's
  end. `Alt+I` (`queue.steer`, listed in
  [Keyboard shortcuts](#keyboard-shortcuts)) steers the oldest follow-up of
  yours without opening the queue, and the queue block above the terminal
  prompt advertises the same key (`docs/tui-queue-and-selection.md`).

### The subagent tree

- Each row is one subagent. Its mark shows its state (running, idle or
  inactive), and its name is on the row.
- A limited child shows its notify limits on the row: the **total** limit as
  the job's fixed budget (`notify 45m · 31m left`, restarts only on a message
  from you or an extend) and the **idle** limit as the time without progress
  (`idle notify 30m · 12m left`, restarts when the child writes or you message
  it). These are notify limits: when one passes you get a notice and nothing
  stops the child. Only a child whose clock is running counts down; a finished
  child shows just the notify limits you set, with no "left". A running child's
  countdown moves every second while the tree
  is open, and a moved deadline (a message from you, an extend, new output)
  reaches the open tree through the daemon's `subagent_update` event without
  waiting for the roster poll. [Subagents](subagents.md) has the full rules.
- **Click a row** to open that agent in the right-hand column. The
  conversation on screen stays the same.
- **Stop** (on a running or idle row) ends that agent's current turn. It does
  not stop the parent conversation.
- Branches fold with the chevron. A folded branch says how many agents sit
  below it.
- **Inactive agents are hidden** by default behind an "N inactive hidden" row.
  Tick **Show inactive** to see them.
- Past **8 agents** a filter box appears. Typing narrows the tree to the names
  that match.

### The subagent panel

The panel shows the agent's model, state and endpoint, then its **task**, its
**recent tools** (up to three, newest first), and its output speed (tok/s)
when the daemon reports them. A live line shows what it is doing now. The
detail bar carries the agent's two notify limits under the same rule as the
tree: the total as the fixed budget with its time left, the idle as the time
without progress with its own, and only a working child counts down. Hovering
a limit says it is a notify limit - "Notify after" and "Idle notify": the
parent is notified when it passes, nothing is stopped.

The message box at the bottom sends a message to that agent. If the agent is
running, the message is queued as a follow-up for its next turn. With **Queue
behavior** set to **Steer** it joins the agent's running turn, and ⌘Enter
(Ctrl+Enter) queues it. Stop in the
panel does the same as Stop in the tree. Close the panel with its close button.

The browser stays on the conversation you had open. Opening an agent never
switches to the agent's own conversation.

Where this lives: `web/src/ui/composer/Strip.svelte` (the pills),
`web/src/ui/composer/SubagentTree.svelte` (the tree, folding, inactive rows,
filter past 8), `web/src/lib/subagents.ts` (the tree's data),
`web/src/ui/panels/AgentPane.svelte` (the panel, Stop, message box),
`web/src/lib/subagentpanel.svelte.ts` (opening it closes the other right-hand
panels). Tests: `web/tests/ui_orbit_subagents.test.ts`, `web/tests/subagents.test.ts`.

## Right-hand column

The right-hand column holds one of four panels at a time: side threads
(`/btw`), a curio, a subagent, or a spec (see [Specs](#specs)). Opening one
closes the others. The width is set by dragging its left edge (or its
keyboard separator: focus the edge and use the arrow keys, Shift for coarse
steps, Home/End for the extremes, the same map the sidebar's handle has);
each pane keeps **its own** width in this browser, because a curio wants to
be wide and side threads narrower. The width starts at the pane's mockup
width (side 380, subagent 420, curio 520, spec 560) and can grow up to
**half the window**, so the conversation keeps at least half its width. A
stored width is re-clamped when the window is resized — a choice made on a
wide window never crowds the conversation after the window narrows — and it
is remembered for the pane, not the window. On a phone and in a window
1100px wide or less the column floats over the conversation and has no
handle (`web/src/ui/Shell.svelte`,
`web/src/ui/panels/columnstate.svelte.ts`, `web/src/lib/shellwidth.ts`;
pinned by `web/tests/rightpanel.test.ts`).

The column eases open and shut. In a wide window the conversation narrows and
the column grows over 0.18s; closing eases back the same way, and the column
keeps showing what was in it until it has gone. Switching between panels of
different widths eases too. In a window 1100px wide or less, and on a phone, the
column floats over the conversation and slides in from the right edge and out
again. With the system setting "reduce motion" it opens and closes at once
(`web/src/ui/panels/RightColumn.svelte`, `web/tests/ui_panel_motion.test.ts`).

Where this lives: `web/src/ui/panels/RightColumn.svelte` (the column and its
resize handle), `web/src/ui/panels/columnstate.svelte.ts` (one panel at a time),
`web/src/lib/side.svelte.ts`, `web/src/lib/curios.svelte.ts`,
`web/src/lib/subagentpanel.svelte.ts`. Tests: `web/tests/ui_panels.test.ts`,
`web/tests/ui_panel_motion.test.ts`.

### Curios

A curio is a page the agent published (see [Curios](curios.md)).

- **Header globe.** Its count is the number of curios open in this session. The
  menu lists them. Click a curio to open it beside the chat (in the right-hand
  column). Each row also has:
  - **Open in new tab**,
  - **Copy link**,
  - **Close**. Closing tells the agent that you closed it.
- **Curio card in the transcript.** When the agent publishes a curio, a card
  appears in the transcript with **Open beside chat** and **Open in new tab**.
  The card covers curios published since this page loaded. An older curio is
  listed in the globe menu.

Where this lives: `web/src/ui/header/CuriosButton.svelte` (globe and menu),
`web/src/ui/panels/CuriosPane.svelte` (the panel and its copy, new tab and
close buttons), `web/src/ui/conversation/cards/CurioCard.svelte`,
`web/src/lib/curios.svelte.ts` (close tells the daemon, `curios.session_close`).
Tests: `web/tests/ui_composer_curios.test.ts`, `web/tests/curios.test.ts`.

## Specs

A spec is the plan an agent writes before it builds: an objective, numbered
requirements, tasks and evidence (see [Spec-driven development](spec-driven-development.md)).
The agent proposes; **you** decide. The web UI gives the deciding a real place:
you never type an id or a revision number, and nothing is approved by chat text.

**Where it is.**

- **Header button.** A checklist icon between the curios globe and the side-threads
  button. It appears when the open conversation has a spec and opens the latest one: the
  newest of its own that waits for you, else its newest, else the project's
  ([which spec opens](spec-driven-development.md#which-spec-opens)). An amber dot means that spec is this conversation's own and waits for you: attached to it, or written by it (a spec the agent created in this conversation lights the dot before it is ever attached, by the same rule the button opens with; one that waits in another conversation shows no dot here); the tooltip says
  which (`Spec: Notifications — review needed`). Click, or press `⌘⇧S` /
  `Ctrl+Shift+S`, to show or hide the pane. The key only shows or hides it.
- **The Spec pane** in the right-hand column, 560px wide (full screen on a phone).
  It shows the title, state, objective, progress (`Requirements 9/12 approved`,
  `Tasks 0/9`, whether the conversation is attached and in which mode, with *set by you* when you chose it and the agent cannot change it) and four
  tabs: **Requirements**, **Tasks**, **Evidence**, **History**. Without a spec the
  pane says "No spec yet — Ask the agent to draft one".
- **Sidebar row `Specs`** (after Usage) with an amber count of specs
  waiting for you in every workspace. It opens the **Specs page** in the main
  area: a table of every spec (state, progress, session, last change), the ones
  that need you first, filtered by All, Needs you, In progress or Done. Open one
  and the pane shows it, with or without a conversation. A session row gets a small
  amber dot when its spec waits for you, and a workspace row when any of its
  conversations do.
- **A card above the composer**, "Spec waiting for your review", appears while the
  conversation's own spec waits (with how many requirements are to approve and how many changed
  since you looked). Its only button is **Open spec** (and **Dismiss**): approving
  happens in the pane, never on the card or in the transcript.
- **Palette and `/spec`.** `Open spec`, `Review spec changes` and `Specs: all` are
  in the command palette (⌘K); `/spec` opens the pane (any arguments are ignored:
  the old `/spec approve …` text is not sent from the browser).

**Reviewing.** Each requirement is a card with its criteria and a status
(`proposed`, `approved`, `rejected`). A card that is waiting has **Approve** and
**Reject…**; Reject asks for a comment (up to 2000 bytes) that the agent reads and
answers by revising the requirement. The sticky footer has **Approve all N** (every
requirement still waiting, all or none) and **Approve spec**, which is enabled only
when the spec is in review and every requirement is approved. When the agent
finishes, the footer offers **Approve completion**. What is offered is decided by
the daemon (`spec.view`'s action lists), not by the page, so a button never
appears for something the daemon would refuse. You cannot approve from the
keyboard: Approve is a click or tap on a visible card.

**Cancelling.** The pane's ⋯ menu has **Cancel spec** (on a phone too) while the
spec is not finished. It asks *Cancel this spec? It cannot be reopened.*, with
**Keep** and **Cancel spec**; see [Cancelling a spec](spec-driven-development.md#cancelling-a-spec).

**What changed since you looked.** The first time you open a spec the agent
changed, a banner says *The agent changed 2 requirements since you last looked*
and the cards carry a `changed` mark; **Review changes** shows each change since the revision you last saw, with
what it said before and after (or *Nothing new*; a very long history shows the
newest 200 revisions and says so). The daemon keeps one "last looked" revision per
spec, so looking in the web or in the terminal clears the marks in both. The pane
counts as looked at once it has been on screen for a moment, never from a
background tab. Your own approvals never mark anything.

**If the spec moves while you read.** Your click carries the revision you were
shown. If the agent edited what you were about to approve, the daemon refuses and
nothing is applied: the pane shows the daemon's own sentence (for example *The
spec changed while you were reading: R5 was edited. Nothing was approved.*, the same words the
terminal shows) with **Show what changed**, keeps your place and refreshes the
card, and you decide again. If the daemon's history cannot say what changed since
you looked, the banner says *The daemon could not tell what changed since you
looked* and every click will be refused and re-read. Edits that do not matter to your
click (the agent adding evidence, claiming a task) do not refuse it. A spec the
agent changes while the pane is open updates live.

**Offline.** With no connection the pane keeps the last view readable, says so,
and every button is off.

**Phone.** The pane covers the screen with a Back bar, a segmented control for
the tabs, full-width cards with 44px Approve and Reject buttons, a sticky bottom bar
(**Approve all N**, **Approve spec**) and the diff and the reject comment as bottom
sheets. There is no swipe to approve.

**Security.** Every word of a spec is the agent's, so the page shows it as plain
text (no HTML, no markdown) with control characters removed. The browser reaches
the daemon only through six narrow bridge calls (`specs.list`, `spec.view`,
`spec.revisions`, `spec.diff`, `spec.seen`, `spec.review.apply`); the approval is
applied under a receipt so a reload cannot apply it twice. Details:
[Spec-driven development](spec-driven-development.md).

The Tasks tab shows each task's owner and claim, and a stuck claim has **Release
claim**. Not in the browser yet: **supersede** (the daemon supports it; the
browser has no control for it, so use the terminal's `spec.user` supersede). This
is the next task for this client; the web otherwise matches the terminal panel.

Where this lives: `web/src/lib/spec.ts` (what the daemon answers, as text),
`web/src/lib/specs.svelte.ts` (the store: list, pane, the one write),
`web/src/ui/panels/spec/` (the pane), `web/src/ui/specs/SpecsPage.svelte`,
`web/src/ui/header/SpecButton.svelte`,
`web/src/ui/conversation/cards/SpecReviewCard.svelte`, the bridge in
`internal/remoteui/api_specs.go`. Tests: `web/tests/specs_store.test.ts`,
`web/tests/ui_spec_pane.test.ts`, `web/tests/ui_spec_entries.test.ts`,
`web/tests/spec_cancel_browser.test.ts`, `internal/remoteui/api_specs_test.go`.

## Usage

The Usage page is a main view like the Specs page: open it from the sidebar's
**Usage** row, `/usage`, the palette's **Usage** action or the usage chip under the
composer. It has three sections:

- **Limits**: one card per account (ChatGPT plan, OpenAI API key, Claude plan,
  Anthropic API key, Antigravity, Google API key) with a bar per window, its reset
  time and how old the values are. A plan you are not signed in to has a **Sign in**
  button (Settings › Providers); a key set by the installation carries a `managed` tag.
- **Totals**: the period chips (Today, Week, Month, All time), the scope chips (All
  workspaces, This workspace), the token kinds and a table by provider.
- **Statistics**: the tokens-per-day chart for the last 30 days (the OpenUI
  `BarChart`, stacked by kind), a table by model and the top five sessions; clicking a
  session opens it.

The **Refresh** button asks the providers' usage endpoints again. The page asks the
daemon with `view: true` only while it is open: when it opens, on every
`usage_changed` hint and every 60 seconds, and never after you leave it. On a phone
(390 px) it is one column with 40 px touch targets and no sideways scroll.

What each number means, where it comes from and the refresh rules are in
[usage.md](usage.md). Where this lives: `web/src/ui/usage/UsagePage.svelte`,
`web/src/ui/usage/LimitCard.svelte`, `web/src/lib/usage.ts` (parsing, words, formats),
`web/src/lib/usage.svelte.ts` (the store, the 60 s timer),
`web/src/lib/mainpage.svelte.ts` (the slot it shares with Specs),
`internal/remoteui/api_usage.go` (the bridge entry). Tests: `web/tests/ui_usage.test.ts`
(including `phone rules: 40px touch targets, one column, no sideways scroll`),
`web/tests/usage.test.ts`, `web/tests/usage_store.test.ts`,
`internal/remoteui/api_usage_test.go`.

## Compaction

Compaction replaces older conversation with a summary so the session fits the model's window. The
page shows it with the same words and the same states as the terminal UI
([docs/tui-compaction.md](tui-compaction.md)), so nobody learns one client's version. The daemon
decides what is happening and publishes `compaction_start`, `compaction_progress` and
`compaction_end`; the page only words them.

Every compaction view carries the same icon (`compact` in `web/src/ui/primitives/icons.ts`: a fold line with
one arrow from above and one from below), tinted amber for a background failure and red for a manual
one. The running pill keeps its spinner ring instead, because that says work is in progress.

**The agent keeps working during a background compaction.** An automatic checkpoint runs beside the
active turn: the reply keeps streaming and tools keep running, so the page says nothing in the
transcript until it ends. Only an overflow, or the check before sending the next step, makes the turn
wait, and only then does the turn's own line say so.

| State | Where | What it says |
| --- | --- | --- |
| Background checkpoint | a quiet pill on its own row above the composer; the turn's live line is unchanged | A spinner, **Compacting in the background**, **part 3 of 8** (only once the daemon says how many parts), a thin progress bar (hidden on a phone) and the elapsed time. The context ring under the composer turns and reads **<share> · compacting**; its card (tap or click it) adds the size before and why (**automatic checkpoint**). |
| Before the next step | the turn's live line (the pill steps aside) | **Compacting before the next step**, with **Summarizing older messages · part 5 of 8 · the agent continues as soon as it is done** under it and the compaction's own clock on the right. The daemon marks these events `blocking`; a dispatch that has to queue behind a background checkpoint still summarizing says so with a `waiting` progress, and the pill turns into this line. Plugin `compact.request` calls are `blocking` too. |
| Manual `/compact` | the pill | **Compacting context**, the same parts and clock. |
| Done | a divider in the transcript | **Context compacted 182k → 24k tokens · 1m 12s · Summary**. **Summary** opens *What the model now remembers*, the saved summary (when no model could write it, the row says **Extract only** instead of **Summary**, on a phone **Extract**), with **your messages** under it (below). |
| Failed | a card at the end of the transcript | **Compaction failed · <reason>**, then **Nothing was removed from the conversation · run /compact to try again**, with a **Retry** button that runs `/compact`, shown only while that command can run (the page is connected, no turn is running). A failed background checkpoint is a warning (amber mark, no red border); a failed manual compaction is an error. |
| Stopped | one quiet line | **Compaction stopped · the conversation is unchanged**. |
| Nothing to do | one quiet line, only for a manual or blocking run the page showed (a background checkpoint that finds nothing to cut leaves no row) | **Nothing needed compacting · the conversation is unchanged**. |

**Your messages under the summary.** Opening **Summary** also lists everything you typed in the
part that was compacted, and in the parts compacted before it: **Your messages · 84**, oldest first,
as you typed them, line breaks included, as plain text. The model gets the same list right after the
summary; what counts as your message and the size limits are in [compaction.md](compaction.md).

- A shortened message ends in **…** and a small **cut** mark. The full message is still in the chat
  above.
- When the oldest messages no longer fit, a line above the list says how many:
  **47 older messages left out for space**.
- More than 8 messages start as the 3 oldest and the 3 newest. **Show 78 more** opens the rest right
  where you clicked, so you read on from there; **Show less** at the end closes them again and puts
  **Show 78 more** back under your pointer, or as near as the page allows. Both work the same when
  the chat was scrolled to the bottom.
- A chat compacted by an older yazi, or with nothing typed in the compacted part, has no list.

A model can carry its own compaction threshold and summary model; **Settings >
Model > Compaction** lists one row per configured model with both dropdowns
and **Add a model**, and a field pinned in `config.json` shows managed and is
read-only. The rules (chat > model > global for the threshold, the summary
model's fallback and its one notice) are the daemon's and are described once in
[docs/tui-compaction.md](tui-compaction.md#per-model-settings); the page only
paints `model_compaction` and `model_compaction_managed`
(`web/src/lib/settings.svelte.ts`, `web/src/ui/settings/SettingsDialog.svelte`,
`web/tests/settings.test.ts` and `web/tests/ui_settings.test.ts`).

The divider shows only figures the page really has. The size before comes from the daemon's end
event; the duration is measured by the page from the start it saw to the end it saw; the size after
is one context-meter reading taken right after the end, kept only when it is smaller than the size before
(a meter that had not caught up leaves it out, it is never looked for later). A page that joined or reconnected
mid-compaction knows no duration, and a compaction loaded from history (the divider is the same one)
has none of the figures: it reads **Context compacted · Summary**. A figure that is not known is left
out, never guessed (**Context compacted from 182k tokens**, **Context compacted to 24k tokens**).
Failure, stop and "nothing to do" are not part of the conversation, so they sit at the end of the
transcript, can be dismissed, and clear when the next compaction starts or another conversation opens.

A reconnect or a switch of conversation resets the status from the snapshot: a compaction still
running is joined (**Compacting in the background**, no duration), one that ended while the page was
away is simply over, and the transcript shows its divider.

On a phone the pill has its own row, so it never crowds the **Subagents** and **Queued** pills; the
bar goes and the title ellipsizes before anything overlaps. The divider and its summary wrap, **Retry**
and **Dismiss** are 40px touch targets, and nothing needs hover: tap the ring to pin its card.

Not offered: stopping a background compaction. The daemon has no method for it (a manual `/compact`
cannot be cancelled from the page either), so there is no Stop button for it.

Where this lives: `web/src/lib/compaction.ts` (the state machine and the wording, pure),
`web/src/lib/compaction.svelte.ts` (the store `chat.svelte.ts` feeds), `web/src/ui/composer/CompactionPill.svelte`
(mounted by `Strip.svelte`), `web/src/ui/composer/UsageReading.svelte` (the ring),
`web/src/ui/conversation/LiveLine.svelte` (the before-the-next-step line),
`web/src/ui/conversation/CompactionDivider.svelte` and `CompactionNotice.svelte` (mounted by
`Transcript.svelte`), `web/src/ui/conversation/KeptMessages.svelte` (your messages under the summary,
read strictly from the entry's `kept_messages` by `compactionOf`; `PlaceHold` in
`web/src/lib/transcriptscroll.ts` keeps your place when the list opens or closes). `compaction_progress` is transient (it is never replayed), so the bridge pushes
it to the page as its own frame (`internal/remoteui/api_acp.go`, `relayCompactionProgress`): only the
lifecycle fields cross (a whitelist, so a field added to the daemon's event reaches the page only on
purpose), never the partial summary text, and a repeat is dropped. The snapshot the bridge serves loses
the partial text too (`stripSnapshotCompactionText`). The other two events arrive in the replay stream;
the page orders only progress against the newest end, and a daemon restart (a new replay generation)
resets the status.
Tests: `web/tests/compaction.test.ts` (the `kept:` tests cover the list), `internal/remoteui/api_acp_test.go`
(`TestAPIBridgeRelaysCompactionProgress`), `internal/app/compaction_blocking_test.go`.

## Transcript

- **Hover actions** on a message: **Copy** (user and assistant messages),
  **Fork from here** (both), and, on the last user message, **Revert**. Revert
  puts that message back in the composer and drops what came after it. Fork from
  here copies the conversation up to that message into a new session and opens
  it.
- **Regenerate** sits on the last reply. Beside it the reply shows its model
  and how long the turn took, when the daemon recorded them. The measured output
  speed of the last call is the tok/s reading in the row under the composer
  (a reply's own tokens over the whole turn, tool calls included, would read
  near 0 on a long agent turn, so the reply does not show one).
- **Stopped.** A reply you stopped is marked *Stopped*.
- **Failed turn.** A failure card says *Turn failed* and *Your message is kept.*
  **Retry** runs the turn again. **Switch model** opens the model picker.
- **Approvals.** When a tool asks for permission, the card offers the scopes
  **This once**, **This session**, **This project** and **Always**, plus **Deny**.
  **Add a note** attaches a short note to your answer. While the daemon's
  home-manager configuration manages sandbox permissions exclusively, the
  **Always** chip is disabled with the reason ("global rules are managed
  exclusively by home-manager") and `/sandbox allow <id> global` is refused
  before it is sent; see [sandbox.md](sandbox.md).
  - **The whole path or command is shown.** A long one wraps after a slash, and
    the file name moves to the next line instead of being cut. A very long
    command scrolls inside its own box, and on a short screen the card scrolls
    so that its top stays reachable.
  - **Cut lines are marked, and Allow asks twice.** When the daemon sends only
    the start of a long line in a diff, that row ends with *rest of this line
    is not shown*; rows cut from the end say the diff is cut here. While any
    content is hidden, the first click on **Allow** only arms a confirmation —
    the button reads **Allow again** and a note says what would be written —
    and the second click answers. **Deny** answers at once. Lines
    that arrive whole wrap inside the diff, and a whole diff answers on the
    first click as before.
  - **An answer that could not be applied stays on screen.** For example: *The
    file changed since this diff was made. Nothing was written.* If the request
    is gone, a card titled *Could not apply your answer* names the file and
    keeps the reason until you press **Dismiss** or a new prompt for the same
    file arrives. If a new prompt is already there when the error arrives, you
    see both. The card is kept in the page only, so reloading clears it.
  - **Typing cannot answer a prompt.** An approval card never takes the keyboard
    focus, and each new prompt gets new buttons, so an Enter or Space meant for
    the previous one does nothing.
  - **One press is one answer.** For half a second after a card comes up or
    replaces another one, and after its button changes to **Allow again**,
    **Allow** does nothing, so the second click of a double click or a double
    tap does not allow something you have not read. **Undo** waits the same
    way, because it changes files. The buttons look the same meanwhile. A held
    Enter or Space counts once. **Deny** never waits. The question card below
    follows the same rule: what only refuses (**Dismiss**, **Cancel**, **No**,
    an option that starts with *Reject*, *Deny*, *No* or *Cancel*) answers at
    once, everything else after the half second. Test:
    `web/tests/approval_browser.test.ts` (real presses in a headless Chromium).
- **Questions from an agent** appear as a card. When the question has a
  deadline, the card counts down ("cancels in 0:47"). The card's first line
  names who asks: the connected agent, *An extension*, or *Yazi asks* for a
  question the daemon itself raises (the quota fallback's "Ask first"), whose
  message reads as prose instead of a code block. *Yazi* comes only from the
  request's own `origin` field, which the daemon sets and a plugin cannot; a
  payload that says `"source": "yazi"` is still labelled as an extension. A
  long answer button wraps inside the card, so a phone page never grows wider
  than the screen. A question that asks for text takes the keyboard focus only
  when nothing else has it: if you are typing in the composer, you stay there
  and click the field when you are ready. Code: `parsePrompt` in `web/src/lib/acp.svelte.ts`,
  `web/src/ui/conversation/cards/QuestionPrompt.svelte`; tests:
  `web/tests/question_origin.test.ts` (live and pending requests keep the
  origin, a spoofed payload is not labelled Yazi) and "the question card
  answers wrap inside a 390px phone instead of widening the page" in
  `web/tests/layout.test.ts`.
- **Edit** (the pencil) sits on each of your messages. It puts the message in
  the composer under an **Editing message** bar. Change it and send, and the
  conversation continues from just before that message with your new text. The
  original message and its replies stay in the session's history tree (`/tree`).
  **Cancel** or Esc leaves the conversation untouched and gives back whatever you
  had half-typed. You can edit any of your messages, but only while no turn is
  running; while one runs the pencil stays greyed out ("Finish the turn to
  edit"). A message with attached images cannot be edited (the button is
  greyed out); use Fork from here for those. Code: `web/src/lib/messageedit.svelte.ts`,
  `editMessage` in `web/src/lib/turn.ts`; tests: `web/tests/ui_messageedit.test.ts`.
- **Notices** are one quiet line each: a cog marks work the harness did on its
  own (for example "subagent completed"), an info mark a system notice. Click
  one to see the text the model received.
- **Jump to latest** appears when you have scrolled up. It returns you to the
  end of the transcript. The pill is frosted so the text under it does not show
  through sharply.

Where this lives: `web/src/ui/conversation/MessageActions.svelte` (hover actions,
Revert, Fork, Regenerate and its model/time/speed label),
`web/src/ui/conversation/UserMessage.svelte`, `web/src/ui/conversation/AssistantMessage.svelte`
(Stopped), `web/src/ui/conversation/cards/FailureCard.svelte` (Retry, Switch model),
`web/src/ui/conversation/cards/SandboxPrompt.svelte` (approval scopes; mounted by
`ui/conversation/cards/ApprovalCard.svelte`), `web/src/lib/sandboxfailure.ts` and
`cards/ApprovalFailure.svelte` (answers that could not be applied), `cards/PathText.svelte`
and `cards/ChangeDiff.svelte` (the path and the diff; tests in
`web/tests/ui_approval_prompt.test.ts`), `web/src/lib/question.ts` (the countdown),
`web/src/ui/conversation/Transcript.svelte` (Jump to latest). Tests:
`web/tests/ui_conversation.test.ts`, `web/tests/ui_cards.test.ts`.

A reply's tables keep their columns' own width: a short column never
squeezes to a couple of characters per line while a long column takes the
rest — cells wrap at words (the longest word is a column's narrowest point),
and a table wider than the column scrolls sideways in its wrapper
(`web/src/ui/conversation/Markdown.svelte`, pinned by `web/tests/layout.test.ts`).

A reply's links are clickable: a written `[label](https://...)` link and a bare
`https://` address (also in bold, lists and table cells), read with the same
rules as the terminal, and every link opens in a new tab so the chat stays
where it was (see
[tui-markdown-rendering.md](tui-markdown-rendering.md#links);
`web/tests/markdownlinks.test.ts`).

## Settings

Open Settings with the gear in the sidebar footer. It has a list of sections on
the left.

Sections: **Appearance**, **Model**, **Conversation**, **Notifications**,
**Agents & tools**, **Providers**, **MCP servers**, **Plugins**, **Endpoints**, **Devices**,
**Keyboard shortcuts**, and **About**.

Where this lives: `web/src/ui/settings/SettingsDialog.svelte` (the sections),
`web/src/lib/settings.svelte.ts`. Tests: `web/tests/ui_settings.test.ts`,
`web/tests/settings.test.ts`.

#### The daemon-backed rows

The daemon rows read `settings.get` when the dialog opens and write
`settings.set` the moment a control changes; a refusal puts the previous
value back and shows the daemon's error under the row.

- **Model**: **Default model** — the provider/model pair new conversations
  start on, with a **Clear** control beside it that sends both keys empty in
  one write; a cleared pair means new conversations follow the daemon's
  `config.json` provider/model again. **On a spent plan**
  (`quota_fallback_mode`: Off / Ask first / Switch automatically, stored as
  `off` / `ask` / `auto`) says what happens at the plan limit. **Quota fallback model**
  (`quota_fallback_provider` + `quota_fallback_model`) sits under it: when
  the session's model reaches its plan limit, the turn continues on this
  model; its **Off** option sends both keys empty in one write. Tests: "the
  quota fallback pair parses, writes as one batch and Off clears both keys" and
  "the quota fallback mode parses off|ask|auto and writes its one key" in
  `web/tests/settings.test.ts`.
- **Conversation**: **Auto-compaction**, **Auto-compact at** — the share of
  the context window at which a background compaction starts, shown as a
  percentage (`75%` by default, steps of 5 from 10 to 95, hint *Share of the
  context window*); it sits directly under **Auto-compaction**, is disabled
  while auto-compaction is off, and shows the managed lock when pinned
  (`compaction_threshold_percent`, see
  [tui-compaction.md](tui-compaction.md#when-automatic-compaction-starts)) —
  **Queue behavior** (`queue_behavior`: **Queue** or **Steer**, what Enter and
  the send button do with a message typed while a turn runs, see
  [Composer](#composer)), **Steering messages** and **Follow-up messages** (when
  several of a kind wait: one at a time, or all at once),
  **Detail mode per client** (on: every browser keeps
  its own transcript detail mode, the default; off: all clients share the
  daemon's one `chat_detail` — the same switch the terminal's `/settings`
  row writes, and `web/src/lib/detail.svelte.ts` re-reads it when the row
  flips), and **Diagrams** (off: a ` ```mermaid ` fence renders as code, see
  [mermaid-web.md](mermaid-web.md)).
- **Agents & tools**: **Subagent depth**, **Subagent idle** — a text row, a
  Go duration like `30m`, `0` or `off` never suspends (the same value and
  rules as the terminal's row, documented in
  [tui-settings.md](tui-settings.md#idle-subagents-rlm_idle_timeout); the row
  validates the form before the daemon sees it) — **Sandbox** and
  **Request retries**.
- **Endpoints**: **Transport** and **Trace sharing** (off, manual,
  automatic — the mode the `/traces` commands work with,
  `internal/app/traces_live.go`).

Rows the browser keeps for itself (theme, text size, backgrounds, motion)
live in [Appearance](#appearance) and never reach the daemon; that split is
pinned by `web/tests/surfaces.test.ts` against the surface table in
`internal/surfaces`.

#### Managed rows (home-manager)

A preference pinned by home-manager is **managed**: the daemon always answers
with the configured value and refuses every write to it. `settings.get`
carries the locked keys as a sorted `managed` list (`ui.preferences`' own
`managed` key, relayed by `internal/remoteui/api_web.go:readSettings`), and
the dialog renders those rows read-only: a **Managed by home-manager** tag on
the row, the hint *Change it in home-manager, then run /reload or restart the
daemon*, and a control that cannot be flipped. The **Default model**'s
**Clear** control hides while the provider/model pair is managed. If a change
is attempted anyway, the row shows the daemon's own sentence —
`preference "traces" is managed by config.json (home-manager); change it
there and reload` — without asking the daemon to repeat itself
(`web/src/lib/settings.svelte.ts`, pinned by `web/tests/managedlock.test.ts`).

To un-lock a row, remove it from the home-manager configuration, switch
again, and run `/reload` (or restart the daemon): the row answers with the
user's own saved value again, or the built-in default when they never saved
one. The value the user saved before the pin is still there — the lock never
deletes it.

The **Agents & tools** tab also lists the stored sandbox permissions
(`web/src/ui/settings/SandboxPermissionsSection.svelte`), with or without a
conversation open: the global rules (the daemon's own, including the ones
home-manager manages) are always listed, and the session- and project-scoped
grants appear when you open the conversation they belong to. **Remove** works
on a global rule either way. The list also includes the removals you made —
each shows when it happened and whether the agent has been told, and offers
no Remove while the grant is already gone; see
[sandbox.md](sandbox.md) for the managed rules and exclusive mode.

A minimal pin looks like this in home-manager (`nix/home-manager.nix`):

```nix
programs.yazi-agent.pinned = {
  compaction_enabled = true;
  traces = "manual";
};
```

Every managed key makes the same journey: written into `config.json`'s
`preferences` object at `home-manager switch`, answered by the daemon from
the next `/reload` on, and shown read-only here. The full option list and the
precedence rules are in [home-manager.md](home-manager.md).

### Appearance

- **Profile.** A display name and a profile picture, shown at the foot of the
  sidebar next to the Settings gear. The picture is cropped to a square and
  shrunk to 128px before it is kept, so a large photo is fine (PNG, JPEG, WebP or
  GIF, at most 8 MB). Both are stored in this browser only; they are not sent
  to the daemon or shared between devices. **Remove** brings back the initial,
  and an empty name shows `yazi` (`web/src/lib/profile.svelte.ts`,
  `web/tests/ui_profile.test.ts`).
- **Theme** (Light, Dark, System) and **Text size** (Small, Medium, Large).
  Text size scales the conversation's messages and the side threads (Small
  92%, Large 110%); the sidebar, header and composer keep their size. Changing
  either crossfades the page, and the switchers slide to the new choice (both
  skipped with the system's reduced-motion setting). Code: `web/src/lib/appearance.ts`,
  `web/src/lib/viewtransition.ts`, `web/src/ui/settings/Segmented.svelte`; tests:
  `web/tests/ui_appearance_motion.test.ts`.
- **Session cost.** How the composer usage card's "Cost this session" line
  words the session's spend; the terminal reads the same preference and words
  it the same (usage.SessionCost). **Cost** shows the money alone, with the
  plan calls counted at their API prices (`$12.34`). **Cost + plan** shows
  that same total with ` (plan)` after it (`$12.34 (plan)`). **Plan** (the
  default) keeps the older wording: `plan` when every call ran on a
  subscription, `$X + plan` when some did (X the billed money), and the billed
  money when none did. A session with no plan calls reads the billed money in
  every mode. The row is daemon-backed: it is inert until the daemon answers
  settings.get, and read-only with the managed tag when home-manager owns the
  key (`web/src/ui/settings/AppearanceSection.svelte`, the rule mirrored as
  `sessionCost` in `web/src/lib/usage.ts`; tests:
  `web/tests/cost_display.test.ts`, `web/tests/usage.test.ts`).
- **New chat background.** The background behind the empty new-chat view.
  Default: **Orbit**. Choices: None, Orbit, Drones, Drift, Custom image.
- **Session background.** The background behind an open conversation. Default:
  **None**, so the transcript sits on the plain surface. Choices are the same.
- **Custom image.** Upload a PNG, JPEG, WebP or GIF of at most **8 MB**. The
  image is stored in this browser only (IndexedDB). Other browsers and devices
  do not get it. **Remove image** clears it.
- **Motion**: **Live** animates the backgrounds. **Still** draws each
  background's still picture even when motion is allowed.
- **Intensity**: how strongly the backgrounds show.
- **Dim behind text**: how far the session background is dimmed behind the
  transcript.

#### Orbit as the session background: the drones are the subagents

With **Session background** set to **Orbit**, the drones behind an open
conversation stand for that conversation's subagents (all of them, at any
depth).

- One drone flies for each subagent that is **working**: running, or waiting
  for you to answer a permission request. A parent whose own subagent is still
  working counts as working too.
- When a subagent **starts**, a drone drops out from under the carrier (the
  "mothership"), joins a ring at its nearest point and climbs round it to its
  place.
- When a subagent is **done** (idle, completed or closed), its drone flies on
  round the far side of its ring, comes back in under the carrier and
  disappears there. If the agent is given more work later, a drone launches
  again.
- Drones pass under the carrier one at a time: several launches come out in a
  row, and several returns dock in a row.
- With no subagent working, the scene is the carrier and its rings only.
- At most **8** drones fly at once (the scene has 8 seats, two on each ring).
  If more agents are working, the first 8 in the list fly and the rest wait:
  when a drone has come home, the next waiting agent launches from that seat.
- Opening a conversation, or loading the page, shows the working agents
  already in orbit (they fade in, in place). Only changes after that are
  flown. The roster is read every 2.5 seconds, so a launch or a return starts
  up to that long after the agent changes.
- Changes that happen while the tab is hidden are not replayed. When you come
  back, the drones are simply in place for the agents working now.
- **Motion: Still** (and the system's reduced-motion setting): nothing moves.
  The still picture shows one drone in place per working agent and is redrawn
  when that number changes.
- The new-chat background and the Settings swatches always show the stock
  drones. They do not follow any roster.

Where it sits: the carrier is in the middle of the conversation area, a little
above half-way up (the composer takes the bottom). The conversation area is the
column between the sidebar and the right column, so the scene re-centres when
either of them opens, closes or is resized, and on a phone it is in the middle
of the screen. The new-chat background is not affected: it stays centred on
the new-chat composer.

The scene is behind the conversation. Nothing of it is drawn over the
transcript, the composer or the header: message bubbles and code blocks cover
it, and plain text runs over it.

How strong it is:

- **The carrier, the rings and the stock look** are at one fifth of the
  new-chat strength. **Dim behind text** fades them further under the
  transcript column (at the default, to a little under half). Set it to 0 to
  see them at their full session strength.
- **The subagent drones and their trails** are drawn above that dim, so the
  **Dim behind text** setting does not fade them: they carry information and
  have to read. In the dark theme they are at the same one fifth. In the light
  theme they are drawn in dark slate at two fifths, because pale drones vanish
  on a white page. **Intensity** still scales them with everything else.
- Body text stays readable over a drone: its contrast over the strongest part
  of a drone is 8.45 to 1 in light and 9.33 to 1 in dark (7 to 1 is the AAA
  bar). A drone never adds to the carrier or a ring under it.

Where this lives: `web/src/lib/backgrounds/fleet.ts` (which agents fly, the
cap, the seats), `web/src/lib/backgrounds/orbit.ts` (`setFleet`, the launch
and return flights, `ORBIT_FLEET_ALPHA`),
`web/src/components/backgrounds/Orbit.svelte` (reads the roster from
`web/src/lib/live.svelte.ts`), `web/src/components/BackgroundLayer.svelte`
(the place above the dim; both stay in `components/`, mounted by `ui/Shell.svelte`).
Tests: `web/tests/ui_orbit_subagents.test.ts`, and the drone text budget in
`web/tests/backgrounds.test.ts`.

Where this lives: `web/src/ui/settings/AppearanceSection.svelte` (the controls),
`web/src/lib/appearance.ts` (the defaults and storage),
`web/src/lib/backgrounds/custom.ts` (the custom image, its 8 MB limit and types),
`web/src/components/BackgroundLayer.svelte` and `web/src/components/backgrounds/`
(the drawings; they stay in `components/`). Tests: `web/tests/backgrounds.test.ts`,
`web/tests/ui_settings.test.ts`.

### Notifications

Where yazi tells you it needs you: **Where** (this browser, the terminal, ntfy,
Gotify), **What** (which events go to which output) and **When** (only when
you're away, quiet hours, how often an agent may notify). The page edits the
daemon's one settings object, so the terminal's `/settings` shows the same
values and a change in either shows up in the other without a reload. Only
the **This browser** permission belongs to the browser. Everything about it,
including what the browser does over plain HTTP, is in
[Notifications](notifications.md#the-web-ui).

Where this lives: `web/src/ui/settings/NotificationsSection.svelte`,
`web/src/ui/NotifyToasts.svelte`, `web/src/lib/notify.svelte.ts`,
`web/src/lib/notifysettings.svelte.ts`. Tests: `web/tests/notify*.test.ts`,
`web/tests/ui_notifications.test.ts`.

### Providers

Sign in to model providers and tool integrations, or add a key. At the top,
**Custom providers** lists OpenAI-compatible endpoints (a gateway, a proxy, a
local server such as Ollama): the ones added here, with **Edit** and **Remove**,
and the ones from `config.json`, read-only. Each row shows whether a key is
stored and how many models the daemon found, or why it found none. **Add
provider** opens a form: Name, ID (filled from the name until you type in it),
Base URL and an optional API key. Editing a provider so that it points at
another host removes its stored key (the form says so before you save, and the
row says so after); add the key again. The ⌘K palette's "add provider" opens
the same form. What the daemon checks, where it keeps them and which keys it
sends where: [Custom providers](custom-providers.md).

Where this lives: `web/src/ui/settings/ProvidersSection.svelte`,
`web/src/ui/settings/CustomProviders.svelte`,
`web/src/ui/settings/CustomProviderForm.svelte`,
`web/src/lib/customproviders.ts`. Tests: `web/tests/ui_custom_providers.test.ts`.

### Endpoints

Endpoints are the machines a conversation's tools run on.

- The list shows each endpoint's name, its address, its status (for example
  connected or failed) and how many sessions run there.
- **Add endpoint** opens a form inline, below the list. Fields: **Name**,
  **SSH target** (`user@host`), **Port** (optional) and **Identity file**
  (optional, an absolute path to a key file). Add endpoint saves it.
- The **⋯** on a row offers:
  - **Make default**: new conversations start on this endpoint.
  - **Cancel connect**: stops a connection attempt that is in progress.
  - **Dismiss error**: clears a failed attempt's error from the row.

The composer's endpoint chip uses the same list. See
[Endpoints](endpoints.md) for what the phases and errors mean.

Where this lives: `web/src/ui/settings/EndpointsSection.svelte` (list, ⋯ menu),
`web/src/ui/settings/EndpointForm.svelte` (the inline form),
`web/src/lib/endpointrows.ts` (the rows). Tests: `web/tests/endpointrows.test.ts`,
`web/tests/endpoints.test.ts`.

### Storage

What takes up space in yazi, on this computer or on another machine, and what can
go: open a group, choose, **Delete…**, confirm. **Clean up automatically** and
**Shrink at next restart** are here too. The terminal's `/settings` has the same
page with the same words. Everything about it is in [Storage](storage.md).

- **Escape** goes back one step: it closes the question, then the list, then
  Settings.
- After a restart with **Shrink at next restart** the browser shows "Shrinking the
  database…", with about how long it takes, until yazi is up, then shows the page
  again as you left it, open windows and typed text included. If another program is
  still writing to the database, it says that yazi could not start instead; if yazi
  is killed meanwhile, that yazi is not running.
- On a phone each row has its second line under the name, and the question comes
  up from the bottom.

Where this lives: `web/src/ui/settings/StorageSection.svelte`,
`web/src/lib/storage.svelte.ts`, `web/src/lib/starting.svelte.ts`. Tests:
`web/tests/storage_page.test.ts`, `web/tests/storage_words.test.ts`.

### Keyboard shortcuts

The shortcuts dialog lists the shortcuts for the composer, the queue, the
diagram viewer and navigation. It opens from Settings or with `?`. The
shortcuts cannot be rebound in the web UI yet.

Where this lives: `web/src/ui/settings/ShortcutsDialog.svelte`,
`web/src/lib/keys.ts`. Tests: `web/tests/keys.test.ts`.

## Limits

- **Back/forward stays in this tab.** It is kept only in memory for this tab,
  so a reload or another tab starts with an empty history. Another browser or
  device does not see it.
- **No clone and no folder browser.** A new chat takes a folder you pick from
  your recent workspaces or type as a path. The page cannot clone a repository
  or browse folders.
- **Workspace names are folder names.** They cannot be renamed. Rename the
  conversation, not the workspace.
- **Curio card covers curios published since the page loaded.** Older curios are
  in the header globe's list.
- **No folder is not an option.** A session needs a folder, so a new chat always
  starts in one.
- **Custom images stay in the browser that uploaded them**, and are limited to
  8 MB.
