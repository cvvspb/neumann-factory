## 1. Update the workflow

- [x] 1.1 Document worktree creation before the first spec write, draft checkpoints, the Designer's acceptance commit and the procedure for explicitly requested spec-only merges.
- [x] 1.2 Document the revision-bound same-worktree transfer, Coordinator run startup and ownership in the roles, workflow, glossary and relevant guides.
- [x] 1.3 Document direct entry with a supplied feature worktree or a new worktree from an eligible target-branch base before run startup.

## 2. Verify takeover

- [x] 2.1 In a temporary Git repository, check isolation from a dirty primary checkout, the acceptance commit on the feature branch, a spec-only merge on explicit request and detection of a changed accepted file.
- [x] 2.2 Exercise a fresh Designer-to-Coordinator session and record the worktree, Designer's acceptance commit, run startup in the same checkout and ownership transfer. Document the session separately from fixture checks.
- [x] 2.3 Strictly validate the change with the project-local OpenSpec CLI.
- [x] 2.4 In a temporary Git repository, start directly from accepted specs on main and confirm the new feature worktree owns the run and the primary checkout is preserved.

## Live verification

The Designer committed acceptance and a fresh Coordinator started the run in
the same worktree. The local archive for `nf-5-designer-worktree-handoff`
contains the handoff record and captured results.

## Fixture verification

Separate temporary Git fixtures covered the optional spec-only merge,
binding-file drift and direct entry from `main` with local work in the
primary checkout. The same run archive contains both fixture scripts and logs.
