# Command Code

The `commandcode` provider talks to Command Code's Provider API at
`https://api.commandcode.ai/provider/v1`, the OpenAI-shaped chat completions
endpoint, with the key stored for `commandcode`.

## Session ID

From December 23, 2026 at 00:00 UTC, Command Code refuses a GOAT, Pro or Max
request on `/chat/completions`, `/responses` or `/messages` that carries no
session ID. The refusal is HTTP 400 `session_id_required`, and the request is
not charged. The rule is described on Command Code's
[Provider API page](https://commandcode.ai/docs/provider).

Yazi sends the session ID in the `CommandCode-Session-Id` header on every
request it makes to Command Code:

- **A session's turns** send that session's Yazi id, so every request of one
  conversation carries the same value and the next conversation carries a new
  one.
- **A request outside a session** (for example a title or an endpoint test)
  sends an id generated once for that provider client, so it is never sent
  without one.

The model list (`/models`) needs no session ID, and none is required by the
API for it.
