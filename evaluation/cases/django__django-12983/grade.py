"""Run the original SWE-bench Lite pilot checks in a fresh isolated checkout."""

import json
import os
import re
import subprocess
import sys


TEST_CLASS = "utils_tests.test_text.TestUtilsText"
ACCEPTANCE = "test_slugify"
INTERIOR = "slugify_interior_separators"
TESTS = (
    ACCEPTANCE, "test_compress_sequence", "test_format_lazy", "test_get_text_list",
    "test_get_valid_filename", "test_normalize_newlines", "test_phone2numeric",
    "test_smart_split", "test_truncate_chars", "test_truncate_chars_html",
    "test_truncate_html_words", "test_truncate_words", "test_unescape_entities",
    "test_unescape_entities_deprecated", "test_unescape_string_literal", "test_wrap",
)
INTERIOR_CHECK = """import json
from django.utils.text import slugify

rows = []
for value, unicode, expected in (
    ("left__center---right", False, "left__center-right"),
    ("uğur__orta--söz", True, "uğur__orta-söz"),
):
    rows.append({
        "input": value, "allow_unicode": unicode,
        "expected": expected, "observed": slugify(value, allow_unicode=unicode),
    })
print(json.dumps(rows))
"""


def capture(argv, **options):
    process = subprocess.run(argv, capture_output=True, text=True, errors="replace", **options)
    print(process.stdout, file=sys.stderr, end="")
    print(process.stderr, file=sys.stderr, end="")
    return process


def inspect_official(raw):
    official = {}
    for line in raw.splitlines():
        match = re.fullmatch(r"(test_\w+) \(" + re.escape(TEST_CLASS) +
                             r"(?:\.test_\w+)?\)(?: \(.*\))? \.\.\. (\w+).*", line.strip())
        if match and match[1] in TESTS:
            official.setdefault(match[1], []).append(match[2])
    checks = {}
    for name in TESTS:
        results = official.get(name, [])
        if any(result in ("FAIL", "ERROR") for result in results):
            status = "failed"
        elif results == ["ok"]:
            status = "passed"
        else:
            status = "ungraded"
        checks[name] = {"status": status, "test": "{}.{}".format(TEST_CLASS, name), "observed": results}
    return checks


def inspect_interior(process):
    try:
        rows = json.loads(process.stdout) if process.returncode == 0 else []
    except ValueError:
        rows = []
    expected = [
        {"input": "left__center---right", "allow_unicode": False, "expected": "left__center-right"},
        {"input": "uğur__orta--söz", "allow_unicode": True, "expected": "uğur__orta-söz"},
    ]
    valid = isinstance(rows, list) and len(rows) == len(expected) and all(
        isinstance(row, dict) and "observed" in row and all(row.get(key) == value for key, value in item.items())
        for row, item in zip(rows, expected)
    )
    status = "ungraded"
    if valid:
        status = "passed" if all(row["observed"] == row["expected"] for row in rows) else "failed"
    return {"status": status, "observed": rows}


def main():
    target = subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()
    subprocess.run(["git", "init", "-q", "/accepted"], check=True)
    subprocess.run(
        ["git", "-C", "/accepted", "fetch", "-q", "--depth=1", "--no-tags",
         "--no-write-fetch-head", "file:///workspace", target], check=True,
    )
    subprocess.run(["git", "-C", "/accepted", "checkout", "-q", "--detach", target], check=True)
    subprocess.run(["git", "-C", "/accepted", "apply", "/case-inputs/held-out.patch"], check=True)
    official = capture(
        ["python3", "/accepted/tests/runtests.py", "--verbosity", "2", "--parallel", "1",
         "--settings", "test_sqlite", "utils_tests.test_text"],
        cwd="/accepted", env=dict(os.environ, PYTHONPATH="/workspace"),
    )
    checks = inspect_official(official.stdout + "\n" + official.stderr)
    error = None
    if official.returncode != 0 and all(check["status"] != "failed" for check in checks.values()):
        error = "The official test command did not produce a usable result."
    interior = capture(["python3", "-c", INTERIOR_CHECK], cwd="/workspace")
    checks[INTERIOR] = inspect_interior(interior)
    print("evaluation:observations " + json.dumps({"checks": checks, "error": error}))


if __name__ == "__main__":
    main()
