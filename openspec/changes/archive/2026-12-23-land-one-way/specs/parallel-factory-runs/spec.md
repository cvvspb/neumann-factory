## MODIFIED Requirements

### Requirement: Land linearly on Neumann Factory main

Every landing on Neumann Factory's `main` SHALL use `tools/land.py`. It lands a
completed run, the accepted specs of one change or edits to the root README. It
SHALL advance the branch only by fast-forwarding to the exact checked candidate.
The candidate SHALL descend from the recorded target tip and introduce zero merge
commits. Before the update, the script SHALL confirm under the shared branch lock
that the target is still at the recorded tip.

#### Scenario: The verified feature and main have diverged

- **WHEN** the Coordinator prepares a verified linear feature for landing
- **THEN** the script rebases the feature commits onto the recorded target tip in a detached worktree, and the Coordinator checks the resulting committed candidate
- **AND** the original feature branch remains at the verified source revision through landing and evidence preservation
- **AND** the script records the source and landed revisions

#### Scenario: The source has a merge absent from main

- **WHEN** a delivery or a README landing would replay a range containing a merge commit that is absent from the target
- **THEN** the script refuses, names the problem and leaves the feature worktree and source revision for resolution

#### Scenario: The Designer is asked to land specs from a mixed feature branch

- **WHEN** the user explicitly requests a spec-only landing and the feature history outside the target includes other work or merge commits
- **THEN** the script prepares one commit on the recorded target tip that contains only the named change's folder, exactly as committed at the feature tip
- **AND** the full configured checks run on that candidate, and the feature branch and worktree stay for delivery
- **AND** the script refuses uncommitted edits to that folder, and a folder that changed on the target since the branch left it
- **AND** if the target already has that exact folder, the script says so and lands nothing

#### Scenario: A checked candidate contains a new merge commit

- **WHEN** the candidate introduces a merge commit beyond the recorded target tip
- **THEN** the landing procedure rejects it and leaves the target at its current
  revision
- **AND** merge commits already reachable from the recorded target tip do not
  prevent a linear candidate from landing

#### Scenario: A change fits no kind of landing

- **WHEN** someone wants to land work that is neither a completed run, one spec change nor edits to the root README alone
- **THEN** the script refuses and the work needs a run

### Requirement: Check only the diff and links for a README-only landing

For a clean linear candidate whose incoming changes consist solely of edits to the
root `README.md`, `tools/land.py` SHALL require only a Git diff check and a local
README link check. It SHALL keep the shared update safeguards. Run verification and
consumer project checks SHALL remain unchanged.

#### Scenario: Land a README edit

- **WHEN** the incoming history and nonempty diff from the recorded tip change only the root README text
- **THEN** the landing checks the diff and committed README links without running unit tests, installing dependencies or invoking OpenSpec
- **AND** only the exact passing candidate can advance the branch under the existing lock

#### Scenario: Reject broken references or whitespace

- **WHEN** a local target or Markdown heading is missing or the incoming diff fails the Git whitespace check
- **THEN** the check identifies the problem and blocks landing even if the ordinary suite would pass

#### Scenario: Preserve normal scope

- **WHEN** a README landing contains an edit to a nested README or another file, or includes a non-README change earlier in its incoming history
- **THEN** the script refuses it, even when the last commit only edits the root README

#### Scenario: Rebuild on a new tip

- **WHEN** the target moves after preparation
- **THEN** the previous result cannot authorize landing, and a new candidate on the new tip gets its own checks

### Requirement: Automate repository-local delivery to main

For Neumann Factory deliveries, a repository-local script SHALL automate
preparation, checked local landing, evidence archival and cleanup. The
Coordinator SHALL retain responsibility for checking the exact combined
result, scope decisions and getting conflicts resolved. The reusable Factory CLI,
run lifecycle and consumer project configuration SHALL remain independent
of this script.

#### Scenario: Prepare an isolated candidate for a completed delivery

- **WHEN** the Coordinator chooses to land a fully verified change
- **THEN** the script checks the completed run, clean source worktree, dedicated feature branch, verified commit and history against the intended local target. It finds the base commit and every other run in the feature checkout itself
- **AND** it prepares the linear candidate on the recorded main tip in a detached worktree without moving the feature branch, automates OpenSpec sync and archival for each delivered change and shows the commits on main that the Verifier did not see
- **AND** a completed intermediate run by itself never triggers landing or cleanup

#### Scenario: Identify the active Factory change from a completed delivery

- **WHEN** a completed run is ready to land
- **THEN** the script archives each active OpenSpec change whose proposal the agreement cites, after confirming that it matches the verified feature
- **AND** a delivery that cites no active change lands without an archive step, and the script says so

#### Scenario: Review interactions before the update

- **WHEN** the Coordinator reviews a prepared candidate, including a clean rebase
- **THEN** the Coordinator instructions require comparing the verified change, intervening target changes and combined diff, checking interactions and lost behaviour against both accepted scopes, and exercising plausible failures with focused tests where useful
- **AND** the Coordinator may finish a rebase conflict in the detached candidate when keeping both sides unchanged resolves it, hands any other in-scope problem to a Builder in another run, and stops for a user decision if the accepted behaviours conflict
- **AND** a moved target alone does not trigger an extra Verifier session, while a resolution that changes the verified feature result still requires fresh feature checks and a fresh verdict under the existing delivery rules

#### Scenario: Advance only to the reviewed and checked result

- **WHEN** the Coordinator names the full ID of the prepared candidate to `land`
- **THEN** the script runs every required project check outside the shared branch lock and preserves the commands, outputs, results, clean checkout observations and exact identities for each attempt
- **AND** it advances a clean local main only by fast-forward to that exact passing commit after checking the expected tip, ancestry and absence of incoming merge commits under the shared lock
- **AND** source drift, changed candidates, unresolved conflicts, incomplete or failed checks, or unsafe prerequisites prevent the update and preserve the evidence and work for inspection

#### Scenario: Another delivery wins the race

- **WHEN** the shared target has advanced since preparation
- **THEN** the script leaves main untouched, releases any lock it owns and supports preparing against the updated tip, naming the new candidate and running all required checks
- **AND** it never applies stale approval or check results to a different candidate

#### Scenario: Preserve evidence and clean up after landing

- **WHEN** the target contains the recorded landing
- **THEN** the script records the correspondence between verified source and landing, preserves the records of every run in the feature checkout and original commits absent from the landed history, and confirms the external archive before removing the feature worktree
- **AND** it removes only clean owned worktrees and deletes only the unused dedicated local feature branch still at the verified tip, without forced removal or changes to other work
- **AND** a failed archive or cleanup reports the successful landing separately, preserves remaining work and allows safe recovery without repeating the update

#### Scenario: Keep the reusable workflow independent

- **WHEN** a consumer project delivers using its own conventions
- **THEN** no new Factory CLI command, configuration, extra verification stage or consumer-specific Git policy is required
- **AND** the guide names what a safe update of a shared branch needs and refers to the script only for Neumann Factory

#### Scenario: Name another commit

- **WHEN** the Coordinator names a commit other than the prepared candidate
- **THEN** the script refuses before running any check
- **AND** it asks for no written review

#### Scenario: Keep the evidence of a landing without a run

- **WHEN** the script lands specs or README edits
- **THEN** it saves the request, the check results and the source and landed revisions in the external archive, outside `.agent/runs/`
- **AND** after a README landing it preserves original commits absent from the landed history, then removes the clean worktree and the unused branch
- **AND** it refuses a README landing from a checkout that holds runs
