# Web search

The agent in a yazi session can search the web. From inside the kernel it calls

```python
hits = await websearch("sqlite fts5 bm25 ranking", limit=5)
for hit in hits:
    print(hit.title, hit.url)
```

`websearch` is `WebsearchFacade` in
`runtime/python/src/yazi_kernel/websearch.py`. The call crosses to the daemon as a
`websearch.search` host request, which `handleWebsearch` in
`internal/app/websearch_host.go` serves; the same handler carries
`websearch.contents`, `websearch.find_similar` and `websearch.answer`. The agent
learns the surface exists from the `websearchPromptSection` string in that file,
which `systemPrompt` in `internal/app/service_new.go` appends to the system
prompt; without it the agent reaches for `curl` and a scraper instead.

## What the agent gets back

Each hit is a `SearchResult` with `id`, `title`, `url`, `snippet`, `published`,
`author` and `score`, plus `text`, `highlights` and `summary` when the backend
can supply them. The response is a `SearchResponse` that adds `backend`,
`provider`, `cost_usd` and `request_id`, so a relay that chose the upstream for
you still names it. Both classes are in `websearch.py` (`SearchResult.from_host`,
`SearchResponse.from_host`); the Go shapes they decode are `search.Result` and
`search.Response` in `internal/search/search.go`.

A field a backend cannot fill stays empty rather than being guessed, and a
response is iterable and indexable over its results, so `hits[0].url` and
`len(hits)` work (`__iter__`, `__getitem__` and `__len__` in `websearch.py`).

## The four backends

| backend | what it needs | where the value goes |
|---|---|---|
| exa | an Exa API key | `/login`'s Integrations tab, row `Exa (web search) · api key` |
| serper | a Serper API key | the same tab, `Serper (web search) · api key` |
| treg | a treg token | the same tab, `treg (tool relay) · api key` |
| searxng | the base URL of a SearXNG instance | `integrations.searxng_url` in the config file, or `YAZI_SEARXNG_URL` |

The three key rows are built by `Commands.login` in
`internal/tui2/app/commands_login.go`; the keys themselves are read back by
`websearchBackend` in `internal/app/websearch_host.go`, which looks up the
credential under the same name the row uses.

These keys are for tools, not models. `auth.metadata` marks their rows
`integration`, and the web chat's model menu leaves them out, so a stored Exa,
Serper or treg key does not show up there as a provider with "models
unavailable" (`parseConfigured` in `web/src/lib/modelmenu.ts`).

The backends differ in more than credentials:

- **exa** calls Exa's API directly with your key. It can fetch page contents,
  find pages similar to one you already have, and answer a question with
  citations (`Exa.FindSimilar` and `Exa.Answer` in `internal/search/exa.go`, and
  `Exa.Contents` for page contents); find-similar and answer are exa-only.
- **serper** calls Serper's Google endpoint (`internal/search/serper.go`).
- **treg** posts the query to a relay that picks the upstream and bills per
  call; the relay's answer names the provider (`internal/search/treg.go`,
  `authorizeTreg` in `internal/app/integrations.go`).
- **searxng** queries a SearXNG instance over its JSON API and needs no
  credential at all (`internal/search/searxng.go`). An instance's `answers` and
  `infoboxes` - the computed answer or the card about the subject - come back as
  the first results, titled `answer` and with the card's own title, and the
  caller's `limit` counts the ranked hits rather than them (`Searxng.Search`).

## Which backend answers

`configuredSearchBackend` in `internal/app/websearch_host.go` decides, in this
order:

1. An explicit `default_search` in the `integrations` block, if it is set.
2. `treg`, then `serper`, then `exa`, then `searxng` - the first one whose
   credential or URL actually resolves.
3. Otherwise `exa`, which is `IntegrationsConfig.SearchBackend`
   (`internal/config/config.go`).

searxng comes last on purpose: it is keyless, so preferring it over a backend
you configured with a key would quietly route a paid backend to somebody's
instance. To make it the default, set `default_search` (see below); to use it
for one call, pass it explicitly:

