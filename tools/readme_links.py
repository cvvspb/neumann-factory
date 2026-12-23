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
CODE = re.compile(r"(?<![`\\])(`+)(?!`).*?(?<!`)\1(?!`)", re.DOTALL)
ONE_LINE = re.compile(r"\s*(?:#{1,6}\s|\||[-=*_][-=*_ ]*$)")  # A heading, table row or rule is a block of its own.
ITEM = re.compile(r"\s*(?:[-+*]|\d{1,9}[.)])\s")


def git(*args):
    return subprocess.check_output(["git", *args]).decode()


def blocks(markdown):
    """Yield the first line number and the text of each block, such as a paragraph or heading, but not code blocks.

    A link or code span can go on in the next line, but not in the next block.
    """
    fence, limit, start, block, quoted = None, 0, 0, [], False
    for number, line in enumerate([*markdown.splitlines(), ""], 1):
        indent = len(line.expandtabs(4)) - len(line.expandtabs(4).lstrip())
        marker = re.match(r"\s*(```+|~~~+)", line)
        if fence:
            if marker and marker[1].startswith(fence) and indent < limit and not line[marker.end():].strip():
                fence = None
            continue
        text = re.sub(r"^ {0,3}(?:> ?)+", "", line)
        indented_code = indent >= 4 and not block
        prose = text.strip() and not marker and not indented_code
        alone = ONE_LINE.match(text)
        if block and (not prose or alone or ITEM.match(text) or (text != line and not quoted)):
            yield start, "\n".join(block)
            block = []
        quoted = text != line
        if marker and not indented_code:
            fence, limit = marker[1], indent + 4
        elif prose and alone:
            yield number, text
        elif prose:
            start = start if block else number
            block.append(text)


def headings(markdown):
    anchors = set()
    for _, text in blocks(markdown):
        heading = re.match(r" {0,3}#{1,6}\s+(.+)", text)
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
    for start, text in blocks(readme):
        text = CODE.sub(lambda code: "\n" * code[0].count("\n"), text)
        for match in LINK.finditer(text):
            if match[1]:
                definitions.add(" ".join(match[1].split()).casefold())
            links.append((start + text.count("\n", 0, match.start()), match[2] or match[3]))
        for match in re.finditer(r"\[([^]]+)\]\[([^]]*)\]", text):
            uses.append((start + text.count("\n", 0, match.start()), " ".join((match[2] or match[1]).split())))
    return links, [(number, label) for number, label in uses if label.casefold() not in definitions]


def check_links():
    """Return the number of local links. A link has to lead to a committed file, as an ignored one stays behind."""
    paths = set(git("ls-tree", "-rtz", "--name-only", "HEAD").split("\0"))
    readme = git("cat-file", "blob", "HEAD:README.md")
    if "\0" in readme:
        raise ValueError("README.md must be text.")
    anchors = {}
    links, undefined = references(readme)
    errors = [f"README.md:{number}: missing reference [{label}]" for number, label in undefined]
    count = 0
    for number, destination in links:
        url = urlsplit(destination)
        if url.scheme or url.netloc:
            continue
        path = posixpath.normpath(unquote(url.path) or "README.md")
        fragment = unquote(url.fragment)
        count += 1
        if path != "." and path not in paths:
            errors.append(f"README.md:{number}: missing target {destination}")
        elif fragment and path.lower().endswith(".md"):
            if path not in anchors:
                anchors[path] = headings(git("cat-file", "blob", f"HEAD:{path}"))
            if fragment not in anchors[path]:
                errors.append(f"README.md:{number}: missing heading {destination}")
    if errors:
        raise ValueError("\n".join(errors))
    return count


if __name__ == "__main__":
    try:
        print(f"README.md: {check_links()} local links checked.")
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
