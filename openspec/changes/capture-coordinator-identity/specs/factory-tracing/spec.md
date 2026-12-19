## ADDED Requirements

### Requirement: Separate Coordinator and worker identifiers

The Factory SHALL use the Codex Coordinator thread for chat correlation,
preserve available dispatch turn context and keep the worker's own identity
distinct from the parent. Ambiguous parent identity SHALL NOT be guessed.

#### Scenario: A Codex Coordinator dispatches Claude Code

- **WHEN** the Coordinator launches a Claude Code worker from a Codex thread
- **THEN** the parent correlation uses the dispatching thread even when the root session ID differs
- **AND** the worker receives its own session ID without inheriting the parent's runtime session and thread identifiers
- **AND** the recorded parent and worker remain distinct when tracing is disabled
