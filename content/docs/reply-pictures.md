# Pictures in replies

An answer can show a picture. When the agent puts an OpenUI `Image` or
`ImageGallery` in a reply (see [Generative UI blocks](openui.md)), the terminal
and the web chat can draw the real picture instead of a placeholder tile.

A picture can be a file — a screenshot, a mockup or a chart the agent made —
or a web address. For a file the daemon makes its own copy when the reply is
saved and hands the client a clean PNG or JPEG; the client never opens the
path itself. For a web address the daemon downloads the picture, checks it and
hands the client a clean PNG; the client never loads the address itself.

Loading a web picture tells the site that hosts it that someone opened the
conversation, so by default yazi asks first, once per site. A file sends
nothing anywhere and asks nothing.

## Pictures from files

Ask the agent to make and show a picture:

```text
Take a screenshot of the settings page, save it in the project, and show it
in the reply with an OpenUI Image.
```

The agent writes the file's path as the `src` of an `Image` (or of an
`ImageGallery` item, or as a `ListItem`'s image):

```openui
root = Card([shot])
shot = Image("The settings page", "docs/settings.png")
```

A gallery with two files, and a list row with a thumbnail, look the same
(`{src, alt}` objects):

```openui
root = Card([gallery, row])
gallery = ImageGallery([
  {src: "docs/settings-dark.png", alt: "Settings, dark"},
  {src: "docs/settings-light.png", alt: "Settings, light"}
])
row = ListBlock([item])
item = ListItem("Settings", "390x844", {src: "docs/settings-phone.png", alt: "Phone"})
```

What counts as a file: a path with no scheme (`docs/settings.png`,
`/workspace/settings.png`, `~/notes/chart.png`), or a `file:///...` URL. A
relative path is inside the project, and `~` means your home folder only when
the chat has no sandbox. A web address (`http`/`https`), a `data:image/...`
URL and anything else stay a web picture or an alt tile as before. The src is
at most 4000 characters and has no control characters.

### How it works

- **When:** the daemon copies the file as soon as the reply is saved (its
  `message_end`), in the background. The end of the reply is not held up by
  the file or the picture; a client shows **Loading…** in the picture's place
  until `session.picture` answers.
- **The copy:** one copy is kept per chat and reply entry, named by the
  file's SHA-256 in `<state>/pictures/<sha256>`, mode `0600`, written to a
  temporary file and renamed into place. The same picture in several replies
  is stored once. A file up to 4 MiB is kept byte for byte; a larger one is
  re-encoded to at most 4 MiB. Changing, moving or deleting the original later
  does not change an old reply.
- **What a client gets:** `session.picture` always decodes and re-encodes the
  stored copy (PNG, or JPEG when the picture is opaque and smaller), so the
  place or camera details in the original file never reach a client. A box
  request is contain-fitted into the box and never enlarged; `full: true`
  asks for the picture at its own size, at most 4 MiB encoded, made smaller
  beyond that.
- **Limits:** files up to 20 MiB, 16 megapixels and 16384 pixels a side (a
  whole-page screenshot like 1440×11000 works); formats are PNG, JPEG, GIF
  (first frame) and still WebP, judged by the bytes. A pipe, device or
  directory is not a picture. One reply copies at most 100 different files,
  and at most four copies read their file at once across the whole daemon.
  A copy left pending by an older daemon is copied again at the next start or
  config reload when it is younger than one hour; older ones answer
  **unreachable**. A pending row shared with a fork is finished by the one
  copy for its entry and file.
- **Off:** with **Load images in replies** set to **Off**, a file picture
  shows only its description (alt text and the reason, like a web picture)
  and `session.picture` refuses with a bad request. **Ask** and **On** are the
  same for files: there is nothing to approve.
- **Failures:** the reply shows the file name and the reason — *was not
  found*, *is not allowed in this chat*, *is too large*, *is not a picture*,
  or *could not be read*. The agent also learns it once, at its next dispatch,
  as one ordinary daemon notice naming every failed file of that reply and its
  reason (for example `These pictures of your last reply were not shown:
  chart.png: was not found`), which starts no new turn. The `told` flag on
  each failed row survives a daemon restart, a fork copies it, and an ACP
  session reads the same sentence through `NotesSince`.
