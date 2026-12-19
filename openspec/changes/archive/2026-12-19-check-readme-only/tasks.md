## 1. Implementation

- [x] 1.1 Check the recorded range and validate the committed README diff and local links.
- [x] 1.2 Wire the selection and failure rules into the shared landing procedure and contributor instructions.

## 2. Verification

- [x] 2.1 Exercise the fast path, blocking failures, mixed histories and changed targets in temporary Git repositories.
- [x] 2.2 Run strict OpenSpec validation, the Python suite and Git whitespace checks for the policy change itself.

## Local replay

In a temporary clone, local main pointed to `f310eee` and the detached
checkout to `5653112`. With only Git on PATH, the new checker passed the
diff and all 14 local links in 0.17 seconds. This measures the checks alone.
It excludes checkout preparation and the branch update. No agents ran in
this fixture.

A second temporary clone exercised the documented branch lock and update.
Moving main and renaming a linked heading prevented the original update.
After rebasing, the checker reported the broken link. Correcting the link
allowed a fast-forward to the exact passing commit.

## Implementation verification

On `71720cc`, 205 unit tests, strict validation of the active change and
all 13 OpenSpec items, and the Git whitespace check passed. The checker
required the full checks for this policy change. These are local command
results, without a separate agent review.
