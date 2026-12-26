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
`provider`, `engines`, `fallback_reason`, `cost_usd` and `request_id`, so a
relay that chose the upstream for you still names it, and a built-in answer says
which engines answered and why they did. Both classes are in `websearch.py` (`SearchResult.from_host`,
`SearchResponse.from_host`); the Go shapes they decode are `search.Result` and
`search.Response` in `internal/search/search.go`.

A field a backend cannot fill stays empty rather than being guessed, and a
response is iterable and indexable over its results, so `hits[0].url` and
`len(hits)` work (`__iter__`, `__getitem__` and `__len__` in `websearch.py`).

## The backends

| backend | what it needs | where the value goes |
|---|---|---|
| builtin | nothing | - |
| exa | an Exa API key | `/login`'s Integrations tab, row `Exa (web search) · api key` |
| serper | a Serper API key | the same tab, `Serper (web search) · api key` |
| treg | a treg token | the same tab, `treg (tool relay) · api key` |
| searxng | the base URL of a SearXNG instance | `integrations.searxng_url` in the config file, or `YAZI_SEARXNG_URL` |
| github, stackoverflow, npm, pypi, go, wikipedia | nothing (official keyless APIs) | - |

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

## Built-in engines (no key)

A fresh yazi can search the web with nothing set up. The `builtin` backend asks
a pool of keyless engines - today Bing, Brave, Marginalia, Mwmbl and Wiby - and
merges what they return. It reads public result pages and one small JSON API;
it runs no JavaScript, solves no captcha, uses no proxy and rotates no
identity. The engines' request shapes, headers, selectors, block markers and
weights live in `internal/search/engines.json`, so a page that moves is a data
edit rather than a Go change; `loadEngineData` is the one function that reads
those bytes, which is what a later signed update replaces.

```python
hits = await websearch("sqlite fts5 bm25 ranking")            # builtin when no key is set
hits = await websearch("sqlite fts5 bm25 ranking", backend="builtin")  # or ask for it
print(hits.backend, hits.engines, hits.fallback_reason)
```

The pool is the point: one engine refuses a busy address after a few queries,
and several take the load in turn.

- **Two engines per query, chosen by tier and recent use.** An engine resting
  after a refusal is skipped, Bing and Brave come before the small indexes (the
  others fill in when one of those is resting, or join as the hedge below), and
  the least used comes first inside a tier, so no engine carries every query.
- **A third as a hedge.** If the first two are slow (700 ms), refuse, or find
  nothing, one more engine joins - and three is the most a query ever reaches.
- **One second of grace.** Once an engine has answered with results, the
  others get one more second; a later answer is dropped from the reply, though
  its refusal is still recorded so its rest state stays right.
- **An answer that is not about the query is a refusal.** A page engine can
  serve a trending module or a captcha's popular links instead of results; an
  answer that shares no word at all with the query is refused rather than
  merged as if it had found something. It does not rest the engine the way a
  429 does: the same query was measured twice and came back the same junk,
  while the next query from that engine answered normally. Measured on recorded
  answers: ten of forty Bing answers shared no word with the query, and none of
  the ten held an acceptable page, so refusing them costs nothing. An empty
  answer is left alone - an engine with nothing to say is not lying.
- **A relevance floor.** Before the answer is cut, a result is dropped unless
  it shares a whole query word that is not ordinary filler (a fixed list of
  common English and technical words: release, notes, latest, example, error,
  file, get, docs ...), lightly stemmed and with compounds (`node.js` also
  `nodejs`). One distinctive word is enough; a word no candidate contains
  raises the bar to two; a language or platform name alone (`go`, `python`) is
  not enough when the query has other distinctive words the result lacks. A
  query that is not English - any non-ASCII letter, or a Turkish or German
  function word - gets a weaker rule: one match is enough, and if nothing
  matches the engines' order is kept rather than emptied. If nothing survives,
  the call fails with `no good results`, naming the engines that answered and
  suggesting a narrower query or a named source - never an empty success.
- **Reciprocal rank fusion.** Each hit scores the sum of `weight / (10 + rank)`
  over the engines that returned it, so a page several engines agree on leads
  and each engine's own order is kept instead of being compared across engines
  with different list lengths. (The constant is 10, not the literature's 60,
  because 60 is tuned for fusing thousands of runs: over two or three web
  engines it flattens the ranks until one long list outranks every other
  engine's best hits.) Duplicates are fused by address (host lowercased
  without a leading `www`, scheme normalized to https, fragment and tracking
  parameters dropped), and only http(s) addresses survive.

