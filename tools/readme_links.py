"""Check the local links in the committed root README. tools/land.py runs this in the candidate of a README landing.

It runs under `python -I`, so no file beside it or on PYTHONPATH can replace a standard-library module.
"""
import posixpath
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

# Inline links and images, and reference definitions. Allow a destination on the next line or in angle brackets,
# a title after it, and parentheses in filenames.
LINK = re.compile(r"(?:\]\(|^ {0,3}\[([^]]+)\]:)\s*(?:<([^>\n]+)>|((?:[^\s()]|\([^()\n]*\))+))", re.MULTILINE)
# A code span, or an escaped character that cannot start one.
CODE = re.compile(r"\\[\\`]|(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)", re.DOTALL)

# What a line can start, after the quotes and list items that hold it.
QUOTE = re.compile(r" {0,3}> ?")
ITEM = re.compile(r" {0,3}(?:[-+*]|(\d{1,9})[.)])(?= |$)")
HEADING = re.compile(r" {0,3}#{1,6}(?: |$)")
RULE = re.compile(r" {0,3}([-*_])(?: *\1){2,} *$")
UNDERLINE = re.compile(r" {0,3}(?:=+|-+) *$")
FENCE = re.compile(r" {0,3}(`{3,}(?=[^`]*$)|~{3,})")
TABLE = re.compile(r" {0,3}\|? *:?-+:? *(?:\| *:?-+:? *)*\|? *$")
BLANK = re.compile(r"^ *$")
# HTML that can follow a paragraph, each with its end. A line with any other lone tag starts HTML after a blank line.
HTML = [(re.compile(" {0,3}" + start, re.IGNORECASE), end) for start, end in (
    (r"<(?:script|pre|style|textarea)(?:[ >]|$)", re.compile(r"</(?:script|pre|style|textarea)>", re.IGNORECASE)),
    (r"<!--", re.compile(r"-->")), (r"<\?", re.compile(r"\?>")), (r"<![a-z]", re.compile(r">")),
    (r"<!\[CDATA\[", re.compile(r"\]\]>")),
    (r"</?(?:address|article|aside|base|basefont|blockquote|body|caption|center|col|colgroup|dd|details|dialog|dir|div"
     r"|dl|dt|fieldset|figcaption|figure|footer|form|frame|frameset|h[1-6]|head|header|hr|html|iframe|legend|li|link"
     r"|main|menu|menuitem|nav|noframes|ol|optgroup|option|p|param|search|section|summary|table|tbody|td|tfoot|th"
     r"|thead|title|tr|track|ul)(?: |/?>|$)", BLANK))]
TAG = re.compile(r""" {0,3}</?[a-z][a-z0-9-]*(?: +[\w:.-]+(?: *= *(?:"[^"]*"|'[^']*'|[^ "'=<>`]+))?)* */?> *$""",
                 re.IGNORECASE)


def git(*args):
    return subprocess.check_output(["git", *args]).decode()


def cells(row):
    return re.split(r"(?<!\\)\|", re.sub(r"^\||(?<!\\)\|$", "", row.strip()))


