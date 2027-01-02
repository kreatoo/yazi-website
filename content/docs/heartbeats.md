# Heartbeats

A heartbeat is a prompt the harness re-enters into a chat on a schedule. A
heartbeat can also carry a small Python check: the schedule runs the check first
and the agent is woken only when the check finds something. That keeps a
"look whether the build passed" beat cheap: a run that finds nothing costs no
model request and leaves nothing in the chat.

## Setting one

The agent creates and updates heartbeats from Python in the kernel:

```python
await heartbeat.set(
    id="deploy-watch",
    schedule="*/5 * * * *",
    prompt="Check the deploy and report what changed.",
    label="deploy watch",
)
```

`schedule` is a five-field cron expression or a single RFC3339 timestamp for a
one-shot beat. `delivery` is `"follow_up"` (default: run when the chat is idle)
or `"steer"` (inject into a running turn).

## Adding a check

Pass `poll` as a function or as its source text, and optionally `timeout` in
seconds (1 to 3600, default 60; setting the heartbeat again without it keeps the
old value):

```python
def check():
    import urllib.request
    try:
        body = urllib.request.urlopen("https://example.test/health", timeout=10).read()
    except Exception:
        return None
    return body.decode() if b"deploy=ok" in body else None

await heartbeat.set(
    id="deploy-watch",
    schedule="*/5 * * * *",
    prompt="The deploy looks ready. Verify it and tell the user.",
    poll=check,
)
```

A check defines exactly one top-level function taking zero or one argument. The
argument is a JSON dict (`state`) kept between runs, up to 64 KiB, for small
things like the previous ETag or the last id already seen. Returning
`None`, `False`, `""` or an empty collection means "nothing happened". Any
other value is a finding: it is turned into text (a string as is, otherwise
JSON, otherwise its Python repr) and cut at 4,000 characters with a mark.

A heartbeat without a check behaves exactly as a beat always has: every tick
wakes the agent.

### A command

```python
async def check():
    result = await bash("test -f /tmp/release-done && cat /tmp/release-done")
    return result.output.strip() or None
```

### Waiting

A check may wait itself, for example for a port or a file to appear; `timeout`
gives it longer when needed:

```python
async def check():
    import asyncio
    for _ in range(30):
        result = await bash("curl -fsS http://127.0.0.1:8080/ready || true")
        if "ready" in result.output:
            return result.output
        await asyncio.sleep(2)
    return None

await heartbeat.set(
    id="preview-ready",
    schedule="*/10 * * * *",
    prompt="The preview server is ready. Open it and check the page.",
    poll=check,
    timeout=90,
)
```

### An MCP server

The check sees the chat's MCP connections and can list and call their tools:

```python
async def check(state):
    tools = await mcp.list_tools("deploy")
    if not any(tool["name"] == "release_status" for tool in tools):
        return "deploy server has no release_status tool"
    result = await mcp.call_tool("deploy", "release_status", {})
    value = result.get("value") if isinstance(result, dict) else result
    if value == state.get("last"):
        return None
    state["last"] = value
    return value
```

A server that pushes changes by itself is not part of this; the check asks the
server on its schedule.

## What a check may do

A check runs in a fresh Python process next to the chat's own, on the chat's
machine and inside the chat's sandbox when there is one. It sees plain Python
and the kernel names that make sense there: `mcp`, `bash`, `websearch`, and the
usual `host_request`. It may call:

- `mcp.list_connections`, `mcp.list_tools`, `mcp.call_tool`
- `websearch.search`, `websearch.contents`, `websearch.find_similar`,
  `websearch.answer`
- `process.start` with `synchronous=true` (which is what `await bash(...)` does)
  and the `process.*` calls that wait for and read that same process

Everything else is refused with `not available in a heartbeat check: <method>`.
The check has the chat's permissions, but it never asks for new ones: where the
chat would show a permission prompt (host configuration, the SSH agent, a paid
search confirmation, a sandbox network prompt, a file outside the sandbox), the
check fails at once and says which permission is missing. Permissions the user
takes back apply to the next run. A synchronous command started by a check does
not appear in the chat's process list and never starts a turn by itself.

## Running and limits

- Each heartbeat has at most one check running. A tick that arrives while the
  check is still running is skipped. At most 4 checks run at once across the
  daemon; others wait without spending their timeout.
- A check's own time starts when its Python runs; starting the chat's sandbox
  does not count.
- A check is killed, with everything it started, when it times out, when the
  heartbeat is paused or deleted, when its source changes, when the chat is
  stopped or deleted, and when yazi stops. What it started also ends when it
  returns. A program that detaches itself completely (a daemon) can run on.
- A run that yazi itself cut off, by a restart or because the chat's sandbox was
  replaced, counts neither as a failure nor as a success. A one-time heartbeat
  whose check was cut off that way runs again.
- The same finding does not wake the chat twice. If the agent is busy, one
  waiting beat is kept and is replaced by the newest finding. A run that finds
  nothing clears the remembered value, so the same value wakes again later.
- A failing check is retried on its schedule. After 3 failures in a row the
  agent is told once with the error; after 10 in a row the heartbeat is paused
  and the agent is told. A successful run resets both counts.
- Setting a check returns its first result immediately (waiting at most 60
  seconds; after that the reply is `running` and the run continues). A value
  found by that first run is remembered without waking the agent, because the
  agent has just seen it.

## Seeing and managing them

`/heartbeat` lists each heartbeat with its name or id, status, schedule and,
when it has a check, a line like `checked 2026-01-02 15:04 · found: ...` or
`checked ... · nothing`, followed by the next run time:

```
deploy watch  enabled  */5 * * * *  Check the deploy and report what changed.
  checked 2026-01-02 15:04 · found: deploy=ok
  next 2026-01-02 15:10
```

A woken turn is still a heartbeat notice in the chat, which says why the agent
woke: `heartbeat: deploy watch · check found something · every */5 * * * *`, or
`check failed`.

From Python the agent uses `await heartbeat.list()`,
`await heartbeat.pause(id)`, `await heartbeat.resume(id)`,
`await heartbeat.delete(id)`, and `await heartbeat.set(..., poll="")` to remove
a check while keeping the heartbeat. The `/heartbeat` command also accepts
`status`, `clear`, `pause <id>`, `resume <id>`, `stop <id>` and
`every <duration> <instruction>`.

Checks belong to the chat's agent surface: the plugin host call and the daemon
RPC `heartbeats.set` accept the same fields but refuse to set or change a check
(`poll`, `timeout`), while an ordinary update through them keeps an existing
check.
