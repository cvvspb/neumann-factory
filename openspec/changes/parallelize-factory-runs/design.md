## Worktree placement

Use the primary project checkout as the anchor. Ignore `/.worktrees/` in the
project's `.gitignore` and create each worktree on its own feature branch
from an explicit base commit that contains its accepted inputs. Use a unique,
readable change slug and keep the path through pauses and resumes. If
project tooling cannot exclude the local directory, use an explicitly chosen
external path. For self-hosting, run the helper from a stable checkout that
matches the framework pin.

## Integration and cleanup

Each run's Coordinator owns its state and returns a verified branch tip.
Before the runs start, name one of their Coordinators as the integration
owner. That Coordinator integrates into the shared target branch one change
at a time. Check the combined candidate before advancing the target. If
integration conflicts or checks fail, retain the worktree and resolve the
problem before advancing the target.

After integration, confirm the run is complete, the verified change is on
the target branch, the workers have stopped and the worktree is clean.
Record the target commit that contains the change, including after a squash
or rebase. Copy `.agent/runs/<run-id>/` to
`~/.local/share/neumann-factory/archive/<project-id>/.agent/runs/<run-id>/`
before running plain `git worktree remove <path>`. If a prerequisite is
missing or Git refuses removal, keep the worktree and report the reason.