A long question is asked as its terms: more than six words phrased as a
question lose their scaffolding (`how do I configure nginx proxy_pass to a unix
socket` is asked as `configure nginx proxy_pass unix socket`), while a query
with a quoted or backticked string is sent exactly as written, because the
caller is asking for that literal (`rewriteQuery` in `internal/search/rank.go`).

The fused list is then re-ordered by the query itself before it is cut
(`rankResults`): BM25 over each hit's title, address and snippet, with a
quoted error string weighing in when the page repeats it, and the fusion order
kept as a prior. It is local and costs a few milliseconds. On the recorded
answers it was neutral (hit@5 40% with it, 40% without, on the tuning split);
it stays because it is the part that will matter when several engines disagree,
and it never made the order worse.

An engine's `rank_weight` says how much its vote is worth. Bing is the full
weight (1); Brave is 0.85, because its addresses are rebuilt from the text the
page displays rather than taken from the link; Marginalia (a small independent
index) is 0.75, Mwmbl 0.6 and Wiby 0.4. A low weight does not hide an engine -
it still contributes every result - it only decides how high an unconfirmed hit
from it can rise against another engine's.

Bing is asked with `ensearch=1`, which asks for English results. From a
non-English market its page otherwise serves trending modules instead of
results - `capital of france` returned a Turkish finance magazine and
`typescript generics constraints` a Lidl store finder - and with the parameter
both returned the right pages. Market and language parameters (`mkt`, `cc`),
cookies, a referer and a different TLS client changed nothing; `ensearch=1` did.
It does not harm queries in other languages: six Turkish and German queries
were asked with and without it, five pairs came back byte for byte the same and
the sixth (German, Eiffel Tower) was junk or empty either way, so it is sent for
every query rather than guessed from the query's language.

Addresses are normalized, never guessed: Bing's result links are
`bing.com/ck/a` redirects that carry the target base64url-encoded in `u=`, and
that value is decoded; Brave links through an opaque `/go/` redirect, so its
address is rebuilt from the text the page shows. A rebuilt Brave address is
only as exact as the display: when a shown path segment contains a space (Brave
prettifies some slugs) or an ellipsis (it cut a long path), the address stops at
the last certain segment - the host and the segments before it - and the
result's snippet starts with `[address shortened]`, so a guessed link is never
passed off as the page (`TestBraveParsesRecordedResults` covers the recorded
page, where `coddy.tech` is such a case). Marginalia, Mwmbl and Wiby give
direct addresses.

The response names what answered: `backend` is `builtin`, `engines` lists the
engines that returned a page (`bing`, `brave`, `marginalia`, `mwmbl`, `wiby`),
and `fallback_reason` is short text saying why they answered after a configured
provider could not - never a URL, a key or a header. `SearchResponse` in
`runtime/python/src/yazi_kernel/websearch.py` decodes both fields.

Two switches (both default on) control it. They are set from the terminal's
`/login` Integrations tab or from the web chat's Settings > Providers >
Integrations section, and an installation can manage them through
`integrations.builtin_search` / `integrations.builtin_search_fallback` in
config.json (home-manager):

```json
{"integrations": {"builtin_search": true, "builtin_search_fallback": true}}
```

- `builtin_search` is whether the engines may be used at all. `false` makes
  `backend="builtin"` an error that says so, and a host with no key then gets
  the usual unconfigured error.
- `builtin_search_fallback` is whether they may answer after the chosen
  provider fails. Turn it off to keep one query with one company: a provider
  error is then returned as it is. It concerns searches only: reading a page
  (`websearch.contents`) still falls back to yazi's own reader when a provider
  cannot fetch it.

Both clients read and write the switches through `search.settings.get` and
`search.settings.put` (`internal/app/search_settings.go`): a session-less,
user-only pair of daemon methods. The value order is the config.json key
(managed, and then locked in both clients), else the stored value, else on;
config.json is never written by a switch. A put publishes the existing
`preferences_changed` hint, so the other clients re-read without a new event,
and the next search uses the new value with no restart. The web frame's
`Used when <Provider> fails` line names the provider an unnamed search would
really use now, which is `""` when none is set up or the default is
`builtin`. It is also `""` - with an empty `provider_name`, so the on row reads
`Answering searches` - when `default_search` names an official source
(`github`, `stackoverflow`, `npm`, `pypi`, `go`, `wikipedia`) or an unknown
backend: an unnamed search never uses a source (it is asked by name) and
refuses an unknown one, so no provider is what it would really reach.