- **Storage and deletion:** the Storage page counts each physical picture
  file once with the Chats group (even when several chats name the same
  stored file), and Other neither loses nor doubles those bytes. Deleting the
  chat deletes its rows and any stored file no other row names (safely while
  another copy of the same file is being made). A branch or a forked or
  cloned chat keeps the copies of the entries it has.
- **Proof:** the daemon side is `internal/app/reply_pictures.go` and
  `internal/app/reply_pictures_parse.go`, with `internal/imagefetch/files.go`
  for the limits and re-encode. `internal/app/reply_pictures_test.go` and
  `internal/app/reply_pictures_unix_test.go` cover a project file, source
  changes and deletes, every format, a large file, a 1440×11000 screenshot,
  problems, sandbox and no-file rules, a swapped link and granted-path link,
  a pipe, a failed write, a truncated stored file, limits of 100 files and four
  copies, a shared fork copy, resumed and expired pending rows, the one
  dispatch notice and ACP `NotesSince`, storage counting, a fork and clone, a
  split copy, and the remote paths; `internal/app/reply_pictures_endpoint_test.go`
  runs a 7.26 MB picture, relative and `~` paths and an escaping link through
  the real endpoint agent; `internal/imagefetch/files_test.go` pins the image
  limits and the metadata-free re-encode. The migration is
  `internal/store/migrations/045_reply_pictures.sql`; its rows are covered by
  `internal/store/session_delete_test.go` and the tree copy in
  `internal/store/treeops.go`.

### Which files a chat may show

A reply can only show what the agent could read itself, with the same rule as
`image.attach` (`requireSandboxReadablePath` and the no-file mode):

- An **unsandboxed** chat may show any file the agent may read, relative to
  the project or anywhere on the machine, and `~/...` means your home folder.
- A **sandboxed** chat may show files inside its project and files covered by
  a `filesystem.read` grant. In the Linux sandbox a path under `/workspace` is
  the project. The whole path is resolved before it is opened, the resolved
  place must be allowed too when it differs from the path you granted, and
  the file is then opened through its held parent directory with no symlink
  following. A link inside the project that leads out of it is refused, and a
  link swapped in while the copy is read is refused too: the project is
  opened through `os.Root`, outside files are re-checked after opening, and
  only regular files are read (a pipe or device opens non-blocking and is
  refused without hanging). A **no-file** sandbox shows no file pictures.
- A chat on **another machine** reads the path through that machine's
  endpoint connection (`endpointconn` `FsRead`, which streams the file in
  chunks with no 5 MiB call limit) with the same rules there; relative paths
  and `~/...` are resolved by the remote agent. The copy is stored on this
  computer, so once shown it still appears when that machine is off.
- A **plugin** cannot call `session.picture` (user-only, like `image.fetch`),
  and its request parameters are not written to the audit log
  (`scripts/generate-plugin-api.py`; `TestReplyPictureIsUserOnlyAndUnlogged`).
  The daemon never opens a path a client sends; it only looks up what it
  copied for that entry.

## Try it (web pictures)

Ask the agent:

```text
Show these two pictures as an OpenUI ImageGallery:
https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png
https://www.gstatic.com/webp/gallery/1.jpg
```

The reply carries a block like this one:

```openui
root = Card([gallery])
gallery = ImageGallery([dice, river])
dice = {src: "https://upload.wikimedia.org/wikipedia/commons/4/47/PNG_transparency_demonstration_1.png", alt: "Dice"}
river = {src: "https://www.gstatic.com/webp/gallery/1.jpg", alt: "River"}
```

With the default setting each tile first says **Load from
upload.wikimedia.org** (or **Load from www.gstatic.com**). Press it (in the
terminal: focus the tile with `Alt+B` and `Tab`, then `Enter` or `Space`, or
click it). The site is added to your allowed sites and the picture loads.
Every other picture that was waiting on the same site loads with it
(`fetchAllowedSite` in `internal/tui2/app/root_pictures.go`; `approve` in
`web/src/openui/imagefetch.ts`). The next time a reply
shows a picture from that site, it loads without asking.

## The two settings

| Setting | Key | Values | Default |
| --- | --- | --- | --- |
| Load images in replies | `load_images_in_replies` | `ask`, `on`, `off` | `ask` |
| Allowed image sites | `image_hosts` | comma-separated sites | empty |

