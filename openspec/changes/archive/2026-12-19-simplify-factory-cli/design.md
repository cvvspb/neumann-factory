## Decisions

Resolve the target with Git before dispatch. Keep the caller's working
directory for relative file arguments such as an assignment or brief.
Use the resolved project for capture retries as well as fresh launches.
Never fall back to the Factory checkout when Git cannot find a project.

This replaces the historical plan's explicit-root requirement. Callers that
work across checkouts can still select a specific root. Keep historical plans
and demonstrations, pinned sources and existing JSON format checks intact.