```python
hits = await websearch("searxng json api", backend="searxng")
```

A host with nothing configured fails a **search** with `search provider is not
configured` (`search.ErrUnconfigured`, `internal/search/search.go`); the prompt
section tells the agent to point you at `/login`. Reading a page is the
exception, because it needs no credential at all - see "Reading a page" below.
A name that is not a backend at all fails with
`unknown search backend <name>; run /login to configure one`.

## What each backend can honour

Passing an option a backend cannot express is not free: the results come back
looking general, and nothing in them says the restriction was ignored.

| option | exa | serper | treg | searxng |
|---|---|---|---|---|
| `limit` | sent | sent | sent | applied to the hits yazi returns |
| `category` | sent | dropped | sent | sent as `categories` |
| `include_domains`, `exclude_domains` | sent | dropped | sent | refused |
| `start_published`, `end_published` | sent | dropped | sent | refused |
| `type` | sent | dropped | dropped | refused |
| `include_text`, `include_highlights`, `include_summary` | sent | dropped | whatever the upstream returns | refused |

serper forwards the query and a result count only (`Serper.Search`), so the
filters above do nothing there. searxng refuses them by name instead of dropping
them - `searxngUnsupported` in `internal/search/searxng.go` answers, for example:

```
searxng search: IncludeDomains is not supported by a SearXNG instance; it searches with whatever its own settings enable
```

`TestSearxngSearchRejectsUnsupportedOptions` covers every option it refuses.
`websearch.contents` is the exception: every backend can read a page. Exa fetches
through its own API, and a backend that has no contents API falls through to
yazi's own fetch, which needs no credential (`websearchContents` in
`internal/app/websearch_host.go`). Document ids are still exa-only, and a
request that carries only ids on another backend says so by name.

## Pointing yazi at a SearXNG instance

SearXNG is the only backend that needs no key. Give yazi the base URL of an
instance whose search API is reachable, and it calls `<url>/search` with
`format=json` (`Searxng.Search` in `internal/search/searxng.go`). There are two
routes to that URL.

The first is the config file, in the `integrations` block:

```json
{
  "integrations": {
    "searxng_url": "https://searx.example.org",
    "default_search": "searxng"
  }
}
```

The file is the one yazi already uses for everything else, not a separate
`integrations.json`: `configPath` in `internal/config/config.go` resolves it to
`$YAZI_CONFIG` if that is set, else `$XDG_CONFIG_HOME/yazi/config.json`, else
`~/.config/yazi/config.json`. `loadIntegrationsAt`
(`internal/config/integrations_load.go`) reads the `integrations` object out of
it, and `saveIntegrationsAt` (`internal/config/integrations_save.go`) replaces
only that object, so the rest of the file survives a save.

The second is the environment variable:

```sh
export YAZI_SEARXNG_URL=https://searx.example.org
```

`searxngEndpoint` (`internal/app/websearch_host.go`) asks
`config.LoadIntegrations`, which reads the config file and then falls back to
`YAZI_SEARXNG_URL` only when the file has no `searxng_url` (`LoadIntegrations` in
`internal/config/integrations_load.go`), so a URL in the file wins over the
variable. The file is re-read per search, which means editing `searxng_url`
applies without restarting the daemon (`TestConfigFileBeatsTheEnvironment` and
`TestRemovingTheURLTakesEffect` in
`internal/app/websearch_searxng_test.go`).

`default_search: "searxng"` in the same block is what makes it the backend the
agent gets when it names none. Without it you can still pass
`backend="searxng"` per call.

There is no TUI editor for any of this yet. The Integrations tab of `/login`
stores an API key for Exa, Serper and treg and has no SearXNG row, and nothing in
the UI writes the `integrations` block - `SaveIntegrations` in
`internal/config/integrations_save.go` has no production caller. Editing the
config file is the way to set `searxng_url`, `default_search`, and the treg
limits below.

A host pointed at searxng with no URL gets an error that names the setting rather
than `/login`, because there is no key to add:

