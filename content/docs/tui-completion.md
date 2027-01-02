# Slash-command completion in the TUI

Typing `/` in the composer opens the completion menu above it. The menu first
lists commands while you type the command's name, and once the draft carries
the command and a space it lists that command's sub-commands (the choices its
usage hint documents, plus the provider ids `/refresh` completes from). The
`@` file menu shares the row above the composer but is described in
[The @ file menu](file-mentions.md); nothing below changes how it works.

## Commands match by prefix, arguments like a fuzzy finder

Command names match by prefix: `/mo` offers `model` and `/sign` offers `login`
through its alias, in the order the command list defines. Only the argument
menu is a fuzzy finder. There you do not have to type the value from the
front: the menu matches a subsequence of the letters, so `/traces uld` offers
`upload`, and it ranks a value your query prefixes or meets on a word boundary
(`openai-codex` for `oc`, the letters after the `-`) above the same letters met
mid-word. (`matchCommand` and `refreshArgumentSuggestions` in
`internal/tui2/app/suggest.go`, the latter scoring with `filemention.Fuzzy`;
pinned by `TestCommandMatchingIsByPrefix`, `TestArgumentMatchingIsFuzzy` and
`TestArgumentFuzzyRankingPrefersTheBoundary` in
`internal/tui2/app/suggest_completion_test.go`.)

A typed argument that some option *starts with* narrows the menu to those
options, and the first `Tab` completes the highlighted one. `/remote s` offers
`start` and `stop` — not `devices`, which the subsequence match also reaches —
and `Tab` writes `start` in; the next `Tab` moves to `stop` and the one after
wraps back to `start`. An argument that starts no option (`uld` for `upload`)
leaves the fuzzy list, and its cycling, exactly as it was, and an empty
argument keeps every option and cycles them all. (`prefixOptions` in
`internal/tui2/app/suggest.go`; pinned by
`TestTabCompletesTheTypedArgumentPrefix`,
`TestTabWithNoTypedPrefixCyclesEveryMatch` and
`TestTabWithAnUnprefixedQueryKeepsTheFuzzyCycle`.)

## Tab completes commands and cycles arguments

- On the command menu `Tab` completes the highlighted command, adds the
  trailing space and opens its argument menu. It never moves between
  commands; use the arrow keys (or `Shift+Tab`, which moves the highlight
  back) to pick a different one first.
- On the argument menu the first `Tab` writes the highlighted value into the
  draft (the inline completion); each `Tab` after it moves the highlight to
  the next value and rewrites the draft, and `Shift+Tab` moves to the previous
  one. Both wrap around at the ends, and the menu stays open while you cycle.
  With a single value, or when the draft already names the highlighted value,
  `Tab` completes it instead.
- `Enter` accepts the highlighted candidate into the composer and closes the
  menu; it does not run anything. The next `Enter` runs the command. When the
  draft already equals the highlighted candidate there is nothing to accept,
  so the first `Enter` runs it right away.
- The exception is a *fresh* argument menu: nothing typed after the accepted
  command's space and no value cycled to. There `Enter` runs the bare
  command — `/mcp` stays `/mcp`, not `/mcp list` — because committing the
  menu's first option would run something you never picked. A value you
  reached by typing, cycling or the arrow keys accepts on the first `Enter`
  as above.
- `Esc` closes the menu and leaves the draft as it is.

(`root_key.go` routes the keys; `cycleSuggestion`, `stepSuggestionBack` and
`acceptSuggestion` in `internal/tui2/app/suggest.go` do the work. The first
`Tab` completing the fresh menu's first option is pinned by
`TestTabOnAFreshArgumentMenuCompletesTheFirstOption`, the rest by
`TestTabCyclesArgumentCandidates`, `TestTabCompletesTheHighlightedCommand`,
`TestEnterAcceptsTheHighlightedCandidateWithoutRunning`,
`TestEnterOnTheFreshArgumentMenuRunsTheBareCommand`,
`TestEnterOnATypedArgumentAcceptsFirst`,
`TestEnterAfterATabCycledCandidateAcceptsFirst` and
`TestEnterOnExactTextRunsImmediately`
(`internal/tui2/app/suggest_completion_test.go`).)

