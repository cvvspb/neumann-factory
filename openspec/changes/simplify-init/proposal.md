## Why

Attachment currently asks the Coordinator to create an external copy of a
project's configuration and select a Factory commit already known at setup.
The Coordinator can prepare the tracked configuration in place.

## What Changes

- **BREAKING** Remove the `init` options for importing a file and overriding the revision.
- Validate the in-place project configuration, fill in a missing Factory pin on first attachment and preserve the configured pin thereafter.
- Keep global project selection and existing Git storage safeguards.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` — attach the project with a parameterless command.

## Impact

Update the CLI, template, startup guidance, attachment tests and evaluation
fixtures. Other project defaults and role resolution are separate decisions.
