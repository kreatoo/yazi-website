# Pasting images into the composer

The TUI composer accepts images pasted from the clipboard and attaches them
to the draft. This page covers what works, what the limits are, and what the
notice under the composer means when a paste does not land.

## How to paste

Press the paste-image chord — **Alt+V** or **Ctrl+V** by default (Option+V or Ctrl+V on macOS) (`app.clipboard.pasteImage`,
rebindable in `keybindings.json`, see [Keybindings](keybindings.md)). The
composer inserts an `[image #1]` placeholder where the caret is; the image
travels with the draft when you send the message, and Escape-parking, editing a
queued draft and retrying a failed send all keep the image bound to its token.

Pasting *text* into the composer (Ctrl+Shift+V in most terminals, or the
terminal's own paste menu) is a bracketed paste and inserts text as usual.
One special case: if the pasted text is exactly one absolute path (or a
`~/...` path) to an existing image file, it becomes an image attachment
instead of text — see "File references" below.

The paste-image chord is also the text fallback: when the clipboard holds no
image but holds text, the chord inserts that text into the composer instead
of reporting "no image on the clipboard". You see the no-image notice only
when the clipboard holds neither an image nor readable text — and a clipboard
that *does* name an image the paste cannot use (a format yazi cannot read, one
over the size limit, or a file manager's copy of a file that is not an image)
reports that failure instead, even when the same clipboard also carries text.
Use the terminal's own paste (Ctrl+Shift+V, or the paste menu) for the text on
such a clipboard.

## Deleting a token, undo, and what a send keeps

Deleting an `[image #N]` token from the draft — with Backspace or Delete, a
selection plus delete or typed replacement, or a kill such as Ctrl+U — does
not throw the image away. The attachment becomes *detached*: it is kept in
the composer's memory, it is not sent with the draft, and (in the web UI) its
chip is hidden. Undo (**Ctrl+Z**, and redo with Ctrl+Shift+Z) or retyping the
literal `[image #N]` brings the same image back, chip included.

A send is the only point where detached images are discarded for good. When
the message goes out, the images its text still references are sent as usual
and stay in session memory, so copying an `[image #N]` token out of the sent
message and pasting it later reattaches that image. The images the sent text
no longer references — the ones you detached by deleting their tokens — are
gone: retyping that token afterwards is not a placeholder any more (in the
terminal the retyped token asks the session's image cache once — see the next
section — and is removed whole when the cache does not know it either), and
the image has to be pasted again. Clearing the composer or starting a new
draft after the send does not bring them back either.

Placeholder numbers are never reused while the old image could still be
restored: after `[image #1]` is detached or discarded, the next paste becomes
`[image #2]`, never a new `[image #1]`.

This behaviour is pinned by the tests in
`internal/tui2/app/composer/image_detach_test.go` and
`internal/tui2/app/image_detach_test.go` (the attach/detach/re-attach state
lives in `internal/tui2/app/composer/image.go` and
`internal/tui2/app/composer/submit.go`; `Decide` records which payloads the
draft had detached and `Sent` discards exactly those on a successful send, so
a failed send and `Restore` keep them).

## Shared between the terminal and the web UI

A session has one shared image cache on the daemon, so an `[image #N]`
token means the same image in every composer of that session. The mechanics
and the limits (how many images, how much memory, what a daemon restart
keeps) are on [Image cache](image-cache.md); this section is what changes in
the terminal.

**Pasting into the terminal works on the web's numbers.** When you paste an
image, the terminal asks the session's cache to store it and the placeholder
carries the number the daemon allocated. If you cut the draft text with its
token and paste it into the web composer, the web resolves the same token to
the same image, and the other way round: a token cut out of the web composer
and pasted here becomes a real attachment.

**A token you paste or type without a payload is fetched, not deleted.** The
first time the draft carries an `[image #N]` the terminal has no image for,
it asks the session's cache. When the cache knows the number, the image
attaches and the notice names it as usual; when the cache answers that the
number is not in the session (you typed the number yourself, or the image
was already discarded), the token is removed whole — the way an unknown
token always was — and the footer says why. That answer is the only one that
removes your text.

Anything short of it keeps the token: if the read fails because the daemon
is busy or the connection dropped, the token stays in the draft and the
terminal tries the number once more on your next edit, or once the
connection is back. If that retry fails too, the token stays in the draft
and is sent as the text it is. A terminal attached to a daemon too old to
have the cache never gets an answer either: the token stays in the draft as
text, and pasted images are numbered locally.

That fallback is not a failure and says nothing: a daemon without the cache
treats every paste the way it always did. A daemon that *has* the cache and
refuses the put is different — the image still attaches, but the number is one
this terminal allocated, and the notice says so (*Attached [image #N] with a
local number: the session cache refused it: …*). The number is only meaningful
in this composer: another client of the session resolves the same `[image #N]`
through the session's cache, to a different image.

**The web page's sizes are its own.** A browser sends an image in one frame,
so from the web one image travels at most 10 MiB and the images of a message
at most 14 MiB as they travel; a picture over that is made smaller in the
browser first. The terminal's limits are the ones under "What the clipboard
can hold" below. See [Remote web UI](remote.md).

**A send discards what you detached.** When you delete a token and the
message goes out, that image is dropped from the session's cache so it does
not linger for the other clients. Images the sent text still references stay
in the cache, so a token copied out of the sent message resolves in any
composer of the session. Only images this terminal put into the cache or
fetched from it are ever discarded — a terminal without the cache never
touches it.

## A pasted image path, and how to keep it as text

A paste that is exactly one absolute path (or a `~/...` path) to an existing
image file becomes an attachment.

**A clipboard image the terminal hands over as a temp-file path attaches
anywhere.** On macOS the system clipboard's image is not an image flavour on
the pasteboard; the terminal (or the shell) writes the picture to a temporary
file and pastes that path, which arrives as a bracketed paste of something
like `/var/folders/1p/.../T/.../pasted-image-20261116-172802-E7D4766E.png`.
A path inside the system temp directory (`os.TempDir()`), including the
`/private/var/...` spelling macOS also uses for it and the
`/var/folders/<x>/<y>/T/...` shape macOS writes when `TMPDIR` names a
different folder, is attached wherever the caret is: into an empty draft, into
typed text, or beside another `[image #N]` token. The token is inserted at the
caret, so the text you had already typed around it is kept.

**Every other image path converts only when the paste is the whole draft**:
the draft is empty, or it consists of exactly that path. Into a draft that
already carries text such a path is pasted as text, because there it reads as
part of what you are writing (a path inside a shell command, say).

A temp path pasted into a non-empty draft still converts, so there is no draft
state that keeps it as text. When you copied the path **as text** and want it
to stay text, paste it with the paste chord instead (**Alt+V**, or **Ctrl+V**):
the chord reads the clipboard's text and inserts it verbatim — no image
conversion, no notice — wherever the caret is
(`TestPasteImageChordPastesATempImagePathAsTextIntoANonEmptyDraft` in
`internal/tui2/app/paste_image_test.go`). When the clipboard holds the image
itself — the terminal-temp-file case above — there is no way to paste the temp
path as text, and that is fine: the path names a file the terminal created for
the paste and deletes shortly afterwards, so the image is what you want and
the path is noise.

A paste that is the whole draft replaces what the draft held. Pasting a path
you had already typed attaches the image and leaves the `[image #N]` token in
place of the path text, so the message does not carry the path beside the
attachment; pasting a path that turns out not to be a file leaves the text as
it is instead of appending a second copy of it. A temp path pasted into a
draft that already carries text was never written to the draft, so when its
read fails the path text goes in at the caret rather than the paste vanishing
behind the failure notice. A file that is there but will not load — a
permission error, a truncated download, a format the decoder refuses — shows
*Paste failed: <reason>* and keeps the path text at the caret
(`TestPasteOfAnUnreadableTempPathKeepsTheTextAtTheCaret`); a path that names
no file at all stays text with no failure notice
(`TestPasteOfATempImagePathThatNamesNoFileStaysTextAtTheCaret`); a path on a
mount that never answers shows the timeout notice below.

Text you type while the path is being classified is kept: the conversion runs
as a read off the paint loop, and when its answer lands only the pasted path's
own text is removed, so a draft that gained typing in the meantime is otherwise
left as it is (`attachedMsg.pasted` in `internal/tui2/app/root.go`).

The classification of a pasted path — the read that decides whether it names an
image, and the stat that tells a missing path from an unreadable file — is
bounded at **five seconds**. A path on a mount that never answers (a hung
network share) ends the paste as text, with the notice *Paste failed: <path>
did not answer within 5s; pasted as text*: the paste cannot attach an image it
could not read, and it must not look like it did nothing at all
(`pastePathTimeout` in `internal/tui2/app/root_key.go`).

When the conversion happens, the notice under the composer says so. For a path
outside the temp directory it also says how to keep the text — the composer
has no undo for an attachment, so the way back is to paste into a non-empty
draft (type a character, paste, delete it). For a temp path that advice is not
true and the path itself is noise, so the notice is the plain
*Attached [image #N]* instead. (`pasteIsWholeDraft`, `pasteIsTempImagePath`,
`pastePathAttachNote` and `imagePathNotice` in
`internal/tui2/app/root_key.go`; pinned by
`TestPasteOfAnImagePathIntoANonEmptyDraftStaysText`,
`TestPasteOfAnImagePathIntoAnEmptyDraftAttachesWithANotice`,
`TestPasteOfAnImagePathOverTheSameDraftAttaches`,
`TestPasteOfATempImagePathIntoANonEmptyDraftAttachesAtTheCaret`,
`TestPasteOfATempImagePathThatNamesNoFileStaysTextAtTheCaret`,
`TestPasteOfAnUnreadableTempPathKeepsTheTextAtTheCaret`,
`TestPasteImageChordPastesATempImagePathAsTextIntoANonEmptyDraft`,
`TestPastedTempImagePathConversionNoticeIsGeneric`,
`TestPastedTempPathConversionKeepsTextTypedDuringTheRead` and
`TestPasteIsTempImagePath` in `internal/tui2/app/paste_image_test.go`.)

## What the clipboard can hold

`internal/tui2/clipboard` reads the clipboard in this order and stops at the
first image it can use:

- **Pixels.** On Linux the clipboard is read with `wl-paste` (from
  `wl-clipboard`) when the session is Wayland, with `xclip` otherwise; both
  are tried, because Xwayland keeps image data on the X clipboard. On macOS
  `pngpaste` is used when installed, with a built-in `osascript` fallback that
  needs nothing extra.
- **Finder copies on macOS.** Cmd+C on a file in Finder (or
  `set the clipboard to POSIX file "..."`) puts a file URL on the pasteboard,
  not pixels. yazi asks osascript for the file's POSIX path — first the
  legacy `«class furl»` flavour, then the `public.file-url` flavour through
  `NSPasteboardTypeFileURL` — and attaches the file through the same
  regular-file, size and format checks as any other paste. This does not
  depend on the type listing answering: if the listing fails, the file probe
  still runs, and the error says the listing failed rather than claiming an
  empty clipboard.
- **File references.** A file manager's *Copy* of an image file puts a
  `text/uri-list` (or GNOME's `x-special/gnome-copied-files`) on the
  clipboard, not pixels. yazi resolves the `file://` URLs against the
  filesystem and attaches the first image file it finds; a missing file is
  skipped, since the source may have been deleted after the copy. A plain
  text clipboard that holds a single path to an image file works the same
  way — but only on Linux: macOS never consults a plain text clipboard, so
  a path copied as text attaches as an image there only via a Finder copy
  (the file-URL probe above).

  A plain-text path that names something other than an image — a directory,
  a `.txt`, any non-image file — is pasted as text: the chord inserts the
  clipboard's contents instead of reporting a paste failure, which is what
  pasting text means
  (`TestReadPlainTextPathThatIsNotAnImageStaysANoImage`). A file manager's
  *Copy* of a non-image file is different: it names files you explicitly
  chose, so it reports a clear error instead of silently becoming text
  (`TestReadAFileManagerCopyOfANonImageStillReportsIt`).

Formats: PNG, JPEG, GIF and WebP attach as-is. TIFF and BMP (macOS
screenshots arrive as TIFF) are decoded and re-encoded to PNG before the
attachment is created. The claimed MIME type is never trusted: the bytes are
identified by magic, so an owner that mislabels its data still pastes, and an
owner that offers an image type without listing it is still found by reading
the helper's default target.

Limits: a payload over **50 MB** is refused with a notice; the same limit
applies to files named by a reference, and a TIFF or BMP payload whose header
declares a canvas over **64 megapixels** is refused before it is decoded —
those headers can claim a canvas far larger than the bytes behind them, and a
decode allocates width × height × 4. That bound is the one the daemon applies
to an image it decodes itself (`clipboardImageMaxPixels` in
`internal/tui2/clipboard`, `TestTranscodeRefusesAHeaderOverThePixelLimit`); the
same limit (`ImageFromPath` and
`clipboardImageFromBytes` in `internal/tui2/clipboard`, enforced by
`TestReadReportsAnOversizeImage`). Only **regular files** are read: a named
pipe, device or socket named by the clipboard is refused on the opened file's
mode, so a FIFO cannot hang the paste and `/dev/zero` cannot be read forever
(`TestImageFromPathRefusesAFifoPromptly`,
`TestImageFromPathRefusesDeviceFiles`); the read itself is capped at the same
50 MB even if the file grows while it is being read, and it honours the
paste's deadline (`TestImageFromPathHonoursACancelledContext`). Reading a
clipboard type is bounded at 3 seconds and listing types at 1 second, and one
paste is bounded overall at about 15 seconds across every helper call it makes
— a Linux paste can issue a dozen calls, each with its own budget, so the
overall bound keeps a clipboard owner that answers slowly (not just one that
hangs) from stretching a paste to the better part of a minute
(`TestReadIsBoundedOverall`). The text fallback has its own limits: a text
payload over **1 MB** is refused, and a text read buffers at most that much
(`TestTextReadIsBufferedAtTheTextLimit`). A hung clipboard owner still cannot
freeze the editor. The attachment must also survive the daemon's image
validation and the selected model: if the current model cannot take images,
the router falls back to the configured image-capable model, and the payload
still has to decode as one of the formats above
(`internal/imageroute/route.go`, `model.ImageContent.Validate`).

## When a paste fails, you see why

Every failure is reported as a notice under the composer ("Paste failed: …",
handled by `attachedMsg` in `internal/tui2/app/root.go`); nothing is
swallowed. The messages name the reason:

- *no clipboard tool found; install wl-clipboard or xclip on Linux, or
  pngpaste on macOS* — no helper was found in `PATH` at all.
- *no image on the clipboard (the clipboard offers: …)* — the helpers ran;
  the clipboard holds something that is neither a usable image nor readable
  text (a URL, or files that are not images). The offered MIME types are
  listed so you can tell what the source app actually copied. When the
  clipboard holds plain text, the chord pastes that text instead of showing
  this notice.
- *no image on the clipboard (the clipboard is empty)* — the pasteboard
  answered its type listing and named nothing.
- *no image on the clipboard (the clipboard contents could not be listed:
  …)* — the listing helper itself failed; its own error is kept, so a broken
  osascript coercion is not mistaken for an empty clipboard.
- *clipboard image is 51 MB, over the 50 MB paste limit*.
- *clipboard image is image/x-…, which yazi cannot read* — an image format
  outside the list above.
- *clipboard file could not be pasted: …* — a file manager's copy named a
  file that exists and is not an image yazi can read (a plain-text path that
  is not an image is pasted as text instead).
- *reading the clipboard with wl-paste failed: …* (or *timed out*) — the
  helper answered with an error; its own message is kept.

## When the session's model cannot take images

A model without image input cannot receive a pasted screenshot. The send is
refused before anything happens to the session: the prompt is not stored, no
turn starts, and the composer gets the exact draft back, image tokens
included, so you can either pick an image-capable model with `/models` or
delete the image token and send the text alone. The refusal names both options
(see [Sending an image](model-picker.md#sending-an-image)); when an
image-capable fallback model is configured for the session, the turn runs on
that model instead and nothing is refused.

The refusal is decided at the prompt seam, before admission appends anything
(`refuseImagesBeforeStore` in `internal/app/session_settings.go`; pinned by
`TestImagePromptRefusedBeforeAnythingIsAppended`,
`TestTextPromptPassesTheImageGate` and `TestImagePromptOnImageModelIsAdmitted`
in `internal/app/prompt_image_gate_test.go`), and the router keeps the same
refusal as a backstop for requests built anywhere else
(`internal/imageroute/route.go`).

## Images already in the conversation

History is treated differently from the message being sent. A screenshot
pasted in an earlier turn stays in the transcript, but when the session's
current model cannot display images, the router replaces that stored image
with a text placeholder — `[image omitted: this model does not display
images]` — in the request it builds, and the turn goes out carrying only what
the new message actually says. One pasted image in the conversation therefore
never wedges later turns: the session keeps working on a text-only model, and
the stored entry keeps its image, so switching back to an image-capable model
shows it again. The rule mirrors the older one for undecodable stored images,
which are replaced with
`[invalid image omitted: corrupt or incomplete data]` the same way, without
touching the durable record.

The split is between the current turn's input and everything an assistant
reply has already closed. Images in the message being sent still refuse (or
route to the fallback); images an earlier turn stored are omitted with the
placeholder. `Route` and `inputStart` in `internal/imageroute/route.go` draw
the line; `TestHistoryImageWithTextInputSendsOnNonImageModel`,
`TestInputImageRefusesOnNonImageModel` and
`TestToolLoopContinuesWithHistoryImageOmitted` in
`internal/imageroute/route_test.go` pin all three cases.

## Troubleshooting checklist

- Linux: install `wl-clipboard` (Wayland) and/or `xclip` (X11, and the
  fallback under Wayland). The paste notice tells you when neither is in
  `PATH`.
- macOS: `pngpaste` (`brew install pngpaste`) covers every image format
  directly; without it the built-in `osascript` path still handles PNG, TIFF
  and Finder file copies.
- "Nothing happens" for a specific app: check what it copies. Some apps put
  only a URL on the clipboard; a remote `https://` URL is not downloaded —
  save the file and paste or type its local path instead.
- The 50 MB limit and the 3-second read timeout are fixed; there is no
  configuration to raise them.

The behaviour on this page is pinned by the tests in
`internal/tui2/clipboard/clipboard_test.go` and
`internal/tui2/app/paste_image_test.go` (fake `#!/bin/sh` clipboard helpers on
a private `PATH`; the pasted-path conversion in the app tests), and the chord
default lives in `internal/tui2/keymap/keymap.go`.
