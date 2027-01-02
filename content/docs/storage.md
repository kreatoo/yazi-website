# Storage: what takes up space, and what can go

Settings has a **Storage** page, in the web chat and in the terminal. It shows what yazi keeps on
your disk, largest first, and lets you delete what you no longer need. Nothing is deleted before you
have seen what goes and confirmed it.

- Web: the gear in the sidebar, then **Storage**. Or press ⌘K / Ctrl+K and type "storage" or "disk".
- Terminal: `/settings`, then **Storage**. Its keys are in [tui-storage.md](tui-storage.md).
- In both, `/settings storage` opens it too.

The numbers on this page are examples. 1 GB is 1,000,000,000 bytes, as Finder counts.

## The page

The top line says how much yazi uses and how much of the disk is free. The bar and the list below it
have one part for each group:

| Group | What it is | Can it go? |
|---|---|---|
| Subagents | what the agents that a chat started wrote | yes |
| Sandbox folders | what programs downloaded inside the sandbox, one folder per project | yes |
| Search index | makes the text of your chats searchable | no, yazi needs it |
| Saved chat states | the Python variables of a chat, to continue where it stopped | those of archived chats |
| Chats | your conversations | yes |
| External agents | programs such as Claude Code and Codex, when yazi installed them | yes |
| Programs yazi needs | Python and the sandbox | no |
| Logs | for finding errors | yes |
| Job output | what background jobs printed; not of a job whose agent has not heard how it ended | yes, and by itself after 24 hours |
| Empty space in the database | what deleted chats left behind, what is still to be removed, and the database's log, which can stay at up to 256 MB | see [Shrinking](#give-the-space-back-to-the-disk) |
| Other | indexes and statistics | no |

**Chats** includes the copies of pictures shown from files in replies (see
[Pictures in replies](reply-pictures.md)); they live in `pictures/` in the
state folder and go when the chat that names them goes.

The page opens at once with the last numbers and says how old they are. yazi counts again by itself
when they are older than a day; **Count again** does it now. Counting runs in the background, and you
can keep using yazi. The very first count takes about a minute on a large database.

Logins, settings, projects and specs are never offered here.

## Delete something

1. Open a group, for example **Subagents**. Each chat has a box; open the chat to see its subagents.
2. Choose. Click single boxes, or use **Choose unused for** 7, 30 or 90 days to choose everything that
   was not used for that long. You can still change single boxes afterwards. **Clear** starts over.
   A line in a box means that some of a chat's subagents are chosen.
3. Press **Delete…**. The question says how many things go, how much space that is, what is lost for
   good, what comes back when it is needed, and what stays. It is worked out when you press, so it can
   differ from the list's numbers, and only what it is about is deleted: what arrives afterwards stays.
   So do job output that was written to since, and the log lines that were added since.
4. Press **Delete permanently**. There is no undo.

The page then shows how far it is, with **Stop**. What was deleted before you stopped stays deleted.
The result counts everything you chose that is still there as not deleted, also what yazi never got
to.
You can close the page; the deletion goes on, and the result is there for ten minutes when you come
back, also if yazi restarted meanwhile and also for a deletion on another machine. The result counts
what really went. If something was not deleted, it says what and why, chats of which some subagents
are gone first; **Show all** (the key `a` in the terminal) lists them when there are more than two.
A sandbox folder or a program that could only be removed in part counts as deleted,
and the rest goes when yazi starts again.

Some things cannot be chosen, and the row says why:

| It says | Meaning |
|---|---|
| Running, In use | something works with it right now |
| Used today | it was used in the last 24 hours |
| Needed | an open chat needs it |
| Goes by itself, nothing is lost | yazi deletes it without being asked |
| Changes not on this computer yet | a copy of a project on another machine that has work you would lose |
| Can't tell if it has changes | yazi could not compare that copy with your project |

yazi checks this again at the moment of deleting. A chat that you use in between is kept. If yazi is
stopped during a deletion, the next start goes on with the rest, with the same checks. If yazi was
killed or crashed, it first waits two minutes, so that two yazi never work on one deletion. After a
day it does not go on any more: then the page only says what was deleted until then.

