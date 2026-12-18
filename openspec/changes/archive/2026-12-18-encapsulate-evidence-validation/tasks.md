## 1. Characterise the current helper

- [x] 1.1 Reuse the temporary Git fixtures in `tests/test_factory.py`. Fill gaps for reruns, superseded citations, ordered tamper diagnostics and persisted recovery. Run the [acceptance examples](proposal.md#acceptance-examples) against the unchanged helper and record the results.

## 2. Extract and compare

- [x] 2.1 Move validation behind the [two operations](design.md#two-read-only-operations). Review both call sites against the design criterion and rerun the same cases with unchanged assertions.
- [x] 2.2 Compare diagnostics, exit codes and saved state with the baseline. Run `python3 -m unittest discover -s tests -v` and `pnpm spec validate --all --strict`.
