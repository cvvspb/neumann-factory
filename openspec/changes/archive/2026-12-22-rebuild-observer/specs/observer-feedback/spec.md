## ADDED Requirements

### Requirement: Review each finished run

In a project that turned the Observer on, the Factory SHALL have a fresh
Observer review each run that lands or is cancelled. It SHALL give the Observer
a readable brief made from the run's own records, and SHALL save the brief and
the answer. It SHALL ask for at most one new issue per run. The review SHALL NOT change the run, its evidence, the landing or
the project's files.

#### Scenario: A run lands after repairs

- **WHEN** a run lands after a check ran out of time and a Verifier found a defect
- **THEN** the brief holds the agreement, the timeline, the end of that check's output and the reports
- **AND** the brief remains available after the feature worktree is removed

#### Scenario: A run is cancelled

- **WHEN** the Coordinator cancels a run with a reason
- **THEN** the review covers that run and its reason

#### Scenario: The review fails

- **WHEN** the Observer cannot start, runs out of time or returns an answer that the Factory cannot read
- **THEN** the command prints the reason and keeps its own successful result
- **AND** the saved brief can be reviewed again on request, without an automatic retry

#### Scenario: Part of an answer is unusable

- **WHEN** an answer names an unknown issue, leaves out a part or is long
- **THEN** the Factory records the usable parts, shows the problem and keeps the whole answer

#### Scenario: The Observer is off

- **WHEN** a run finishes in a project that did not turn the Observer on
- **THEN** no brief is written and no session starts

### Requirement: Keep one list of issues

The Factory SHALL keep one local list of issues per project, shared by its
linked worktrees. An issue SHALL hold its occurrences by run, a suggestion, how
to tell whether the suggestion helped and the user's decisions. The Observer
SHALL see the list with each brief.

#### Scenario: The same problem returns

- **WHEN** a review finds a problem that is already on the list
- **THEN** the run is added to that issue
- **AND** reviewing the same run again does not count it twice
- **AND** the suggestion can improve while the issue is open, and stays as approved afterwards

#### Scenario: An ordinary run

- **WHEN** a run finishes without a problem worth a Factory change, including one where repairs fixed what the Verifier found
- **THEN** the review can end without an issue

#### Scenario: A fix did not hold

- **WHEN** a fixed problem returns in a run whose Factory contains the fix
- **THEN** the issue is open again with its earlier decisions
- **AND** a run on a Factory without the fix leaves the issue fixed

#### Scenario: Two runs land close together

- **WHEN** two reviews finish at the same time
- **THEN** the list holds the results of both

### Requirement: Raise issues in the landing message

The Coordinator SHALL tell the user about new, recurring and reopened issues
when it reports the end of a run, and SHALL stay silent when there are none.
Any agent and the user SHALL be able to read the list with one command.

#### Scenario: A review finds a new issue

- **WHEN** a landing ends with a new issue
- **THEN** the landing message names its ID, what happened and the suggestion in one or two lines
- **AND** the Coordinator does not start work on it

#### Scenario: A dismissed issue happens again

- **WHEN** a review adds an occurrence to an issue that the user dismissed
- **THEN** the list records it and the Coordinator does not raise it

### Requirement: Act on an issue only after the user decides

Only the user SHALL approve or dismiss an issue. The Factory SHALL record the
decision with the user's words. An approved issue SHALL become an ordinary
change with its own agreement, verification and landing.

#### Scenario: The user approves an issue

- **WHEN** the user tells any agent to go ahead with an issue
- **THEN** that agent records the approval and starts a normal Factory change that names the issue
- **AND** the change leaves out details of the project where the problem was seen

#### Scenario: The fix lands

- **WHEN** that change lands
- **THEN** its Coordinator records the issue as fixed with the landed commit

## REMOVED Requirements

### Requirement: Observe interactions within one project

**Reason**: Reviews now cover finished runs. The local opt-in and separate history per project move to "Review each finished run".

**Migration**: None. Existing feedback records stay on disk and are not read.

### Requirement: Review new work occasionally

**Reason**: Replaced by "Review each finished run". Interaction counts, session ends and stalls no longer trigger reviews.

**Migration**: None. Existing feedback records stay on disk and are not read.

### Requirement: Investigate from bounded evidence

**Reason**: Replaced by "Review each finished run", which gives the Observer the run's records.

**Migration**: None. Existing feedback records stay on disk and are not read.

### Requirement: Offer one suggestion at the next interaction

**Reason**: Replaced by "Raise issues in the landing message". Notices in chats are removed.

**Migration**: None. Existing feedback records stay on disk and are not read.

### Requirement: Act only on an explicit decision

**Reason**: Replaced by "Act on an issue only after the user decides". Reply commands and background handoffs are removed.

**Migration**: None. Existing feedback records stay on disk and are not read.

### Requirement: Check whether a Factory change helped

**Reason**: Replaced by "Keep one list of issues", which records whether a fix held.

**Migration**: None. Existing feedback records stay on disk and are not read.

### Requirement: Disclose the Factory review in an actionable suggestion

**Reason**: An approved suggestion becomes an ordinary delivery, whose own approval covers what is sent for review.

**Migration**: None. Existing feedback records stay on disk and are not read.
