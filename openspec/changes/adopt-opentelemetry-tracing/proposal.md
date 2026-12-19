# Adopt OpenTelemetry for factory and worker traces

## Why

A checkout can already send metadata to any tracing executable. Native worker tracing still depends on how the operator selects LangSmith. At `a49522c`, selecting its alias enabled native capture, submitted once and saved a receipt. Selecting the identical adapter through an executable wrapper did none of those things. Both fixture workers exited with status 17.

Claude Code documents a simpler way to nest its work. A headless worker can inherit a W3C trace parent and export its own spans over OTLP. The factory can supply the dispatch context and let the operator choose the destination.

## What Changes

- Add an optional OpenTelemetry (OTel) integration that exports factory run, assignment and dispatch spans. Pass the dispatch span context to `claude -p` so its native model and tool spans join the trace.
- Make the LangSmith alias and executable routes equivalent. Keep vendor-specific preparation, receipts and retries inside the integration. Preserve existing tracing settings and version 1 metadata plugins.
- Verify the native path against a local OTLP receiver with content capture off. LangSmith compatibility checks can use a local CLI fixture.

## Capabilities

### Modified Capabilities

- `factory-tracing` gains portable native traces and equivalent behaviour across plugin selection routes. See the [acceptance scenarios](specs/factory-tracing/spec.md).

## Impact

The change affects the `neumann-factory` CLI (including `launch`), tracing integrations, contributor tests and operator documentation. Per-role model selection, additional worker runtimes and migration of historical traces are deferred. The [design decisions](design.md) define the boundary.
