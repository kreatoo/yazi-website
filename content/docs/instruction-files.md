# Changes to AGENTS.md and skills

Yazi reads some files by itself: `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and your
skills. They tell every later session what to do, so an agent does not change them
on its own. When it tries, you see a diff first.

```text
 Change AGENTS.md +2 −1
 ────────────────────────────────────────────────────────────
    41   ## Tests
    42
    43 - - `scripts/check.sh` is the only gate: run it before a push.
    43 + - `scripts/check.sh --fast` is the gate while you work; run the full
    44 +   `scripts/check.sh` once before a push.
 ────────────────────────────────────────────────────────────
 › Allow for once
   Allow for this session
   Deny with comment
   Deny
```

Removed lines are red and added lines are green. The web chat shows the same diff in
the approval card above the message box. In the terminal a long path wraps onto
the next line of the title, so it stays readable at 40 columns, and the change
size moves to a line of its own when it does not fit beside it.

Characters you cannot see are spelled out, so the diff says what the file holds:
a carriage return shows as `<U+000D>`, a direction mark as `<U+202E>`, and a
variation selector (which chooses the shape of the letter before it) as
`<U+FE0F>`. A row whose text is only the beginning of its line ends with `… [cut]`. When the
daemon sent only part of the change, the terminal dialog also says "Not the whole
diff is shown"; read the file before you allow it.

A letter only moves the highlight to an answer (`y`, `n`, `d`, `a`, `p`, `g`), and
Enter on the highlighted row answers; `Esc` denies at once. A second, different
letter means you are writing, and it all goes into the message box. While you are
typing, the dialog ignores your keys and they stay in the message (see "How a
prompt lists its answers" in [sandbox.md](sandbox.md)).

- **Allow for once** writes exactly what the diff shows, and the agent goes on. If
  the file changed after the diff was made, nothing is written and the agent
  proposes the edit again with a new diff. A new file is written with its folders:
  `edit` with an empty `old_string` shows the whole new file, and in Python the call
  is `await edit(path=..., old_str="", new_str=...)`. A file created that way is not
  executable, so run a script with its interpreter.
- **Allow for this session** also stops asking in this session, for all of these
  files. In a sandbox, commands can write them too, right away: the sandbox is
  rebuilt with the files open before the agent continues, so the agent's current
  turn is cut short and restarts with a short notice. It is listed with the
  session's other permissions (`/sandbox permissions`), where you can take it
  back.
- **Deny** leaves the file as it is. A comment goes to the agent.

If you leave the session before you answer, the prompt waits for you there for a
day. Your answer still writes (or drops) the change you saw. After a day the prompt is
gone and nothing is written; a change with **Keep** and **Undo** then stays. If the
session was moved to another machine or folder in the meantime, nothing is written
either, and the agent is told to propose the edit again.

## Which files

Only the files yazi loads for the session:

- `AGENTS.md`, `CLAUDE.md` and `GEMINI.md` in the project folder, in the folders
  above it, and in the global configuration folder;
- everything in a skills folder: `.yazi/skills` and `.prime/skills` in the project
  and the folders above it, the global skills folders, and skills given with
  `--skill`;
- the file a link with one of these names points to.

A file with the same name elsewhere is an ordinary file: `docs/AGENTS.md`, or the
copy in another git worktree.

## Where the real file must be

The edit tool asks only about a file whose real content is one yazi loads. A link
with one of the names above is followed to the file it points to, and that file
must be in the project or in a skills folder, or be itself a context file of a
folder above the project. A link to anything else - a file in your home folder,
`/etc`, another project - is refused, and nothing is read.

Yazi's own folders are stricter, and this counts for whatever leads into them, a
skills folder that is itself a link included:

- in the state folder (`~/.local/state/yazi` unless you changed it: `auth.json`,
  `sandbox-permissions.json` and the rest) only its own `skills` folder is
  edited;
- in the global configuration folder (`~/.config/yazi` on Linux,
  `~/Library/Application Support/yazi` on macOS, or the folder of `YAZI_CONFIG`)
  and in the folder of `config.json` (`~/.config/yazi` on macOS too) only
  `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` and its `skills` folder. A project below
  such a folder keeps its own files: with `YAZI_CONFIG=~/yazi.json` your home
  folder is one, and the skills of a project in it are still edited.

A second name of one of these files (a hard link, looked for in these folders and
one level down) is treated as the file itself: an edit of it is refused, and the
check after a command reads none of it.

So a `CLAUDE.md` linked to `config.json`, or a `.yazi/skills` linked to the state
folder, cannot be used to change either, also when that folder is under the
project and also after **Allow for this session**. The refusal answers before the
file is read or compared, so a wrong guess at the content is answered exactly
like a right one, and no prompt appears that could be used to test what a file
contains. With the sandbox off, the check after a command does not read these
files through such a link either, so it shows nothing of them and offers no undo
for them.

The diff of a link whose target is refused shows where the link leads and says
its content is not shown, instead of reading that content into the prompt.

On a folder that ignores capital letters (the default on macOS) `AGENTS.md` and
`AGENTS.MD` are one file, and it is asked about once and shown once. A protected
path written in another spelling, such as `.YAZI/skills/a/SKILL.md`, is the same
file too; the sandbox rules name every spelling the same way. Letters outside
the plain alphabet are covered as well: a project folder spelled with an
accented or otherwise non-ASCII letter, such as `grün`, is sealed in both of its
cases, through spelling alternatives the macOS rule engine reads
(`internal/sandbox/seal_rules.go`, `foldPattern`, proven by
`TestFoldPatternSpellings`).

## A project behind a link

On macOS `/tmp` and `/var` are links to `/private/tmp` and `/private/var`, and a
home folder or the state directory can be a link too, so a project or a skills
folder is often spelled through one. Yazi opens these folders through the one
folder it trusts for them: the project folder, the state directory and the global
configuration folders (`internal/app/instruction_files.go`, `instructionSet.trustedBase`;
the open is `pathsafe.OpenDirUnder` in `internal/pathsafe/dir.go`, proven by
`TestOpenDirUnderResolvesLinksAboveTheBase` and the linked-TMPDIR runs of the
instruction tests). The links above that folder - the system's own ones - are
resolved once, so the files are found and the prompts are raised.

A project opened through a link to its folder (`cd ~/link && yazi`) is one of
these: its files are protected like any project's.

A link under the trusted folder is still refused and still asked about: a command
that renames `.yazi` away and links another folder in its place, or swaps
`AGENTS.md` for a link, is put back the same way it is where the paths spell out
in full.

## Commands

**With the sandbox on**, the files are read-only for every command, also for a
process left running in the background. A refused command tells the agent to use the
edit tool instead. On Linux a command can still create a file that was not there,
such as a new `CLAUDE.md`. Yazi removes it after the command and shows it to you as a
diff; allow it and the file comes back, protected like the others.

On macOS the rules are about names, so the sandbox also cannot create a skills
folder that was missing when it started: a folder prepared elsewhere and renamed
onto `.yazi` or `.yazi/skills` would bring a skill in without a prompt. A new skill
is made with the edit tool, or you create the folder yourself; after the sandbox
is rebuilt the folder is ordinary and writable again, with the skills inside it
read-only. The same goes for
a link: when `CLAUDE.md` is a link to `docs/rules.md`, `docs/rules.md` is read-only,
and a command that replaces the link finds it put back. Only the link is undone; the
file it points to is never removed. The diff of a new link also shows the text of the
file it points to, and if that text changes before you answer, nothing is written. If a command put a folder where one of these files
was, the folder is moved to `<name>.put-aside-1` and a notice tells you.

Nothing a command wrote, or moved there from elsewhere, is lost when it is put back,
denied or undone: a copy stays for 7 days in `sandbox/instruction-files` under yazi's
state folder (`~/.local/state/yazi` unless you changed it).

When a command changes one of these files while its diff is still waiting for you,
and nothing else touched the file in between, the two changes are one prompt:
**Keep** keeps the latest content, and **Undo** puts back the file as it was before
the first change. When you edit the file yourself in between, the new prompt starts
at your version instead: **Undo** then puts back your version (the first command's
change stays). The earlier prompt stays too, so you still see what the first
command changed; it says that its **Undo** cannot take that change back any more,
and it does not try: **Keep** it, or edit the file yourself.

This also stops git: a `git pull`, `git merge`, `git checkout` or `git rebase` that
has to change one of these files fails inside the sandbox. Run it yourself, or answer
the agent's next edit with **Allow for this session** first; after that approval the
same git command works, because the sandbox is rebuilt with the files open. The agent
is told this rule when the session starts, not only when a write fails.

**With the sandbox off**, a command cannot be stopped. The edit tool still asks, and
after a command that changed one of these files you get its diff with **Keep** and
**Undo**. The same goes for a project folder kept in sync with another machine.

Your own editing is left alone. What changes between two commands is yours, also
a file you add then, by hand or with `git pull`, and in a sandbox so is any change
the sandbox could not have made: to a read-only file, or outside the folders it
can write. One exception is the sandbox on Linux, which cannot seal a file that was
not there when it started. Such a file is offered to you (Keep or Undo) when it
appears between two commands, and again when it changes, also after **Keep**,
even when nothing ran: a process in the sandbox can write it. From your next
prompt on it is read-only for the sandbox, and your changes to it are yours. On
macOS the sandbox rules stop all this, so a file that appears there is taken as
yours, also one you put where a link such as `CLAUDE.md → AGENTS.md` was. Content
changes of sealed files stay yours. The two can still be confused
when you create one of these files in the project, or replace a link to one, at
the moment a command runs: it is put back and offered to you as a diff like the
agent's.

## Limits

- On another machine (an SSH endpoint) the edit tool asks, but commands there are not
  blocked: the read-only protection covers the local sandbox only. The files there are
  recognized by name, and a file that a link names only when the project folder on this
  machine has the same link, as a synced folder does. Global folders and `--skill`
  folders are read from this machine, so their copies over there are ordinary files.
  A path spelled from that machine's home folder (`~/AGENTS.md`,
  `$HOME/app/AGENTS.md`, `~/../you/app/AGENTS.md`, a skills folder under `~`) is
  asked about too: the daemon cannot resolve it there, so the name alone decides,
  and a file of yours over there that only happens to carry one of the names is
  asked about as well. A new file is created over there the same way as here:
  `edit` with an empty `old_string` shows the whole new file, and allowing it
  creates it with its folders on that machine. There the edit is refused when the
  name is a link that leads out of the session's folder, or into yazi's own
  folders on that machine. A file that no link moves is edited wherever it is (a
  worktree, another checkout, your `~/.claude/CLAUDE.md`), also when the way to it
  has a link, like `/tmp` on macOS or a home folder behind one. A path starting
  with `./~/` names a folder called `~` in the session's folder, not your home
  folder. A `..` in a path for that machine is taken out of the text before any
  link is followed.
- ACP agents such as Claude Code or Codex edit files with their own tools and their
  own prompts. Yazi does not see those edits.
- `host_operation` runs the exact command you approved, whatever it changes.
- A program a command leaves running on its own (`setsid`, `nohup … &` inside a script)
  is not tracked. With the sandbox off, what it creates or changes between two
  commands is taken for yours. With the sandbox on Linux a file it creates then is
  still offered to you; a change to a file that was already there can only come
  from you, because that file is read-only for the sandbox.
- A skills folder that contains the project itself (`--skill .`) is not protected, and
  neither is what a link inside a skills folder points to elsewhere.
- A link whose target is refused is refused before anything is read (see "Where the
  real file must be"); the state folder is refused there too.
- With the sandbox off, the agent's read, edit and shell tools are deliberately
  unconfined, so they can reach the state folder like any other host file; only the
  instruction-file prompts hold there.
- A link made on another machine (an SSH endpoint) is seen only when the project
  folder here has the same link: where the folders are not kept in sync, the edit
  tool cannot follow a link over there and asks about the name as before.
- Of the skills folders together, the first 4096 files are compared. A new file beyond
  that is not noticed.
- Comparing takes time before and after every command: about 4 ms in all with 1,000
  skill files and about 18 ms with 4,000, measured on a local disk.
- A file over 1 MB is not read, so a command that leaves one over the limit cannot
  be shown as a diff or undone. You and the agent get a notice saying the file is
  too large to show or undo and was left as the command made it; the file is never
  moved aside, deleted or rewritten for it. Files over 1 MB are otherwise not
  compared, and one command raises at most five prompts; the other files are named
  in a notice.
- The diff you answer shows at most 1,500 rows. A line longer than about 2,000 bytes
  is cut and ends in `…`; each such row carries `cut`, the number of characters that
  are not shown. A binary file is summed up (`binary file, 1234 bytes, sha256 …`)
  instead of shown. In both cases the request has `"truncated": true` and the prompt
  warns that the diff is incomplete: what is written is the whole file the agent
  proposed, not the cut text. Deny and ask the agent to make a smaller change if you
  need to read all of it first.
- On another machine the edit tool still asks, but the write is done there by that
  machine's edit tool: a link made only over there is followed by the edit, so only
  the names above (and links the folder here also has) are recognized there. The
  refusal above holds there for those names.

What proves it: `internal/app/instruction_files_test.go` (edits, answers, commands),
`internal/app/instruction_unlock_test.go` (the rule in the system prompt, and the
sandbox rebuild a session approval triggers before the turn continues),
`internal/app/instruction_attack_test.go` (ways around the protection),
`internal/tool/remote/instruction_helper_test.go` (what an edit does on an SSH
machine),
`internal/app/instruction_own_files_test.go` (links into yazi's own folders, the
config file's folder, hard links, a project opened through a link),
`internal/sandbox/seal_test.go`, and the case `files/sealed` of the
[shared sandbox test suite](sandbox.md#the-shared-sandbox-test-suite), which tries to
get around the protection in a real sandbox.
