## MODIFIED Requirements

### Requirement: Use the Claude subscription for every Claude Code session

The Factory SHALL open every Claude Code session with the user's subscription,
for worker turns and Observer reviews alike. It SHALL remove Anthropic API
credentials, an alternative API address and cloud provider switches from that
session's environment. It SHALL also remove the identity of the launching chat
from every agent session it opens.

#### Scenario: An API key is set in the terminal

- **WHEN** the environment holds an Anthropic API key or a Bedrock, Vertex or Foundry switch and the Factory opens a Claude Code session of any kind
- **THEN** the session receives none of them
- **AND** other environment settings pass through unchanged

#### Scenario: The subscription is signed out

- **WHEN** a worker turn would start Claude Code without a subscription sign-in
- **THEN** no Claude Code session starts
- **AND** the worker turn records the sign-in problem
