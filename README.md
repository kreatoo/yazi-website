# yazi-website

The product site for [Yazi](https://src.krea.to/kreato/yazi), a durable
coding-agent runtime.

Published at **https://yazi.krea.to**.

## What is here

```
index.html install.html   generated pages
docs/                     generated knowledge base, one page per Yazi doc
content/docs/             the Yazi repository's docs/*.md, copied by tools/sync-docs.py
install.sh                the curl | bash installer, hand-written, linted in CI
assets/css/tokens.css     dark palette and shared design tokens
assets/css/site.css       layout, components, motion
assets/css/previews.css   interactive product cards from tools/previews.py
assets/js/orbit.js        Yazi's canvas renderer (generated)
assets/img/orbital-sky.webp  backdrop shared by both pages
assets/js/site.js         interaction layer
design/dna.json           original design baseline
tools/build.py            page generator
tools/pages_*.py          page bodies
tools/pages_docs.py       docs catalog: categories, page order, search index
tools/markdown.py         the Markdown renderer for the docs (standard library only)
tools/                    verification harnesses
```

## Building

The pages are generated from `tools/`, and the output is committed so the site
opens without a build.

```sh
python3 tools/build.py        # regenerate index.html and install.html
python3 tools/check-links.py  # verify internal links and anchors
python3 -m http.server 8000   # preview at http://localhost:8000
```

The docs pages come from the Yazi repository. To refresh them, sync and rebuild:

```sh
python3 tools/sync-docs.py ../yazi   # copies ../yazi/docs/*.md and records the commit
python3 tools/build.py
```

`.github/workflows/sync-docs.yml` does this every day at 04:17 UTC (or on demand
from the Actions tab) and opens a `sync-docs` pull request when a doc changed.

The build stops if a doc is missing from `CATEGORIES` in `tools/pages_docs.py`,
so a new page in the Yazi repository has to be placed in a section before it
ships.

Editing a page means editing `tools/pages_*.py`, not the HTML. The deploy
workflow fails if the committed HTML does not match a fresh build.

`install.sh` is the exception: it is not generated. It is served as-is at
https://yazi.krea.to/install.sh, and the workflow runs `bash -n` and
`shellcheck` on it before deploying.

The Orbit renderer is committed, so the normal build does not require Node or
another checkout. To refresh it from `../yazi/web/src/lib/backgrounds/orbit.ts`,
run `node tools/sync-orbit.cjs` with Node 24 and commit the updated JS. Both the
hero and the interactive fleet card use this renderer. The other product cards
use sample data and native controls, with no connection to a running daemon.

## Verification

```sh
node tools/verify.cjs     # behavioural checks
node tools/edge.cjs       # edge cases
node tools/contrast.cjs   # text roles against their real backdrop
node tools/shoot.cjs 1440 index.html   # screenshots
```

The `.cjs` harnesses need Playwright with Chromium and are local-only; they are not part of
the deploy. `tools/contrast.cjs` is worth knowing about: it hides each text
element, screenshots the box underneath, and measures the ratio against the
actual ground rather than the computed colour, because some text sits over artwork.

## Deploying

See [DEPLOY.md](DEPLOY.md). Pushes to `main` deploy to GitHub Pages.

## Licence

AGPL-3.0. See [LICENSE](LICENSE).