```
no searxng_url configured; set integrations.searxng_url in config.json or export YAZI_SEARXNG_URL
```

That string is `websearchBackend`'s, pinned by `TestSearxngBackendNamesTheURLSetting`
in `internal/app/websearch_searxng_test.go`. The config route, the environment
route and the whole path from `websearch.search` to a live instance are pinned by
`TestSearxngBackendResolvesFromTheConfigFile`, `TestSearxngEndpointFromEnvironment`
and `TestWebsearchSearxngReturnsHits` in the same file.

A config file that will not parse is a different error, and deliberately not
treated as "not configured": `reading the search configuration failed: ...`
carries the JSON error, because a typo is something the user can fix while a
missing URL they already added is not (`TestBrokenConfigIsReportedNotIgnored`).

What yazi sends is only what a SearXNG instance understands: the query, the
format, an explicit page number, and `categories` when the call named a category
(`Searxng.Search`). A base path is kept, so `https://host/searx` is queried as
`https://host/searx/search`, and the request carries a `yazi/<version>` user
agent rather than Go's default, because instances routinely refuse the bare Go
one. Two things are not reachable from configuration: the search language,
because the host builds the backend with no `Language` set, and a standing
category, because `Categories` is left empty too. The instance's own defaults
apply; `category` on the call is the only way to steer it. `limit` cannot be
asked for over the API, so yazi keeps the first `limit` hits of the page the
instance returned.

A URL that carries a basic-auth password stays private in every message about
it. `redactURL` (`internal/search/searxng.go`) keeps the user name and replaces
the password with `redacted`, `redactAuthority` does the same by hand when the
address will not parse at all, and `urlCause` drops the `*url.Error` wrapper
that would quote the whole URL. So an unparseable instance URL is reported as
`searxng search: <redacted address> is not a usable instance URL: <cause>`
rather than with the password in it
(`TestSearxngSearchDoesNotLeakCredentialsFromAParseError`, and
`TestSearxngSearchDoesNotLeakURLCredentials` for a refused request).

## Reading a page

Search finds links; reading them is the other half. `websearch.contents(urls)`
returns the page behind up to 100 addresses in one call, in the order you asked,
as Markdown with a `title` when the page has one
(`Fetcher.Contents` in `internal/search/fetch.go`). A repeated address is fetched
once (`compactURLs`), so the answer has one result per distinct address.

You get this even with no search backend configured at all: reading a URL needs
no credential, and `contents` falls through to the fetcher when the backend has
no contents API (`websearchContents` in `internal/app/websearch_host.go`). A call
that asks for document `ids` instead of URLs needs exa, because ids name exa's
index; ids and urls in the same request are refused rather than half-answered
when the request lands on the fetch path
(`TestWebsearchContentsRefusesIdsOnTheFetchPath`), while an exa request sends
both, since they name the same documents.

The response names `fetch` as its `backend`, so a caller can tell a page yazi read
itself from one a search API returned. That name is a label, not a backend you
can pass as `backend=`; `include_highlights` and `include_summary` are exa
features, and on the fetch path the page text is what you get.

What the fetcher is allowed to do is the point of it:

- **Public addresses only.** A URL naming `localhost`, `10.0.0.0/8`,
  `169.254.169.254`, a unique-local IPv6 address or any other non-public range is
  refused before a socket opens, and a hostname is checked **after** resolution,
  when the address that was checked is the address that is dialled. That second
  part is what stops DNS rebinding (`sandbox.PublicNetworkAddress`, called from
  the dialer `guardedTransport` installs). Redirects are re-checked one by one
  against the same rules, and the client refuses to use an HTTP proxy from the
  environment, because a proxy would connect on our behalf.
- **No credentials.** A URL carrying `user:pass@` is refused rather than sent,
  and the password is never echoed back: every message and every failed
  result's `url` field goes through `redactURL`, which keeps the user name and
  replaces the password with `redacted` (`TestFetcherDoesNotLeakURLCredentials`
  and `TestFetcherFailedResultRedactsTheAddress` in
  `internal/search/fetch_test.go`).
