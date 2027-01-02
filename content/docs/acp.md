# ACP agents

`/acp` runs a session's turns on an external coding agent over the [Agent Client Protocol](https://agentclientprotocol.com) instead of yazi's own models. The agent gets yazi's tools (by default `ipython`, which reaches everything yazi's models can do) through an MCP server named `yazi`, and only those: its native tools are switched off. Tool calls run in yazi as usual, with yazi's sandbox, transcript rows and live output.

Built-in agents: `opencode` (default), `claude` (Claude Code) and `codex` (Codex). Any other ACP agent can be added from config (`generic` profile).

## Using /acp

| Command | Effect |
| --- | --- |
| `/acp` | List yazi and the agents. Picking yazi switches back to it; picking an agent opens its panel: use it in this session (or switch back to yazi), its model, permission mode, Connect / Disconnect (whether `/model` lists it), and while it runs the session its options (effort, …), restart and a new agent session. A change reopens the panel on the same row; Esc goes back one level. |
| `/acp on`, `/acp <agent>` | Switch the session to the default agent, or to `<agent>`. |
| `/acp off` | Back to yazi's models; the agent's turns stay in the transcript. |
| `/acp connect [<agent>]`, `/acp disconnect [<agent>]` | Add an agent's models to `/model`, or remove them, without switching the session (no agent: pick one from a list). |
| `/acp model [value]` | Pick or set the agent's model (agent-native names, e.g. `haiku`, `gpt-6-luna`, `opencode/…`). |
| `/acp permissions [<agent>] [manual\|auto\|full]` | Set an agent's permission mode (saved to config). |
| `/acp option [id [value]]` | Show or set the agent's other session options (effort, …). |
| `/acp status` | Agent, model, mode, state, ACP session, context and cost. |
| `/acp restart`, `/acp new` | Restart the agent process (same ACP session), or start a fresh ACP session. |

## Agents as model providers (/model)

An agent is listed in `/model` only after you connect it: a fresh yazi lists no agent models and starts no agent probe. Switching a session to an agent (`/acp <agent>`, `/acp on`, the web chat's agent picker) connects it; `/acp connect <agent>` connects one without switching, and `/acp disconnect <agent>` (or the web chat's settings rows) removes it again. The connected set is daemon-wide and kept in `<state>/acp/connected.json`. Disconnecting an agent does not move a session off it; a session that runs on an agent keeps running there. Naming a disconnected agent's model (`/model claude-acp/haiku`, `rlm.spawn(model="codex-acp/…")`) is refused with the `/acp <agent>` hint, while a child without `model` still inherits its parent's agent.

