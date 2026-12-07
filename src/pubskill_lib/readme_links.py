"""Check inline README links and a bounded subset of GitHub heading anchors."""

from functools import lru_cache
from html import unescape
import re
from urllib.parse import unquote, urlsplit


_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_HEADING = re.compile(r"^ {0,3}#{1,6}[ \t]+(.*)$")
_SETEXT = re.compile(r"^ {0,3}(?:=+|-+)[ \t]*$")
# Plain headings cover Unicode letters/digits, spaces and common punctuation.
# Inline markup, HTML and uncommon punctuation require a Markdown renderer.
_PLAIN = re.compile(r"[\w .,:;!?()'+/&#\-]+")
_INLINE_CODE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", re.DOTALL)
_RAW_BLOCK = re.compile(r"^ {0,3}<(pre|script|style|textarea)(?=[\s>])", re.I)
_LINK = re.compile(
    r"""(?<!\\)\[[^\[\]]*\]\(\s*(?:<(?P<angle>[^<>]*)>|(?P<bare>(?:[^\s()\\]|\([^\s()]*\))+))"""
    r"""(?:\s+(?:"[^"]*"|'[^']*'))?\s*\)"""
)
_HTML = re.compile(r"</?[A-Za-z][\w-]*(?:[\s/>]|$)")
# CommonMark block tags (type 6) may interrupt a paragraph. Other tags only
# introduce a type 7 block when the complete tag stands alone outside a paragraph.
_BLOCK_TAG = re.compile(
    r"</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|"
    r"details|dialog|dir|div|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|"
    r"head|header|hr|html|iframe|legend|li|link|main|menu|menuitem|nav|noframes|ol|optgroup|option|"
    r"p|param|search|section|summary|table|tbody|td|tfoot|th|thead|title|tr|track|ul)(?=\s|/?>|$)", re.I,
)
_TAG_NAME = r"[A-Za-z][A-Za-z0-9-]*"
_ATTRIBUTE = r"""[ \t]+[A-Za-z_:][\w.:-]*(?:[ \t]*=[ \t]*(?:'[^']*'|"[^"]*"|[^\s"'`=<>]+))?"""
_WHOLE_TAG = re.compile(rf"(?:<{_TAG_NAME}(?:{_ATTRIBUTE})*[ \t]*/?>|</{_TAG_NAME}[ \t]*>)[ \t]*")
_NESTED = re.compile(r"^\s*(?:(?:>\s*|(?:[-+*]|\d+[.)])\s+))+[ \t]*(?:#{1,6}(?:\s|$)|`{3}|~{3}|=+\s*$|-+\s*$)")


def _lines(text):
    """Yield Markdown outside literal blocks. None marks a region with unknown anchors."""
    fence = raw_end = ""
    comment = html_block = False
    lines = text.splitlines()
    frontmatter_end = 0
    if lines and lines[0].rstrip() == "---":
        frontmatter_end = next((i for i, s in enumerate(lines[1:], 2) if s.rstrip() in {"---", "..."}), 0)
    for number, line in enumerate(lines, 1):
        if number <= frontmatter_end:
            if number == 1:
                yield number, None
            continue
        if raw_end:
            if raw_end in line.lower():
                raw_end = ""
            continue
        if html_block:
            html_block = bool(line.strip())
            continue
        match = _FENCE.match(line)
        if fence:
            if match and match[1].startswith(fence) and not match[2].strip():
                fence = ""
            continue
        if not comment and match and not (match[1][0] == "`" and "`" in match[2]):
            fence = match[1]
            continue
        if not comment:
            start = line.lstrip(" ")
            if len(line) - len(start) <= 3:
                block = _RAW_BLOCK.match(line)
                if block:
                    raw_end = f"</{block[1].lower()}>"
                elif start.startswith("<![CDATA["):
                    raw_end = "]]>"
                elif start.startswith("<?"):
                    raw_end = "?>"
                elif start.startswith("<!") and not start.startswith("<!--"):
                    raw_end = ">"
                elif _BLOCK_TAG.match(start):
                    html_block = True
                elif _WHOLE_TAG.fullmatch(start):
                    previous = lines[number - 2] if number > 1 else ""
                    html_block = not previous.strip() or bool(_HEADING.match(previous) or _FENCE.match(previous))
                if raw_end or html_block:
                    if raw_end and raw_end in line.lower():
                        raw_end = ""
                    yield number, None
                    continue
        original = line
        visible = []
        while line:
            marker = "-->" if comment else "<!--"
            before, found, after = line.partition(marker)
            if not comment:
                visible.append(before)
            if not found:
                break
            comment = not comment
            line = after
        line = "".join(visible)
        if line.lstrip().startswith("#") and (original != line or line.startswith(("    ", "\t"))):
            # Formatting removed from the source can change block ownership.
            yield number, None
        elif not line.startswith(("    ", "\t")):
            yield number, line