- **Bounded cost.** Two mebibytes of HTML per document, up to 512 KiB of text
  read from it, 40 000 characters per page window, a 512 byte title, a 20
  second deadline per request, at most five redirects, and four pages in flight
  (`fetchMaxBytes`, `fetchTextCap`, `fetchChunkChars`,
  `fetchTitleLimit`, `fetchTimeout`, `fetchRedirects`, `fetchWorkers` in the same
  file). One `contents` call has a 25 second budget of its own
  (`fetchCallBudget`) so that it answers before the host request times out:
  pages it never reached come back with "not fetched: the call ran out of time"
  instead of the whole call failing.
- **Markdown, not a word pile.** `#` headings, `- ` list items, fenced code,
  `a | b |` table rows and `[label](url)` links (`renderMarkdown`, `renderNode`
  in the same file). Scripts, styles, `noscript`, `svg`, `iframe`, `nav`,
  `footer`, `aside`, buttons, form controls and anything marked
  `role=navigation|banner|contentinfo|complementary|search|dialog` or
  `aria-hidden=true` is dropped first (`droppedTags`, `droppedRoles`,
  `hiddenElement`). When a page has exactly one `<main>`, or failing that exactly
  one `<article>`, and that subtree holds more than half the words, the answer is
  that subtree (`singleContentRoot`), which is the difference between an article
  and a page's furniture. Declared charsets are honoured: for HTML the header
  first, then the document's own meta tag, then UTF-8 (`charset.NewReader`), and
  for plain text from the header (`decodeBody`). It is still not a reader view on
  every site: a page whose chrome is real markup inside one main element (a wiki's
  language list, a forum's sidebar) keeps that chrome.
- **One fetch, many windows.** The sixteen most recently read pages are kept in
  memory (`fetchCache`, `pageCache` in `internal/search/fetch.go`). The first read
  of a URL is always fresh; every continuation window comes from that stored copy,
  so reading a long page in five windows costs the site one request and cannot mix
  two versions of the page inside one answer.
- **A second try as somebody else.** A site that refuses with 401, 403, 429, 202
  (AWS WAF's challenge) or 405 answers the retry carrying Slackbot's and the
  Facebook link-preview user agents, because paywalls and WAFs whitelist them to
  render their preview cards; a page that is scripts-plus-almost-no-words is
  treated the same way, and the longest answer wins (`fetchAgents`,
  `Fetcher.fetchOne`). This is a workaround, not a right: if a site still says no,
  that is the answer.
- **Every page accounted for.** A page that fails comes back as a result with the
  reason in `snippet` and no text, instead of vanishing from the list
  (`failedResult`), and a page that answered 200 with nothing readable says so
  (`the page had no readable text`) rather than passing for a page that was read.

What it cannot read: PDFs, images, anything that only exists after JavaScript
runs, and a page whose elements nest more than 512 deep - the HTML parser drops
such a document whole, so the result says so rather than returning nothing. A
page behind a CAPTCHA comes back as the CAPTCHA page's text, which is honest but
useless; yazi does not pretend to have read the article.

One consequence is worth stating plainly, because it is a security property and
not only a convenience: `contents` makes **the daemon** fetch a URL **the agent**
named, and no prompt stands in front of it. The guard keeps the target public,
so this cannot reach your LAN, your metadata service or your loopback ports, but
the request does leave your machine carrying whatever the URL itself contains.
Treat an address you hand the agent the way you would treat a query: nothing
private in it.

Long pages come in windows, and each window says where the next one starts:

```python
hits = await websearch("sqlite fts5 bm25", limit=3)
page = await websearch.contents([hits[0].url])
print(page[0].title, len(page[0].text))
while "characters remain" in page[0].text:
    offset = int(page[0].text.rsplit("offset=", 1)[1].rstrip("]"))
    page = await websearch.contents([hits[0].url], offset=offset)
    print(page[0].text)
```

`offset` is a keyword-only argument of `contents` (`offset: int | None = None`
in `websearch.py`): a non-negative integer, counted in characters rather
than bytes, that is sent to the daemon whenever you give it - `0` included - and
refused with a `ValueError` when it is negative or not an integer. It applies to
the fetch path; exa returns whole documents and refuses an offset, which the
error says. There is no extra response field for paging: the continuation note is
the tail of the window's `text`, and an offset past the end of the page comes back
as a result whose `snippet` names the page's real length.
`test_contents_forwards_offset_for_the_next_window`,
`test_contents_rejects_bad_offset` and
`test_contents_keeps_window_note_and_past_end_reason` in
`runtime/python/tests/test_websearch.py` pin those three behaviours.

## Why your own instance, and not a public one

A SearXNG instance serves JSON only when its `settings.yml` lists `json` in
`search.formats`; the shipped default is `formats: [html]`
(<https://docs.searxng.org/admin/settings/settings_search.html>). Most public
instances leave it that way, and the ones that turn it on carry the traffic that
follows: a script gets rate-limited, and an operator tired of scrapers puts a
challenge in front of the whole site.

So the honest recommendation is an instance you run yourself, or one whose
operator you know and who has agreed to serve you. yazi deliberately ships no
default instance (`Searxng.Endpoint` in `internal/search/searxng.go` says why):
pointing every unconfigured host at one instance would funnel other people's
queries through an operator who never agreed to it.

When the instance answers with something that is not JSON, yazi says so instead
of returning an empty result list (`searxngNotJSON`, same file):

```
searxng search: https://searx.example.org answered HTTP 200 with an HTML page;
enable `formats: [json]` in that instance's settings.yml, or point Endpoint at an instance that serves JSON
```

A rate limit is named
separately - `HTTP 429` - so you are not sent to edit `settings.yml` for a
problem that only waiting fixes, and an instance that reports an engine failure
in its JSON says that instead of returning an empty list of hits. `TestSearxngSearchRefusesHTMLBody`,
`TestSearxngSearchReportsRateLimiting` and `TestSearxngSearchSurfacesAnInstanceError`
(`internal/search/searxng_test.go`) pin those answers.

## Anubis challenges

Many SearXNG deployments sit behind Anubis, which answers a script with a
proof-of-work page: hash a challenge with an incrementing nonce until the digest
has a few leading zero hex digits, then redeem the winning nonce.

yazi solves that in Go. `internal/anubis/anubis.go` wraps the HTTP transport:
`Transport.RoundTrip` notices the challenge page, `solve` searches for a nonce
across goroutines (`search`), redeems it at Anubis's pass-challenge endpoint, and
replays the request you actually made. The transport owns its cookie jar, so the
verification cookie and the authorisation cookie share one jar; the
package-level `sharedSearxngClient` in `internal/search/searxng.go` is the one
client, and so the one jar, for the whole process, which is what keeps a solved
challenge solved for later searches instead of paying for a fresh solve on every
call (`TestSearxngClientKeepsTheSolvedChallenge` in
`internal/app/websearch_searxng_test.go`). The searxng backend builds such a
client itself when no client is passed (`Searxng.Search`).
`TestSearxngSearchSolvesAnubisChallenge` (`internal/search/searxng_test.go`) and
`TestSolvesProofOfWorkAndReplaysRequest` (`internal/anubis/anubis_test.go`)
cover the solve.

What it will not do:

- **WebAssembly challenge algorithms are refused by name.** Only the `fast` and
  `slow` proof-of-work methods are solved. `sha256`, `argon2id`, `hashx` and any
  other wasm method are refused rather than attempted, and the error names the
  algorithm it refused (`solve`, `ErrUnsupportedChallenge`).
- **An oversized challenge is refused.** A challenge whose `id` or `randomData`
  is longer than 4096 bytes is unsupported rather than hashed
  (`maxChallengeField` in `internal/anubis/anubis.go`): the difficulty cap bounds
  how many hashes are tried, not what each one costs, and a megabyte of data at
  difficulty 6 is hours of CPU instead of seconds. An honest challenge carries a
  short id and a few dozen bytes of data.
  `TestOversizedChallengeFieldIsRefused` (`internal/anubis/anubis_test.go`)
  covers it.
- **A difficulty above six is refused**, and anything longer than a sha256 digest
  is refused regardless of the cap. `defaultMaxDifficulty` in
  `internal/anubis/anubis.go` is six, overridable through `Options.MaxDifficulty`,
  because a hostile server could otherwise pin a CPU for minutes. Each extra hex
  digit is sixteen times the hashing, so the cap is what stands between a
  challenge page and minutes of work. For scale, measured on a 12-core laptop
  with the default worker count: difficulty 5 averaged about 0.12 s, difficulty
  6 about 0.32 s, and difficulty 7 took over a minute.
- **CAPTCHAs that are not Anubis are out of scope.** A reCAPTCHA or hCaptcha wall
  is not an Anubis challenge; you get the page the site served.

One tradeoff is worth stating plainly. Operators deploy Anubis to keep automated
clients out, and a solver does not change that intent: expect some instances to
refuse you anyway, on the challenge or afterwards. yazi solving the proof of work
is not permission to use an instance. If one asks you to stop, use your own, or
ask the operator.

## What a search costs

- **searxng** costs no key and no per-call fee from yazi; the instance pays, in
  upstream engine rate limits and in the operator's patience.
- **exa** and **serper** are billed by those services against your own key. yazi
  reports what the provider says a call cost in `cost_usd` where it says
  anything.
- **treg** bills per call through the relay. Its policy lives in the
  `integrations.treg` block (`TregIntegrationConfig` in
  `internal/config/config.go`) and is enforced by `authorizeTreg` in
  `internal/app/integrations.go` before the call is dispatched:

| key | effect |
|---|---|
| `enabled` | `false` refuses every treg call (`treg is disabled; enable it in the Integrations tab of /login`) |
| `components` | allow list of capabilities (`search`, `scrape`, ...); empty means all |
| `deny` | glob patterns applied after `components`; deny wins |
| `session_cap_usd` | spend ceiling for the whole agent tree, charged to the root session |
| `confirm_over_usd` | ask before a call that costs more than this |

The cap is shared across an agent tree: a subagent's relay spend is charged to
the root session, because a per-child budget is invisible in aggregate
(`tregSpend` and `rootSession` in `internal/app/integrations.go`,
`TestTregSessionCapIsSharedAcrossTree`). Reaching it answers
`treg session cap reached: $<spent> spent of $<cap>`.

`confirm_over_usd` goes through the permission prompt as the `spend.treg`
permission with the resource `treg:<tool>`, so "Always allow" covers later calls
of the same tool and "once" is spent after a single call
(`confirmTregCharge`, `spendTregConfirmation`). treg reports the real cost in its
response, so the price before a call is usually unknown; with a threshold set,
an unknown price counts as over it and the prompt appears - that is the spend you
asked to be asked about. Both numbers are config-file only; no TUI field writes
them.

## Results are untrusted

Search results are external text. Whoever wrote the page chose it, and yazi
passes it through as received. The agent's own instructions say what to do with
that: cite the URLs, and never put credentials or private source in a query. The
second half matters because a query leaves your machine for a third party - treat
it as something published, not something typed into a prompt.

## Checking it works

Ask the agent to search:

> Search the web for the SQLite FTS5 bm25 documentation and cite the URLs.

Every response names the backend that answered in its `backend` field, so a
search that comes back with hits at all is the proof that a backend is wired up.
Ask the agent which backend answered if you want to check it picked the one you
configured.

If you configured searxng, you can test the instance without yazi:

```sh
curl -sS 'https://searx.example.org/search?q=test&format=json' | head -c 300
```

A JSON object with a `results` array means the instance serves the API and
yazi's requests will be answered. An HTML page, a `403`, or a challenge page
means the instance is not serving JSON to you: `formats: [json]` is off, a rate
limit is in the way, or a challenge stopped the request - the two sections above
say which part yazi can and cannot get past.
