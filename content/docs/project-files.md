# Project files: skills and prompt templates

A project can carry its own skills and prompt templates, and Yazi reads them from
the project tree without any configuration. This page says which directories are
read, in what order, and what the rename from `.prime` to `.yazi` means for a
project that already has files in the old place.

## Where they are read from

For both skills and prompt templates, Yazi walks from the filesystem root down to
the session's working directory and reads one directory per level:

| kind | directory | file it looks for |
|---|---|---|
| skill | `<dir>/.yazi/skills/<name>/` | `SKILL.md` |
| prompt template | `<dir>/.yazi/prompts/` | any `*.md` |

The pre-rename directory names still work:

| kind | pre-rename directory |
|---|---|
| skill | `<dir>/.prime/skills/<name>/` |
| prompt template | `<dir>/.prime/prompts/` |

Both are read at every level. Nothing is written to either one: these are your
files, and Yazi only reads them.

## What wins

Later sources win, and the order is:

1. the global skill or template directory in the state directory,
2. each project level from the filesystem root down to the working directory,
3. an explicit `--skill`/`--prompt` path.

Inside one project level, `.yazi` is read after `.prime`, so a name that exists in
both resolves to the `.yazi` copy. When a project file overrides another, the
daemon reports it as a warning naming both paths, so a shadowed file is visible
rather than silent.

## Why `.yazi` and not a bare `.yazi/` file

`.yazi/uploads` is already used for images the web chat writes next to a session's
sources, so the project directories are the subdirectories `skills` and `prompts`
under `.yazi`, never `.yazi` itself. Nothing in the upload path reads or writes
`skills` or `prompts`, so the two cannot collide.

## The old name will keep working

`.prime/skills` and `.prime/prompts` are read for compatibility with projects set
up before the rename to Yazi. They will keep being read for as long as an existing
project can have files there; there is no removal date yet, and this page will say
so when there is one. Moving a project to `.yazi` is optional, and doing it while
leaving the old files in place is safe: the `.yazi` copy wins.

## What proves it

`TestDiscoverReadsBothProjectSkillDirectories` (`internal/skills/skills_test.go`)
covers both directories and the `.yazi`-wins clash for skills;
`TestTemplatesReadBothProjectDirectories` (`internal/prompts/prompts_test.go`)
covers the same for templates. Both fail if the `.prime` read or the ordering is
removed.