Both are daemon preferences, so the terminal and the web chat share them
(`internal/uiprefs/schema.go` `Defaults` and `Validate`, pinned by
`TestLoadImagesInRepliesPreferenceValidates` and
`TestImageHostsPreferenceValidates` in `internal/uiprefs/schema_test.go`).
Any other value, `auto` included, is refused.

- **Ask** (the default): a picture loads only when its site is in the allowed
  list. Any other picture shows a **Load from &lt;site&gt;** button. The daemon
  answers "needs approval" before it looks up or connects to anything
  (`handleImageFetch` in `internal/app/image_fetch.go`,
  `TestImageFetchAskNeedsApprovalWithoutNetwork`). Pressing the button allows
  the site and fetches the picture in one step (`allowImageHost`,
  `TestImageFetchApproveAllowsTheSiteAndFetches`). Approvals made at the same
  time each add their site, once, and a **Clear** waits for an approval in
  progress instead of interleaving with it
  (`TestImageFetchConcurrentApprovalsAppendOnce`,
  `TestImageHostsWriteWaitsForAnApproval`).
- **On**: every site loads without asking (`TestImageFetchOnLoadsEverySite`).
  The address checks below still apply.
- **Off**: nothing is fetched. The terminal keeps the framed placeholder tile
  and the web chat shows the alt text with an **Open** link. The daemon
  refuses every fetch, `data:` pictures included, with `image loading is off`
  (`TestImageFetchOffRefusesEverything`).

**Where to change them.** In the terminal, `/settings` has a **Load images in
replies** row (Ask / On / Off) and an **Allowed image sites** row
(`internal/tui2/app/commands_settings.go`; `TestSettingsCarriesALoadImagesRow`,
`TestAllowedImageSitesRow` in `internal/tui2/app/picture_test.go`). In the web
chat they are under Settings › Conversation (`web/src/ui/settings/SettingsDialog.svelte`;
`web/tests/load_images_setting.test.ts`). The sites row shows `None`, `1 site`
or `N sites`, and **Clear** empties the list at once, with no confirmation.
Pictures that are already drawn stay; new ones ask again. A change to the mode
applies at once in a running terminal (`TestLoadImagesAppliesLive`).

**What counts as a site.** A site is the address's host in lowercase, with
international names in punycode, IPv6 addresses in brackets, and `:port` only
when the port is not the default one for `http` or `https` (`HostKey` in
`internal/imagefetch/hostkey.go`, `TestHostKey`). Allowing `i.example.com`
does not allow `cdn.example.com`: the address's own host must match exactly
(`uiprefs.ImageHostAllowed` in `internal/uiprefs/image_hosts.go`). The list
holds at most 200 sites and 4096 characters (`MaxImageHosts`,
`MaxImageHostsLen`).

**Redirects in ask mode.** A picture often redirects to a CDN. In ask mode
every redirect must land on the address's own site, a site with the same
registrable domain (`cdn.example.com` for `i.example.com`, by the public
suffix list; `a.github.io` and `b.github.io` are different), or a site in the
allowed list. Anything else is refused with "the image redirected to a site
you have not allowed" before the new host is looked up
(`WithSiteCheck` and `SameRegistrableDomain` in `internal/imagefetch`;
`TestImageFetchAskChecksRedirectsAgainstTheList`,
`TestSiteCheckRefusesARedirectBeforeTheTargetIsResolved`,
`TestCachedRedirectsAreHeldToTheSiteCheck`, `TestSameRegistrableDomain`).
In on mode redirects are not held to the list.

**Pictures inside the reply.** A `data:image/…;base64,` picture has no site
and loads in ask mode as well as on (`TestImageFetchDataURLsLoadInAsk`). The
web chat draws one directly, since the page already has the bytes
(`pictureSource` in `web/src/openui/imagefetch.ts`). Off draws it as the tile
in both clients.

## Privacy: why "ask" is the default

When a picture loads, the daemon's machine connects to the picture's host.
That host, and the DNS servers that resolve its name, learn that the
conversation was opened, when, and from which network address. The daemon
sends no cookies, no credentials and no `Referer`, so they learn nothing
else from yazi (`TestRequestsCarryNoCookieRefererOrAuthorization`).

