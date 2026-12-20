# How yazi finds bash

Two places run your commands under **bash**: the `bash` tool on the machine the
daemon runs on (`internal/tool/bash/bash.go`, `resolveShell`), and a background
command on an SSH endpoint (`internal/process/remote/manager.go`,
`launcherScript`). Neither falls back to `sh`. This page says where the shell is
looked for, what happens when nothing is found, and the safety rule that keeps a
project file from being run as a shell.

Two other paths are deliberately not bash and are unchanged: a sandboxed session
runs its commands as `/bin/sh -c` inside the sandbox
(`internal/tool/sandboxed/tools.go`), and the Python kernel's `process.start` and
the completion gate run `/bin/sh -c` on the host
(`internal/process/process_unix.go`, `internal/completiongate/process_unix.go`),
because neither needs bash syntax.

## What yazi looks for

Two places, in this order:

1. **`/bin/bash`**, if it is a regular executable file. This is the historical
   default and the first choice on a normal Linux or macOS host.
2. **The first `bash` in an absolute entry of `PATH`**, in `PATH` order. This is
   what makes a NixOS host or a container image with no `/bin` at all work: there
   the shell lives in `/nix/store/…/bin` or `/usr/bin`, and `PATH` names it.

The first of those that exists wins. A `bash` that is a directory, or a file with
no execute bit, is skipped rather than used.

**A relative `PATH` entry is skipped**, and this is deliberate. An empty entry —
`PATH=":/usr/bin"` or `PATH="/usr/local/bin:"` — and `.` both mean "look in the
current directory" to a shell. Resolving `bash` through one of them gives a
*relative* name, and a program that then starts it resolves that name against its
own working directory, which for yazi is your project. A project that contains a
file called `bash` — a script, a build artifact, a file from a cloned
repository — would be executed instead of a shell, with the daemon's authority.
Skipping the entry costs nothing on a host whose `PATH` is absolute, which is
every normal one.

## When there is no bash

Yazi refuses, and the refusal says what it looked for and what to do:

```
no bash: yazi looked for /bin/bash and for bash in every absolute PATH entry,
and found neither; install bash or add its directory to PATH
```

Install bash, or put its directory in the `PATH` the daemon sees, and run the
command again. There is no setting to point yazi at another shell, and no `sh`
fallback: the tool is named and documented as bash, commands run under a login
shell (`bash -lc`) and may use bash-only syntax (arrays, `[[ ]]`, `${var,,}`), so
running them under `sh` would produce quietly wrong results instead of a clear
error.

## On an SSH endpoint

A session whose execution endpoint is another machine runs its commands there,
through a small Python launcher (`internal/process/remote/manager.go`,
`launcherScript`). The launcher applies the same rule on the endpoint: `/bin/bash`
first, then the first `bash` in an absolute `PATH` entry, relative entries
skipped.

When the endpoint has no usable bash, the launcher does not crash. It writes a
terminal record with **exit code 127** and an error naming bash, so
`process.status`, `process.wait` and the remote `bash` tool report a failed
command you can read:

```
exit_code: 127
error: no bash on the endpoint: /bin/bash is not a regular executable file and
no absolute PATH entry has one; install bash or add its directory to PATH
```

The same record is written when the resolved file passes every check and the
exec still fails — a script whose shebang names an interpreter that is not
installed, or a binary built for another architecture:

```
exit_code: 127
error: cannot run /usr/local/bin/bash: [Errno 2] No such file or directory
```

Before this, both cases killed the launcher with a traceback and left the record
saying `running` for ever, so the command looked like it was still going and
never reported an exit.

## What proves it

- `internal/tool/bash/bash_test.go`: `TestResolveShellIgnoresRelativePathEntries`
  (a project file named `bash` is never resolved), `TestResolveShellRefusalIsActionable`
  (the message names `/bin/bash`, `PATH` and what to do, and no config knob), and
  `TestDefaultShellRunsOnHostsWithoutBinBash`.
- `internal/process/remote/launcher_test.go`: `TestLauncherBashSearchIgnoresRelativePathEntries`,
  `TestLauncherBashSearchUsesAnAbsolutePathEntry`,
  `TestLauncherBashSearchPrefersThePreferredPath`,
  `TestLauncherBashSearchFindsNothingWithoutBashAnywhere`,
  `TestLauncherRunsTheCommandWithABashOnlyOnPath` (the NixOS and container case,
  end to end), `TestLauncherRecordsAStatusWhenNoBashExists` and
  `TestLauncherRecordsAStatusWhenBashCannotBeExecuted` run the launcher's own
  search and the launcher program itself.
