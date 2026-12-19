"""Check a README-only landing. Exit 3 means the full project checks apply."""
import argparse
import posixpath
import re
import subprocess
import sys
from urllib.parse import unquote, urlsplit


FULL_CHECKS = 3


def git(*args):
    return subprocess.check_output(["git", *args])


def check_checkout(tip, candidate):
    if git("rev-parse", "--verify", "refs/heads/main").strip().decode() != tip:
        raise ValueError("Local main differs from the recorded tip. Rebuild and recheck.")
    if (git("rev-parse", "--verify", "HEAD").strip().decode() != candidate
            or git("status", "--porcelain=v1", "--untracked-files=all")):
        raise ValueError("Expected a clean checkout at the recorded candidate.")


def readme_only(tip, candidate):
    incoming = f"{tip}..{candidate}"
    git("merge-base", "--is-ancestor", tip, candidate)
    if git("rev-list", "-1", "--merges", incoming):
        raise ValueError("The candidate introduces a merge commit.")
    # Inspect each commit too. A net diff hides changes that were reverted.
    changes = git("diff", "--no-renames", "--name-only", "-z", tip, candidate, "--")
    if changes != b"README.md\0":
        return False
    history = git("log", "--format=", "--raw", "-z", "--no-renames", incoming, "--")
    # Git's raw records include old/new modes, blob IDs, status and the exact path.
    edit = rb":100644 100644 [0-9a-f]+ [0-9a-f]+ M\0README\.md\0"
    return re.fullmatch(rb"(?:" + edit + rb")+", history) is not None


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


# Inline links and images, and reference definitions. Allow angle-bracket
# destinations, a title after the destination, and parentheses in filenames.
LINK = re.compile(r"(?:\]\(|^ {0,3}\[([^]]+)\]:)\s*(?:<([^>]+)>|((?:[^\s()]|\([^()]*\))+))")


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


def check_links(candidate):
    paths = set(git("ls-tree", "-rtz", "--name-only", candidate).decode().split("\0"))
    readme = git("cat-file", "blob", f"{candidate}:README.md").decode()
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
                anchors[path] = headings(git("cat-file", "blob", f"{candidate}:{path}").decode())
            if fragment not in anchors[path]:
                errors.append(f"README.md:{number}: missing heading {destination}")
    if errors:
        raise ValueError("\n".join(errors))
    print(f"README.md: {count} local links checked.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("expected_tip")
    parser.add_argument("candidate")
    args = parser.parse_args()
    tip, candidate = args.expected_tip, args.candidate
    print(f"Checking {tip}..{candidate}", flush=True)
    try:
        check_checkout(tip, candidate)
        if not readme_only(tip, candidate):
            print("Full project checks required. The range is not an edit to README.md alone.")
            return FULL_CHECKS
        print("Only README.md changed. Skipping unit and OpenSpec checks.")
        print(f"git diff --check {tip} {candidate}", flush=True)
        subprocess.run(["git", "diff", "--check", tip, candidate, "--"], check=True)
        check_links(candidate)
        check_checkout(tip, candidate)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 1
    print(f"README checks passed for {candidate}.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
