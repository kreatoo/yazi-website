# The session-shared image cache

When you paste an image into the composer - in the terminal UI or in the web
UI - the image is stored once per session, under a number both composers use.
Paste in the web composer, cut the `[image #N]` token out of the draft, and
paste the text into the terminal composer: the image is recognised there too,
and the other way around.

## How it works

The daemon keeps one image cache per session. A client that pastes an image
asks the daemon to store it (`session.image_put`) and the daemon answers with
the image's number; the client then writes the `[image #N]` token into the
draft. Any client of the same session that later sees a token whose image it
does not have - because the token was typed, pasted as text, or cut from the
other client's draft - asks the daemon for that number
(`session.image_get`) and the image appears in its composer again. The client
that sends a draft discards the images the sent text no longer references
(`session.image_discard`).

Numbers are allocated by the daemon, not by the clients. Per session they are
monotonic and never reused while the cache lives, and on the first use in a
session the daemon starts above the highest `[image #N]` that already appears
in the session's stored user messages. A daemon-allocated number therefore
never collides with a token that is already in the conversation history.

## Limits and lifetime

- Only `image/png`, `image/jpeg`, `image/gif` and `image/webp` are accepted,
  and one image is at most 20 MiB decoded (`model.MaxImageBytes`). From the
  web page, or another client of its bridge, one image is at most 10 MiB
  (`webMaxPutImageBytes` in `internal/remoteui/api_imagecache.go`); the web
  page makes a larger picture smaller first (see [remote.md](remote.md)).
- A session's cache holds at most 64 images and 128 MiB of image bytes. A
  paste that would exceed a bound evicts the oldest images (by the time they
  were put) and the put reply names the evicted numbers. An image still
  referenced by another client's draft can disappear this way - the draft's
  token then stays unresolvable until that number is put again.
- The daemon also bounds the image bytes it keeps across ALL sessions at
  512 MiB in total. A paste that would push the daemon-wide total past the
  bound evicts the globally oldest image, whichever session it belongs to. A
  put reply names only the numbers evicted from its own session; an image
  evicted from another session simply answers "not found" to that client's
  next fetch, exactly like a per-session eviction.
- Discarding is per number and idempotent. Only the sending client's detached
  images are discarded; another client's draft that still references a number
  keeps working until that number is discarded or evicted.
- The cache is in memory in the daemon. It is not persisted: a daemon restart
  empties every session's cache, and the tokens already in the history stay as
  plain text. Deleting a session drops its cache immediately - including the
  caches of the child sessions a tree delete removes - and a paste that races
  the delete cannot re-create a cache for a session that is being erased. A
  session that is merely stopped keeps its cache, because its draft may still
  reference the tokens.
- An unknown number answers with
  `image #N is not in this session's image cache`.
- The three methods validate strictly: a request with a misspelled or unknown
  field is refused, not ignored. The daemon numbering also stays sane if the
  conversation history contains an absurd token like
  `[image #99999999999999999999]`: it is treated as plain text and never
  influences the numbering.

These are daemon facts (internal/app/image_cache.go, methods wired in
internal/app/service_handle.go); see docs/pasting-images.md for what each
composer does on paste, and docs/plugin-api.md for the generated surface.
The three methods are client-only: a plugin is refused at dispatch, whatever
grant it holds, because they are composer state, not a plugin surface.
