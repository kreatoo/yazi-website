# Top-level invocation parity (0.9.5 comparison)

Invocation settings use a client-owned in-process daemon. Temporary API keys never
enter process arguments or the credential store. `--cwd` is applied before config,
resource discovery and runtime startup, then restored.

Supported resource controls: `--no-tools`, `--no-builtin-tools`/`-nbt`, `--tools`/`-t`
(ipython), `--no-extensions`/`-ne`, repeatable `--skill` and `--prompt-template`,
`--no-skills`/`-ns`, `--no-prompt-templates`/`-np`, `--no-context-files`/`-nc`.
Disabling discovery does not disable explicit resource paths. These runtime settings
also apply to RPC, ACP, and resumed sessions using the isolated daemon. A session
already leased by another runtime must first be released; invocation flags do not
reconfigure the shared daemon.

`@file` attachments load bounded UTF-8 text or detected images relative to effective
cwd. Images use structured model content parts rather than textual base64. Mixed
text and image attachments preserve attachment order. Ordinary positional prompt
text precedes attachments. Arguments after `--` remain literal. Unsupported binary
files fail. Model-specific image support remains enforced by provider routing.

`--autonomous` enables the existing continuation engine. Positive integer flags map
to turn, token, continuation, gate-retry, and time budgets: `--autonomous-max-turns`,
`--autonomous-max-tokens`, `--autonomous-max-continuations`,
`--autonomous-gate-retries`, and `--autonomous-timeout-ms`.
`--goal` and `--goal-token-budget` create a goal before the initial prompt.
Goal, autonomous, and attachment invocation flags require a new top-level session;
they are rejected on RPC/ACP and session-resume commands rather than ignored.

`--no-session` uses an in-memory database and a private temporary state root for
legacy imports, credentials, harness, processes, runtime assets, and artifacts.
The root is removed after runtime shutdown, including startup errors. Shared Go
credentials are copied for use, not modified. This is not a zero-write mode: tools,
plugins, project paths, external caches and services are outside this isolation.
Abrupt process termination can leave temporary files. Global Go skills/prompts are
not copied to the private root; explicit paths remain available. Existing-session
resume with `--no-session` is rejected.

The confinement covers the processes the run starts, not only the run itself: the
private root is published as `YAZI_STATE_DIR` and `YAZI_SOCKET_PATH` for every
child (the sandboxed shell, a subagent, `yazi login`, `yazi auth set`), and
`YAZI_DB_PATH` carries the run's own database - `:memory:` for `--no-session`, so a
child does not open your `agent.db`. A child therefore resolves the private
credential store instead of the one under `~/.local/state/yazi`. Without that a
`yazi login` inside a `--no-session` run stored its credential in your real
`auth.json` while the run's own store stayed empty. Configuration is not
redirected: `YAZI_CONFIG`, the plugin root, the theme directory and the sandbox
socket still point at your own files, which is why plugins and external
configuration stay outside the isolation.

Installed 0.9.5 offline mode skips version/background discovery checks and does not
prohibit model inference. Go also skips remote provider discovery. Its Python
provisioner now requires a verified existing runtime or bundled wheels when offline;
it does not silently fetch missing dependencies. Offline wheel provisioning invokes
uv with offline mode and disables Python downloads. Explicit Python interpreters
retain normal verification. A fresh ephemeral root with no bundled wheels needs an
explicit usable interpreter in offline mode.

## Exact remaining blockers

- JavaScript `--extension`/`-e`: Go uses subprocess plugins, not the installed JS API.
- `--theme` and `--no-themes`: no compatible invocation theme discovery/loader.
- Generic resource allowlists: no equivalent invocation-scoped category policy;
  these flags remain errors (existing resource commands manage persistent policy).
- `--autonomous-gate` and `--autonomous-gate-timeout-ms`: no completion-gate command
  executor. The gate-retry budget alone does not implement command execution.
- ACP MCP server declarations are not applied as per-session daemon MCP config.
  ACP effort choices are generic; unsupported choices return settings errors.
  Existing concurrent ACP event-consumer limitations are unchanged.
- Plain positional messages retain Go CLI print-and-exit behavior.

Tests cover attachment bounds/types, parser validation, private config storage,
offline provisioning commands, and RPC/ACP invocation parameter propagation.
