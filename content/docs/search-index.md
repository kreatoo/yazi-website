# The search index and the size of the database

When an agent looks something up in an old chat (`history.search`), yazi asks a search index in
`agent.db`. Up to schema 40 that index kept the text of every message a second time. Now it only keeps
the words, and yazi takes the text from the message itself when it shows a hit. Searches find the same
messages in the same order, with the same excerpts, and the index needs about a quarter of the space.

A new database has the small index from the start. A database that you already have is changed over by
itself, in the background.

## What happens after the update

About a minute after its start, the daemon begins to build the small index next to the old one. You can
go on working:

- Search uses the old index until the new one is complete, and then changes over at once. It never uses a
  half-built one (`TestConversionWithTwoDaemonsAndBusyChats`).
- The work is done in very small pieces with pauses between them, and with longer pauses while chats are
  saving messages. For a large database that takes a while.
- You can stop yazi at any time. If it is stopped, or crashes, it goes on after the next start
  (`TestConversionKilledAtEveryStep`).
- When the new index is in use, the old one is removed, also in small pieces.

This happens once. For a database of 12.5 GB with a million messages it took about 10 minutes while nobody was
chatting, and it takes over an hour while chats save messages all the time; meanwhile, saving a message can be about
2 ms slower.

The daemon writes a line to `daemon.log` when it begins and when it is done. To see how far it is:

```sh
yazi db status
```

```
search index: being made smaller in the background while yazi runs, 412000 of 1076675 messages done; search works as usual
```

### Not enough space on the disk

Both indexes exist for a while, so the work needs room. It does not begin with less than 3 GB of free
disk space (more for a database larger than 16 GB: 1 GB plus an eighth of its size). If the disk
fills up while it copies, it stops below 1 GB. In both cases the old index stays in use, `daemon.log` and
`yazi db status` say what is missing, and yazi looks again every five minutes
(`TestSearchIndexWaitsForDiskSpace`).

```
search index: waiting for disk space to make it smaller: it needs 3.0 GB, 2.1 GB is free; search works as usual
```

### The file does not get smaller by itself

The space of the old index becomes free space *inside* `agent.db`, and new messages use it first. If you want it
back on your disk, `yazi db status` says how. A database made by an old release has to be rebuilt once, while yazi is
stopped; with a newer one `yazi db vacuum` is enough, and yazi can keep running. See
[Getting space back](ops-safety.md#getting-space-back).

## Going back to an older version

An older yazi does not know the small index. Before the change is done it finds its own index and works as always. After
that (`TestOlderYaziOnAConvertedDatabase`):

- **Chats work.** You can go on in them, and what you write is also there when you update again.
- **Searching old messages does not work.** `history.search` and `history.context` fail with
  `no such table: transcript_fts`. They never answer as if there were no messages. The same is true for a database that
  a newer yazi has created.

The older yazi does not build its large index by itself, because no chat can save a message while that runs, and for a
large database it runs for minutes. If you want to stay with the older version and search in it, tell it to:

1. Stop every yazi that uses the database, the newer and the older: `yazi shutdown`.
2. Take the note out of the database that says the index has been built (with `sqlite3`, which macOS has; use your
   own path if you have set one). While the old index is still there, the command changes nothing:

   ```sh
   sqlite3 ~/.local/state/yazi/agent.db "DELETE FROM schema_migrations WHERE version=20 AND NOT EXISTS (SELECT 1 FROM sqlite_schema WHERE name='transcript_fts')"
   ```

3. Start the older yazi. It builds the index before it answers. With a database of several GB this takes minutes, and it
   needs free disk space for the index and the same again for the write-ahead log: for a 12.5 GB database about 4 GB
   each. `yazi` stops waiting after two minutes and says `daemon did not become ready within 2m0s`; the
   daemon goes on with the work. Wait, and start `yazi` again.

When you update again, the newer yazi removes the large index once more. The small one was kept up to date
in the meantime, so this time nothing has to be copied.

## For developers

`internal/store/search_index.go` describes the steps and why they are safe. In short: a table named
`transcript_fts` (the old index) is always complete, and while it exists search uses it. When it does not
exist, `transcript_index` is complete. `internal/store/migrations/041_search_index.sql` creates the new
index; migration 020, which created the old one, is only kept as test data
(`internal/store/testdata/020_transcript_search.sql`). Its number stays recorded in `schema_migrations`, also in new
databases, so that an older yazi does not run it.
