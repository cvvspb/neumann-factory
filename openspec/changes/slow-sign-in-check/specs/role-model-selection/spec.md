## MODIFIED Requirements

### Requirement: Use the Claude subscription for every Claude Code session

The Factory SHALL open every Claude Code session with the user's subscription,
for worker turns and Observer reviews alike. It SHALL use Claude Code's normal
sign-in when there is one. Otherwise it SHALL accept a subscription token in
`CLAUDE_CODE_OAUTH_TOKEN`. It SHALL remove Anthropic API credentials, an
alternative API address and cloud provider switches from that session's
environment. It SHALL also remove the identity of the launching chat from every
agent session it opens. If a check of the sign-in times out, the Factory SHALL
repeat that check once.

#### Scenario: An API key is set in the terminal

- **WHEN** the environment holds an Anthropic API key or a Bedrock, Vertex or Foundry switch and the Factory opens a Claude Code session of any kind
- **THEN** the session receives none of them
- **AND** other environment settings pass through unchanged

#### Scenario: A token is set beside the normal sign-in

- **WHEN** Claude Code is signed in to a subscription and `CLAUDE_CODE_OAUTH_TOKEN` is set
- **THEN** the session uses the normal sign-in and does not receive the token

#### Scenario: Only a token is available

- **WHEN** Claude Code has no normal sign-in, `CLAUDE_CODE_OAUTH_TOKEN` is set and Claude Code reports that it would use that token with Anthropic
- **THEN** the session starts and receives the token
- **AND** it still receives no API key, alternative API address or cloud provider switch

#### Scenario: The subscription is signed out

- **WHEN** a worker turn would start Claude Code without a normal sign-in or an accepted token
- **THEN** no Claude Code session starts
- **AND** the worker turn records the sign-in problem

#### Scenario: A sign-in check does not answer in time

- **WHEN** a check of the sign-in times out before a worker turn or an Observer review
- **THEN** the Factory repeats that check once with its own time limit and goes on with the answer
- **AND** if the second check times out too, no session starts and the problem is recorded
- **AND** any other answer or failure of a check is not repeated
