# Dead code: what was deleted, and what is deliberately kept

The Phase 3 sweep (audit item Y-197) ran `deadcode` from
`golang.org/x/tools/cmd/deadcode` over every main package, twice: once plain and
once with `-test`. A symbol reported by both runs is unreachable from every
binary *and* from every test. That intersection is the only thing deleted here;
a symbol reported only by the plain run is used by a test and stays.

```sh
go install golang.org/x/tools/cmd/deadcode@latest   # dev tool, not a go.mod dependency
deadcode ./...        > /tmp/deadcode-main.txt
deadcode -test ./...  > /tmp/deadcode-test.txt
```

Run it in CI as a report, not a gate: it cannot see a `//go:build ignore` script
(`scripts/release/assemble.go` imports `internal/release`) and it reports every
`Method*`-adjacent helper a generated surface reaches only at runtime.

## Deleted

| Package | Removed |
| --- | --- |
| `internal/wakeup` | the whole package: a durable wakeup coordinator no binary constructed. Process completion wakes a session through `processruntime.Config.OnTerminal` (`internal/app/session_runtime.go`), which was already the live path. |
| `internal/sandbox` | `container_backend.go` and `internal/sandbox/containerapi`: the retired container-api backend. `docs/sandbox.md` already says it is not selectable; `DefaultSpecification` moved to `defaults.go`. |
| `internal/sshtunnel` | the port-forward `Tunnel` API (`Start`, `Ensure`, `startForward`, `Close`, `freeLoopback`, `setProcessGroup`/`killProcessGroup`). The live surface is `bootstrap.go` (`DetectPlatform`, `InstallManagedBinary`, `LocalSourceDir`), used by `internal/sandbox/remote_backend.go`. |
| `internal/store` | `Store.AppendEntries`, the unfenced batch append, and the matching `session.Persister` method. `AppendEntriesPreservingCompaction` is the fenced live path; the atomicity and concurrency tests were ported to it rather than deleted. |
| `internal/catalog/loader` | `HTTPDiscovery` and `DiscoverAll`: an authenticated discovery client nothing constructed. `serviceconfig.Options.Cache` and its branch went with it — startup discovery has no cache; the per-provider model cache is `internal/app/catalog_cache.go`. |
| `internal/tui2` | `app/session.go` + `session_test.go` (a second Session model with its own event pump, Y-227), `app/panels/{settings,mcp}.go` (`NewSettings`/`NewMCP`, test-only; the real panels are built in `commands.go`), `widgets/markdown`'s `Render`/`New`/`NewWidget` and the `Widget` type with its methods. Dead helpers: `rowsText`, `itoa` and `treeModeDescription` and `treeRows`/`treeRowsMode` (`app/commands_panels.go`), `parseBool`/`settingLabel`/`settingDescription`/`isSandboxText` (`app/commands_settings.go`), `Commands.messages`, `Commands.cancelDevice`, `Status.rightParts`, `Root.fullscreenView`, `drawLinkedLines`, `modelName`, `dialog.paint`/`paintButtonRow`, `TreePanel.modeName`, `pluginui.drawOpaque`, `pluginui.New` (the panicking constructor; `NewChecked` stays), `buffer.runeAt`, `openLine`, `wrap` (`widgets/text.go`; `wrapLimit` stays), `composer.NewQueue`/`Queue.editByID`. |
| `internal/app` | `navigation.go` (`FilterTree`, whole file with its test), `SessionLabel`, `skillImportAllowed`, `reducingSummaryChunks`, `summarizeWithReductionPlan`, `startActor`, `restartPendingLocked`, `liveOAuthFlows` (the mutating wrapper; `liveOAuthFlowsLocked` stays, `runtime_reload.go` calls it), `removeProvider`, `revokePluginSecretHandle`, `cleanupPluginProviderHostStreams`, `codexTokensFromGrant`, `taskStateFromPatch`, `recordAssistantUsage`, `clearCompactionProgress`. Where a test covered only the wrapper it was ported to the live path (`prepareSummary`+`summarizePrepared`, `publishSessionProjectionEvent`, `recordAssistantUsageAt`, `updateProviders`). |
| `internal/pluginapi`, `internal/plugin/boundary`, `internal/modelscope`, `internal/catalog` | `Names`, `MarshalJSON`, `ValidateSchema`, `MarshalBoundaries`, `resolveModelScopeFromModels`, `must`. |
| `internal/cliinput` | `UsageError`, `ExitCode`, `BindRuntimeFlags`, `MergePrompt`, `NewEventWriter`/`EventWriter`, the unused `Event` DTO (+ `TestMergePrompt`, `TestEventWriter`, `TestExitCodes`; `TestRuntimeFlags` ported onto `ResolveCWD`). `DefaultMaxStdinBytes` stays: `DefaultLimits` reads it. |
| `internal/prompts` | the whole `Registry` type (`NewRegistry`, `Reload`), `LoadTemplate` |
| `internal/mcp/settings` | the whole `Registry` type (`NewRegistry`, `Verify`, `put`, `Status`) and `Verifier` |
| `internal/login` | `subscription.go` + its test, whole files (`SubscriptionSource`, `NewSubscription`, `parseExpiry`) |
| `internal/oauth` | `ListenLocal` |
| `internal/packages` | `Extract`, `rejectSymlinkComponents`. The hostile-archive coverage is ported onto the live path: `extractInto` directly, and `Manager.Install` over https for a traversal, a symlink and a device entry (`TestInstallRefusesAHostileArchive`). |
| `internal/usage` | `Cost.TotalMicros` |
| `internal/context` | `SelectRecent` (+ its test), `Meter.Observed` (assertions ported onto `Tokens()`). `SummarizerFunc.Summarize` stays — see "Func adapters" below. |
| `internal/daemon/replay` | `PersistenceFunc`, `WithPersistence` |
| `internal/image` | `Base64Content`, `TerminalMarker.String` (+ `TestMarker`) |
| `internal/provider/control` | `ReasoningCatalog.Validate`, `AuthError.Error`/`Unwrap`, `IsAuthError`, `Subscription.Token`, `Redact` |
| `internal/plugin` | `hooks.SkippedPlugins` (test ported onto `skippedPlugin`), `install.VerifyRegistry` (assertions ported onto `VerifyRegistryEntry`), `boundary.MarshalBoundaries` |
| `internal/procguard` | `newSignalGuardFor` (test ported onto the exported guard) |
| `internal/auth/openaicodex` | `FromCredential`, `AccountID` |
| `internal/commands` | `New` |
| `internal/kernel` | `retainedExecutions.len` |
| `internal/update` | `Activate` (test ported onto `Rollback`) |
| `internal/modelscope` | `resolveModelScopeFromModels` |
| `internal/pluginapi` | `Names`, `MarshalJSON`, `ValidateSchema` |

