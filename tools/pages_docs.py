import json
import re
from html import escape
from pathlib import Path

from markdown import render, SOURCE_TREE

ROOT = Path(__file__).resolve().parent.parent
CONTENT = ROOT / "content" / "docs"

CATEGORIES = [
    ("start", "Get started",
     "Install the binaries, choose a platform build, and fit Yazi into your shell, tmux and Nix setup.",
     ["install", "platforms", "home-manager", "tmux", "shell-resolution"]),
    ("terminal", "The terminal UI",
     "Keys, settings, the composer, and what each part of the transcript is telling you.",
     ["keybindings", "tui-settings", "tui-completion", "file-mentions", "pasting-images",
      "tui-queue-and-selection", "abort-and-send-queued", "tui-revert", "tui-side-conversation",
      "side-threads", "tui-compaction", "tui-markdown-rendering", "mermaid", "footer-statistics",
      "tui-notifications", "tui-specs"]),
    ("clients", "Web, desktop and remote",
     "The browser client, the desktop app, pairing another device, and where notifications go.",
     ["web-ui", "web-commands", "mermaid-web", "desktop", "remote", "notifications", "openui",
      "curios", "reply-pictures"]),
    ("models", "Models and providers",
     "Signing in, custom endpoints, model lists, plan usage, reasoning replay and external ACP agents.",
     ["model-picker", "model-refresh", "custom-providers", "commandcode", "google-antigravity",
      "opencode-go-responses", "anthropic-thinking-replay", "codex-reasoning-replay", "usage", "acp"]),
    ("work", "Working on a project",
     "Specs, workspace context, subagents, search, and the tools an agent works with.",
     ["spec-driven-development", "projects", "agents", "project-files", "subagents", "code-index",
      "web-search", "computer-use", "image-cache", "refinement", "autonomous-gates",
      "bounded-episodes"]),
    ("run", "Execution and safety",
     "Where commands run, what they are allowed to touch, and how the daemon stays up across reloads.",
     ["sandbox", "permissions", "endpoints", "mcp", "ops-safety", "interactive-reload",
      "runtime-reload"]),
    ("plugins", "Plugins",
     "Installing and trusting plugins, the API they call, and the Python SDK.",
     ["plugins", "plugin-install", "plugin-api", "plugin-python-sdk"]),
    ("internals", "Internals",
     "Architecture, client contracts, parity checks, benchmarks and profiling, for contributors.",
     ["architecture", "current-architecture", "harness-notices", "transport-plan", "surface-parity",
      "invocation-parity", "plugin-platform-plan", "benchmarks", "benchmarks-endpoints", "profiling",
      "dead-code"]),
]

TITLES = {
    "interactive-reload": "Runtime reload: the client side",
    "runtime-reload": "Runtime reload: the daemon side",
}

FEATURED = ["install", "keybindings", "spec-driven-development", "sandbox"]

SEARCH_ICON = (
    '<svg width="16" height="16" viewBox="0 0 16 16" fill="none" aria-hidden="true">'
    '<circle cx="7" cy="7" r="4.75" stroke="currentColor" stroke-width="1.4"/>'
    '<path d="m10.5 10.5 3 3" stroke="currentColor" stroke-width="1.4" stroke-linecap="round"/></svg>'
)
ARROW_LEFT = (
    '<svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">'
    '<path d="M13 8H3M8 3 3 8l5 5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" '
    'stroke-linejoin="round"/></svg>'
)
ARROW_RIGHT = (
    '<svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true">'
    '<path d="M3 8h10M8 3l5 5-5 5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" '
    'stroke-linejoin="round"/></svg>'
)
EXTERNAL = (
    '<svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">'
    '<path d="M4 12 12 4M4 4h8v8" stroke="currentColor" stroke-linecap="round" stroke-width="1.5" '
    'stroke-linejoin="round"/></svg>'
)


def shorten(text: str, limit: int = 170) -> str:
    if len(text) <= limit:
        return text
    cut = text[:limit]
    sentence = cut.rfind(". ")
    if sentence > limit * 0.55:
        return cut[: sentence + 1]
    return cut[: cut.rfind(" ")].rstrip(",;:") + "…"


def lead(text: str, limit: int = 180) -> str:
    sentences = re.split(r"(?<=[.!?])\s+(?=[A-Z/`(\"])", text)
    out = ""
    for sentence in sentences:
        if out and (len(out) >= 70 or len(out) + len(sentence) > limit):
            break
        out = f"{out} {sentence}".strip()
    out = shorten(out, limit)
    if out.endswith(":"):
        out = out[:-1].rstrip() + "."
    return out


