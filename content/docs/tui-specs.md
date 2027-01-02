# Specs in the terminal

A spec is the agent's written plan: requirements for you to approve, tasks, the evidence it
collects and a history of every change ([spec-driven-development.md](spec-driven-development.md)
explains the rules and the daemon calls). The terminal shows it in a panel, so you review a spec
with single keys and never type a spec id or a revision number. The web UI has the same surface
in its Spec pane; the words and the rules are the same in both.

## When a spec waits for you

While this conversation's own spec needs you (the agent put it in review, or finished and asks
you to accept the work), the line above the prompt shows a chip, and the key that opens the panel.
The conversation's own spec is the one attached to it and the one it wrote - a spec the agent
created in this conversation lights the chip before it is ever attached, by the same rule
`/spec` opens by.

```text
● spec: review needed · Alt+s                       Collapsed mode (Ctrl+O to expand)
>
```

It stands after whatever else that line says ("working 30s · ● spec: review needed · Alt+s"). A
narrow terminal shortens it ("● spec: review", then "● spec") or gives it a row of its own; it is
never cut in the middle of a word. Only the conversation that wrote or attached the spec shows it:
other sessions of the project stay quiet, and `/spec list` or `/projects` shows everything that waits. The chip is
drawn from what the daemon says about the spec, never from text in the conversation, and it goes
away as soon as nothing waits. Option+S is the key on macOS and Alt+S
elsewhere; rebind it as `app.spec.open` in `keybindings.json` ([keybindings.md](keybindings.md)).
The key opens the panel from the conversation only; inside a panel the letters below are the panel's.