## Kept and documented, not wired (Y-167's other half)

`session.connection.abort_queued` stays. It is reachable — the daemon dispatches
it (`internal/app/connection_live.go`), `connection.AbortAndSendQueuedResult`
exposes it in Go, and `docs/abort-and-send-queued.md` specifies the queue policy
it implements — but no *client* calls it: the TUI's Escape uses
`session.cancel` + `session.cancel_work`. Y-167 offered "wire it into Escape or
remove it"; neither was done here, deliberately:

- removing it means deleting a `Method*` constant and regenerating the plugin
  surface, which is a protocol change, not a dead-code sweep;
- wiring it into Escape changes what the key does on a session with a parked
  follow-up lane, which is a product decision, not a cleanup.

It is a documented, reachable API with no in-tree caller. If that is still true
after the next audit, delete it with the surface change.

### The remaining report, and why it is not zero

After the sweep `deadcode ./...` still lists ~215 symbols and `deadcode -test`
~35; only 20 are in both, and every one of those is accounted for:

| Symbol | Why it stays |
| --- | --- |
| `sdk` (`Client.*`, `daemonTransport.*`, `Error.Error`) | the published Go client; `sdk/example_test.go` is its documentation and no in-tree binary links it |
| `internal/procguard` `itoa`, `internal/sandbox` `sanitize` | called from `procname_linux.go` / `runc_backend.go`, both `//go:build linux` |
| `internal/tui2/host` `Attach` | the real attachment constructor, exercised only by the host package's tests |
| `internal/plugin` `bwrapArgs`, `tmpfsShadowedDir` | called from `sandbox_linux.go` (`//go:build linux`); this report ran on darwin |