def minutes(words: int) -> int:
    return max(1, round(words / 220))


def load() -> tuple[dict, str]:
    names = sorted(p.stem for p in CONTENT.glob("*.md"))
    listed = [slug for _, _, _, slugs in CATEGORIES for slug in slugs]
    missing = sorted(set(names) - set(listed))
    stale = sorted(set(listed) - set(names))
    if missing or stale or len(listed) != len(set(listed)):
        raise SystemExit(
            "docs catalog is out of date: "
            f"uncategorised {missing}, missing files {stale}; edit CATEGORIES in tools/pages_docs.py"
        )
    known = set(names)
    docs = {}
    for name in names:
        result = render((CONTENT / f"{name}.md").read_text(), f"docs/{name}.md", known)
        result["slug"] = name
        result["title"] = TITLES.get(name) or result["title"] or name.replace("-", " ").capitalize()
        docs[name] = result
    for key, label, _, slugs in CATEGORIES:
        for slug in slugs:
            docs[slug]["category"] = (key, label)
            docs[slug]["backlinks"] = []
    for name, doc in docs.items():
        seen = []
        for target in doc["links"]:
            if target != name and target not in seen:
                seen.append(target)
        doc["related"] = seen
        for target in seen:
            if name not in docs[target]["backlinks"]:
                docs[target]["backlinks"].append(name)
    commit = (CONTENT / "SOURCE").read_text().strip() if (CONTENT / "SOURCE").exists() else "main"
    return docs, commit


def sidebar(docs: dict, current: str) -> str:
    groups = []
    for key, label, _, slugs in CATEGORIES:
        has_current = current in slugs
        items = []
        for slug in slugs:
            mark = ' aria-current="page"' if slug == current else ""
            items.append(f'<li><a href="{slug}.html"{mark}>{escape(docs[slug]["title"])}</a></li>')
        groups.append(
            f'<details class="side__group" data-side-group{" open" if has_current or current == "" else ""}>'
            f'<summary class="side__head mono">{escape(label)}</summary>'
            f'<ul class="side__list">{"".join(items)}</ul></details>'
        )
    return (
        '<aside class="docs__side" id="docs-side" data-docs-side>'
        f'<button class="side__search" type="button" data-search-open>{SEARCH_ICON}'
        '<span>Search docs</span><kbd class="mono">/</kbd></button>'
        '<nav class="side__nav" aria-label="Documentation">'
        '<a class="side__home" href="index.html"' + (' aria-current="page"' if current == "" else "")
        + '>Overview</a>' + "".join(groups) + "</nav></aside>"
    )


def toc_items(headings: list, spy: bool) -> str:
    out = []
    number = 0
    attr = " data-toc-link" if spy else ""
    for level, hid, text in headings:
        prefix = ""
        if level == 2:
            number += 1
            prefix = f'<span class="toc__n mono">{number:02d}</span>'
        out.append(f'<li class="toc__item toc__item--{level}"><a href="#{hid}"{attr}>{prefix}<span>{escape(text)}</span></a></li>')
    return "".join(out)


def toc(headings: list) -> str:
    if len(headings) < 2:
        return '<nav class="docs__toc" aria-label="On this page"></nav>'
    items = toc_items(headings, True)
    return (
        '<nav class="docs__toc" aria-label="On this page"><div class="toc__inner">'
        f'<p class="toc__head mono">On this page</p><ul class="toc__list">{items}</ul>'
        '<a class="toc__top" href="#top">Back to top</a></div></nav>'
    )


