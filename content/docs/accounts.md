# Accounts: several sign-ins and keys per provider

One provider can hold several accounts: two ChatGPT subscriptions, a ChatGPT
subscription plus an OpenAI API key, two Anthropic keys, a Gemini key next to a
Google Antigravity sign-in. Each account has its own name, its own usage, and
can be chosen per chat, per workspace, or as the provider's default.

## What an account is

An account is one credential in `auth.json`, identified by its key there
(`internal/auth/accounts.go`):

- the plain provider id (`openai-codex`) is the provider's **first account**,
  so an existing `auth.json` needs no migration;
- every further account is `<provider id>#<8 hex>` (`openai-codex#1a2b3c4d`),
  made by `auth.NewAccountKey`;
- the environment and a pinned key show as `<provider>@env` and
  `<provider>@config` (`TestEnvironmentAndPinnedAccountsAreListed`), and a
  home-manager account as `<provider>#cfg-<slug>` (`TestManagedAccountIsReadAtUse`).

Nothing secret is stored outside `auth.json` (or the environment, the pinned
key, and a managed key file). The name, the default and the per-workspace
choice live in `agent.db` (`provider_accounts`, `account_defaults`,
`workspace_accounts`, migration 040, `internal/store/accounts.go`).

Provider ids are grouped into the families a user sees as one provider:
`openai-codex` and `openai` are both **openai**, `google-antigravity` and
`google` are both **google**, and every other id is its own family
(`provider.Family`, `internal/provider/accounts.go`; grouping pinned by
`TestFamilyGroupsTheProvidersTheUserSeesAsOne`).

An `auth.json` written by an older yazi keeps working unchanged: it is read as
the provider's first account, with no re-login and no rewrite
(`TestOldAuthJSONIsTheFirstAccount`).

## Adding, naming and removing

`accounts.add_key` adds an API key (the first stored key of a provider keeps
the plain id), `accounts.replace_key` replaces one key, `accounts.rename`
renames an account, `accounts.remove` removes one and its secret, and
`accounts.set_default` makes one the provider's default
(`internal/app/accounts_methods.go`). Sign-in methods take an optional
`account`: `"new"` for another account, an id for an existing one, absent for
the first account (`auth.oauth.begin`, `auth.device.begin`;
`TestSignInAccountTargets`).

The first sign-in of a provider creates its first (plain) account, and two
sign-ins of the same identity end as one account, not twins
(`TestFirstSignInUsesThePlainAccount`,
`TestConcurrentSignInsOfOneIdentityMakeOneAccount`); a managed id (`@env`,
`@config`, `#cfg-`) is never a sign-in target
(`TestSignInRefusesManagedTargets`). Two concurrent added keys are two
accounts (`TestConcurrentAddKeyCallsMakeTwoAccounts`), and a sign-in failure
marks only its own provider's account (`TestGoogleFailureMarksTheGoogleAccount`).

Names are unique per family, 1-40 runes, no control characters
(`config.ValidAccountName`, `internal/config/accounts.go`). An account with no
stored name shows its sign-in email, else the sign-in's short product name
("ChatGPT", "ChatGPT 2", "Claude", ...); keys are numbered "key 1", "key 2"
(`nameAccounts`; `TestUsageReportsEveryAccountSeparately`,
`TestAccountsListIsMetadataOnly`, `TestSignInAccountsWithNoEmailGetShortNames`). A managed account - the environment, the
pinned key, a home-manager declaration - has no rename or remove action
(`managed` in `accounts.list`; `TestManagedAccountIsReadAtUse`).

