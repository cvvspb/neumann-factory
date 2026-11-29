# Pinned upstream grading

The scored case registrations bind the bytes used in replay. Briefs, gold
patches, test lists and grading bundles come from the task revisions in the
accepted [fixture manifest](../../../openspec/changes/archive/2026-11-29-extend-delivery-evaluation-pilot/fixtures.json).
Each registration stores the raw registry manifest so the image manifest
digest and OCI config digest can be checked offline. Docker can expose
either digest as its local image ID, depending on its image store.

The `django/harness/` files come byte for byte from SWE-bench v4.1.0,
commit `726c5461e2ef52d83cf1ea2107870a8bb3328d57`:

| Staged file | Upstream path |
| --- | --- |
| `constants.py` | `swebench/harness/constants/__init__.py` |
| `grading.py` | `swebench/harness/grading.py` |
| `log_parsers.py` | `swebench/harness/log_parsers/python.py` |
| `run_evaluation.py` | `swebench/harness/run_evaluation.py` |

Django fixtures use their published `eval.sh` and the pinned harness's Django
result parser and pass-and-fail resolution. Ansible fixtures use SWE-bench
Pro V2's published `tests/test.sh` and its companion files from commit
`66f92766bba642462d4bbe5479e83f91f9211862`. The `django.py` and
`ansible.py` adapters stage inputs and capture upstream evidence.