The address itself is chosen by the model. A web page, a file or a tool
result the agent read can carry an instruction that makes it write an image
address with your conversation's data in the query string. Loading that
address would send the data to whoever owns the host. Ask mode stops this:
nothing loads from a site you have not allowed, and the approval is a press
you make on a picture you can see. Keep that in mind before you allow a site
anyone can publish under, and before you switch to on.

## What the daemon does to a picture

The daemon method is `image.fetch`. It is user-only: a plugin cannot call it,
and its parameters are not written to the audit log, because an image address
can carry a token (`scripts/generate-plugin-api.py`,
`TestImageFetchIsUserOnlyAndUnlogged` in `internal/app/image_fetch_test.go`).
The web chat reaches it through one bridge entry
(`internal/remoteui/api_imagefetch.go`, `TestBridgeImageFetchIsAnExplicitEntry`).

| Rule | Limit | Proof |
| --- | --- | --- |
| Addresses | `http`, `https`, or `data:image/png`, `jpeg`, `gif`, `webp` with `;base64`; at most 8192 bytes | `checkTarget`, `parseDataURL`; `TestRefusesURLsThatAreNotHTTPOrImageData`, `TestDataURLs` |
| Refused outright | user name or password in the address, a zone id, a fragment, a bad port | `TestRefusesCredentialsZoneIDsFragmentsAndBadPorts` |
| Private networks | loopback, private, link-local and other non-public addresses are never contacted, whether written as a number or reached through a name; the address checked is the address dialled, so DNS rebinding does not get through; listing `localhost` as a site does not change this | `guardedTransport` in `guard.go`; `TestRefusesPrivateLiteralAddresses`, `TestRefusesNamesThatResolveToPrivateAddresses`, `TestDNSRebindingNeverDialsThePrivateAnswer`, `TestMixedAnswersDialOnlyThePublicAddress` |
| Redirects | at most 5, each one checked again | `TestRedirectsAreRecheckedAndCapped` |
| Proxy | proxy environment variables are ignored | `TestProxyEnvironmentIsIgnored` |
| Download size | 8 MiB | `MaxBodyBytes`; `TestOversizeBodiesAreRefused` |
| Time | 10 s each to connect, finish TLS and receive the response headers; 20 s for the whole fetch | `requestTimeout`, `totalTimeout` in `imagefetch.go`; `TestUpstreamFailuresAreUnavailable` |
| Formats | PNG, JPEG, GIF (first frame), WebP (still only; animated WebP is refused), animated PNG (its default image); the format is read from the bytes, not the `Content-Type` | `sniff` in `decode.go`; `TestFetchesEveryAcceptedFormatIgnoringContentType`, `TestMagicLiesAreRefused`, `TestAnimatedGIFAnswersItsFirstFrame`, `TestAnimatedPNGAnswersTheDefaultImage`, `TestAnimatedWebPIsRefused` |
| Source size | at most 4096 px a side and 16,000,000 pixels, checked from the header before decoding | `MaxSourceSide`, `MaxSourcePixels`; `TestDecompressionBombsAreRefusedFromTheHeader` |
| Answer | a new PNG of the decoded pixels only (no metadata), fitted into the box the client asked for (at most 2048 px a side), at most 2 MiB | `render` in `decode.go`; `TestAnswerIsASanitisedReencode`, `TestPictureIsFittedIntoTheBox`, `TestOutputPNGIsCapped` |
| Cache | in memory only: 32 pictures / 64 MiB, plus the downloaded bytes for one minute so another size of the same picture is not a second download; failures are not cached | `cache.go`; `TestRepeatFetchesAreServedFromTheCache`, `TestCacheEvictsByEntriesAndBytes`, `TestNewBoxSizesReuseTheDownloadedBody`, `TestDownloadedBodiesExpire`, `TestFailuresAreNotCached` |
| Load on the daemon | at most 6 downloads and 8 fetches in progress at once, for all clients together | `fetchSlots`, `workSlots`; `TestDownloadsAreCappedDaemonWide`, `TestBodiesWaitingForADecodeAreBounded` |
| Errors | name the scheme, the host or the limit, never the address | `TestImageFetchRefusalsAreBadRequestsWithoutTheURL` |

A picture that fails for any reason is drawn as its alt-text tile. Nothing is
retried on its own.

## In the terminal

