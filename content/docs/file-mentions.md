# The @ file menu

Type `@` in the composer to mention a file from the current project. As you
type, Yazi ranks the project's files and directories and shows the best
matches; accept one with Enter or Tab and its path is inserted at the cursor
(quoted when the path needs it). Shift+Tab moves the highlight to the
previous match without touching the draft. The same menu is offered in the terminal client
and the web chat, and both rank the same way because the daemon answers
`files.suggest` from the session's working directory instead of each client
walking the disk itself.

What follows the inserted path depends on the entry and on the key that
accepted it:

- **Tab on a directory** keeps the cursor on the mention, so the next character
  you type extends it. Tab on `@onl` inserts `@only/` and the menu opens on the
  contents of `only/` at once, so the arrows and another Tab pick
  `only/file.txt` without typing anything; typing `f` narrows the list as
  before.
- **Tab on a file** appends the separating space: Tab on `@beta.g` inserts
  `@sub/beta.go `, so the next word of the message does not start glued to the
  path. The mention is complete, and there is nothing left to walk into.
- **Enter** finishes the mention with a space whatever it names: Enter on
  `@onl` inserts `@only/ `. Enter commits to the path rather than stepping into
  it, so the directory's contents do not reopen (the space closes the menu for
  that draft).

In the terminal client this is `acceptFileSuggestion` in
`internal/tui2/app/file_suggest.go`, whose Enter gesture is
`acceptSuggestionEnter` in `internal/tui2/app/suggest.go` (the `@` menu's
`tui.select.confirm` branch in `root_key.go` calls it; Tab calls
`acceptSuggestion`). Pinned by `TestFileMentionTabOnAFileAppendsASpace`,
`TestFileMentionTabOnADirectoryKeepsItBare`,
`TestFileMentionEnterAlwaysAppendsASpace` (internal/tui2/app/
file_suggest_space_test.go), `TestFileMentionTabSpacing` and
`TestTabOnADirectoryOpensItsContents`. The web chat accepts a mention without
a trailing space for both gestures (`applyMention` in
`web/src/lib/mentions.ts`, pinned by `web/tests/mentions.test.ts`); the
space rules above are the terminal's for now.
Accepting a file (not a directory) also keeps the menu closed for that exact
draft, so the next Enter sends the message instead of picking another file; the menu reopens
as soon as you edit the text.

## The walk has a cap

The menu is meant to open instantly on any checkout, so one walk stops after
8000 entries (`maxFiles` in `internal/filemention/filemention.go`). That is
plenty for a listing to look complete, but a very large repository can hold more
files than the cap. When that happens the menu does not pretend the list is the
whole project:

- a directory whose contents were cut short is labelled `not fully indexed`;
- the menu adds a footer, `List truncated: keep typing a path, e.g.
  helm-charts/, to search inside it.`

Clients also receive a `truncated` boolean on the `files.suggest` answer, so a
custom client can show the same warning.

The label covers the whole branch the walk stopped in, not just the directory it
stopped inside. If the cut happens in `big/deep/`, then `big/` is marked too: a
query for `big/` is answered from a listing that never saw all of `big/`, so the
menu must not present it as complete. A directory that fills the cap exactly and
holds nothing more counts as complete, because nothing is missing from it; the
walk reads one entry past its buffer limit to tell those two cases apart, so a
level that happens to end exactly at 8000 entries still reports the truncation
if a directory in it had more to give.

The walk leaves dependencies, VCS metadata and build output out of the menu
(`skipDir` in `internal/filemention/filemention.go`: `.git`, `.hg`, `.svn`,
`.jj`, `node_modules`, `vendor`, `target`, `dist`, `build`, `__pycache__`,
`.cache`, `.next`, `.turbo`, `.gradle`, the mypy/pytest/ruff caches, `coverage`,
and the `venv`/`.venv` environments). Typing one of those names does not get
around it: a scoped walk of a skipped directory is refused, so `@node_modules/`
and `@.git/config` find nothing, and no file inside those trees is ever
suggested. The check runs on the directory the walk would actually open, not
only on what was typed, so a symlink named `deps` pointing at `node_modules` is
refused the same way, and the name comparison ignores case so `.GIT` and `Build`
are treated as `.git` and `build` by both the shallow and the scoped walk.

