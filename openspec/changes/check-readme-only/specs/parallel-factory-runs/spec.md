## ADDED Requirements

### Requirement: Check only the diff and links for a README-only landing

For Neumann Factory's local main, a clean linear candidate whose incoming
changes consist solely of edits to the root `README.md` SHALL require only
a Git diff check and a local README link check for landing. The procedure
SHALL record the selection against the current tip and candidate and keep
the shared update safeguards. Run verification and consumer project checks
SHALL remain unchanged.

#### Scenario: Land a README edit

- **WHEN** the incoming history and nonempty diff from the recorded tip change only the root README text
- **THEN** the landing checks the diff and committed README links without running unit tests, installing dependencies or invoking OpenSpec
- **AND** only the exact passing candidate can advance the branch under the existing lock

#### Scenario: Reject broken references or whitespace

- **WHEN** a local target or Markdown heading is missing or the incoming diff fails the Git whitespace check
- **THEN** the check identifies the problem and blocks landing even if the ordinary suite would pass

#### Scenario: Preserve normal scope

- **WHEN** a candidate edits a nested README, another file, or includes a non-README change earlier in its incoming history
- **THEN** the full required checks still apply even when the last commit only edits the root README

#### Scenario: Rebuild on a new tip

- **WHEN** the target moves after check selection
- **THEN** the previous result cannot authorize landing and the procedure reselects and reruns checks against the new tip