def doc_page(docs: dict, order: list, slug: str, commit: str) -> str:
    doc = docs[slug]
    index = order.index(slug)
    prev_slug = order[index - 1] if index > 0 else None
    next_slug = order[index + 1] if index + 1 < len(order) else None
    pager = []
    if prev_slug:
        pager.append(
            f'<a class="pager__link pager__link--prev" href="{prev_slug}.html">'
            f'<span class="pager__label mono">{ARROW_LEFT}Previous</span>'
            f'<span class="pager__title">{escape(docs[prev_slug]["title"])}</span></a>'
        )
    else:
        pager.append("<span></span>")
    if next_slug:
        pager.append(
            f'<a class="pager__link pager__link--next" href="{next_slug}.html">'
            f'<span class="pager__label mono">Next{ARROW_RIGHT}</span>'
            f'<span class="pager__title">{escape(docs[next_slug]["title"])}</span></a>'
        )
    key, label = doc["category"]
    source = f"{SOURCE_TREE}docs/{slug}.md"
    mobile_toc = ""
    if len(doc["headings"]) >= 2:
        items = toc_items(doc["headings"], False)
        mobile_toc = (
            '<details class="docs__mtoc"><summary class="mono">On this page</summary>'
            f'<ul class="toc__list">{items}</ul></details>'
        )
    return f"""
  <div class="docs-sky" aria-hidden="true"></div>
  <div class="docs" id="top">
    <button class="docs__browse" type="button" data-side-toggle aria-expanded="false" aria-controls="docs-side">
      <svg width="16" height="16" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M3 6h14M3 10h14M3 14h9" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
      <span>Browse docs</span>
    </button>
    {sidebar(docs, slug)}
    <article class="docs__article">
      <nav class="crumbs mono" aria-label="Breadcrumb">
        <a href="index.html">Docs</a><span aria-hidden="true">/</span>
        <a href="index.html#{key}">{escape(label)}</a>
      </nav>
      <h1 class="docs__title">{escape(doc["title"])}</h1>
      <dl class="docs__facts">
        <div><dt class="mono">Section</dt><dd><a href="index.html#{key}">{escape(label)}</a></dd></div>
        <div><dt class="mono">Reading time</dt><dd>{minutes(doc["words"])} min</dd></div>
        <div><dt class="mono">Sections</dt><dd>{sum(1 for h in doc["headings"] if h[0] == 2)}</dd></div>
        <div><dt class="mono">Source</dt><dd><a href="{escape(source)}" rel="noopener">docs/{slug}.md{EXTERNAL}</a> <span class="docs__at mono">at <a href="{SOURCE_TREE.replace('src/branch/main/', 'commit/')}{commit}" rel="noopener">{commit[:8]}</a></span></dd></div>
      </dl>
      {mobile_toc}
      <div class="prose">
{doc["html"]}
      </div>
      {related(docs, doc)}
      <nav class="pager" aria-label="More docs">{"".join(pager)}</nav>
    </article>
    {toc(doc["headings"])}
  </div>
{search_dialog()}
"""


def related(docs: dict, doc: dict) -> str:
    blocks = []
    for title, slugs in (("Linked from this page", doc["related"]), ("Pages that link here", doc["backlinks"])):
        slugs = slugs[:8]
        if not slugs:
            continue
        items = "".join(
            f'<li><a class="rel__item" href="{slug}.html">'
            f'<span class="rel__cat mono">{escape(docs[slug]["category"][1])}</span>'
            f'<span class="rel__title">{escape(docs[slug]["title"])}</span></a></li>'
            for slug in slugs
        )
        blocks.append(f'<div class="rel__group"><h2 class="rel__head mono">{title}</h2><ul class="rel__list">{items}</ul></div>')
    if not blocks:
        return ""
    return f'<aside class="rel" aria-label="Related pages">{"".join(blocks)}</aside>'


def search_dialog() -> str:
    return f"""
  <div class="search" data-search hidden>
    <div class="search__scrim" data-search-close></div>
    <div class="search__panel" role="dialog" aria-modal="true" aria-label="Search the docs">
      <div class="search__field">
        {SEARCH_ICON}
        <input class="search__input" type="search" placeholder="Search the docs" autocomplete="off" spellcheck="false" aria-label="Search the docs" aria-controls="search-results" data-search-input />
        <kbd class="mono">Esc</kbd>
      </div>
      <ul class="search__results" id="search-results" role="listbox" data-search-results></ul>
      <p class="search__empty" data-search-empty hidden>No section matches every word. Try fewer or shorter words.</p>
      <p class="search__hint mono"><span>↑↓ move</span><span>Enter open</span><span>Esc close</span></p>
    </div>
  </div>"""


