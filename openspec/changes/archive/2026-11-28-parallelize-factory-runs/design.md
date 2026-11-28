## Worktree placement

Use the primary project checkout as the anchor. Ignore `/.worktrees/` in the
project's `.gitignore` and create each worktree on its own feature branch
from an explicit base commit that contains its accepted inputs. Use a unique,
readable change slug and keep the path through pauses and resumes. If
project tooling cannot exclude the local directory, use an explicitly chosen
external path. For self-hosting, run the helper from a stable checkout that
matches the framework pin.

## Integration and cleanup

Each feature Coordinator owns its run, merge and cleanup. Coordinators use
the shared target branch and its commit history to see what has landed.
Each prepares a combined candidate against a recorded target tip and runs
the required checks. Preparation and checks can happen in parallel.

Use one short, repository-local lock for updates to each shared target
branch. The first Coordinator to acquire the lock with a passing candidate
based on the current target tip can advance it. Recheck the target tip under
the lock. If it has advanced, release the lock, rebuild the candidate on the
new tip and rerun the checks. Keep the lock only for the tip check and update.

The Coordinator landing a change resolves conflicts within the scope of
both accepted changes and checks the combined result again. If the
resolution would change either feature's accepted behavior, ask the user
to decide before proceeding. Keep the worktree if integration is blocked.

After merging, each Coordinator confirms the run is complete, the verified
change is on the target branch, workers have stopped and the worktree is clean.
Record the target commit that contains the change, including after a squash
or rebase. Copy `.agent/runs/<run-id>/` to
`~/.local/share/neumann-factory/archive/<project-id>/.agent/runs/<run-id>/`
before running plain `git worktree remove <path>`. If a prerequisite is
missing or Git refuses removal, keep the worktree and report the reason.
