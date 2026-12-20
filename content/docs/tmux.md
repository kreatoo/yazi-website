# tmux Setup

Yazi requests disambiguated modified keys at startup. Terminals that support the
Kitty keyboard protocol receive `Shift+Enter` as a distinct key; xterm-compatible
terminals and tmux receive the `modifyOtherKeys` form. Unsupported terminals
ignore both requests, so plain `Enter` and the `Ctrl+J` newline fallback keep
working.

## Recommended tmux configuration

Add to `~/.tmux.conf`:

```tmux
set -g extended-keys on
set -g extended-keys-format csi-u
```

Then restart tmux completely so panes inherit the new mode:

```bash
tmux kill-server
tmux
```

`csi-u` is the most reliable format. It forwards modified Enter as
`\x1b[13;2u` (Shift+Enter) and `\x1b[13;5u` (Ctrl+Enter). Yazi also accepts
tmux's default xterm `modifyOtherKeys` form, such as `\x1b[27;2;13~`, but the
recommended setup keeps one format.

Without extended keys, tmux collapses modified Enter to plain `\r`; in that
terminal `Shift+Enter` cannot be distinguished from `Enter`. Use `Ctrl+J` as the
portable newline key in that case.

## Requirements

- tmux 3.2 or newer (`tmux -V`)
- A terminal that reports extended keys, such as Kitty, Ghostty, WezTerm,
  iTerm2, or Windows Terminal

## Ghostty / editor mappings

A terminal mapping that converts `Shift+Enter` to a raw line feed (`\n`) is
received as `Ctrl+J`. That still inserts a newline because `Ctrl+J` is bound to
the same action, but it is no longer a real `Shift+Enter` event.
