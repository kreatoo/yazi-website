# Storage in the terminal

`/settings`, then **Storage**, or type `/settings storage`. The page shows what takes up space in
yazi and deletes what can go. What each group is, what can be deleted and what is lost with it is
in [storage.md](storage.md); this page is only about the terminal. The web has the same page with the
same words under Settings › Storage.

```text
────────────────────────────────────────────────────────────────────────────────
Settings › Storage

  This computer ▾                                           Counted 2 hours ago
  21.4 GB used                                            9.8 GB free of 494 GB
  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

› ■ Subagents            4,227, started by chats                 6.2 GB  ›
  ■ Sandbox folders      Downloads of 41 projects                4.6 GB  ›
  ■ Search index         To find text in chats                   4.0 GB  needed
  ■ Saved chat states    To continue where a chat stopped        3.0 GB  ›
  ■ Chats                282                                     900 MB  ›
  ■ External agents      Claude Code, Codex                      700 MB  ›
  ■ Programs yazi needs  Python, sandbox                         500 MB  needed
  ■ Logs                 To find errors                          100 MB  Delete
  ■ Job output           Goes by itself after 24 hours            15 MB  Delete
  ■ Other                Indexes, statistics                     1.4 GB  needed

  Clean up automatically  off

  ↑↓ move · Enter open · c count again · Esc back
────────────────────────────────────────────────────────────────────────────────
```

`›` opens a list, `needed` cannot be deleted, `Delete` goes as a whole. The numbers are the last ones
counted; if they are old, yazi counts again in the background and the page changes by itself.

After a shrink a faint line under the bar says what the disk got back, `Shrunk: 1.5 GB back`, until yazi
counts again.

## Keys

| Where | Key | Does |
| --- | --- | --- |
| everywhere | Up / Down, PageUp / PageDown, Home / End | move |
| | Esc | one step back: from a question to the list, from the list to the page, from the page to `/settings` |
| the page | Enter | open a list; on **This computer** choose another machine; on **Empty space** shrink at the next restart, or try that again; on a time of the automatic cleanup the next one |
| | d | delete logs or job output |
| | c | count again, or try a machine again that did not answer |
| | s | stop the deletion that is running |
| | a | after a deletion that kept more than two things: show all of them |
| | u | undo "Shrink at next restart" or "Try again at next restart" |
| | Space | turn the automatic cleanup on or off |
| | Left / Right | change a time of the automatic cleanup |
| a list | Space | choose the row, or a chat with all its subagents |
| | Enter | show or hide the subagents of a chat; on "… more" show more |
| | o | choose everything not used for 7, 30 or 90 days, then nothing again |
| | s | sort by size or by last use |
| | x | clear the choice |
| | d | delete what is chosen, after a question |
| a question | y | yes. Any other key goes back |
| the question of the automatic cleanup | Up / Down, Left / Right | choose a row, change its time; only Esc cancels |

The footer names only the keys that do something on the row you are on. Enter, Esc and the arrows
follow your [keybindings](keybindings.md); the letters are fixed.

## A list

```text
────────────────────────────────────────────────────────────────────────────────
Settings › Storage › Subagents   6.2 GB · 4,227

Choose unused for  7 days · 30 days · 90 days             Sort  Size · Last use

› [-] ▾ Checkout rewrite                         640   402 chosen        1.1 GB
         ·  fix-tax-rounding                           ● Running          84 MB
         ·  review-checkout                            Used today         61 MB
        [x] compare-tax-rules                          41 days ago        58 MB
            637 more
  [-] ▾ Move the shop to Postgres                512   431 chosen        910 MB
        [x] schema-audit                               47 days ago        88 MB
        [x] copy-orders                                47 days ago        74 MB
        [ ] test-rollback                              12 days ago        52 MB
            509 more
  [x] ▸ Search page redesign                     388   2 months ago      640 MB
  [-] ▸ Nightly report job                       305   211 chosen        520 MB
  [x] ▸ Read the old API docs                     96   3 months ago      210 MB
  [ ] ▸ Fix the invoice PDF                       74   9 days ago        160 MB
        138 more chats

  2,914 chosen · 4.2 GB
  ↑↓ move · Enter close · Space choose · o days · s sort · x clear · d delete
  Esc back
────────────────────────────────────────────────────────────────────────────────
```