Everything else in the plain run is a symbol a *test* calls (the test seams above,
`acpclient/acptest`, `tui2/parity`, `host.NewFake`, `term.NewFake`, the
`hostschema`/`pluginapi` descriptor helpers the coverage tests read). The report
is therefore a coverage signal, not a to-do list — which is why it runs in
`scripts/check.sh` as report-only.

## Behaviour notes that came out of the sweep

- **Device-code sign-in has no explicit cancel in the TUI.** `Commands.cancelDevice`
  was unreachable and is gone; starting a second sign-in still cancels the first
  (`commands_login.go` calls `app.MethodDeviceCancel`), and the web UI offers an
  explicit Cancel (`web/src/ui/settings/ProvidersSection.svelte`). The daemon method
  is still dispatched, so nothing is broken — the TUI just has no key for it. Wiring
  one is a product decision, not a cleanup, so it is recorded here rather than done.

## Deliberately kept

- **`sandbox.DockerSocketPaths` / `dockerContextSocket`** (`internal/sandbox/seatbelt_docker.go`).
  The docker socket-path candidate resolver behind the macOS Seatbelt docker
  support. Production authority is a stored `device` grant naming the exact
  socket, so the resolver is never called by a live daemon — only the smoke
  script and the docs describe its order. Kept as the tested documentation of
  that order and for a future approval pre-fill; if it is ever wired into the
  approval flow, the resource shown to the user must echo the exact resolved
  path and never a context-derived guess, because
  `dockerContextSocket` parses a hostile
  `~/.docker/contexts/meta/<sha256>/meta.json`.
- **`sandbox.SeatbeltWithSocketGrants`** (`internal/sandbox/seatbelt_docker.go`).
  Builds a Seatbelt policy with approved socket connects and tool read paths
  added. Activation composes the same fields inline, so only
  `seatbelt_docker_test.go` calls it; it is kept as the tested statement of how
  socket grants extend a policy without touching a running worker.
- **`Root.attachImage`** (`internal/tui2/app/root.go`). The single-image form of
  `attachImages`; the paste paths attach through `attachImages`, and
  `draft_test.go` uses this one to bind a payload to a draft placeholder
  directly.
- **`internal/tui2/term` image protocols.** `term/image.go` and `image_test.go` were deleted by
  the Phase 3 sweep because nothing emitted a picture. They are back with a caller: the TUI
  header draws the brand mark, so `Detect`/`Query`/`EncodeImage`/`KittyTransmit`/`KittyPlace`/
  `KittyDelete`/`TmuxPassthrough` are reached from `app/probe.go` and `app/logo_place.go`, and
  `sixel.go`/`raster.go`/`halfblock.go` from the same two files plus `app/logo.go`. The sixel
  encoder is real now (PNG decode, median-cut palette, transparency, RLE) instead of the old
  generated placeholder. `deadcode` may still report `ParseProtocol`, `Protocol.String` and
  `FromEnv`: the first two are the documented name mapping the env override is tested through,
  and `FromEnv` is the one-call form of `Detect` for embedders.
