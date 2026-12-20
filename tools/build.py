#!/usr/bin/env python3
"""Builds the site's HTML from one shell and two page bodies.

Why a generator: nav and footer were duplicated across pages and drifted. The
shell lives in one place here, so a link added once appears everywhere, and the
current page is marked from a table rather than by hand.

    python3 tools/build.py

Writes index.html and install.html at the repo root.
The output is checked in, so the site still opens without running this.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

PAGES = ("index", "install")
SOURCE_URL = "https://src.krea.to/kreato/yazi"


HEAD = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover" />
<meta name="color-scheme" content="dark" />
<meta name="theme-color" content="#090a0e" />
<title>{title}</title>
<meta name="description" content="{description}" />
<!-- The site is dark-only (color-scheme: dark, one palette in tokens.css), so the
     icon and both brand marks are the -dark artwork; no prefers-color-scheme pair. -->
<link rel="icon" href="{root}assets/img/favicon.svg" type="image/svg+xml" />
<link rel="preload" href="{root}assets/fonts/montserrat-regular.woff2" as="font" type="font/woff2" crossorigin />
<link rel="preload" href="{root}assets/fonts/montserrat-medium.woff2" as="font" type="font/woff2" crossorigin />
<link rel="stylesheet" href="{root}assets/css/tokens.css" />
<link rel="stylesheet" href="{root}assets/css/site.css" />
{page_assets}
</head>
<body>

<a class="skip" href="#main">Skip to content</a>

<div class="progress" aria-hidden="true"><i data-progress></i></div>

<header class="nav" data-nav>
  <div class="nav__inner">
    <a class="brand" href="{root}index.html" aria-label="Yazi, home">
      <!-- Wing-only mark: the full logo's drones turn to specks at nav size. -->
      <img class="brand__mark" src="{root}assets/img/mark-dark.svg" alt="" width="42" height="42" />
      <span class="brand__word">yazi</span>
    </a>
    <nav class="nav__links" aria-label="Sections">
{links}
    </nav>
    <div class="nav__actions">
      <a class="btn btn--ghost btn--sm" href="{root}install.html"{install_current}>Install Yazi
        <svg width="15" height="15" viewBox="0 0 16 16" fill="none" aria-hidden="true"><path d="M3 8h10M8 3l5 5-5 5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/></svg>
      </a>
      <button class="nav__toggle" type="button" data-nav-toggle aria-expanded="false" aria-controls="nav-menu" aria-label="Open menu" hidden>
        <svg width="20" height="20" viewBox="0 0 20 20" fill="none" aria-hidden="true"><path d="M3 6h14M3 10h14M3 14h14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round"/></svg>
      </button>
    </div>
  </div>
  <nav class="nav__menu" id="nav-menu" aria-label="Sections" data-nav-menu hidden>
{menu_links}
  </nav>
</header>

<main id="main">
"""

FOOT = """</main>

<footer class="foot">
  <div class="wrap">
    <div class="foot__grid">
      <div class="foot__brand">
        <a class="brand" href="{root}index.html">
          <!-- Wing-only mark, -dark variant, as in the header. -->
          <img class="brand__mark" src="{root}assets/img/mark-dark.svg" alt="" width="24" height="24" />
          <span class="brand__word">yazi</span>
        </a>
        <p class="foot__tag">A coding agent that keeps the original spec across context windows.</p>
      </div>
      <nav class="foot__col" aria-label="How it works">
        <p class="foot__head mono">How it works</p>
        <a href="{root}index.html#bounded-episodes">Fresh context</a>
        <a href="{root}index.html#revisioned-state">Owned, revisioned work</a>
        <a href="{root}index.html#continual-harness">Learning from runs</a>
      </nav>
      <nav class="foot__col" aria-label="Product">
        <p class="foot__head mono">Product</p>
        <a href="{root}index.html#features">Features</a>
        <a href="{root}install.html">Install</a>
        <a href="{root}docs/index.html">Docs</a>
        <a href="{root}index.html#cache">Prompt cache</a>
        <a href="{root}index.html#acp">Bring your own agent</a>
      </nav>
      <div class="foot__col">
        <p class="foot__head mono">Project</p>
        <p class="foot__meta">AGPL-3.0 · Go 1.26</p>
        <a href="{root}index.html#tools">Tools</a>
        <a href="https://src.krea.to/kreato/yazi">Yazi source</a>
      </div>
    </div>
    <div class="foot__base">
      <p class="foot__line">
        Yazi is an independent Go implementation based on
        <a href="https://github.com/PrimeIntellect-ai/prime-agent">Prime Agent</a>,
        created by Prime Intellect. Architecture informed by
        <a href="https://arxiv.org/abs/2608.23552">Prime Agent: A Self-Improving RLM Harness</a>
        and <a href="https://arxiv.org/abs/2310.08560">MemGPT</a>.
      </p>
      <p class="foot__line foot__line--dim">Sandboxing reduces risk; it is not a claim of perfect containment.</p>
    </div>
  </div>
</footer>

<script src="{root}assets/js/site.js" defer></script>
</body>
</html>
"""


def links(current: str, root: str = "") -> str:
    """Use local fragments on the landing page and shared destinations elsewhere."""
    home = "" if current == "index" else f"{root}index.html"
    docs = f"{root}docs/index.html"
    items = [
        (f"{home}#features", "Features"),
        (f"{home}#mechanisms", "How it works"),
        (f"{home}#tools", "Tools"),
        (docs, "Docs"),
        (SOURCE_URL, "Source"),
    ]
    external = ('<svg width="13" height="13" viewBox="0 0 16 16" fill="none" aria-hidden="true">'
                '<path d="M4 12 12 4M4 4h8v8" stroke="currentColor" stroke-linecap="round" '
                'stroke-width="1.5" stroke-linejoin="round"/></svg>')
    return "\n".join(
        f'      <a href="{href}"{' aria-current="page"' if label == "Docs" and current == "docs" else ""}>'
        f'{label}{external if href == SOURCE_URL else ""}</a>'
        for href, label in items
    )


def page(path: str, stem: str, title: str, description: str, body: str, assets: str, root: str) -> int:
    section_links = links(stem, root)
    html = (
        HEAD.format(
            page_assets=assets,
            title=title,
            description=description,
            links=section_links,
            menu_links=section_links,
            install_current=' aria-current="page"' if stem == "install" else "",
            root=root,
        )
        + body
        + FOOT.format(root=root)
    )
    target = ROOT / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(html)
    return len(html)


def build() -> None:
    from pages import BODIES, TITLES, DESCRIPTIONS
    from pages_docs import build_docs

    for stem in PAGES:
        size = page(
            f"{stem}.html", stem, TITLES[stem], DESCRIPTIONS[stem], BODIES[stem],
            '<link rel="stylesheet" href="assets/css/previews.css" />\n'
            '<script src="assets/js/orbit.js" defer></script>' if stem == "index" else "",
            "",
        )
        print(f"wrote {stem}.html ({size:,} bytes)")

    docs_assets = (
        '<link rel="stylesheet" href="../assets/css/docs.css" />\n'
        '<script src="search-index.js" defer></script>\n'
        '<script src="../assets/js/docs.js" defer></script>'
    )
    total = 0
    pages = build_docs()
    for item in pages:
        total += page(item["path"], "docs", item["title"], item["description"], item["body"], docs_assets, "../")
    print(f"wrote {len(pages)} docs pages ({total:,} bytes)")


if __name__ == "__main__":
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent))
    build()
