## ADDED Requirements

### Requirement: Disclose Claude verification before delivery approval

When a background batch uses Claude Code for verification, the Factory
SHALL include Anthropic, the review material and necessary rechecks in the
initial recap. Only an explicit go for the disclosed batch SHALL carry
that scope to the Coordinator. The Coordinator SHALL respect host approval
requirements and obtain a new decision before expanding the scope or
changing the destination.

#### Scenario: Approve one delivery and its repairs

- **WHEN** Designer or Architect offers a batch with Claude Code as Verifier
- **THEN** the one-line recap explains that a go covers sending the change's specs, relevant source, diff and check evidence to Anthropic via Claude Code for review and necessary rechecks
- **AND** after an explicit go, the Coordinator receives the decision and can request a recheck within that scope without a routine second question

#### Scenario: Avoid unintended approval

- **WHEN** a user agrees with a design detail, defers a suggestion or approves another batch
- **THEN** that action grants no permission to send this batch to Anthropic
- **AND** a batch that uses a Codex Verifier requests no Claude review permission

#### Scenario: The actual review differs from the recap

- **WHEN** the recipient changes or the Verifier needs material beyond the disclosed scope
- **THEN** the Coordinator explains the difference and waits for an explicit decision before sending that material
- **AND** if the host independently blocks an otherwise approved review, the Coordinator reports the reason and honours the block