def index_page(docs: dict, commit: str) -> str:
    jumps = "".join(f'<a href="#{key}">{escape(label)}</a>' for key, label, _, _ in CATEGORIES)
    featured = []
    for slug in FEATURED:
        doc = docs[slug]
        featured.append(
            f'<a class="kb-card" href="{slug}.html">'
            f'<span class="kb-card__cat mono">{escape(doc["category"][1])}</span>'
            f'<span class="kb-card__title">{escape(doc["title"])}</span>'
            f'<span class="kb-card__text">{escape(lead(doc["summary"], 130))}</span>'
            f'<span class="kb-card__go">Read{ARROW_RIGHT}</span></a>'
        )
    sections = []
    for key, label, blurb, slugs in CATEGORIES:
        rows = "".join(
            f'<li><a class="kb-doc" href="{slug}.html"><span class="kb-doc__title">{escape(docs[slug]["title"])}</span>'
            f'<span class="kb-doc__text">{escape(lead(docs[slug]["summary"]))}</span>'
            f'<span class="kb-doc__meta mono">{minutes(docs[slug]["words"])} min{ARROW_RIGHT}</span></a></li>'
            for slug in slugs
        )
        sections.append(
            f'<section class="kb-cat" id="{key}"><div class="kb-cat__head">'
            f'<h2 class="kb-cat__title">{escape(label)}</h2>'
            f'<p class="kb-cat__blurb">{escape(blurb)}</p>'
            f'<p class="kb-cat__count mono">{len(slugs)} pages</p></div>'
            f'<ul class="kb-cat__list">{rows}</ul></section>'
        )
    total = len(docs)
    sections_count = sum(len(doc["headings"]) for doc in docs.values())
    return f"""
  <section class="pagehead pagehead--docs">
    <div class="wrap">
      <p class="pagehead__over mono">Knowledge base</p>
      <h1 class="pagehead__title">Yazi documentation</h1>
      <p class="pagehead__lede">
        Guides and reference for installing, configuring and running Yazi, from the terminal
        and web UI to models, sandboxes and plugins.
      </p>
      <button class="kb-search" type="button" data-search-open>
        {SEARCH_ICON}<span>Search commands, settings and errors</span><kbd class="mono">/</kbd>
      </button>
      <nav class="page-jumps" aria-label="Sections">{jumps}</nav>
    </div>
  </section>

  <section class="section section--tight kb">
    <div class="wrap">
      <h2 class="kb__over mono">Start here</h2>
      <div class="kb-featured">{"".join(featured)}</div>
      {"".join(sections)}
    </div>
  </section>
{search_dialog()}
"""


def search_index(docs: dict) -> str:
    entries = []
    for key, label, _, slugs in CATEGORIES:
        for slug in slugs:
            doc = docs[slug]
            html = doc["html"]
            parts = re.split(r'(<h[23] id="[^"]+">.*?</h[23]>)', html, flags=re.S)
            current_id, current_title = "", ""
            chunks = [("", "", parts[0])]
            for i in range(1, len(parts), 2):
                match = re.match(r'<h[23] id="([^"]+)">(.*?)</h[23]>', parts[i], re.S)
                hid = match.group(1)
                title = re.sub(r"<[^>]+>", "", match.group(2)).rstrip("#").strip()
                chunks.append((hid, title, parts[i + 1] if i + 1 < len(parts) else ""))
            for hid, title, body in chunks:
                text = re.sub(r"<pre>.*?</pre>", " ", body, flags=re.S)
                text = re.sub(r"<[^>]+>", " ", text)
                text = re.sub(r"&amp;", "&", text)
                text = re.sub(r"&lt;", "<", text)
                text = re.sub(r"&gt;", ">", text)
                text = re.sub(r"&quot;|&#x27;", "'", text)
                text = re.sub(r"\s+", " ", text).strip()
                if not hid and not text:
                    continue
                entries.append([doc["title"], title, f"{slug}.html" + (f"#{hid}" if hid else ""), label, text[:900]])
    return "window.YAZI_DOCS=" + json.dumps(entries, ensure_ascii=False, separators=(",", ":")) + ";\n"


def build_docs() -> list:
    docs, commit = load()
    order = [slug for _, _, _, slugs in CATEGORIES for slug in slugs]
    pages = [{
        "path": "docs/index.html",
        "title": "Docs — Yazi",
        "description": "The Yazi knowledge base: install, configure and run Yazi, from the terminal UI to sandboxes, providers and plugins.",
        "body": index_page(docs, commit),
    }]
    for slug in order:
        doc = docs[slug]
        pages.append({
            "path": f"docs/{slug}.html",
            "title": escape(f"{doc['title']} — Yazi docs"),
            "description": escape(lead(doc["summary"], 155) or doc["title"]),
            "body": doc_page(docs, order, slug, commit),
        })
    (ROOT / "docs").mkdir(exist_ok=True)
    (ROOT / "docs" / "search-index.js").write_text(search_index(docs))
    return pages