## The first option is what the bare command does

A command whose argument menu offers verbs also has one option that names what
the bare command does, and the menu lists it FIRST, highlighted the moment the
menu opens. Enter on a fresh menu has always run the bare command, so it and
the highlighted option are the same action now: `/remote` starts the web
remote and its menu opens on `start`; `/mcp` opens the connection list and its
menu opens on `list`. The first `Tab` completes that first option into the
draft — the menu opens highlighted on it, so the option that names the bare
action is reached without stepping past it — and the `Tab`s after it cycle
onward from there.

| Command | First option (the bare action) |
|---|---|
| `/remote` | `start` — start the web remote |
| `/mcp` | `list` — the MCP connection list |
| `/plugins` | `list` — the installed plugins |
| `/acp` | `list` — the agent roster (its usage metadata in `internal/commands` lists `list` first, so the menu opens on it) |
| `/traces` | `status` |
| `/nightly` | `status` |
| `/sandbox` | `status` |
| `/autonomous` | `status` |
| `/heartbeat` | `status` |
| `/spec` | `status` |
| `/fullscreen` | `toggle` |
| `/speed` | `toggle` |
| `/tier` | `panel` — the service-tier selector |

(`defaultArgs` and `withDefaultArgument` in `internal/tui2/app/suggest.go`
order the menu; the handlers in `internal/tui2/app/commands*.go` and
`acp.go` accept the verb with exactly the bare behaviour — pinned by
`TestArgumentMenuListsTheBareDefaultFirst` and the handler tests in
`internal/tui2/app/default_args_test.go`, and by
`TestEveryAdvertisedSubcommandIsAccepted`.)

`/sandbox`'s menu also offers `requests`, `allow` and `deny`; the id and the
scope after them are typed (see "Answering a request" in
[sandbox.md](sandbox.md)).

Commands whose argument is a value you type (`/model [search]`,
`/compact [instructions]`, `/goal [objective]`, `/btw [question]`, `/name`, `/new`, `/chat`,
`/resume`, `/export`, `/import`, `/preview`) open no verb menu and keep no
default: their argument is yours to type.

`/agents.md` spells its choices in its usage hint (`[show|reload]`), so the
menu reads them straight from the alternation: `/agents.md <tab>` offers
`show` first and completes it on the first `Tab`, and `/agents.md r<tab>`
narrows to `reload`. A hint with a single bracketed word is ambiguous on its
own - `[reload]` could be a choice or a value you type like `[search]` - so a
command that cannot carry an `|` in its hint names its choices in the
`literalArgs` table instead. That table is currently empty: every command with
literal choices today spells an alternation.

## The argument menu opens with the space

Accepting a command inserts its name plus one trailing space, and the
sub-command menu opens at that moment — you do not have to type a letter
first. `/mcp` completed to `/mcp ` immediately offers `list`, `get`,
`enable`, `disable` and `remove`. With nothing typed or cycled yet, `Enter`
runs the bare command: `/mcp` sends `/mcp`, not the menu's first option. From
there the first `Tab` writes the first option in (`list` for `/mcp`), the
`Tab`s after it cycle the sub-commands, `Enter` accepts the highlighted one
into the draft, and the `Enter` after that runs it — the same for an argument
you typed yourself. A command whose usage names a value instead of choices
(`/model [search]`) opens no menu; its argument is yours to type.

(`acceptSuggestion` clears the hold that used to suppress the menu until the
next keystroke; pinned by `TestArgumentMenuOpensRightAfterTheAcceptedSpace`
and the sub-command part of `TestSlashCompletionAppendsTheArgumentSpace` in
`internal/tui2/app/suggest_test.go`.)

## How many rows the menus show

The slash menu, a command's argument menu and the `@` file menu all show the
same number of candidates at a time: the **Autocomplete max items** setting
(`autocomplete_max_visible` in `/settings`, 3 to 20, default 5). A longer list
scrolls with the highlight and says how many rows are above and below it
(`↑ 3 · ↓ 12 more`); the highlighted command's description sits under the
list. Every menu row sits above the prompt box: the menu takes its rows from
the conversation, never from the prompt. On a terminal too short for the
whole menu it shows fewer candidates instead, keeping the highlighted one and
the `more` line in view, and drops the description first.

