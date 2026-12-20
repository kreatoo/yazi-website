import posixpath
import re
from html import escape

SOURCE_TREE = "https://src.krea.to/kreato/yazi/src/branch/main/"
SOURCE_RAW = "https://src.krea.to/kreato/yazi/raw/branch/main/"

FENCE = re.compile(r"^( {0,3})(`{3,}|~{3,})\s*([\w+.-]*)[^`]*$")
HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.*?)\s*#*\s*$")
LIST_ITEM = re.compile(r"^( *)([-*+]|\d{1,9}[.)])( +|$)(.*)$")
HR = re.compile(r"^ {0,3}([-*_])( *\1){2,}\s*$")
TABLE_RULE = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
COPY_ICON = (
    '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" aria-hidden="true">'
    '<rect x="5.5" y="5.5" width="8" height="8" rx="1.5" stroke="currentColor" stroke-width="1.3"/>'
    '<path d="M10.5 3.5v-.5a1 1 0 0 0-1-1h-6a1 1 0 0 0-1 1v6a1 1 0 0 0 1 1H4" stroke="currentColor" '
    'stroke-width="1.3" stroke-linecap="round"/></svg>'
)


def plain(text: str) -> str:
    text = re.sub(r"!\[([^\]]*)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"<(https?://[^>]+)>", r"\1", text)
    text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|<>~])", r"\1", text)
    text = text.replace("`", "")
    text = re.sub(r"(\*\*|__|~~)(.+?)\1", r"\2", text)
    text = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"\1", text)
    text = re.sub(r"(?<!\w)_(?!\s)(.+?)(?<!\s)_(?!\w)", r"\1", text)
    text = re.sub(r"<br\s*/?>", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def slugify(text: str) -> str:
    text = plain(text).lower()
    text = re.sub(r"[^\w\- ]", "", text)
    return text.replace(" ", "-")


class Renderer:
    def __init__(self, doc_path: str, known_docs: set[str]):
        self.doc_path = doc_path
        self.known_docs = known_docs
        self.slugs: dict[str, int] = {}
        self.headings: list[tuple[int, str, str]] = []
        self.links_out: list[str] = []

    def unique(self, base: str) -> str:
        base = base or "section"
        if base not in self.slugs:
            self.slugs[base] = 0
            return base
        self.slugs[base] += 1
        candidate = f"{base}-{self.slugs[base]}"
        while candidate in self.slugs:
            self.slugs[base] += 1
            candidate = f"{base}-{self.slugs[base]}"
        self.slugs[candidate] = 0
        return candidate

    def url(self, raw: str, image: bool = False) -> str:
        raw = raw.strip().strip("<>")
        if not raw or raw.startswith(("#", "mailto:")) or re.match(r"^[a-z][a-z0-9+.-]*:", raw, re.I):
            return raw
        target, _, fragment = raw.partition("#")
        base = posixpath.dirname(self.doc_path)
        resolved = posixpath.normpath(posixpath.join(base, target)) if target else self.doc_path
        if resolved.startswith("docs/") and resolved.endswith(".md") and "/" not in resolved[5:]:
            name = resolved[5:-3]
            if name in self.known_docs:
                self.links_out.append(name)
                return f"{name}.html" + (f"#{fragment}" if fragment else "")
        if resolved.startswith("../") or resolved == "..":
            return raw
        prefix = SOURCE_RAW if image else SOURCE_TREE
        return prefix + resolved + (f"#{fragment}" if fragment else "")

    def inline(self, text: str, nested: bool = False) -> str:
        if not nested:
            self.store = []
        store = self.store

        def keep(html: str) -> str:
            store.append(html)
            return f"\x00{len(store) - 1}\x00"

        def code_span(match: re.Match) -> str:
            body = match.group(2)
            if body.startswith(" ") and body.endswith(" ") and body.strip():
                body = body[1:-1]
            return keep(f"<code>{escape(body.replace(chr(10), chr(32)))}</code>")

        text = re.sub(r"(`+)(.+?)(?<!`)\1(?!`)", code_span, text, flags=re.S)
        text = re.sub(r"\\([\\`*_{}\[\]()#+\-.!|<>~])", lambda m: keep(escape(m.group(1))), text)

        def image(match: re.Match) -> str:
            alt = plain(match.group(1))
            src = self.url(match.group(2), image=True)
            return keep(f'<img src="{escape(src)}" alt="{escape(alt)}" loading="lazy" />')

        text = re.sub(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)", image, text)

        def link(match: re.Match) -> str:
            label = self.inline(match.group(1), nested=True)
            href = self.url(match.group(2))
            external = bool(re.match(r"^https?://", href))
            attrs = ' rel="noopener"' if external else ""
            return keep(f'<a href="{escape(href)}"{attrs}>{label}</a>')

        text = re.sub(r"\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\(\s*<?([^)\s>]+)>?(?:\s+\"[^\"]*\")?\s*\)", link, text)

        def autolink(match: re.Match) -> str:
            href = match.group(1)
            return keep(f'<a href="{escape(href)}" rel="noopener">{escape(href)}</a>')

        text = re.sub(r"<(https?://[^>\s]+)>", autolink, text)
        text = re.sub(r"<br\s*/?>", lambda m: keep("<br />"), text)
        text = re.sub(
            r"(?<![\w\"'=/])(https?://[^\s<>\x00]*[^\s<>\x00.,;:!?)\]'\"])",
            lambda m: keep(f'<a href="{escape(m.group(1))}" rel="noopener">{escape(m.group(1))}</a>'),
            text,
        )
        text = escape(text, quote=False)
        text = re.sub(r"\*\*(?!\s)(.+?)(?<!\s)\*\*", r"<strong>\1</strong>", text, flags=re.S)
        text = re.sub(r"(?<!\w)__(?!\s)(.+?)(?<!\s)__(?!\w)", r"<strong>\1</strong>", text, flags=re.S)
        text = re.sub(r"(?<![\w*])\*(?![\s*])(.+?)(?<![\s*])\*(?![\w*])", r"<em>\1</em>", text, flags=re.S)
        text = re.sub(r"(?<![\w_])_(?![\s_])(.+?)(?<![\s_])_(?![\w_])", r"<em>\1</em>", text, flags=re.S)
        text = re.sub(r"~~(?!\s)(.+?)(?<!\s)~~", r"<del>\1</del>", text, flags=re.S)
        if nested:
            return text
        while "\x00" in text:
            text = re.sub(r"\x00(\d+)\x00", lambda m: store[int(m.group(1))], text)
        return text

    def code_block(self, lang: str, body: str) -> str:
        label = escape(lang or "text")
        return (
            '<div class="code prose-code" data-code>'
            f'<div class="code__bar"><span class="mono">{label}</span>'
            f'<button class="prose-code__copy" type="button" data-code-copy hidden>{COPY_ICON}'
            '<span>Copy</span></button></div>'
            f"<pre><code>{escape(body)}</code></pre></div>"
        )

    def heading(self, level: int, raw: str) -> str:
        level = max(2, level)
        hid = self.unique(slugify(raw))
        inner = self.inline(raw)
        if level <= 3:
            self.headings.append((level, hid, plain(raw)))
        anchor = f'<a class="prose-anchor" href="#{hid}" aria-label="Link to this section">#</a>'
        return f'<h{level} id="{hid}">{inner}{anchor}</h{level}>'

    def table(self, rows: list[str]) -> str:
        def cells(line: str) -> list[str]:
            line = line.strip()
            if line.startswith("|"):
                line = line[1:]
            if line.endswith("|") and not line.endswith("\\|"):
                line = line[:-1]
            out, buf, ticks, i = [], "", 0, 0
            while i < len(line):
                ch = line[i]
                if ch == "\\" and i + 1 < len(line) and line[i + 1] == "|":
                    buf += "\\|"
                    i += 2
                    continue
                if ch == "`":
                    ticks ^= 1
                if ch == "|" and not ticks:
                    out.append(buf.strip())
                    buf = ""
                else:
                    buf += ch
                i += 1
            out.append(buf.strip())
            return out

        head = cells(rows[0])
        aligns = []
        for spec in cells(rows[1]):
            spec = spec.strip()
            if spec.startswith(":") and spec.endswith(":"):
                aligns.append("center")
            elif spec.endswith(":"):
                aligns.append("right")
            else:
                aligns.append("")

        def cell(tag: str, value: str, idx: int) -> str:
            align = aligns[idx] if idx < len(aligns) else ""
            style = f' style="text-align:{align}"' if align else ""
            return f"<{tag}{style}>{self.inline(value.replace(chr(92) + '|', '|'))}</{tag}>"

        html = ['<div class="prose-table"><table><thead><tr>']
        html += [cell("th", value, i) for i, value in enumerate(head)]
        html.append("</tr></thead><tbody>")
        for row in rows[2:]:
            values = cells(row)
            values += [""] * (len(head) - len(values))
            html.append("<tr>" + "".join(cell("td", v, i) for i, v in enumerate(values[: len(head)])) + "</tr>")
        html.append("</tbody></table></div>")
        return "".join(html)

    def starts_block(self, line: str) -> bool:
        if FENCE.match(line) or HEADING.match(line) or HR.match(line):
            return True
        if line.lstrip().startswith(">"):
            return True
        item = LIST_ITEM.match(line)
        if item and item.group(4).strip() and len(item.group(1)) < 4:
            marker = item.group(2)
            return not marker[0].isdigit() or marker[:-1] == "1"
        return False

    def blocks(self, lines: list[str]) -> str:
        out: list[str] = []
        i = 0
        n = len(lines)
        while i < n:
            line = lines[i]
            if not line.strip():
                i += 1
                continue
            fence = FENCE.match(line)
            if fence:
                indent, mark, lang = len(fence.group(1)), fence.group(2), fence.group(3)
                body: list[str] = []
                i += 1
                while i < n and not re.match(rf"^ {{0,3}}{re.escape(mark[0])}{{{len(mark)},}}\s*$", lines[i]):
                    text = lines[i]
                    strip = min(indent, len(text) - len(text.lstrip(" ")))
                    body.append(text[strip:])
                    i += 1
                i += 1
                out.append(self.code_block(lang.lower(), "\n".join(body)))
                continue
            heading = HEADING.match(line)
            if heading:
                out.append(self.heading(len(heading.group(1)), heading.group(2)))
                i += 1
                continue
            if HR.match(line):
                out.append("<hr />")
                i += 1
                continue
            if line.lstrip().startswith(">"):
                quote: list[str] = []
                while i < n and lines[i].strip() and (lines[i].lstrip().startswith(">") or quote):
                    text = lines[i].lstrip()
                    if text.startswith(">"):
                        text = text[1:]
                        if text.startswith(" "):
                            text = text[1:]
                    elif self.starts_block(lines[i]):
                        break
                    quote.append(text)
                    i += 1
                out.append(f"<blockquote>{self.blocks(quote)}</blockquote>")
                continue
            if "|" in line and i + 1 < n and TABLE_RULE.match(lines[i + 1]) and "-" in lines[i + 1]:
                rows = [line, lines[i + 1]]
                i += 2
                while i < n and lines[i].strip() and "|" in lines[i]:
                    rows.append(lines[i])
                    i += 1
                out.append(self.table(rows))
                continue
            item = LIST_ITEM.match(line)
            if item and len(item.group(1)) < 4 and (item.group(4).strip() or True):
                i = self.list_block(lines, i, out)
                continue
            para = [line.strip()]
            i += 1
            while i < n and lines[i].strip() and not self.starts_block(lines[i]):
                if "|" in lines[i] and i + 1 < n and TABLE_RULE.match(lines[i + 1]) and "-" in lines[i + 1]:
                    break
                para.append(lines[i].strip())
                i += 1
            text = "\n".join(para)
            proof = re.match(r"^(Proof|Tests?|Evidence|Code):\s*", text)
            if proof:
                label = {"Proof": "Where this is proven", "Test": "Tests", "Tests": "Tests",
                         "Evidence": "Evidence", "Code": "Code"}[proof.group(1)]
                out.append(
                    f'<details class="prose-proof"><summary><span class="mono">{label}</span>'
                    f'<span class="prose-proof__hint">in the source</span></summary>'
                    f"<p>{self.inline(text[proof.end():])}</p></details>"
                )
                continue
            out.append(f"<p>{self.inline(text)}</p>")
        return "\n".join(out)

    def list_block(self, lines: list[str], i: int, out: list[str]) -> int:
        first = LIST_ITEM.match(lines[i])
        base = len(first.group(1))
        ordered = first.group(2)[0].isdigit()
        start = int(first.group(2)[:-1]) if ordered else 1
        items: list[list[str]] = []
        loose = False
        n = len(lines)
        current: list[str] = []
        content_indent = 0
        saw_blank = False
        while i < n:
            line = lines[i]
            match = LIST_ITEM.match(line)
            if match and len(match.group(1)) == base and match.group(2)[0].isdigit() == ordered:
                if current:
                    items.append(current)
                    if saw_blank:
                        loose = True
                marker = match.group(2)
                gap = match.group(3)
                content_indent = base + len(marker) + (len(gap) if 0 < len(gap) <= 4 else 1)
                current = [match.group(4)]
                saw_blank = False
                i += 1
                continue
            if not line.strip():
                j = i + 1
                while j < n and not lines[j].strip():
                    j += 1
                if j >= n:
                    break
                nxt = lines[j]
                indent = len(nxt) - len(nxt.lstrip(" "))
                nxt_item = LIST_ITEM.match(nxt)
                if indent > base and indent >= min(content_indent, base + 2):
                    current.append("")
                    saw_blank = True
                    i += 1
                    continue
                if nxt_item and len(nxt_item.group(1)) == base and nxt_item.group(2)[0].isdigit() == ordered:
                    saw_blank = True
                    i += 1
                    continue
                break
            indent = len(line) - len(line.lstrip(" "))
            if indent > base:
                strip = min(indent, content_indent)
                current.append(line[strip:])
                i += 1
                continue
            if saw_blank or self.starts_block(line):
                break
            current.append(line.strip())
            i += 1
        if current:
            items.append(current)
        tag = "ol" if ordered else "ul"
        attrs = f' start="{start}"' if ordered and start != 1 else ""
        for body in items:
            if any(not text.strip() for text in body[1:]):
                loose = True
        long_items = sum(1 for body in items if len(" ".join(body)) > 160)
        if loose or (len(items) > 1 and long_items * 2 >= len(items)):
            attrs += ' class="prose-list--rows"'
        html = [f"<{tag}{attrs}>"]
        for body in items:
            inner = self.blocks(body)
            if not loose and inner.startswith("<p>"):
                end = inner.find("</p>")
                inner = inner[3:end] + inner[end + 4:]
            task = re.match(r"^\[( |x|X)\]\s", inner)
            if task:
                box = "☑" if task.group(1).lower() == "x" else "☐"
                inner = f'<span class="prose-task">{box}</span> ' + inner[task.end():]
            html.append(f"<li>{inner}</li>")
        html.append(f"</{tag}>")
        out.append("".join(html))
        return i


def render(markdown: str, doc_path: str, known_docs: set[str]) -> dict:
    lines = markdown.replace("\t", "    ").replace("\r\n", "\n").split("\n")
    title = ""
    for idx, line in enumerate(lines):
        match = HEADING.match(line)
        if match and len(match.group(1)) == 1:
            title = plain(match.group(2))
            lines = lines[:idx] + lines[idx + 1:]
            break
        if line.strip():
            break
    renderer = Renderer(doc_path, known_docs)
    html = renderer.blocks(lines)
    parts = re.split(r"(?=<h2 id=)", html)
    wrapped = []
    if parts and parts[0].strip():
        wrapped.append(f'<div class="prose-intro">{parts[0]}</div>')
    for part in parts[1:]:
        wrapped.append(f'<section class="prose-section">{part}</section>')
    html = "\n".join(wrapped)
    words = len(re.sub(r"<[^>]+>", " ", html).split())
    summary = ""
    in_fence = False
    para: list[str] = []
    for line in lines:
        if FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if not line.strip():
            if para:
                break
            continue
        if not para and (HEADING.match(line) or LIST_ITEM.match(line) or line.lstrip().startswith(("|", ">"))):
            continue
        para.append(line.strip())
    summary = plain(" ".join(para))
    return {
        "title": title,
        "html": html,
        "summary": summary,
        "headings": renderer.headings,
        "links": renderer.links_out,
        "words": words,
    }
