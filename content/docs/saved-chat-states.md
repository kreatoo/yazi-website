# Saved chat states

An agent can work in Python, and what it defines there (variables, functions, imports)
stays from one cell to the next. When yazi closes the environment of a chat, because nobody
used the chat for a while for example, it saves these variables in a file. It does the same
for all open chats when you stop, restart or update yazi. When the chat goes on, they are
loaded again, so the agent does not have to start over.

A file is up to 20 MB, and yazi writes a new one whenever a chat closes whose Python has run
something. You do not have to do anything about them: yazi deletes the ones that no chat
needs any more.

## When you press Stop

Stop ends the running cell, also one that keeps Python busy (`time.sleep`, `subprocess.run`,
a long loop), and the variables stay. Only a cell that does not give way within a second,
for example one that catches every exception, costs the chat its Python.

## When yazi stops

Stopping yazi saves the variables of all open chats and subagents, also of those that run on
another machine. Usually that takes a moment. It never takes more than 8 seconds; what is not
saved by then is skipped, and the log names the chat:

```text
saved the Python variables of 12 chats before the stop, in 640ms
session 3f2a...: the Python variables are not saved: not done after 8s
```

- Nobody waits for a calculation longer than those 8 seconds. One that waits for something
  (`await ...`) is interrupted at once, and what it has defined up to then is saved. One that
  keeps Python busy (`time.sleep`, a long computation) is not interrupted when yazi stops:
  yazi gives it the 8 seconds to end by itself. If it does not, nothing of that chat is saved
  since its last save.
- If yazi is killed or crashes, there is no time to save. The chat goes on with the last
  saved state.
- Files that were open, connections and running processes cannot be saved.

When yazi starts again, the chats whose turn was interrupted go on by themselves. They are
started up to eight at a time, so one whose machine is off does not hold the others.

The agent does not go on with old variables without knowing. If something is missing, it
reads this with the next message, also in a chat that yazi continues by itself:

> [kernel restore] The Python variables of this chat are from 26 December 2026, 14:05. What
> was defined or changed since then could not be saved and is gone. Define again what you
> need; files are not affected.

Names that cannot be loaded again are listed as soon as the agent uses Python.

A chat on another machine has its Python there. If that Python ends while yazi runs, for
example because the connection dropped, its variables are gone, and the agent reads this
with the next message:

> [kernel restore] Python on build-box ended, and the variables of this chat are gone.
> Define again what you need; files are not affected.

## Where they are

In `artifacts/` in yazi's state folder, usually `~/.local/state/yazi/artifacts`. The name of
a file is the checksum of its content, so two chats with the same variables share one file.
Only you can read these files. They hold whatever the agent had in its variables.

Pictures and the files of plugins are in the same folder.

## What stays, and for how long

| Saved state | How long it stays |
| --- | --- |
| The newest one of a chat, also of an archived chat | as long as the chat |
| One from when a chat closed, after a newer one replaced it | 30 days after that |
| One from when yazi stopped, after a later stop on the same line of the chat saved another | it goes at once |
| Those of a chat you delete, and of its subagents | they go with the chat |
| One that no chat names, left over from before for example | 7 days after it was saved |

"At once" means the next time yazi looks for files to delete, see below. A line of a chat is
what leads from its start to one of its ends: going back and going on another way makes a
second one, which keeps the state it started from until it has saved its own.

- `yazi db prune` deletes the states of the chats it deletes, too. With `--db` it does not,
  because that database may be a copy.
- A state that several chats share stays as long as one of them needs it.
- On the [Storage page](storage.md) you can delete the states that only archived chats need.
  Their messages stay; Python starts empty if you open such a chat again.
- A chat that you went back in, or copied, keeps the state for the point it is at, however
  old that is.
- Pictures and files of plugins are never deleted here. Neither is a file that yazi does
  not recognise for sure as a saved state. That includes the few that very old versions
  wrote in another form.

## Going back in a chat

You can go back to any point of a chat. The chat opens and all its messages are there. Its
Python starts with the newest state from before that point that is still there: the ones from
when the chat closed stay for 30 days, the ones from a stop of yazi only until a later stop on
the same line.
If a newer one is gone, or the agent worked on after it was saved, the agent reads from when
the variables are. If none is left, it reads this:

> [kernel restore] The saved Python variables from this point of the chat were deleted, to
> free space or because newer ones replaced them long ago. Define again what you need; files
> are not affected.

## When it happens

yazi looks five minutes after its start and then once a day, in the background, and rests
most of the time. If it is stopped in between, it goes on the next time. A deleted chat does
not wait for that: its states go right after it. With a very large database that takes a
minute or two. When something was deleted, the log
(`daemon.log` in the state folder) says how much:

```text
deleted 927 saved chat states that no chat needs any more, 1450.1 MB, in 1m22.328s
```

There is no setting for it.

## More than one database

If you start yazi with a database of its own (`--db`, `YAZI_DB_PATH`) and leave the state
folder as it is, its chats save their states in the same `artifacts/`. So yazi leaves a note
for every database it uses, in `artifacts/.databases/`, and asks all of them before it deletes
anything.

- If one of them is not there, on a drive that is not connected for example, or because you
  moved `agent.db` away and a new one took its place, nothing is deleted. The log names the
  database and the note. If the database is gone for good, one you only tried something with
  for example, delete the note; otherwise yazi forgets it 30 days after it first missed it.
- If a note is damaged, or what it names is not a database of yazi, nothing is deleted either.
  The log says which file to delete.
- The note is made when a yazi with this cleanup first uses the database. If you have used
  another database only with older versions, start yazi with it once before the others have
  run for five minutes. Otherwise its states that are more than 7 days old are deleted.
- If you put an older copy of `agent.db` in its place, yazi cannot tell. The next time it
  looks, five minutes after the start, it deletes the states that only the newer database
  names, if they were saved more than 7 days ago. A chat in the older copy can also miss its
  last state from a stop, because a later stop replaced it. To look into an old copy, start
  yazi with a copy of the whole state folder.
- On a drive that cannot lock files (some network drives) nothing is deleted.
