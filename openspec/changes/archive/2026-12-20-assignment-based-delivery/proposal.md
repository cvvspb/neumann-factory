## Why

The reusable delivery helper currently asks callers to supply both an assignment
and a selection of versioned project change files. The extra interface makes a
self-contained agreement cumbersome and teaches the helper how projects should
select requirements. The original assignment should describe the accepted outcome
and remain the agreement for the lifetime of the run.

## What Changes

- Start delivery with `neumann-factory start FILE [--overrides FILE]`. Remove
  `--change`, `--accepted-revision` and `--assignment` without aliases.
- Save the original assignment as immutable, integrity-checked evidence. It can
  state the requirements or identify authoritative project sources and their
  revision. Agents reconcile those references. Maintain the separate checks for
  project configuration, ordinary guides, the checkout and the candidate.
- Use `neumann-factory repair [FILE]`. Reuse the current execution instructions
  when omitted. When supplied, use the new brief within the original agreement.
  Preserve worker provenance, the repair allowance, checks and approval gates.
- Carry the original agreement through restart, takeover, focused dispatch and
  independent review. Make it available as a Verifier requirement reference.
- Migrate callers, workflow and role instructions, tests, evaluation and Factory
  landing. Preserve the Factory's local OpenSpec requirement and safe archive
  selection. Keep its interpretation outside the reusable CLI.

## Capabilities

### Modified Capabilities

- `accepted-run-inputs` makes the original assignment the run agreement
  and changes the lifecycle arguments.
- `change-design` carries the project-native agreement into a saved
  Coordinator assignment.
- `parallel-factory-runs` identifies the correct Factory OpenSpec change
  for landing when the verified run has no selected change paths.

## Impact

CLI, runtime state and role handoffs, Factory OpenSpec delivery and the
evaluation driver. Verifier-quality investigation, grading criteria, Django
changes and unrelated workflow or permission changes remain separate.