def blocks(markdown):
    """Return the first line number and the text of each block, and whether its headings and definitions count.

    A link or code span can go on in the next line, but not in the next block. Closed fences and indented code are left
    out. An unclosed fence, HTML and table cells are searched for links, but their headings and definitions do not count.
    Backticks in an unclosed fence or HTML make no code span, so they are blanked and hide no link.
    """
    found, block, kind = [], [], None
    holders, bare = [], False  # The open quotes, as 0, and list items, as the width of their indentation.
    for number, line in enumerate(re.split(r"\r\n?|\n", markdown.expandtabs(4)), 1):
        depth = 0
        for width in holders:
            quote = QUOTE.match(line)
            if not (quote if width == 0 else not line[:width].strip()):
                break
            line = line[width or quote.end():]
            depth += 1
        closed = depth < len(holders)
        if bare and not closed and BLANK.match(line):
            holders.pop()  # An item with nothing beside or right below its marker is empty.
        bare = False
        if closed and kind != "paragraph":
            kind = None
        if kind == "fence":
            marker = FENCE.match(line)
            if marker and marker[1].startswith(fence) and not line[marker.end():].strip():
                found.pop()
                kind = None
            else:
                block.append(line.replace("`", " "))
            continue
        if kind == "html":
            block.append(line.replace("`", " "))
            kind = None if end.search(line) else kind
            continue

        inside, opened = kind == "paragraph" and not closed, []
        while not RULE.match(line) and not (inside and UNDERLINE.match(line)):
            quote, item = QUOTE.match(line), ITEM.match(line)
            if quote:
                opened.append(0)
                line = line[quote.end():]
            elif item:
                text = line[item.end():]
                if inside and (not text.strip() or int(item[1] or 1) != 1):
                    break  # Such an item cannot follow a paragraph without a blank line.
                gap = len(text) - len(text.lstrip())
                bare = not text.strip()
                opened.append(item.end() + (1 if bare or gap > 4 else gap))
                line = line[opened[-1]:]
            else:
                break
            inside = False

        goes_on = kind == "paragraph" and not opened
        marker = FENCE.match(line)
        end = next((end for start, end in HTML if start.match(line)), not goes_on and TAG.match(line) and BLANK)
        alone = (BLANK.match(line) or RULE.match(line) or HEADING.match(line) or marker or end
                 or (inside and UNDERLINE.match(line)))
        if goes_on and not alone:
            if inside and TABLE.match(line) and len(cells(line)) == len(cells(block[-1])):
                kind = "table"
                found += [(number - 1, [cell], False) for cell in cells(block.pop())]
            else:
                block.append(line)  # Also without the marks of the quotes and items that hold the paragraph.
            continue
        holders = holders[:depth] + opened
        if kind == "table" and not opened and not alone:
            found += [(number, [cell], False) for cell in cells(line)]
            continue
        kind = None
        if marker:
            kind, fence, block = "fence", marker[1], []
            found.append((number + 1, block, False))
        elif end:
            kind, block = None if end.search(line) else "html", [line.replace("`", " ")]
            found.append((number, block, False))
        elif HEADING.match(line):
            found.append((number, [line], True))
        elif not alone and not line.startswith("    "):
            kind, block = "paragraph", [line]
            found.append((number, block, True))
    return [(number, "\n".join(lines), counts) for number, lines, counts in found]


def headings(markdown):
    anchors = set()
    for _, text, counts in blocks(markdown):
        heading = counts and re.match(r" {0,3}#{1,6} +(.+)", text)
        if heading:
            title = re.sub(r"\s+#+$", "", heading[1].strip())
            slug = re.sub(r"[^\w -]", "", title.lower()).replace(" ", "-")
            anchor = slug
            suffix = 0
            while anchor in anchors:
                suffix += 1
                anchor = f"{slug}-{suffix}"
            anchors.add(anchor)
    return anchors


def references(readme):
    """Return the line and destination of each link, and the line and label of each reference without a definition."""
    links, uses, definitions = [], [], set()
    for start, text, counts in blocks(readme):
        text = CODE.sub(lambda code: "\n" * code[0].count("\n"), text)
        for match in LINK.finditer(text):
            if match[1] and counts:
                definitions.add(" ".join(match[1].split()).casefold())
            links.append((start + text.count("\n", 0, match.start()), match[2] or match[3]))
        for match in re.finditer(r"\[([^]]+)\]\[([^]]*)\]", text):
            uses.append((start + text.count("\n", 0, match.start()), " ".join((match[2] or match[1]).split())))
    return links, [(number, label) for number, label in uses if label.casefold() not in definitions]


def check_links(name, paths, read):
    """Return the number of local links in a Markdown file. Each has to lead to one of the paths.

    Paths are relative to the root of the repository, and read returns the text of one.
    """
    markdown = read(name)
    if "\0" in markdown:
        raise ValueError(f"{name} must be text.")
    anchors = {}
    links, undefined = references(markdown)
    errors = [f"{name}:{number}: missing reference [{label}]" for number, label in undefined]
    count = 0
    for number, destination in links:
        url = urlsplit(destination)
        if url.scheme or url.netloc:
            continue
        path = posixpath.normpath(posixpath.join(posixpath.dirname(name), unquote(url.path))) if url.path else name
        fragment = unquote(url.fragment)
        count += 1
        if path != "." and path not in paths:
            errors.append(f"{name}:{number}: missing target {destination}")
        elif fragment and path.lower().endswith(".md"):
            if path not in anchors:
                anchors[path] = headings(read(path))
            if fragment not in anchors[path]:
                errors.append(f"{name}:{number}: missing heading {destination}")
    if errors:
        raise ValueError("\n".join(errors))
    return count


def check_readme():
    """Check the committed README. A link has to lead to a committed file, as an ignored one stays behind."""
    paths = set(git("ls-tree", "-rtz", "--name-only", "HEAD").split("\0"))
    return check_links("README.md", paths, lambda path: git("cat-file", "blob", f"HEAD:{path}"))


if __name__ == "__main__":
    try:
        print(f"README.md: {check_readme()} local links checked.")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
