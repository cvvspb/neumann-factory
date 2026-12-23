"""Check the local links in the committed root README. tools/land.py runs this in the candidate of a README landing.

It runs under `python -I`, so no file beside it or on PYTHONPATH can replace a standard-library module.
"""
import posixpath
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit

# Inline links and images, and reference definitions. Allow angle-bracket
# destinations, a title after the destination, and parentheses in filenames.
LINK = re.compile(r"(?:\]\(|^ {0,3}\[([^]]+)\]:)\s*(?:<([^>]+)>|((?:[^\s()]|\([^()]*\))+))")


def git(*args):
    return subprocess.check_output(["git", *args]).decode()


def prose(markdown):
    """Exclude fenced examples from both link and heading discovery."""
    fence = None
    for number, line in enumerate(markdown.splitlines(), 1):
        marker = re.match(r" {0,3}(```+|~~~+)", line)
        if fence:
            if marker and marker[1].startswith(fence) and not line[marker.end():].strip():
                fence = None
        elif marker:
            fence = marker[1]
        elif not line.startswith(("    ", "\t")):
            yield number, line


def headings(markdown):
    anchors = set()
    for _, line in prose(markdown):
        heading = re.match(r" {0,3}#{1,6}\s+(.+)", line)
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
    definitions = set()
    uses = []
    for number, line in prose(readme):
        line = re.sub(r"(`+).*?\1", "", line)
        for match in LINK.finditer(line):
            if match[1]:
                definitions.add(match[1].casefold())
            yield number, match[2] or match[3]
        for label, key in re.findall(r"\[([^]]+)\]\[([^]]*)\]", line):
            uses.append((number, key or label))
    for number, key in uses:
        if key.casefold() not in definitions:
            raise ValueError(f"README.md:{number}: missing reference [{key}]")


def check_links():
    """Return the number of local links. A link has to lead to a committed file, as an ignored one stays behind."""
    paths = set(git("ls-tree", "-rtz", "--name-only", "HEAD").split("\0"))
    readme = git("cat-file", "blob", "HEAD:README.md")
    if "\0" in readme:
        raise ValueError("README.md must be text.")
    anchors = {}
    errors = []
    count = 0
    for number, destination in references(readme):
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
