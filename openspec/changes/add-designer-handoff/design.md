# Design

## Decisions

**One human-facing role per stage.** Design and execution use separate peer chats. The user can close the Designer chat after handoff. Only the Coordinator owns run state and dispatches the Builder and Verifier. Use the host's new-chat facility when available and explicitly requested. On a host without it, give the user the same self-contained opening message.

**The project owns its spec format.** Read the target's instructions, relevant code, tests and active changes. On OpenSpec projects, use the local workflow to explore and draft the proposal and behavioural deltas. Record consequential choices in the change design. Link an existing architectural decision, or propose a separate ADR when future changes will need the rationale. In other projects, follow their conventions or write one short Markdown change document outside `.agent/`. The factory helper consumes named files. It needs no OpenSpec CLI, schema parser or project adapter.

**Acceptance travels with the files.** The handoff identifies the target checkout, outcome, primary change document, additional binding paths and accepted project Git revision. Select the files containing behavioural scenarios and binding design choices. A task checklist is editable delivery guidance. The Coordinator checks selected file contents against the accepted revision and the working tree. An unrelated commit may advance HEAD without changing the agreement. Project acceptance and the existing framework revision pin identify different things.

**Keep the original evidence chain.** Extend the current single-file path in the standard-library helper. Record run-specific paths without editing the shared project configuration per change. Include them in snapshots, drift detection, reconciliation and verifier references. Preserve the accepted revision and old evidence when the agreement changes. One OpenSpec change can span several bounded runs. Finish verification against the active files, then follow the project's sync and archive process once the whole change is accepted.

## First use in this repository

Install OpenSpec locally for factory development and initialise its project workflow while preserving this change. Document how to run the local CLI and validate the change in strict mode. Use the existing v0.2 workflow for the bootstrap. Until the helper supports multiple accepted files, the Coordinator can use its existing document references in an isolated fixture for the extra binding files and verify the handoff revision explicitly. Exercise the resulting feature through its normal entry point.