For example, with `autocomplete_max_visible` set to `10`, typing `/` shows ten
commands; moving the highlight to the last command scrolls the list and the
last command stays readable above the prompt.

(`suggestionHeight` and `menuWindow` in `internal/tui2/app/suggest.go` size
the band and the painted window from the same count; pinned by
`TestCompletionMenusStayAboveThePromptBox` in
`internal/tui2/app/suggest_prompt_overlap_test.go`.)

## The session tree selector

`Escape` on an idle prompt (or `Tab` on an empty one) opens the session tree:
a flat branch view with the filter modes `[default]`, `[no-tools]`, `[user]`,
`[labeled]` and `[all]`, cycled with `Ctrl+O`/`Ctrl+Shift+O` and jumped to
directly with `Ctrl+D`, `Ctrl+T`, `Ctrl+U`, `Ctrl+L` and `Ctrl+A`. Type to
search, `↑/↓` to move, `←/→` to page, `Escape` to close.

`Enter` on a row rewinds the session to just before that entry — the "fork
before the message" move — and puts the prompt's text back in the composer so
you can edit and resend it. Two rules keep that from multiplying branches:

- `Enter` on a prompt the agent never answered does nothing but close the
  panel and report it: *"The agent never answered this prompt, so there is
  nothing to fork."* There is no answer to abandon, and rewinding would only
  set the session up to append an identical unanswered copy when the restored
  draft is sent again. `Enter` on an answered prompt still forks normally.
- The `[user]` list shows only prompts the user typed. Rows the harness
  submitted in the user channel on the user's behalf — the relays of other
  agents' messages, heartbeat beats and the wake and system-notice prompts
  that older builds kept in the user channel before they became notices, and
  a beat that had to stay a user message because it carried content parts —
  are model input, not rewind points, and stay out.
  The daemon decides which rows those are and sends the answer as each
  user-channel row's `origin` (`user`, `agent` or `harness`) in
  `tree.projection`; the terminal reads that field and never matches the text
  itself (see [harness-notices.md](harness-notices.md#who-wrote-a-user-channel-row)).
  A prompt you type is stamped as yours when it is sent, so a message of yours
  that opens with a harness tag such as `[system notice]` stays in the list.
  Only a row an older build stored without any stamp is judged by its first
  line, and there a typed tag cannot be told from a real notice. `/fork` lists
  the same messages: its rows come from `session.history`, which leaves the
  agent and harness rows out. The stored harness notices (the expandable
  `[subagent completed]`-style rows) are not messages at all and never appear
  in any mode as user prompts.
- The `[user]` list hides an unanswered prompt that carries an identical
  unanswered prompt below it and keeps the deepest one: rewinding to either
  abandons the same tail and restores the same text, so the copies above only
  repeat the row. Answered prompts and the other filter modes list every row
  unchanged.

Opening the tree twice in a row (two fast `Escape` or `Tab` presses racing the
projection reads) replaces the open selector instead of stacking a second one,
so a selection always leaves the panel closed.

(`commands_sessions.go` builds the command, `commands_panels.go` the rows and
the select guard, `panels/tree_panel.go` the panel; pinned by
`TestTreeEnterPopsExactlyOnceWhenTwoBuildsRace`,
`TestTreeEnterOnUnansweredPromptReportsInsteadOfBranching`,
`TestTreeEnterOnAnsweredPromptStillForks`,
`TestTreeEnterOnFailedBranchClosesThePanelAndReports`
(`internal/tui2/app/tree_select_test.go`) and
`TestTreeUserModeHidesDuplicateUnansweredRows`; the user-channel veto is
pinned by `TestTreeUserModeShowsOnlyGenuineUserMessages` and, against a real
daemon for both `[user]` and `/fork`,
`TestUserChannelRowsFromTheDaemonStayOutOfTreeUserAndFork`
(`internal/tui2/app/tree_user_only_test.go`).)