`/spec` opens the same panel on this conversation's latest spec, the one the web's header button opens too:
its newest that waits for you, else its newest. A conversation without a spec gets the project's
([the whole rule](spec-driven-development.md#which-spec-opens)); a project without one shows the empty list.
`/spec list` always opens the list, and `/spec show <id>` opens one spec (the first characters of
the id are enough).

## The panel

```text
Spec › Notifications  review
rev 23 · 9/12 requirements · 0/9 tasks · attached, approval required
Requirements │ Tasks │ Evidence │ History                              tab / 1-4

Δ 2 requirements changed since you looked — d to see the diff

▸ R5  Browser output                                                 proposed  Δ
     · Permission states default / granted / denied are each shown
     · Over HTTP: “In-tab only” and the ntfy pointer
  R8  Presence: one notification, not three                          proposed  Δ
  R10 Quiet hours                                                       proposed
  R1  Daemon notification router                                        approved

  a approve · x reject… · A approve all 3 · d diff · o objective · space expand
```

| Key | What it does |
| --- | --- |
| Tab, Shift+Tab, `1`-`4`, ←/→ | Requirements, Tasks, Evidence, History |
| ↑/↓, PgUp/PgDn | Move through the rows |
| Space or Enter | Show more of the row under the cursor (its description) |
| `a` | Approve the requirement under the cursor |
| `x` | Reject it. You are asked for a comment (optional, up to 2000 bytes); the agent is told at once (a notice in its transcript quoting the comment) and its spec context repeats it on its next turn |
| `A` | Approve all N waiting requirements. The panel lists the keys first; Enter confirms, Esc cancels. All or none are approved |
| `S` | Approve the spec (once every requirement is approved), or accept completion (when the agent asks for it) |
| `b` | Send an approved spec back to review |
| `C` | Cancel the spec for good. The panel asks first; Enter cancels it, Esc keeps it. A confirmation is withdrawn if the spec changes under it |
| `r` | On the Tasks tab, release a stuck claim. The panel names the agent that holds it; Enter confirms |
| `d` | Show the changes as a diff, per item, with `-` and `+` lines. On History it compares one revision with the one before it. Esc returns |
| `o` | Show or hide the spec's objective |
| `l` | Back to the list of specs (when the list is known) |
| Esc | One step back: out of a prompt, out of a diff, then to the list if you came from it. On the list, or a spec opened directly, it closes the panel |

A review key does something only when the daemon's answer for this spec offers it: the hint line
lists exactly the keys that would act, and a key the daemon did not offer just says so. After an
approval the cursor moves to the next requirement you can still approve, so a run of `a` keys
reviews a list.

The first line starts with `Spec ›`, so a spec that happens to be called "Notifications" is not taken for
the Notifications screen (the web pane shows the same "SPEC" label). On a narrow terminal `Spec ›` stays and
the title wraps under it; the list keeps its plain "Specs" header.

**What changed since you looked.** The daemon remembers, per spec, the last revision you looked at,
and the web UI and the terminal share it: looking in one clears the marks in the other. When the
panel opens on a spec the agent edited since, it shows `Δ` on the changed items and the banner above;
`d` shows what changed. The panel reports the spec as seen as soon as it shows it, but it keeps its
marks until you close it.

If the daemon's history does not reach back to what you last saw (an old spec, or a pruned log), the
banner says "The daemon could not tell what changed since you looked" instead of a count, and no diff is
offered (`d` says so). Your keys keep working: the daemon refuses the ones that depend on the change and the
panel refetches. The web pane says the same words.

**If the spec changes while you read.** Every key carries the revision you were looking at. When the
agent edits something your click depends on (the requirement you approve, or anything under a
spec-level approval), the daemon refuses the click and nothing is applied. The panel keeps your
place, shows the daemon's own sentence, exactly as it came ("The spec changed while you were reading: R5 was
edited. Nothing was approved."; "Nothing was changed." for a reject, send back, release or cancel), and the click still carries the older revision until you have
looked: a move, a tab switch or `d` counts. New evidence holds the revision too, because accepting completion rests on it: if the agent adds
evidence while you read, `S` is refused with the daemon's sentence ("The agent added evidence while you were reading. Nothing was
approved."; the web shows the same one), and the Evidence tab marks the new item with `Δ`; every other verb is unaffected.
While a spec waits for completion the panel shows "The agent says the work is done. Check the evidence, then
confirm". A confirmation you had open is withdrawn if what it lists changed.

A diff over a very long history says so: "Showing the newest 200 revisions" and "Showing the first 100
evidence records" mean the daemon cut what it sent. A mode you chose with `/spec attach` shows as "attached,
approval required, set by you"; the agent cannot change or detach it.

Everything the agent wrote is shown as plain text: control characters and escape sequences are
removed, nothing is interpreted as markup, and long text wraps instead of being cut off.

## Narrow terminals

Below 64 columns the list shows one block per spec (title, then state, progress and age). A requirement
or task row keeps its columns while the title has room, and otherwise puts key and state on one line and
the title under it. At 40 columns the tab strip becomes `Reqs │ Tasks │ Evidence │ History`, the facts
line and the hints wrap, and every word of a title still reaches the screen.

## The `/spec` shortcuts

The older verbs still work, and no longer need a revision or, usually, an id. They call the same
`spec.review.apply` as the panel, and they only approve what you have looked at: the revision they
send is the one the daemon last recorded as seen for that spec (by the panel or the web UI). If you
have never opened the spec, they refuse with "Open the spec first (Option+s)." and send nothing; if
the agent changed what the verb depends on since you looked, the daemon refuses as it would a stale
click. `attach` and `detach` are the exception: they belong to this session and never wait for a
look. If you do type a revision, it is the one you say you saw and the daemon checks it.

```text
/spec approve requirement R5          # the attached spec, or the only one that needs you
/spec approve requirement 3f9a R5     # an id prefix of at least four characters
/spec approve all                     # every waiting requirement
/spec reject R5 needs an HTTP example # key, then the comment
/spec approve spec
/spec approve completion
/spec review                          # send an approved spec back to review
/spec cancel                          # cancel the spec for good; asks first
/spec release A1                      # release a task claim
/spec attach approval-required        # or advisory
/spec detach
/spec create "Safe export" "Export a project without exposing credentials"
```

The old forms (`/spec approve requirement <id> <revision> <key>`, `/spec release <id> <revision> <key>
<generation>`, `/spec attach <id> <revision> [mode]`) are accepted unchanged. If two specs wait and
none is attached, a shortcut asks which one instead of guessing.

## Limits

- Supersede, and the evidence tags of `spec.user`, have no key in the panel; they remain daemon
  calls for now.
- Attaching a spec to the session is `/spec attach`; the panel shows the attachment but does not
  change it.
- A daemon without the spec calls shows no chip, and `/spec` says the daemon does not know them.

## What proves each claim

`internal/tui2/app/panels/spec_test.go`: the layout and keys (`TestSpecDetailPaintsTheMockup`,
`TestSpecKeysFollowTheViewsActionLists`, `TestSpecApproveAllConfirmsWithTheKeys`,
`TestSpecRejectTakesAComment`, `TestSpecReleaseConfirmsWithTheOwner`, `TestSpecCancelAsksFirst`,
`TestSpecCancelQuestionDoesNotOutliveTheView`), the stale-click rule
(`TestSpecAChangedItemKeepsTheOldRevisionUntilLooked`), marks and seen (`TestSpecSeenAndMarksSurvive`),
the diff (`TestSpecDiffShowsUnifiedChangesPerItem`), text safety (`TestSpecTextIsSanitised`) and
narrow terminals (`TestSpecNarrowTerminalsNeverClip`).
`internal/tui2/app/commands_spec_test.go`: the shortcuts over `spec.review.apply`
(`TestSpecVerbsNeedNoRevisionAndKeepTheirGrammar`, `TestSpecCancelCommandAsks`), a fresh command id per action, the conflict
(`TestSpecPanelConflictKeepsThePlace`), the push and chip (`TestSpecChangedRefreshesTheChipAndThePanel`,
`TestSpecChipAndKeyThroughTheRoot`) and `spec.seen` (`TestSpecSeenIsPostedOncePerRevisionWhileVisible`).
`internal/connection/global_event_test.go` and `internal/tui2/host/spec_changed_ingest_test.go`: the
`spec.changed` broadcast reaches the terminal.