`default_search: "builtin"` is allowed and makes them the default backend.
With no provider configured they answer anyway (unless `builtin_search` is
off); with one configured, that provider is asked first and the engines answer
once if it fails for a provider reason (network, quota, 5xx, rejected key, or
the provider's own timeout - a caller's cancelled context is not one). If the
engines fail too, their error is the one returned (the time, the sources),
with a note that no provider is set up. A
backend named explicitly in the call never falls back, and a caller's own
mistake - an empty query, an option the backend refuses, a cancelled context -
never triggers it either. A paid provider is never asked twice.

Many agents at once share one service per daemon: identical queries in flight
are asked once, answers are cached in memory for a few minutes (bounded in
entries and bytes, never written to disk), each engine has a minimum spacing
between requests across all sessions, and an engine that refuses rests for a
growing time while the others answer. When every engine is resting the error
says so and names when to try again instead of waiting silently.

A burst that cannot drain before the call timeout is reported as busy, with the
engine and the number of requests waiting, rather than as a bare deadline. Rest
state is the only thing persisted (`builtin-search-rest.json` in the state
directory), and it stores an engine name, a time and a count - never a query.

Requests go only to each engine's own hosts over HTTPS, with a bounded body
size and time, no cookie jar, and the same refusal of private addresses the
page fetch uses; a redirect to a foreign or private host is refused.

Which services receive a query: the two or three general engines that answer it
(Bing, Brave, Marginalia, Mwmbl, Wiby today) and up to two official sources its
kind fits (Stack Exchange, GitHub, Wikipedia, npm, PyPI, Go or crates.io) -
or the one
backend the call names. Nothing else is sent, and no query is written to disk.

The built-in search is meant for English queries: a Turkish query is filtered
weakly rather than strictly (see the floor above), and Turkish queries answered
poorly in the last measured run. Quality, plainly: 40 unseen queries were judged
by reading the pages, and
65-75% of them had a right page in the first five (31 of 40 by the reviewer's
count, with a few of those struck). It is strong on error messages and facts,
weak on releases and packages. That was measured before the last change - the
relevance floor that drops results about one common word, and the package
routes - and has not been measured again since. Do not expect more than that:
these are public pages read as a person's browser would be served them, one
engine can answer with a page about a single word of the query (Bing does that
for about a third of the answers measured from one network, in a real browser
as much as in yazi), and the official sources cover only what they index. Such
an answer is refused rather than shown, and a query with nothing good left gets
an error naming the engines and a narrower query or a named source, never an
empty success.

What this connection saw, recorded honestly, one spaced request at a time and
never a retry after a refusal: Bing, Brave, Marginalia, Mwmbl and Wiby answered
with relevant results. DuckDuckGo answered its lite page with a bot challenge (a
duck captcha) and its html page with "this browser is not supported";
Mojeek answered with a captcha; Qwant says it is not available in this
country; Google, Yandex and Startpage answered with a JavaScript or
proof-of-work page; Ecosia and Yep answered HTTP 403, Dogpile HTTP 202 and
Yahoo HTTP 500. Only the engines that answered are in the pool; DuckDuckGo is
still described in `engines.json` (its parser and recorded pages are tested)
but has `"enabled": false`, because a captcha is not something yazi may solve,
and a disabled engine is never asked. Flip that field to ask it again from a
network it does not challenge. The earlier version of this backend identified
itself with a `compatible; yazi-search` user agent and got HTTP 202 from
DuckDuckGo and HTTP 429 from Brave after one page: a self-identifying bot user
agent is what those engines refuse, so the engine data now carries the headers
a browser sends. That is headers only - there is still no JavaScript, no cookie
jar and no TLS fingerprint change.

## Highlights without a model

`include_highlights=True` on a search used to be an exa-only option. On the
built-in backend it now works with no key and no model: the pages behind the
leading results are read by the same fetcher `contents` uses, and each page's
paragraphs are ranked against the query with BM25 (`RankPassages` and
`ReadResults` in `internal/search/fetch_passage.go`), so the best passages come
back in the result's `highlights`. `include_text=True` fills `text` with the
start of the same pages. At most five leading results are read, a repeated URL
once, and a page that cannot be read keeps its snippet and gets no text: the
search itself never fails because an enrichment did.