Matching is still a subsequence over what the shallow listing holds, so
`@.git/` can rank `.github/workflows/` - a real directory with a real file in it,
not the repository metadata. Nothing stops you typing a skipped path into a
message by hand; the menu simply never suggests one.

A scoped walk also refuses anything that is not a directory, so a named pipe or a
device in the tree cannot stall the menu.

## Shallow files come first

The walk is breadth-first: every shallow entry is listed before any deeper one,
so the files at the top of a repository are always offered even when the cap
cuts the walk. The cap is also spent fairly across the top-level directories;
one huge folder cannot starve its siblings of an entry. Directories that were
not finished are still shown, marked as not fully indexed.

## Search inside a large folder

When the query contains a path prefix, the menu searches inside that folder
instead of only over the shallow list. Typing

```
@helm-charts/val
```

walks `helm-charts/` with its own budget and ranks over both its listing and the
shallow one, deduplicated by path. This is how a file deep inside a folder that
the initial walk had to skip still appears: type enough of the folder's path and
the menu walks just that subtree.

Both listings matter because matching is a subsequence, not a prefix test:
`@helm-charts/val` also matches `sub/helm/values.yaml`, which only the shallow
listing holds. The shallow listing is walked once and shared by every keystroke
of one menu, so typing inside a folder does not walk the checkout again.

When the scoped walk finishes, the answer is complete for the prefix even if the
shallow listing was cut elsewhere. That is deliberate: a match outside the folder
is possible (matching is a subsequence, so `@helm-charts/val` also matches
`sub/helm/values.yaml`), but the footer's advice is "keep typing a path", which is
what someone who typed `helm-charts/` has already done. The flag is set when the
listing the answer was actually read from was cut: a scoped walk that stopped at
its cap, or a scoped directory that is missing or refused, in which case the
shallow listing's own truncation still applies.

The paths a scoped walk yields stay relative to the session's working directory,
and the walk refuses a directory that is absolute, contains `..`, resolves
outside the project, or names a directory the walk skips, so a mention can never
point outside the repository or into its dependencies.

## Caching

Keystrokes share a walk: the daemon caches each listing per `(working directory,
scoped directory)` for five seconds (`fileIndexTTL` in
`internal/app/files_suggest.go`). A file created a moment ago still appears the
next time the menu opens.

Two more limits keep that cache from growing with whatever a client types:

- it holds at most 16 listings (`maxFileIndexes`), dropping the least recently
  used one first, because each retained listing of a large checkout is worth a
  few hundred kilobytes;
- concurrent requests for the same listing share one walk instead of each
  starting their own, and a scoped query walks only the folder it names, never
  the whole checkout first. The shallow listing it also ranks over is walked
  once per five seconds rather than once per keystroke, unless enough other
  folders are opened to push it out of the 16-entry cache.

## A slow disk does not freeze the terminal

The terminal client walks the tree itself (`internal/tui2/app/filecache`), and on a slow disk
(a Windows drive under WSL, a network mount) one walk takes seconds. It runs beside the loop
that answers keys: the menu waits 50 ms for it, which a local disk needs no more than, and
otherwise opens when the walk ends, while typing goes on. A listing older than five seconds
answers while it is walked again. Until this, every key waited for the walk. Proven by
`TestASlowWalkDoesNotHoldUpTheKeys` (`filecache/slow_walk_test.go`) and
`TestTheFileMenuOpensWhenASlowWalkLands` (`file_suggest_slow_test.go`).

## Very long queries

The fuzzy match scores a path fragment, so the query is clipped to 256 bytes
before it is scored (`maxFuzzyQuery` in `internal/filemention/filemention.go`),
and a query longer than the path it is compared against is rejected without
scanning it. The clip happens before the query is lowercased, so a long paste is
not copied once per file either.

The cost of a very long query is therefore about the cost of a 256 byte one: a
megabyte pasted into the composer ranks in milliseconds rather than the seconds
it used to take.