What you lose:

- **Subagents**: their own messages and files. The chat that started them stays, with their answers;
  of a long answer only the first part. The chat cannot wake these subagents again.
- **Chats**: all their messages, their subagents and their saved states. Your project files stay.
- **Sandbox folders**: logins and files that a program kept inside the sandbox. Your project files are
  somewhere else and stay. Downloads come back when they are needed.
- **Saved chat states** of archived chats: the messages stay, but Python starts empty in that chat.
- **External agents**: nothing; yazi installs them again when you use them.

If the question was open for a long time, or something changed meanwhile, yazi counts again and asks
you to confirm the new numbers.

## Give the space back to the disk

Chats and subagents are in one database file. Deleting them makes room *inside* that file, so the disk
does not get it back yet. The page shows it as **Empty space in the database**.

**Shrink at next restart** is offered when at least 50 MB of the file itself are free. The database's
log does not count: a restart alone gets rid of it.

yazi does not open while the file is rebuilt, so the row says how long that takes. Before you choose it
reads "Rebuilds the file at the next start, about 4 minutes", and afterwards "Shrinks when yazi restarts,
about 4 minutes".

Press **Shrink at next restart**, then restart yazi when it suits you: run `yazi shutdown` and open it
again. An update or a restart of the computer does it too. Before yazi opens the database, SQLite
rewrites it without the empty space (`VACUUM`). **Undo** takes the choice back before the restart. Good
to know:

- It needs free disk space of about twice what stays in the database. SQLite builds a copy in its folder
  for temporary files, then writes it into the database's log, beside the file. When both are on one
  disk, that disk needs both; otherwise each needs room for one. If there is too little, the row says how
  much is needed and how much is free, and names the temporary folder when the space is missing there.
  When that happens at the start, your choice stays: yazi starts as usual and looks again at the next
  start.
- The more stays, the longer it takes. Measured on an M4 Pro: a 4.4 GB file of which 1.4 GB stays took
  20 seconds and 2.8 GB of free disk space at most; a 14 GB file of which 9.8 GB stays took 3 minutes 40
  seconds and 19.5 GB.
- Meanwhile the browser and the terminal say that yazi is shrinking its database, and about how long
  that takes for a file of this size. A terminal that was already open starts yazi again by itself and
  says it in one line; what you do there answers "yazi is starting again" until it is done.
  The row and these lines count the time the same way: "a few seconds" under 15 seconds, then seconds
  rounded to ten, and minutes from 90 seconds on. SQLite does not say how far it is. The browser and
  the terminal go on by themselves when it is done; you can close them, the work goes on.
- Another yazi that starts meanwhile, or a `yazi db` command, waits until it is done, however long that
  takes, and says `Shrinking the database…`.
- Other programs that use the database can read it meanwhile but cannot save. An older yazi, from before
  this page, does not wait: it stops with "database is locked". Start it again when the work is done.
- If one of them is writing, yazi gives up after 5 seconds. It drops your choice only once it has saved
  why.
  - If that program has finished by then, yazi starts as usual and the page says that another program was
    saving. Press **Try again at next restart** if you still want it.
  - If it is still writing, yazi does not start. It says "yazi could not start: another program is using
    the database. It tries again when you open yazi." Your choice stays, and such a try is not one of the
    three below.
- If one of them is reading, the database is rewritten, but the file gets small only when that program
  stops. Until then the page says "Gets smaller when the other program stops reading it".
- If yazi is killed meanwhile, the database is as it was, or done. After a few seconds the browser says
  that yazi is not running. The next start goes on. After three tries that broke off, yazi starts as usual
  and asks you again.
- If it does not work for another reason, yazi starts as usual too. The page says why, and offers
  **Try again at next restart**.
- `yazi update` waits for it. While yazi shrinks its database, an update does not start.

Afterwards a line under the bar says what the disk got back, for example "Shrunk: 1.5 GB back", until
yazi counts again.

yazi never does this without being asked. After the first time it is not needed again: from then on
the space goes back to the disk by itself.

