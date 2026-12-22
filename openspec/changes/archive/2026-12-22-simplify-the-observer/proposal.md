# Remove the Observer from delivery runs

## Why

The Factory should record facts and enforce a few hard rules, and the agent
should decide what to do. A Coordinator can look into conflicting evidence
itself, so a separate Observer worker with its own report format adds a role
that delivery does not need. Reporting the outcome of an Observer suggestion
repeats about twenty checks that landing already made. This is the last of
several changes agreed with the user. It builds on `trust-roles-and-landing`.

## What Changes

- **BREAKING** Remove `dispatch --role observer`, its report format and its rule
  that the checkout stays unchanged. Runs no longer save Observer instructions
  or settings.
- Leave the Observer out of the evaluation. Its runtime preflight qualifies three
  worker turns.
- **BREAKING** `feedback outcome landing` takes `--commit` in place of `--target`
  and `--evidence`. It saves the commit and whether local `main` contains it.
- Drop the 180 character limit on Observer texts.

The project-local feedback reviews keep their Observer role and its settings. A
later change replaces that feature. A run saved with Observer settings can still
be continued and landed.

## Capabilities

### Modified Capabilities

- `role-model-selection` launches Builder and Verifier only.
- `delivery-evaluation` qualifies three worker turns.
- `observer-feedback` records the reported commit and whether `main` has it.

## Impact

Role, session, evidence, run and feedback modules, the CLI, the landing tool's
feedback call, the evaluation, role instructions, the guide and tests.
