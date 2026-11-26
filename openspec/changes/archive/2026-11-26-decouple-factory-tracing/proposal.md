# Decouple factory tracing from LangSmith

## Why

The factory already records what happened locally. Its run helper and Claude launcher also know how LangSmith represents a trace, where to send it and how its plugins connect sessions. Supporting another tracing tool would currently mean changing run and dispatch code.

## What Changes

- Let the operator select one tracing plugin for a checkout or turn factory tracing off. LangSmith becomes the first supported plugin. An integration author can supply another plugin through the same documented interface.
- Keep worker execution, local capture, resume and verification independent of the tracing selection and of plugin failures.
- Expose the relationship between a Coordinator turn and the worker session it launched whenever the runtime identifies that turn. Each plugin controls its own opt-in for conversation content.
- Identify the assigned role independently of the runtime and observed model, so a change of model still produces a recognisable Builder or Verifier trace.
- Keep the current LangSmith integration usable with existing checkout settings, commands and saved captures.
- LangSmith is the first shipping plugin. A second product integration can follow when the operator chooses a tracing tool.

## Capabilities

### New Capabilities

- `factory-tracing` covers the observations available to another tracing tool and compatibility with the current integration.

## Impact

The affected entry points are `neumann-factory` and `capture-claude`. The [acceptance scenarios](specs/factory-tracing/spec.md) cover the operator and plugin author. The [design](design.md) records plugin selection, content opt-ins and the boundary with the follow-up on model selection.