Sandbox folders, saved states, logs and programs are ordinary files. Their space is free at once.

## Clean up automatically

This is off until you turn it on. The switch is under the list on this computer's page. It asks first:
for subagents, sandbox folders and chats you choose *Never* or *Not used for 7, 30 or 90 days*, and it
shows what would go now with these times. It suggests 30 days for subagents and sandbox folders, and
*Never* for chats.

After **Delete and turn on** it deletes these at once and then looks once a day. It never deletes what
you could not choose by hand. Under the switch you see what the last run did, that it was stopped, or
why it did not work.
A shorter time asks again; a longer one, *Never* or turning it off does not, because it deletes nothing.

To set it with `config.json` (or home-manager), write all four values:

```json
{
  "preferences": {
    "storage_cleanup": {
      "on": true,
      "subagents_days": 30,
      "sandboxes_days": 30,
      "chats_days": 0
    }
  }
}
```

`0` means never; the other values are 7, 30 and 90. The page then says "Set in config.json" and shows
the times, but you cannot change them there. `config.json` cannot ask you first, so yazi waits a day
instead: each time the cleanup is turned on there, or gets a shorter time, the next one comes a day
later. Before the very first one the page says "Runs for the first time tomorrow".

Turning the cleanup off, or giving it a longer time, also stops one that is running. What it deleted
until then stays deleted.

Plugins cannot turn this on, and neither can an agent in a [sandbox](sandbox.md). An agent without a
sandbox works as you do on this computer, so it could: it can use yazi's socket or change
`config.json`, as with every other setting.

## Other machines

With [endpoints](endpoints.md) set up, the name at the top of the page chooses the machine. yazi asks a
machine only when you choose it. There you see sandboxes, copies of your projects, the programs yazi
put there and job output. Chats are always on this computer. Several versions of yazi can work on one
machine side by side, and what the helper of one keeps while it runs is its own: that output can go
when the helper has ended.