The terminal draws a loaded picture with the terminal's graphics protocol
when it has one and as coloured half blocks when it does not. Which protocol,
the larger view and the keys are described in
[Transcript rendering](tui-markdown-rendering.md#pictures-in-replies). In
short: kitty, iTerm2 and sixel draw real pixels, at most six pictures a
screen; `NO_COLOR` keeps the framed tile; a picture is at most 12 rows tall;
`Enter` opens a larger view, `Esc` closes it and `o` opens the address in the
browser. Inside tmux (`allow-passthrough on`) kitty and iTerm2 pictures are
placed only in fullscreen mode and once tmux has said where the pane is; the
inline mode shows the half-block preview.

## In the web chat

The page's Content-Security-Policy allows images only from the page itself
and `data:` addresses (`img-src 'self' data:`, `internal/remoteui/remote.go`),
so the browser never contacts a picture's host. The page asks the daemon
through `image.fetch` and draws the PNG it gets back
(`web/src/openui/components/ReplyPicture.svelte`,
`web/src/openui/imagefetch.ts`). The test
`the CSP stays strict: no remote image source is admitted anywhere` in
`web/tests/openui_images.test.ts` pins this.

- A picture is fetched only once it is within 400 px of the visible part of
  the page; at most 3 fetches run at once per page and 24 answers are kept
  for re-renders (`MAX_IN_FLIGHT`, `CACHE_ENTRIES`).
- A picture that asks shows **Load from &lt;site&gt;** and an **Open** link.
  Off and failed pictures show the alt text, with **Open** when the address
  is `http` or `https`; an address the page will not load at all
  (`safeImageSrc` in `web/src/openui/tier1.ts`) shows the alt text alone.
- A gallery tile that shows its picture is a button that opens an enlarged
  view; Escape or **Close** closes it. A tile without a picture cannot be
  enlarged.

These are pinned by `web/tests/openui_images.test.ts`.

**Changes made elsewhere apply at once.** When a site is allowed or the mode
changes in the terminal (or in another browser), the daemon tells every open
page that the preferences changed, and the page reads them again. A picture
that was showing **Load from &lt;site&gt;** for a site that is now allowed
fetches again by itself, once, without asking; turning the mode to **On**
does the same for every waiting picture. Clearing the allowed sites draws
nothing away: pictures already shown stay. Nothing is written back in
response, so two clients never bounce the change between them
(`newlyAllowedSites` and `allowSites` in `web/src/openui/imagefetch.ts`,
`refresh` in `web/src/lib/settings.svelte.ts`; pinned by
`web/tests/preferences_live.test.ts`).
The daemon sends that notice after an approval that added a site
(`allowImageHost` in `internal/app/image_fetch.go`) and after any write of
`load_images_in_replies` or `image_hosts`; approving a site that is already
allowed sends nothing (`TestPreferenceWritesBroadcastPreferencesChanged`).

## Managed by home-manager

Both keys can be pinned with home-manager
(`pinned.load_images_in_replies` and
`pinned.image_hosts`, see
[Pinned preferences](home-manager.md#pinned-preferences)). While the allowed sites
are managed, the daemon refuses to add one ("the allowed image sites are
managed", `TestImageFetchManagedHosts`), so neither client offers **Load
from**: the terminal shows the plain tile, whose `Enter` and click open the
address in the browser (`TestManagedSitesShowThePlainTile`), and the web chat
shows the alt text with **Open**.

## Limits

- Only OpenUI `Image` and `ImageGallery` pictures load. A Markdown image
  (`![alt](https://…)`) in a reply is unchanged: the web chat's policy blocks
  a remote one and shows its alt text (`renderImage` in
  `web/src/lib/markdownimage.ts`), and the terminal shows the address as a
  link (`internal/tui2/widgets/markdown/inline.go`).
- Nothing a picture does reaches the agent. Loading, the larger view, `o` and
  a click are all local.
- The terminal sends a `data:` picture to the daemon to decode, so it is
  held to the daemon's formats and its 8192-byte address limit; an AVIF or BMP
  `data:` picture is a tile there, while the web chat draws it directly. The
  web chat, in turn, takes no image address longer than 4000 characters
  (`safeImageSrc` in `web/src/openui/tier1.ts`), so a longer `data:` picture
  or `http(s)` address shows only its alt text there.
- Real-terminal checks are still pending: the protocol behaviour is proven
  against recorded escape sequences, not yet on screen in kitty, iTerm2,
  WezTerm, a sixel terminal or tmux.
