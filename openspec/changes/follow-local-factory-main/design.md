## Context

The project pin is shared through Git. Following local updates is a preference for one installation. Conflating those two would change other developers' behaviour.

## Decisions

Use `neumannFactory.versionPolicy` in the Factory checkout's local Git configuration. Setting it to `latest` selects the committed tip of `refs/heads/main` in that repository, even if another branch is checked out. Unsetting it restores existing behaviour. Do not fetch, pull or rewrite the project pin.

Use the resolved commit for launch, preflight comparison, framework snapshots and the run's fingerprint. Keep the actual project configuration covered by the input checks. A saved run takes its Factory revision from the run record, including during reconciliation. Preserve helper identity checks. If a matching helper is needed, give an actionable way to use the recorded revision.

## Scope

Keep the existing role settings precedence, project attachment format and verification gates. The internal implementation and test layout are delivery choices. Remote updating, installation management and changing the laptop's configuration are outside this code change.