- On an endpoint, *Programs yazi needs* counts `~/.cache/yazi/endpoints` there: the
  sandbox helper that yazi uploads once per version. It is shown as needed, so the
  Storage page does not offer to delete it. Old helper folders are removed by the sandbox
  install itself, as [endpoints.md](endpoints.md#helper-on-the-endpoint) describes.
- Only yazi's own files are counted. A project folder that you picked yourself is never listed.
- A copy is listed under the name of its project. Its folder on that machine has a code behind the
  name, which the path shows. Copies of projects with the same name keep the code in their names, so
  that no two rows look the same. Where a name does not fit, the terminal shortens it in the middle.
- A copy of a project can go only if everything in it is also on this computer. A chat that worked there
  gets a new copy the next time you use it, but files that git ignores do not come back.
- Job output there can come from another computer's yazi, too: what a job printed over plain ssh stays
  for 30 days when this computer does not know its chat, and the question says so.
- A sandbox folder there counts as used when a file in it was last changed.
- If a machine cannot be reached, you see the last numbers with their age, and **Try again**.
- If the connection drops while something there is being deleted, yazi connects once more and looks.
  What is gone counts as deleted, and what is still there is listed as not deleted. When the deletion
  is still at work there, yazi waits for it first, for up to 15 minutes.
- If yazi itself stopped in the middle of such a deletion, it looks in the same way before it goes on:
  what is gone by then counts as deleted, also when the deletion is too old to go on.
- If the machine cannot be reached, a deletion ends with "server could not be reached. Count again to
  see what is left." (with the machine's name). What is not listed as deleted or not deleted then may
  be gone or not. It ends the same way when yazi cannot tell whether the deletion there has ended: it
  is still at work after those 15 minutes, or the home folder there is on a network disk that cannot
  lock files.
- "Not everything counted" means that counting there took longer than 30 seconds.

## How long it takes

Measured once, on a 12-core MacBook (M4 Pro, 24 GB) with 20 GB of yazi data: a 12.8 GB database
with 1.1 million messages in 4,555 chats and subagents. Other data and other machines take other times.

| | |
|---|---|
| Opening the page | 14 ms (251 ms the very first time, with no numbers yet) |
| The first count after the update | 100 seconds, longer than a count is meant to take (60); once |
| Counting again | 9.4 seconds |
| Lists, and the question before deleting chats or subagents | 13 ms or less |

The questions for sandbox folders, external agents, saved chat states and other machines measure those
anew first, so they take longer, the more there is.

The first count runs in the background, once: you can go on working, and the page shows its numbers
when it is done. Every later count is the short one.

Chats go on saving meanwhile. The time to save one message, "19 of 20 saves" and "99 of 100 saves"
being the time that so many stay under:

| | 19 of 20 | 99 of 100 | longest |
|---|---|---|---|
| While nothing else runs | 5 to 7 ms | 12 to 47 ms | up to 49 ms |
| While counting | 2 ms | 8 ms | 16 ms |
| While deleting | 18 ms | 69 ms | 93 ms |

So a save that happens during a large deletion can take 11 ms longer than usual, a few take 25 ms
longer or more. That is the price of pauses between the steps: with them, deleting some thousand
subagents takes around a quarter of an hour, which you do not have to wait for.

The row for deleting comes from an earlier version, whose steps cost more. On a made-up database, while
one chat with 2,000 subagents was deleted (two runs):

| While deleting | 19 of 20 | 99 of 100 | longest |
|---|---|---|---|
| Earlier version | 19 to 20 ms | 39 to 45 ms | 84 to 86 ms |
| This version | 12 to 13 ms | 23 to 24 ms | 80 to 82 ms |
| Nothing else running | 5 to 6 ms | 17 to 19 ms | 23 to 26 ms |

This version also deleted twice as many subagents in the same time.

## Limits

- The automatic cleanup is for this computer only.
- The tokens and cost of deleted chats still count on the [Usage](usage.md) page. In *Top sessions* they
  are one row, "Deleted chats", which opens nothing.
- Escape goes back one step: from the question to the list, from the list to the page.

## What yazi does in the background

- It deletes a chat at once and its messages after that, some at a time, so that other chats can save in
  between. "Deleting…" is over when the space is really free.
- A deletion works in short steps and pauses between them, so that chats go on saving at their usual
  speed. A large deletion takes longer for that. A chat with many subagents goes one subagent after
  the other; if it is used or looked at meanwhile, here or in another yazi, or you press **Stop**, the
  chat stays, without the subagents that are already gone. The report says how many those are.
- "Last used" is when somebody, or an agent, last wrote in a chat or below it. A side question, a
  change of its goal or a heartbeat, a label on a message and a permission taken back count too. So do
  renaming the chat, bringing it back from the archive, changing its model or a setting, switching its
  branch, forking it and importing it: what you just did something to is not deleted as unused.
  Archiving does not count, nor does saving the Python variables when a chat closes. The lists of chats
  keep their order.
- The saved Python variables of an archived chat stay as long as anything of the chat was used in the
  last 24 hours. **Delete…** takes only those that were on offer when it asked you.
- A chat with a waiting prompt, a heartbeat, a scheduled job, a background job, a side question on its
  way, or an answer that its chat has not got yet is "In use" or "Running".
- The numbers for files are from the last count; those for chats are always from now.
- After a crash, or when yazi was killed, a chat can stay "In use" for up to half an hour. A normal
  stop, such as `yazi shutdown` or an update, ends that at once.

Where this lives (web): `web/src/ui/settings/StorageSection.svelte` (the page), `StorageList.svelte`
(inside a group), `StorageAsk.svelte` (the questions), `web/src/lib/storage.svelte.ts` (the state) and
`web/src/components/Shrinking.svelte` (while yazi shrinks). The words are in `web/src/lib/storage.ts`; both
clients are tested against `internal/storageapi/storagefake/words.json`. Tests:
`web/tests/storage_page.test.ts` and `web/tests/storage_words.test.ts`. In the daemon:
`internal/app/storage*.go`, `internal/app/session_fence.go`, `internal/store/storage.go`,
`internal/store/session_delete.go`, `internal/store/shrink.go`, `internal/storagefiles` and
`internal/storageremote`.