`[x]` is chosen, `[-]` partly, `·` cannot be chosen, and the row says why. A chat with subagents that run
is still open for its old ones: only what runs or was used in the last 24 hours is locked. Nothing is
deleted before the question after `d`, which says how much goes and what is lost for good:

```text
────────────────────────────────────────────────────────────────────────────────
Settings › Storage › Subagents   6.2 GB · 4,227

  Delete 2,914 subagents?
  4.2 GB, from 97 chats

  Lost for good   Their messages and files
  Stays           The chats and the answers in them
                  (long ones only the first part)

  The disk gets the 4.2 GB back after shrinking.

  y delete permanently · any other key cancels
────────────────────────────────────────────────────────────────────────────────
```

If the question is older than 15 minutes, or something changed meanwhile, yazi shows the new numbers
and asks once more. A deletion goes on when you close the page or the terminal; open the page again
to see how far it is.

## A narrow or low window

Below 76 columns the small text moves to a line of its own, and only for the row you are on:

```text
────────────────────────────────────────
Settings › Storage

  This computer ▾   Counted 2 hours ago
  21.4 GB used    9.8 GB free of 494 GB
  ━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

› ■ Subagents                   6.2 GB ›
    4,227, started by chats
  ■ Sandbox folders             4.6 GB ›
  ■ Search index                4.0 GB
  ■ Saved chat states           3.0 GB ›
  ■ Chats                       900 MB ›
  ■ External agents             700 MB ›
  ■ Programs yazi needs         500 MB
  ■ Logs                        100 MB
  ■ Job output                   15 MB
  ■ Other                       1.4 GB

  Clean up automatically  off

  ↑↓ move · Enter open · c count again
  Esc back
────────────────────────────────────────
```

With 24 rows the page and its lists scroll with the cursor, and a list opens on the first row that
can be chosen. A question that does not fit says so in its footer. Before deleting it reads
`↑↓ scroll`, and the arrows then scroll it instead of cancelling. The question of the automatic
cleanup reads `↑↓ move and scroll`: the arrows move through its three rows and then on to its end.

## While yazi shrinks

The row of **Empty space** says how long yazi will be closed: before you choose, "Rebuilds the file at the
next start, about 4 minutes", and afterwards "Shrinks when yazi restarts, about 4 minutes".

If you chose "Shrink at next restart", SQLite rewrites the database (`VACUUM`) when yazi starts the
next time. The command then says so and waits as long as it takes:

```text
Shrinking the database…
  About 20 seconds for a file of this size
  yazi opens by itself when it is done

  Ctrl+C leaves, shrinking goes on
```

The time is a guess from how much stays in the database: SQLite does not say how far it is. Under 15
seconds it reads "A few seconds for a file of this size". Where the line does not fit, as at 40 columns,
it takes two.

A terminal that stays open through the restart, for example after `yazi shutdown` in another window,
starts yazi again itself and says the same in one line, over the prompt or on the Storage page:

```text
Shrinking the database · about 20 seconds · goes on by itself
```

It appears once the restart has taken a few seconds, and goes when the terminal is connected again.

The lines go as soon as there is nothing to say any more. If another program is still writing to the
database, yazi does not start, and the command ends with
`yazi: could not start: another program is using the database. It tries again when you open yazi.`

Nothing of this is written when the output is not a terminal, as in `yazi -p "…" | less` or a script.

## Where the code and the tests are

| What | Code | Tests |
| --- | --- | --- |
| The page: keys, requests, events | `internal/tui2/app/panels/storage.go` | `TestStorage*` in `panels/storage_test.go`, on the fake daemon `internal/storageapi/storagefake` |
| How it looks, every state at 80 and 40 columns | `internal/tui2/app/panels/storage_view.go` | `TestStorageFrames`, `testdata/storage_frames.txt` |
| The words, the same as on the web | `internal/tui2/app/panels/storage_words.go` | `TestStorageWords`, `internal/storageapi/storagefake/words.json` |
| Any key on any page: nothing too wide, the cursor in view, Esc one step | | `TestStorageAnyKeys`, `TestStorageEscGoesBackOneStep` |
| `/settings storage`, the daemon's events, the minute | `internal/tui2/app/commands_storage.go` | `TestStoragePage*` in `commands_storage_test.go` |
| The lines while yazi shrinks, and their words | `internal/tui2/startwait` | `startwait_test.go` |
| The captures above | the page's own paint | `TestStorageCapturesInTheDocsAreCurrent` |
