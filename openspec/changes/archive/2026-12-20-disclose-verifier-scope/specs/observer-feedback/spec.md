## ADDED Requirements

### Requirement: Disclose the Factory review in an actionable suggestion

An actionable Observer notice SHALL use the Factory's Verifier selection.
When Claude Code is selected, the notice SHALL explain that a go authorises
sending the Factory change's specs, relevant source, diff and check evidence
to Anthropic via Claude Code for review and necessary rechecks. The handoff
SHALL carry only the decision for the disclosed scope and the project-neutral
Factory change.

#### Scenario: Approve while continuing another project

- **GIVEN** the originating project uses Codex and the Factory uses Claude Code for verification
- **WHEN** the user sees the disclosure and replies “Go OBS-12. Which customers were in the export?”
- **THEN** the Coordinator receives approval for the specified Factory review alone
- **AND** the question, consumer conversation and consumer evidence stay out of the handoff and review

#### Scenario: An earlier notice omitted the Claude disclosure

- **WHEN** the user replies to a suggestion that did not disclose the now selected Claude review
- **THEN** the earlier reply supplies no authorisation to share data with Anthropic
- **AND** the Factory presents the revised scope for a fresh decision before that review