Every connected, available agent is also a model provider, so `/model` (and the web chat's model picker) lists its models next to yazi's: `claude-acp` (Claude Code ACP), `codex-acp` (Codex ACP), `opencode-acp` (OpenCode ACP), and `<id>-acp` (`<Name> ACP`) for an agent added in config. A model id is the provider plus the agent's own model value: `claude-acp/haiku`, `codex-acp/gpt-6-luna`, `opencode-acp/nano-gpt/deepseek/deepseek-v4-flash`. Connecting an agent is enough; agents that are unavailable (not installed, disabled, misconfigured) are not listed. Connecting or disconnecting an agent, and a background refresh that changes an agent's list, broadcast a session-less `models_changed` event, so the TUI and the web chat read `models.list` again.

- `/model claude-acp/haiku` (or picking it in the selector) switches the session to Claude Code with model `haiku`, exactly like `/acp claude` followed by `/acp model haiku`: the same session settings, model check, notes and handoff. It is refused while a turn runs, like `/acp`.
- Picking one of yazi's own models while an agent runs the session switches back to yazi (as `/acp off`, with the configured `handoff.to_yazi`) and selects that model. A model that does not exist leaves the agent on.
- While an agent runs the session, the session reports the agent's provider and model (`/model` marks it current, `session.info`, `session.list` and the web chat show `claude-acp/haiku`); the stored session model stays yazi's, which summaries and the switch back use. Picking an agent's model never changes yazi's default model for new sessions.
- `/acp` stays for permissions, options, status and restarts; both paths write the same settings.

The model lists are read in the background and cached for a day under `<state>/acp/catalog/` (never while `/model` or a turn waits; a list that is missing or older is refreshed asynchronously, a failed refresh keeps the old list): `opencode models` for opencode (all of its providers' models, several hundred), Codex's model catalog (`codex debug models`) for Codex, and for Claude Code and generic agents, which report models only per session, a short-lived agent process that opens one ACP session without yazi's tools or instructions, reads its model option and stops (Claude Code's session runs in a directory under `<state>/acp/catalog/probe/`). Until an agent has listed its own models, the catalog offers a built-in fallback set, so a connected agent is in `/model` at once: Claude Code `default`, `opus`, `sonnet`, `haiku`, `fable`, `claude-opus-5`, `claude-sonnet-5`, `claude-haiku-4-5-20251001`; Codex the model catalog its CLI generated before, else `gpt-6.1-sol`, `gpt-6-astra`, `gpt-6-sol`, `gpt-6-luna`. Listing them runs and installs nothing. When the agent's pinned adapter is not installed yet (Codex's models can already be listed through its `codex` CLI), these entries are marked `· installs on first use` (the `/acp model` list says `installs the adapter on first use (~350 MB)` / `(~450 MB)`): picking one selects the agent, and its first turn installs the adapter (see *Adapters*). Nothing is installed in the background, and the catalog probe skips an agent whose adapter is missing. A fallback model is accepted without a warning (a model outside the set with one, as before); the agent itself checks it at its first turn. The first session's model option then replaces the fallback set in the cache. The catalog entries have yazi's tool support, no yazi reasoning levels (an agent's effort is `/acp option`), and the context window of yazi's catalog entry for the same model when there is one (`codex-acp/gpt-6-luna` → `gpt-6-luna`). Their cost is the agent's, as below; the entries carry no price, and yazi's catalog prices are not applied twice.

Switching from yazi to an agent hands it a summary of the conversation; switching back keeps the agent's turns as ordinary transcript entries (both configurable, see `handoff` below). Each agent keeps its own ACP session and model per yazi session: switching from one agent to another and back resumes the first agent's session, sends it only what happened since its last reply, and restores the model you chose for it (the agent's configured default only when you never chose one). Messages that the previous agent (or yazi's model) received but did not answer — a failed or cancelled turn — are handed to the new agent as history ("that attempt failed: …"), not sent again as its prompt; only what you type after the switch is the prompt (if you type nothing new, the next turn retries them with the new agent). The web chat has the same picker and settings: it answers the agent's permission dialogs and changes permission modes too.

Agents use their own logins and model access; yazi stores no agent credentials. Log in once with the agent's CLI (`opencode auth login`, `claude` then `/login`, `codex login`). A turn that needs a login fails with that hint and the status shows `auth required`.

## Agents

**opencode** runs `opencode acp`. yazi's tools, instructions and permission rules are injected through `OPENCODE_CONFIG_CONTENT`; providers, models and auth stay those of your opencode config. Your MCP servers are disabled, every native tool is denied (except `read` for free models with `options.free_models_native_read`, below), and plugins are disabled except opencode's built-ins and your provider plugins (`options.user_plugins: true` keeps all, `options.keep_plugins: ["id", …]` keeps some).

OpenCode's free models (`opencode/…-free`) do not work in yazi by default. OpenCode's Zen service serves them only to requests that carry one of OpenCode's own tools and refuses the rest with a free-usage-limit error ("Free models work in OpenCode"); yazi gives every agent only its `ipython` tool, whatever the model. The free models stay listed, marked "not usable from yazi"; selecting one is accepted with a warning, and its turns fail with an explanation naming the option below. Use a paid OpenCode model or one of your own providers, or turn the option on.

`options.free_models_native_read: true` (default `false`) lets the agent use OpenCode's own `read` tool, and only it, while a free OpenCode model is selected — that is enough for Zen to serve the model. Its scope:

- Free models only (`opencode/<id>-free`, with or without a variant suffix). With any other model (paid OpenCode models, your own providers) the agent still sees only yazi's tools, even with the option on. yazi switches between the agents `yazi`/`yazi-full` and `yazi-free`/`yazi-full-free` with the model, without restarting opencode; changing the option itself restarts the agent.
- Read-only: files and directory listings. Every other native tool stays denied and hidden.
- Workspace only: paths inside the session's working directory (and its subdirectories) are allowed; paths outside it are denied — including other parts of the same git repository, absolute paths elsewhere and `..` (opencode checks paths lexically: a symlink inside the workspace that points outside it is followed).
- Not asked: reads inside the workspace run without a permission dialog in both `manual` and `full` mode (yazi's own tools are still asked in `manual`). They show up as ordinary tool rows in the transcript.
- Outside yazi's sandbox: `read` is opencode's tool and runs in the opencode process, so yazi's sandbox and its mount rules do not apply to it; the workspace rule above is enforced by opencode's permission rules.

**claude** runs the Claude Code adapter `@agentclientprotocol/claude-agent-acp` 0.95.0. The installed `claude` CLI is used (`CLAUDE_CODE_EXECUTABLE`), with your login. Every session is created with no built-in tools, no settings files (so no user hooks, allow rules or personas) and `--strict-mcp-config` (no other MCP servers), and with `CLAUDE_CODE_DISABLE_ADVISOR_TOOL=1` (no `advisor` server tool, which would consult an Opus model); yazi's instructions replace Claude Code's system prompt. `ANTHROPIC_API_KEY` from yazi's environment is not passed on (it would switch Claude Code to API billing); set it in the agent's `env` to use a key. Its model list comes from the background catalog probe (see *Agents as model providers*) until the agent runs. When a session is resumed, the adapter's session log (`~/.claude/projects/…`) shows `/model opus` followed by `/model <configured model>`: the adapter restores its default model before yazi applies the configured one. Both are local commands; no request is sent to the default model (every API request in the log uses the configured model).

**codex** runs the Codex adapter `@agentclientprotocol/codex-acp` 2.2.2 with the installed `codex` CLI (or `options.codex_path`) and your `~/.codex` login and sessions. yazi passes per-session overrides (`CODEX_CONFIG`: native tool features and the shell snapshot off (no login shell sourcing your rc files at session start), your MCP servers disabled, the `yazi` server, yazi's instructions as developer instructions) and starts Codex's app-server through `yazi-runtime` with a model catalog stripped of tool metadata. The catalog is generated from `codex debug models` and refreshed daily.

When `claude-agent-acp` or `codex-acp` is not on `PATH`, yazi installs the pinned adapter with `npm` on first use into `<state>/acp/pkgs/` (about 350 MB and 450 MB; the status shows `starting… (installing …)`) and runs it with `node`. No network is needed after that. To use another adapter build, set `command`.

## Configuration

Agents are configured under `acp` in `config.json`; every field is optional for a built-in agent.

```json
{
  "acp": {
    "default_agent": "claude",
    "idle_timeout": "15m",
    "permission_timeout": "10m",
    "handoff": { "to_agent": "summary", "to_yazi": "transcript" },
    "agents": {
      "opencode": { "model": "anthropic/claude-sonnet-4-5", "permission_mode": "manual" },
      "claude": { "model": "haiku", "permission_mode": "auto" },
      "codex": { "model": "gpt-6-luna", "permission_mode": "full", "options": { "codex_path": "/usr/bin/codex" } },
      "my-agent": {
        "profile": "generic",
        "name": "My agent",
        "command": ["my-agent", "--acp"],
        "modes": { "manual": "ask", "full": "allow-all" }
      }
    }
  }
}
```

`idle_timeout` stops an agent process idle that long (`"0"` keeps it until the session closes). Stopping the process keeps what the agent reported: `acp.status` still lists the agent's own options (with the values you picked, so `/acp option` and the web panel keep working) and its cost total, and the session's ACP session id and context reading, so a stopped agent looks like a paused one rather than a fresh one. `permission_timeout` rejects a permission dialog nobody answers after that long (default `10m`, so a `manual` turn with no UI attached does not wait forever; `"0"` waits forever). `handoff.to_agent` is what an agent receives when a session switches to it: `summary` (default, a yazi-model summary of the conversation) or `none`. `handoff.to_yazi` is what yazi's model continues from: `transcript` (default, the agent's turns as they are) or `summary` (compacted with the yazi model first).

`profile` picks the implementation (`opencode`, `claude`, `codex` or `generic`); empty means the built-in profile named like the agent id, else `generic`. `env` adds variables to the agent's environment, `tools` exposes extra yazi registry tools beyond `ipython`, `disabled` hides an agent, and `modes` maps yazi's modes onto agent-native mode values (it also overrides the built-in mappings below). An agent that is not a built-in uses the `generic` profile: yazi's tools go in `session/new` as a stdio MCP server, the instructions go in the first prompt, and the model is the agent's `model` config option. Codex also takes `options.extra_config`, a JSON object merged under yazi's `CODEX_CONFIG` overrides. Edits of the `acp` block made outside yazi apply on `/acp restart` (`acp.restart`) or a runtime reload (`runtime.reload`). A restart is refused while a turn runs (`session_busy`), and a turn submitted while the restart is being prepared waits for it and then runs on the new agent process instead of racing it into a second one.

## Permission modes

The mode is set per agent and maps onto the agent's own permission system. In `manual` and `auto` every permission request the agent sends reaches you as a dialog with the agent's own options; in `auto` the agent's classifier decides first and only escalations reach you. `full` answers requests with "allow once".

| yazi | opencode | Claude Code | Codex |
| --- | --- | --- | --- |
| `manual` | ask for every yazi tool (free models with `free_models_native_read`: workspace `read` is not asked) | `default` | `read-only` |
| `auto` | — | `auto` (classifier) | `agent` (auto review) |
| `full` | allow | `bypassPermissions` | `agent-full-access` |

yazi's sandbox applies inside its tools in every mode.

## Sessions on an agent

- Automatic compaction is skipped while a session runs on an agent (the agent manages its own context). A manual `/compact` still runs, with the yazi model.
- Child agents (`agent.spawn`, `await rlm.spawn(prompt, name="…", model=…, time_limit="1h")`) choose their model like any other model. Without `model` a child inherits the parent's current model, its ACP agent and model included: a child of a session on Claude Code runs on Claude Code. `model="codex-acp/gpt-6-luna"` (any `<agent>-acp/<model>` id) runs the child on that agent and model; a yazi model id runs it on yazi. A child on an agent stores the parent's yazi model as its own. The instructions of every session (yazi's models and agents alike) list the connected ACP providers with a few example ids and this call, so an agent can be asked to "spawn a codex-acp/gpt-6-luna child to do X".
- A child's permission mode: when the parent runs on an agent, the child inherits the parent's effective permission mode (stored on the child as a session override, `acp_permission_mode`, which wins over the agent's configured mode until the session changes it); when the parent runs on yazi, the child uses its agent's configured mode. A mode the child's agent does not support (`auto` for opencode) falls back to `manual`, with a note in the child's transcript and in the spawn result. The child's permission dialogs appear in the child's session; the parent's transcript gets a note ("Subagent <name> needs permission") and the child's progress line says it waits.
- Usage is recorded under provider `acp:<agent>` with the agent's model name (`<agent>/<model>`). When the agent reports a cost (Claude Code's `usage_update` cost, a cumulative session total), each turn's usage record gets the growth of that total since the previous turn, so the footer's session cost includes it; `/acp status` shows the agent's own running total. The agent's own cost always wins. A turn of an agent that reports tokens but no cost (Codex) is priced from yazi's model catalog at the agent's applied model: the model value as a catalog id (`provider/model`, or a model id; the same id under several providers counts when their prices agree), else the part after its first slash (OpenCode's `nano-gpt/deepseek/…`). **These Codex costs are estimates at the catalog's API prices**: a ChatGPT subscription is not billed per token, so the number is what the same tokens would cost through the API, not what you pay. The agent reports one sum for a whole turn, so the estimate uses the normal prices, never the higher ones for long prompts, and leaves cache writes out ([usage.md](usage.md#how-a-request-is-priced)). The usage schema has no estimated-cost flag, so the footer and `/session` show the estimate like any other cost. A turn whose model has no catalog match (or no catalog price) stays unpriced, exactly like a yazi model without catalog prices: the footer then shows no session total (a total shown before that turn disappears), because part of the cost is unknown (it never shows a partial sum as if it were complete). The first turn after an agent restart that loads a session from before cost tracking existed has no agent baseline; for an agent that reports cost it is unpriced as well.
- Tool calls of kind `think` (Codex's "Guardian Review" of each tool call in `auto` mode) are not actions: they show up as a reasoning line with their verdict, not as a tool row, and a denied review also becomes a note.
- Forking or cloning a session keeps its agent selection and starts a fresh ACP session for the copy.
- Workspace instructions (`AGENTS.md` and the other context files) are not part of the instructions an agent is started with: yazi keeps them as append-only notices in the transcript. The agent receives the newest one as a `<yazi-workspace-instructions>` block, once per ACP session and change: at the start of a prompt, right before your message, or, when the instructions change during a turn, with the result of the yazi tool call that ended the tool round. The notices are never sent as your message, as steering, or in a handoff summary.
- The agent's notes (the harness list that [automatic refinement](refinement.md) edits) are part of the instructions it is started with. When notes change after that, the agent gets a short `[notes updated]` text with what is new, changed or removed: at the start of its next prompt, right before your message, or, when they change during a turn, with the result of the yazi tool call that ended the tool round. yazi stores for each ACP session which notes it knows, so a change is told once per session, also after a `/compact`, after you go back in the history tree, and after a daemon restart. Tests: `internal/acpbackend/notes_test.go` and `TestACPAgentIsToldAboutNotes`.
- A message you steer into a running agent (see [Queue behavior](tui-queue-and-selection.md#queue-behavior-queue-or-steer)) reaches it as text with the result of its next yazi tool call; when the turn has none left, it starts the next prompt. A message with a picture is not steered: yazi queues it as a follow-up, so the agent gets the picture itself. Test: `TestSteeringAnACPAgent` (`internal/app/queue_behavior_test.go`).
- Files an agent reads into its own context by itself are left out of that block (it gets only the others, and no block when it reads them all), so it sees each file once. opencode reads every `AGENTS.md` from the session directory up to your home directory (when the directory is inside it, otherwise up to the repository root), unless `OPENCODE_DISABLE_PROJECT_CONFIG` is set. Codex reads `AGENTS.md` from the repository root down to the session directory (only that directory outside a repository); a directory with an `AGENTS.override.md`, docs together larger than 32 KiB, or a Codex config that sets `project_doc_max_bytes` or `project_root_markers` make yazi send those files itself. `CLAUDE.md`, `GEMINI.md` and yazi's user-level `AGENTS.md` always come from yazi. Claude Code (its settings sources, CLAUDE.md included, are off) and generic agents get every file from yazi.
- A yazi tool that waits for a sandbox decision keeps the agent's tool call open until you decide (the bridge's tool timeouts are a day); the decision continues that call, so the agent gets no extra prompt. A decision the tool no longer waits for (the turn was cancelled, or the grant changes the sandbox mounts) resumes the session with one new prompt, as on the yazi model.

## What an agent reads in a message

An agent reads the text of a prompt for itself, and it runs outside yazi's sandbox. Claude Code opens the file an `@path` names (also a quoted or `~` path, a directory, or a link inside the project that points out), and Claude Code, Codex and OpenCode run a leading `/` as one of their commands (`/logout` signs Codex out). So yazi says in what it hands over which text may do that:

- **What you type or paste** stays a command when it starts with `/`. With the sandbox **off**, `@` mentions stay as they are. With the sandbox **on**, a mention that leads outside the project folder is not opened: yazi puts a space after its `@`, so the agent still reads the path as text, and says so in the conversation: `@~/.ssh/id_rsa was not opened: it is outside the project. Turn the sandbox off or copy the file.` Agents read a shorter name than you typed (Claude Code drops what follows the last letter or digit, so `@link*` or `@link…` opens `link`), and yazi stops those too: a mention is left out when anything it could be cut down to is outside. Mentions inside the project work as before. A session on another computer has no project folder where the agent runs, so nothing is inside it.
- **What a card sends** is never a command and never a mention. The client marks it (`session.prompt`, or `session.subagent.prompt` for a subagent's chat, with `"as_text": true`), and yazi puts "The following was not typed by the user as a command:" before it in the same block. The mark stays with the message in the queue, when it is steered, and when it is regenerated or sent again from the session tree unchanged; editing its text makes it yours. A client that does not set `as_text` (an older one) is treated as typing: its `/` text is still a command.
- **Everything else yazi adds** (instructions, the handoff with its old tool output, other agents' messages, notices, notes) never carries a mention. A text of this kind that starts with `/` gets the same sentence before it.

Claude Code 2.1 (adapter 0.95.0), Codex (adapter 2.2.2) and OpenCode 1.18.21 were tried with a stand-in model. Limits: the file is checked when the prompt is handed over, not when the agent opens it; an agent's own custom commands may run whatever they contain; and text you type for Codex can still name a skill with `$`. Tests: `internal/acpbackend/mentions_test.go`.

## Limits

- `yazi --mode acp` (the ACP *server* yazi runs for another client) accepts text
  prompts only. `initialize` advertises `image`, `audio` and `embeddedContext` as
  unsupported, and a prompt carrying such a block is refused with
  `unsupported prompt content: …` rather than silently dropped
  (`internal/acp/acp.go`, `promptText`). `RunRequest` carries a `Text` string
  (`acp.RunRequest.Text`), so images cannot be added without changing the runner
  contract. The ACP *agents*
  yazi drives are unaffected: they get yazi's tools, images included.
- Codex keeps four tools of its own that cannot be switched off: `request_user_input`, `list_mcp_resources`, `list_mcp_resource_templates` and `read_mcp_resource`. The MCP ones only see the `yazi` server; `request_user_input` has no UI in ACP.
- Claude Code adds a never-callable `DeferredToolPlaceholder` (deferred-loading marker) to its tool list.
- Your Codex MCP servers are found in `~/.codex/config.toml` and the project's `.codex/config.toml`, cross-checked with `codex mcp list`; a server defined elsewhere (a plugin) is covered by the plugin feature being off.
- Claude Code refuses `bypassPermissions` when running as root, so `full` fails there.
- A daemon reached only over TCP (no local socket) cannot start the MCP bridge: agents then see no yazi tools.
- Model and mode are re-applied after every session load or resume; the agents do not restore them.
- Changed workspace instructions are added to the transcript when a prompt arrives only while the session is idle; during a turn they are added at the next tool boundary, so a turn that ends without another tool round leaves them to the next prompt sent while idle.