The whole set is driven over a real store by
`TestAccountsMethodsManageTheAccountSet`: adding two keys, renaming one,
refusing a duplicate name, making it the default, and removing it so the default
falls back to the remaining account (only that account's secret is deleted).

## Choosing an account

The narrowest choice wins (`effectiveAccount`, `internal/app/accounts.go`):

1. the **chat** choice (`accounts.session.set`, stored in the session's
   preferences as `accounts`: family -> account id);
2. the **workspace** choice (`accounts.workspace.set`, stored locally in
   `agent.db` keyed by project id or workspace root - never in the shared
   yazi-store, because projects have members). Both sides use the same
   canonical scope: a session's folder resolves to the project id of its
   workspace when it belongs to one (`projectScope`,
   `TestWorkspaceAccountChoiceAppliesToATurn`); with no project, the nearest
   ancestor folder (itself included) that has a choice for that family
   applies, read with one query for the whole bounded chain
   (`folderScopeChain`, `TestWorkspaceChoiceAppliesToSubfolders`). Every scope
   is endpoint-qualified (`local:/path`, `tulip:/path`), so the same path on
   another machine never matches, and `accounts.workspace.get` answers what
   applies to the folder it is given;
3. the **default** (`accounts.set_default`, plus home-manager's
   `account_defaults`);
4. with no choice at all, exactly today's precedence: the pinned key, the
   environment, the store's first account.

`TestAccountPrecedence` pins each level in that order. A new chat has no
session yet, so `accounts.list` also takes `cwd` and `endpoint` (used only
without `session_id`) and resolves the chain a session in that folder would
(`TestAccountsListResolvesTheLandingFolder`); the composer passes them, so its
account label names who will pay before the first message. An account is a
candidate only when its provider's catalog has the same model id, so switching
to an account of another provider id in the family ("openai-codex" to "openai")
routes the request to that provider with the same model
(`rotationCatalog` in `accounts_rotation_test.go`).

A subagent copies its parent's chat choice, and `rlm.spawn(account="work")`
overrides it for that child (`TestSubagentInheritsAndOverridesTheChatAccount`;
the Python facade is `runtime/python/src/yazi_kernel/agents.py`).

## When a plan runs out: rotation

If a request fails because **that account's** plan is exhausted - the same
signals the quota fallback uses, evaluated against that account's usage - the
turn retries on the next account of the family (`openWithQuotaFallback`,
`internal/app/quota_fallback.go`):

- order: the chosen account, then the other sign-ins by the time they were
  added, then API keys (`TestRotationTriesEveryAccountOnceInOrderKeysLast`);
- one request per account, and the first account that works ends the rotation
  (`TestRotationStopsAtTheFirstAccountThatWorks`);
- an account known to be out - a window at 100% with a reset time, or a refusal
  carrying one - is skipped without a request until then
  (`TestRotationSkipsAKnownOutAccountWithoutARequest`);
- a window at 100% is not a refusal: an account may still serve from credits or
  a balance. Before the turn gives up, the accounts skipped for that reason
  alone are asked once (`TestSpentWindowsAreAskedOnceBeforeATurnGivesUp`);
- OpenCode Go's free models (their id ends in `-free`) do not use the plan, so a
  spent month neither blocks them nor moves the chat to another account
  (`usage.PlanCovers`,
  `TestAFreeModelRunsOnTheChosenAccountWhenThePlanIsSpent`);
- the quota fallback model runs only after every account is out
  (`TestQuotaFallbackOnlyAfterEveryAccountIsOut`);
- a plain 429, a 401 or a network error never rotates
  (`TestNoRotationForAPlain429Or401`).

The reset a refusal names is kept as data, never parsed out of its message:
the ChatGPT error body's `resets_at`, else the reply's `Retry-After`
(`provider.FailureReset`, `TestUsageLimitCarriesItsResetAsData`,
`TestFailureResetReadsRetryAfter`). It is remembered per account - and per model
when the limit is per model - in the usage record the skip, the notice and
`accounts.list` all read (`TestASpentPlanIsRememberedAcrossMessages`). Two
accounts of one provider keep separate records. A plain 429 is not a spent
plan: it never moves the chat to another account
(`TestAPlain429DoesNotMoveTheChat`).

A reset already in the past (clock skew) counts as unnamed, one absurdly far
away is capped at 30 days, and a usage refresh that shows the limit available
again, a renewed sign-in or a replaced key clears the record - only for the
entries those windows describe, so another model's limit stays out until its
own reset (`TestTheOutRecordIsClearedAndCapped`,
`TestAvailableWindowsClearOnlyTheModelTheyDescribe`). When a refusal names no
reset the account is still skipped, for two minutes
(`accountOutUnknownReset`), but the notice shows no time: asking again on every
message cannot succeed, and two minutes bounds how long a window that reopened
in between stays unnoticed. The record lives in memory, so a restart asks the
spent account once more and learns the same refusal again - the provider owns
the plan's state, and a reset may well have passed while yazi was down.

Rotation writes no preference: the chosen account comes back by itself after
its reset. The switch is announced once per switch in the transcript - "work is
out until 18:00 · using personal", with the weekday when the reset is another
day and without "until" when the reset is unknown
(`TestAccountSwitchNoticeOncePerSwitch`).

Encrypted reasoning belongs to the account that issued it: a turn served by
another account drops the encrypted blob (keeping its summary text in the
transcript) instead of replaying it, and the issuing account is recorded beside
`response_reasoning` (`provider.ReasoningFromAccount`,
`internal/session/turn_persist.go`; `TestStreamDropsAnotherAccountsReasoning`
and `TestStreamReplaysItsOwnAccountsReasoning`).

## Usage per account

The usage view and the footer chip have one card per account, titled with its
name once the family has two or more ("ChatGPT plan · work", chip "ChatGPT work
5h 86%") and with today's wording otherwise (`usage.AccountTitle`,
`usage.AccountWord`, filled by `usageAccounts` in `internal/app/usage_get.go`;
`TestUsageReportsEveryAccountSeparately`). An account with nothing to report yet
is left out, the existing G3 rule (`usageAccountShown`).
The card carries the credential id (`account_ref`), the name and whether it is
the family default, so a client never has to reconstruct them.

Which account served each call is stored beside the usage row, not in it:
`usage_event_accounts` holds one row only for a call that did not run on the
provider's first account, so the report joins it by primary key and a row
written before accounts existed needs no backfill.

Whether a call is a plan call is decided from the account that served it, not
from a global last-seen flag: the Anthropic sign-in flag is kept per account
(`anthropicAuth` in `internal/app/usage_state.go`), so two sessions cannot
relabel each other's rows. `TestUsagePlanIsRecordedAtWriteTime` pins the label of
a key call, a sign-in call, and that history is not relabelled.

## Concurrent renewals

Each account has its own rotating refresh token, so each has its own writer
lock, renewal slot and in-memory pair (`codexStateFor`,
`internal/app/codex_accounts.go`). A renewal of one account that hangs at the
issuer does not hold up another account's renewal
(`TestConcurrentRenewalsOfTwoAccountsDoNotSerialise`). The write stays a
compare-and-swap on the refresh token, so a sign-in and a renewal cannot retire
each other's token.

## In the terminal and in the web page

Both clients show the same account model, read from the same `accounts.list`
answer, and neither names an account that a request would not use.

- **Providers.** `/login` in the terminal lists one row per account, family
  first ("OpenAI · work"), with the kind and the default and managed tags.
  Add account expands in place to Sign in / Add key, and a row opens Rename,
  Sign in again or Replace key, Make default and Remove; a managed account has
  no actions. In the web page the same rows live in Settings → Providers.
  Terminal: `TestLoginAccountRows`, `TestLoginAddAccountExpandsInPlace`,
  `TestLoginExpansionEscKeepsThePanel`, `TestLoginAccountRename`,
  `TestLoginAccountMakeDefault`, `TestLoginAccountReplaceKey`,
  `TestLoginAccountRemoveAsks`, `TestLoginManagedAccountHasNoActions`,
  `TestLoginAddKeyUsesAddKey`. Web: `web/tests/ui_providers_accounts.test.ts`.
- **The account beside a model.** The model chip in the footer and the rows of
  the model picker name an account only when its family has two or more, and
  then the account a request for *that model* would run on: the family's
  effective account when its provider lists the model, else the account the
  daemon's resolution picks for it. Terminal: `TestAccountSelectionCases` (the
  table shared with the web test), `TestModelTrailingNamesAccount`,
  `TestFooterModelLabelNamesAccount`, `TestFooterAccountNameIsModelScoped`.
  Web: `web/tests/accounts_selection.test.ts`.