def _link_lines(text):
    """Inspect inline links outside literal HTML and single- or multiline code spans."""
    lines = [""] * len(text.splitlines())
    for number, line in _lines(text):
        if line is not None:
            lines[number - 1] = line
    # Blank lines separate Markdown paragraphs. Preserve positions so every
    # finding still identifies the line that contains the original link.
    content = "\n".join(lines)
    blocks = re.split(r"(\n[ \t]*\n)", content)
    masked = (_INLINE_CODE.sub(lambda m: re.sub(r"[^\n]", " ", m[0]), block) for block in blocks)
    return "".join(masked).splitlines()


def _headings(path):
    """Return positively witnessed anchors and whether missing ones can be ruled out."""
    if path.suffix.lower() not in {".md", ".markdown"} or not path.is_file():
        return {}, False
    try:
        content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return {}, False
    anchors = {}  # Next candidate suffix for each occupied slug.
    complete = True
    for _, line in _lines(content):
        if line is None or _HTML.search(line) or _SETEXT.match(line) or _NESTED.match(line) or "[^" in line:
            complete = False
            continue
        match = _HEADING.match(line)
        if not match:
            continue
        title = re.sub(r"[ \t]+#+[ \t]*$", "", match[1]).strip()
        if not title:
            continue
        if line.startswith(" ") or not _PLAIN.fullmatch(title) or re.search(r"(?<!\w)_|_(?!\w)|&(?:#|\w)", title):
            complete = False
            continue
        slug = "".join(c for c in title.lower() if c.isalnum() or c in "_ -").replace(" ", "-")
        anchor = slug
        while anchor in anchors:
            anchors[slug] += 1
            anchor = f"{slug}-{anchors[slug]}"
        anchors[anchor] = 0
    return anchors, complete


def check_readme_links(target, readmes, sink):
    target = target.resolve()
    headings = lru_cache(maxsize=128)(_headings)
    for name in readmes:
        readme = target / name
        try:
            if not readme.exists():
                continue
            if not readme.resolve().is_relative_to(target) or not readme.is_file():
                sink.add("docs", "README is outside the local regular-file scope", name, "hmmm")
                continue
            text = readme.read_text(encoding="utf-8")
        except (OSError, UnicodeError, RuntimeError):
            sink.add("docs", "README links could not be read", name, "hmmm")
            continue
        for number, line in enumerate(_link_lines(text), 1):
            for match in _LINK.finditer(line):
                dest = match["angle"] or match["bare"] or ""
                where = f"{name}:{number}"
                try:
                    url = urlsplit(unescape(dest))
                    if url.scheme or url.netloc or url.path.startswith("/"):
                        continue
                    local = unquote(url.path, errors="strict")
                    fragment = unquote(url.fragment, errors="strict")
                    if local.startswith("/") or "\0" in local:
                        raise ValueError("invalid relative path")
                    resolved = (readme.parent / local).resolve() if local else readme.resolve()
                except (OSError, RuntimeError, ValueError):
                    sink.add("docs", f"README link could not be resolved: {dest}", where, "hmmm")
                    continue
                if not resolved.is_relative_to(target):
                    sink.add("docs", f"README link escapes repository: {dest}", where)
                elif not resolved.exists():
                    sink.add("docs", f"README links to {dest}", where)
                elif fragment:
                    known, complete = headings(resolved)
                    if fragment in known and not url.query:
                        continue
                    page_anchor = fragment.lower() in {"top", "readme"} or fragment.startswith("user-content-")
                    if not complete or url.query or page_anchor:
                        sink.add("docs", f"README anchor outside plain Markdown heading scope: {dest}", where, "hmmm")
                    else:
                        sink.add("docs", f"README links to missing heading: {dest}", where)
