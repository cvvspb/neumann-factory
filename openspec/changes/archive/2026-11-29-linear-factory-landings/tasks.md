## 1. Landing procedure

- [x] 1.1 Document detached rebasing, spec-only preparation and the shared linear-history check.
- [x] 1.2 Update the Factory's workflow and contributor instructions.

## 2. Validation

- [x] 2.1 Exercise the documented Git recipe in temporary repositories for both roles, including target movement, conflicts and candidates with merge commits.
- [x] 2.2 Run strict OpenSpec validation for the change and all current specs.

The temporary Git fixtures covered a stale candidate and rebuild, new merge
commits at preparation and landing, a detached rebase conflict, a spec-only
rebase followed by delivery, and a path-limited spec landing with specs
already present. Both successful landing paths preserved the original feature
refs.