It is not a written summary. A highlight is a passage that matched - the cheap
half of what a hosted API does - and `include_summary` stays an exa feature: for
a summary, read the pages with `contents` and summarize them yourself. On exa,
the flags are still sent to Exa, which does the work its own way.

## Official sources

Some questions are better asked of the site that owns the answer than of a
general web engine. Six official, keyless APIs are available by name:

| backend | asks | what it states as its limit |
|---|---|---|
| github | GitHub's search API: repositories by default, issues with `type="issues"` | at most 1000 results per search; 10 searches a minute without a token |
| stackoverflow | the Stack Exchange advanced search on Stack Overflow | keyless clients get a small daily quota (300 requests) and a possible backoff |
| npm | the npm registry search | at most 250 results per request |
| pypi | PyPI's JSON API, exact package name only | PyPI has no official search API |
| go | the Go module proxy, exact module path only | the proxy has no search API |
| wikipedia | the MediaWiki search API on English Wikipedia | titles and snippets, not article text |

```python
hits = await websearch("sqlite fts5", backend="github")
issues = await websearch("bm25 ranking", backend="github", type="issues")
pkg = await websearch("ddgs", backend="pypi")            # exact name
mod = await websearch("golang.org/x/net", backend="go")  # exact module path
```

They are asked by name, and a plain search also asks the ones a query's kind
fits: code and error messages go to Stack Exchange, entities and facts to
Wikipedia, a repository question to GitHub, a Go module path to the Go proxy,
and a crate or a package named with its registry to crates.io, npm or PyPI, and
a query that looks like none of them asks Stack Exchange only - at most two sources, and Wikipedia only when the query looks like a fact
or an entity, never as the default for an unsure technical one. A `site:`
operator or a source's own name overrides that choice (`site:github.com bm25`, `wikipedia sqlite fts5`); the operator is
removed before the source is asked, because it already searches its own site,
and an exact-name source is asked only when a bare name is left. `serde
crate` goes to crates.io, `left-pad npm package` to npm, and `owner/repo
release notes` (or `changelog`, or `latest version`) to that repository's
GitHub releases when the query names it. A source's
hits join the merge only when they share a word with the query (so a weak source
cannot push a good general hit out) and count 0.8 against a general engine's 1.
`engines` names a source when it answered. A source is paced by its own
published limit: an automatic one that would have to wait is skipped for that
query (the general engines answer it), while one the caller names waits up to
ten seconds or the call's deadline and then says it is busy with a retry time. A source that cannot express the
request (a domain filter, say) or is resting is skipped, and none of them is a
fallback for another backend. Each is a `search.Backend` view
of the daemon's one keyless service (`search.Source` in
`internal/search/sources.go`), so it shares the in-flight answers, the memory
cache, the per-source rate limit and the rest after a refusal with everything
else. The APIs' own limits are respected: a spent `X-RateLimit` window holds the
source until it resets, `Retry-After` sets the rest, and Stack Exchange's
`backoff` is a hold even after a good answer.

GitHub uses no user token in this step, even when one is stored. That is the
limit in the table - 10 searches a minute and 1000 results per search - and a
token the user allows can lift it later.

PyPI and the Go module proxy have no official search API, so those two do the
honest part: one exact name lookup (the JSON API, the module proxy) and an
error that says so for anything else. Their sites are not scraped.

Options follow the same rule as the engines, honoured or refused by name:
`limit` is honoured (sent to GitHub, Stack Overflow, npm and Wikipedia, trimmed
to what the API accepts, and applied to the answer); `type="issues"` is
GitHub's issue search; `include_domains`, `exclude_domains`, `category`,
`start_published`, `end_published`, `include_text`, `include_highlights` and
`include_summary` are refused by name. `TestOfficialSourceSupports` pins the
refusals.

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

`builtin` is not one of those candidates: it is keyless, so preferring it
would route a query away from a provider the user configured. It answers when
nothing resolves, or after the resolved provider fails (see "Built-in engines"
above). The official sources are not candidates either - a
`default_search` that names one is refused with a message saying so - though a
plain search can still ask one automatically when the query clearly asks for it
(see "Official sources" above).

A host with nothing configured and the built-in engines turned off fails a
**search** with `search provider is not configured` (`search.ErrUnconfigured`,
`internal/search/search.go`), or the named credential message; the prompt
section tells the agent to point you at `/login`. Reading a page is the
exception, because it needs no credential at all - see "Reading a page" below.
A name that is not a backend at all fails with
`unknown search backend <name>; run /login to configure one`.