- **Test seams.** `store.DriverName`, `session.NewTurnForTest`, `catalog.installBundledForTest`,
  `app.HostMethodNames` / `registerHostMethod` / `unregisterHostMethod`,
  `app.contextNoticeSkipCount`, `host.NewFake`, `term.NewFake`, `theme.SetCustomThemesDir`.
  Each exists so a test can drive a real path; `deadcode` reports them because no binary calls
  them.
- **Func adapters.** `context/controller.SummarizerFunc.Summarize`,
  `daemon.HandlerFunc.Handle`, `diagnostics.EventSourceFunc.Events` and
  `acp.RunnerFunc.Run` are the method halves of adapter types that satisfy a live
  interface (`Summarizer`, `Handler`, `EventSource`, `Runner`). Each is reported by
  the plain run only, because the callers are tests that inject a behaviour without
  a struct — five packages for `HandlerFunc` alone. Deleting the method would leave
  `HandlerFunc(f)` unable to satisfy the interface and break the build in those
  packages.
- **Test seams, continued.** `pluginruntime.WithOwner` (the exported form of the
  owner-context stamp; `internal/app/plugin_scope_policy_test.go` and
  `plugin_review_fixes_test.go` use it to prove a host call is answered by its owning
  generation) and `acpbackend.IsContextNotice` (below).
- **Linux-only code.** `internal/plugin`'s `bwrapArgs` and `tmpfsShadowedDir` are LIVE:
  `sandbox_linux.go` calls `bwrapArgs` for every sandboxed plugin process. `deadcode`
  runs on this darwin host, so the `//go:build linux` caller is invisible to it — the
  same reason `procguard.itoa` and `sandbox.sanitize` show up. Not deleted.
- **Config writers.** `config.SaveACP`, `config.SaveIntegrations` / `saveIntegrationsAt`. Their
  readers (`LoadACP`, `LoadIntegrations`) are live, and these are the only writers of those
  blocks; the tests pin the file shape a hand edit must survive.
- **`internal/release`.** `FindTarget`, `Assemble` and friends are called from
  `scripts/release/assemble.go`, which is `//go:build ignore` and therefore invisible to
  `deadcode`.
- **`internal/sandbox`.** `sandboxEnvironment` (`runc_backend.go` calls it) and
  `SeatbeltWithFilesystemGrants` (the darwin Seatbelt tests drive it; `BuildSeatbeltFilesystemGrants`
  is the live entry point and the wrapper is its documented one-value form).
- **`internal/daemon/attachments`.** The manager is an ownership/quota/snapshot registry; the
  per-client queue the audit (Y-156) described is already gone. `ReleaseSnapshot` and `Cleanup`
  have no production caller today — they are the only way to drop a snapshot early or expire one
  on demand, and the quota tests use them. Kept, not wired.
- **`internal/tui2/parity`, `internal/acpclient/acptest`, `sdk`.** Harness and client surfaces
  with no in-tree main-package caller: the first two are test infrastructure, and `sdk` is a
  published API (`sdk/example_test.go` is its documentation).
- **`acpbackend.IsContextNotice`.** The exported predicate over the unexported
  `asContextNotice`. Three packages' tests use it to tell a workspace-instructions
  notice from a message the user wrote (`internal/app/acp_context_test.go`,
  `internal/app/context_notice_race_test.go`, `cmd/yazi-runtime/acp_e2e_test.go`);
  `deadcode` reports it because no binary calls it.
- **`app.WithSkillSession`.** The exported form of `withSkillSession`, which
  `service_handle.go` uses for every `skills.invoke`; `internal/integration/skills_live_test.go`
  drives the live `InvokeSkill` path through it. It exists for an embedder that builds its own
  coordinator, which is why no binary calls the exported name.
- **`internal/app/hostschema.Methods`/`Redact`.** `Methods` is the coverage half of
  `TestHostMethodTableMatchesDescriptors`; `Redact` is the documented floor for host payloads
  (AGENTS.md) and `internal/plugin/audit.Redact` is its live counterpart. Both are kept as the
  contract, not as callers.
