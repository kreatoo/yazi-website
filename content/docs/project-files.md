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

1. the global skill or template directory in the state directory (`<state>/skills`,
   `<state>/prompts`) - the legacy location, still read,
2. the skills directory of every global context directory: the directory of
   `YAZI_CONFIG` when set (Home Manager sets it to your configuration
   directory), otherwise the XDG user configuration directory (`~/.config/yazi`
   on Linux, `~/Library/Application Support/yazi` on macOS). Skills are read
   from `<context dir>/skills`, in the order the directories are configured, so
   a later directory wins a name clash. A directory reachable twice (listed
   twice, or the state directory equal to a context directory) is read once,
3. each project level from the filesystem root down to the working directory,
4. an explicit `--skill`/`--prompt` path.

Prompt templates do not have the second entry: their only global directory is
the state directory.

Running with `--no-skills` disables skill discovery entirely: every global
source (the state directory and the configured context directories) and every
project level. `--no-prompt-templates` is the same switch for templates.

## Changing them

An agent that wants to change a skill or an instruction file shows you the diff first:
[Changes to AGENTS.md and skills](instruction-files.md).

## Symlinks

Home Manager installs skills as symlinks into the Nix store, and discovery
follows them, with limits so a link cannot make every prompt build walk the
filesystem:

- Global skills roots (the state directory and the configured context
  directories, Home Manager links included) and explicit `--skill` roots may
  themselves be symlinks. A symlinked skill **directory** is followed only
  when it is a direct child of a global skills root - the Home Manager install
  shape `<config>/skills/<name> -> /nix/store/...`. Inside a followed skill,
  and in project and explicit sources, a nested symlinked directory is not
  descended.
- A project skills source (`.yazi/skills` or `.prime/skills` under a project
  ancestor) is skipped with the warning `<path>: skipping symlinked project
  skills path` when any component from the ancestor down to the skills
  directory is a symlink - `.yazi`, `.prime` or `skills` itself - so a
  committed link cannot point discovery outside the project.
- A symlinked `SKILL.md` **file** is read through its link everywhere, in
  global, project, and explicit sources alike.
- A walk stops with a warning after 4 directory levels or 2048 directories in
  one source.
- A symlink cycle is skipped with a warning, a dangling link is reported, and
  any other filesystem error (a self-referential `SKILL.md` link, an unreadable
  directory) is a warning too: one broken link never aborts discovery.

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

`TestDiscoverGlobalDirsInOrder` (`internal/skills/skills_test.go`) covers the
global directory order and the clash between the state directory and a
configured context directory; `TestDiscoverFollowsSymlinkedSkillDirectory` and
`TestDiscoverFollowsSymlinkedSkillMd` cover the Home Manager symlink
installations; `TestDiscoverDoesNotFollowSymlinkedSkillDirsOutsideGlobalRoots`
covers the confinement of that rule to global roots,
`TestDiscoverSkipsSymlinkedProjectSkillsRoot` skips a symlinked project
`skills` root (`.yazi/skills` and `.prime/skills`) with a warning naming the
link while a symlinked global root and its direct symlinked child are
followed, and `TestDiscoverSkipsSymlinkedProjectDotDirectory` covers a
symlinked `.yazi` or `.prime` parent, also skipped with a warning;
`TestDiscoverCapsSkillDepth` and `TestDiscoverCapsDirectoryBudget` the walk
bounds, `TestDiscoverWarnsInsteadOfFailingOnBrokenLinks` and
`TestDiscoverWarnsOnDanglingDirectorySymlink` the warn-not-fail rule, and
`TestDiscoverSkipsSymlinkCycle` proves a symlink cycle ends as a warning
instead of an endless walk.
`TestDiscoverReadsBothProjectSkillDirectories` (`internal/skills/skills_test.go`)
covers both directories and the `.yazi`-wins clash for skills;
`TestTemplatesReadBothProjectDirectories` (`internal/prompts/prompts_test.go`)
covers the same for templates. Both fail if the `.prime` read or the ordering is
removed.