## What each backend can honour

Passing an option a backend cannot express is not free: the results come back
looking general, and nothing in them says the restriction was ignored.

| option | exa | serper | treg | searxng | builtin |
|---|---|---|---|---|---|
| `limit` | sent | sent | sent | applied to the hits yazi returns | applied after merging |
| `category` | sent | dropped | sent | sent as `categories` | refused |
| `include_domains`, `exclude_domains` | sent | dropped | sent | refused | filtered on the merged hits |
| `start_published`, `end_published` | sent | dropped | sent | refused | refused: no pooled engine has an exact date filter (DuckDuckGo's `df` is the only one described, and it is not asked) |
| `type` | sent | dropped | dropped | refused | refused |
| `include_text`, `include_highlights`, `include_summary` | sent | dropped | whatever the upstream returns | refused | text and highlights: the leading results' pages are read and ranked (see "Highlights without a model"); summary refused |

serper forwards the query and a result count only (`Serper.Search`), so the
filters above do nothing there. searxng refuses them by name instead of dropping
them - `searxngUnsupported` in `internal/search/searxng.go` answers, for example:

```
searxng search: IncludeDomains is not supported by a SearXNG instance; it searches with whatever its own settings enable
```

`TestSearxngSearchRejectsUnsupportedOptions` covers every option it refuses;
`TestEnginesRefuseUnexpressibleOptions` does the same for the built-in engines,
and `TestBuiltinFiltersDomainsAndLimit` covers the two options the backend
filters itself.
`websearch.contents` is the exception: every backend can read a page. Exa fetches
through its own API, and a backend that has no contents API falls through to
yazi's own fetch, which needs no credential (`websearchContents` in
`internal/app/websearch_host.go`). Document ids are still exa-only, and a
request that carries only ids on another backend says so by name.

## Pointing yazi at a SearXNG instance

