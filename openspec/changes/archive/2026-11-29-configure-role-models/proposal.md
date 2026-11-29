# Configure the model for each Factory role

## Why

Operators can already choose a model for some individual sessions. A project
needs a repeatable way to use different models for different roles and override
a single role for a bounded run. The same controls should let an evaluation
request matching model settings across the roles it uses.

## What Changes

- Provide shipped Factory defaults, installation defaults selected by local Git
  config, project defaults in `.agent/project.json`, and caller overrides. Each
  source uses the same runtime, model and reasoning-effort entry per role.
  This applies to the Designer, Coordinator, Builder, Verifier and advisory
  Observer.
- Let the caller override the runtime, model or effort for each role at run
  start. Roles in the same run can use different installed runtimes.
- Apply the concrete model ID and explicit effort at session launch. Preserve
  the run's choices for fresh sessions and repairs. Apply caller-supplied
  overrides in automated launches and support fresh and already-open
  Coordinator chats.
- Record requested settings and runtime observations against the session. Surface
  rejected explicit choices and require a new run to change a saved choice.

## Capabilities

### New Capabilities

- `role-model-selection`: choose, apply and inspect runtime and model settings by role.
  The [acceptance scenarios](specs/role-model-selection/spec.md) cover
  default precedence, launch paths and continuity.

## Impact

The change affects the Factory helper, role startup and dispatch instructions,
existing launch paths and the operating guide. Existing runtime controls
apply the selected settings and execute sessions. The delivery verification
gate keeps its existing criteria. The extend-delivery-evaluation-pilot change
defines the evidence required for model-matched scoring. See the [design decisions](design.md).
