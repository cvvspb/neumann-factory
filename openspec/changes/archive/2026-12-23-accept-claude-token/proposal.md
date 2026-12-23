# Accept a Claude subscription token where nobody is signed in

## Why

The evaluations are moving to Harbor, where an agent works inside the task's
container. Nobody is signed in to Claude Code there. The user can provide a
token made with `claude setup-token`, which belongs to their subscription.

The Factory refuses it in two places. It removes `CLAUDE_CODE_OAUTH_TOKEN` from
every Claude Code session, and it accepts only the sign-in method `claude.ai`.
Claude Code 2.1.353 reports `oauth_token` for such a token. So no role can use
Claude Code in a container.

## What Changes

- Claude Code's normal sign-in still comes first. With one, the Factory removes
  the token, as it does today.
- Without one, and with `CLAUDE_CODE_OAUTH_TOKEN` set, the session keeps the
  token. It starts if Claude Code then reports `oauth_token` with Anthropic as
  the provider.
- API keys, another API address and cloud providers stay removed and refused in
  both cases.
- This holds for every Claude Code session the Factory opens.

## Limits

`claude auth status` does not contact Anthropic for a token. An expired or
revoked token passes this check and fails when the session starts, which the
worker's saved output shows.

## Capabilities

### Modified Capabilities

- `role-model-selection` accepts the token when there is no normal sign-in.

## Impact

`neumann_factory/agents.py`, the operating guide and tests.