SearXNG needs no key (the built-in engines are the other keyless answer). Give yazi the base URL of an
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
index; ids and urls in the same request are read as the urls when the request lands
on the fetch path (the ids name exa's index and cannot be resolved there)
(`TestWebsearchContentsRefusesIdsOnTheFetchPath`), while an exa request sends
both, since they name the same documents.

The fallback also covers a backend that fails. When exa returns an error for a
URL request - no credits, a rejected key, a rate limit, a 5xx - the page is read
by yazi's own fetcher instead, and the reply carries a `fallback_reason` naming
exa and the kind of failure, exactly as a search does
(`TestWebsearchContentsFallsBackWhenExaFails`). A caller's own mistake never
falls back (an offset exa cannot page, a cancelled context), and neither does an
ids-only request: no other reader knows exa's ids, so that error says so and
points at the urls to pass instead
(`TestWebsearchContentsNamesTheAlternativeWhenExaFailsOnIds`).

`find_similar` and `answer` are exa-only, and their errors say what to do
without it. `find_similar` answers with the exa backend, or "exa is the only
backend that can find similar pages, so without it search for the page's title
or topic with websearch(), then read the hits with websearch.contents()".
`answer` says "search with websearch(), read the top hits with
websearch.contents(), and answer from their text yourself" - the agent is the
model that can write the answer. A host with no exa key hears that from the
start; a host whose exa key fails hears exa's error followed by the same
sentence.

The response names `fetch` as its `backend`, so a caller can tell a page yazi read
itself from one a search API returned. That name is a label, not a backend you
can pass as `backend=`. `include_summary` stays an exa feature. `include_highlights`
is no longer one on the built-in search backend, which ranks the pages it read
against the query itself (see "Highlights without a model" above). A contents
call returns page text.

What the fetcher is allowed to do is the point of it:

- **Public addresses only.** A URL naming `localhost`, `10.0.0.0/8`,
  `169.254.169.254`, a unique-local IPv6 address or any other non-public range is
  refused before a socket opens, and a hostname is checked **after** resolution,
  when the address that was checked is the address that is dialled. That second
  part is what stops DNS rebinding (`sandbox.PublicNetworkAddress`, called from
  the dialer `guardedTransport` installs in `internal/search/fetch.go`).
  Redirects are re-checked one by one against the same rules, and the client
  refuses to use an HTTP proxy from the environment, because a proxy would
  connect on our behalf.
- **No credentials.** A URL carrying `user:pass@` is refused rather than sent,
  and the password is never echoed back: every message and every failed
  result's `url` field goes through `redactURL`, which keeps the user name and
  replaces the password with `redacted` (`TestFetcherDoesNotLeakURLCredentials`
  and `TestFetcherFailedResultRedactsTheAddress` in
  `internal/search/fetch_test.go`).
- **Bounded cost, bounded politeness.** Two mebibytes per document, up to
  512 KiB of text read from it, 40 000 characters per page window, a 512 byte
  title, a 20 second deadline per request, at most five redirects and eight
  pages in flight (`fetchMaxBytes`, `fetchTextCap`, `fetchChunkChars`,
  `fetchTitleLimit`, `fetchTimeout`, `fetchRedirects`, `fetchWorkers` in
  `fetch.go`). A host gets at most two requests in flight and a 250 ms gap
  between their starts (`fetchHosts`, `hostGate` in `fetch_shared.go`), and a
  `429` or `503` with `Retry-After` rests it for the time it asked. One
  `contents` call has a 25 second budget of its own (`fetchCallBudget`) so that
  it answers before the host request times out: pages it never reached come back
  with "not fetched: the call ran out of time" instead of the whole call
  failing.
- **One read shared.** Concurrent reads of the same URL - from one agent or
  from ten - join a single request (`fetchInflight`), and the pages read are
  kept in a cache bounded in entries, bytes and age (64 entries, 16 MiB, ten
  minutes; `fetchCache`, `pageCache`), never written to disk. The first read of
  a URL is always fresh; every continuation window comes from the stored copy,
  so reading a long page in five windows costs the site one request and cannot
  mix two versions of the page inside one answer. A cancelled caller stops
  waiting; it does not cancel the others' shared read.
- **The page, not its furniture.** Scripts, styles, `noscript`, `svg`,
  `iframe`, `nav`, `footer`, `aside`, buttons, form controls, anything marked
  `role=navigation|banner|contentinfo|complementary|search|dialog` or
  `aria-hidden=true`, hidden elements, and the class/id names of cookie walls,
  ad slots, share bars, newsletter prompts and modals are dropped first
  (`pruneChrome`, `noiseWords`, `dropElement` in `fetch_read.go`). The content
  is then the subtree the text-density score likes best - the classic
  readability vote, with class/id hints - or the one `<main>`/`<article>` when
  it holds most of the page, or a class the page uses for its reading view
  (`markedReadingView`, `scoredContent`). Inside it, blocks whose text is
  mostly link labels are removed (`linkDense`), which is what takes out menus,
  tag clouds and "related" boxes. It is still not a reader view on every site: a
  page whose chrome is real markup inside one main element keeps some of it.
- **Markdown, not a word pile.** `#` headings, nested `- ` and `1. ` list
  items, fenced code with the language the page declared, inline `code`,
  `[label](url)` links, and tables as `| a | b |` rows with a header separator
  (`markdownWriter`, `renderCode`, `renderTable` in `fetch_read.go`). Declared
  charsets are honoured: for HTML the header first, then the document's own
  meta tag, then UTF-8 (`charset.NewReader`), and for plain text from the
  header (`decodeBody`).
- **PDFs, without a dependency.** A PDF is parsed object by object, its
  FlateDecode streams inflated with `compress/zlib`, object streams unpacked,
  and each page's text operators replayed with the font's ToUnicode map when it
  has one (`fetch_pdf.go`). It is a text extractor, not a renderer: a scanned
  PDF with no text layer says so rather than returning an empty page.
- **Stack Overflow through its API.** Stack Overflow answers ordinary page
  requests with a 403 wall even to a browser, but its public API answers the
  same question without a key, so a Stack Overflow question URL is read from
  `api.stackexchange.com` (question and top answers) before the page is tried
  (`fetch_stackexchange.go`). The API's keyless quota is small and shared, which
  the cache helps with; a failure falls back to the page.
- **Every page accounted for.** A page that fails comes back as a result with the
  reason in `snippet` and no text, instead of vanishing from the list
  (`failedResult`), and a page that answered 200 with nothing readable says so
  (`the page had no readable text`) rather than passing for a page that was read.
  A refusal is one request, not three: yazi reports it and rests the host rather
  than asking again as another agent.

What it cannot read: images, anything that only exists after JavaScript runs
(react.dev renders nothing in HTML), and a page whose elements nest more than
512 deep - the HTML parser drops such a document whole, so the result says so
rather than returning nothing. A page behind a CAPTCHA comes back as the
CAPTCHA page's text, which is honest but useless; yazi does not pretend to have
read the article.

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