- **Choosing the account for a chat.** In the web page, the menu on the model
  chip has an **Account** row between Model and Agent; picking a model does not
  ask for one. In the terminal, Enter on a model opens the Account step after
  the model picker, because its picker has no such menu. Both appear only when
  two or more accounts of the family offer the model, list only those accounts,
  mark the default and check the one in use. Terminal: `TestModelAccountStep`,
  `TestRequestAccountStepReadsTheDaemon`,
  `TestRequestAccountStepFallsBackForOneAccount`, `TestAccountStepMatchesMockup`.
  Web: `web/tests/ui_composer_accounts.test.ts`.
- **Project settings.** One account row per family with two or more accounts,
  "default" first; the choice is stored locally by project id and shows again
  when the page is reopened. Terminal: `TestProjectSettingsAccountRows`. Web:
  `web/tests/ui_project_accounts.test.ts`.
- **Usage.** One Limits card per account, titled with its name, the default
  marked; the provider totals name the account too. Terminal:
  `TestUsageShowsEveryAccountOfAFamily`,
  `TestUsageLimitsMatchAccountsMockupAt80`,
  `TestUsageLimitsMatchAccountsMockupAt40`. Web:
  `web/tests/ui_usage_accounts.test.ts`.
- **The rotation notice.** One harness line in the transcript, "work is out
  until 18:00 · using personal", wrapped inside 40 columns: terminal
  `TestAccountRotationNotice`.

## Limits

- An account id is never renamed: making an account the default does not move
  its credential to another key (a renewal in flight would lose its token).
  `accounts.set_default` writes only the `account_defaults` row
  (`handleAccountsSetDefault`).
- Resolution makes no network request; the account list is built from one
  credential read, one small table read and the session's stored choices
  (`accountSnapshot`, and the zero-request assertion in
  `TestSingleAccountMakesTodaysRequests`).
- The plugin surface refuses every `accounts.*` method; they are user-only
  (`TestAccountsMethodsAreUserOnly`), and their params are never written to the
  plugin audit log when they carry a key (`TestAccountKeyWritesNeverReachTheAuditLog`).
- A home-manager `key_file` should be readable only by the user running the
  daemon (mode 0600, as sops-nix and agenix produce). yazi does not refuse a
  group-readable file - a working sops setup may be group-readable - but the key
  is exactly as protected as that file.
- Removing an account's credential is bounded: a hung token renewal holds the
  account's write lock for at most `codexRefreshTimeout` (60 s,
  `TestRemovingAnAccountDuringAHungRenewalIsBounded`).
