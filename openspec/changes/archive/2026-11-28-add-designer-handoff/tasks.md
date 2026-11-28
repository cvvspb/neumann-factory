## 1. Bootstrap the factory's project workflow

- [x] 1.1 Install and initialise OpenSpec locally for the factory. Preserve the accepted change, document the reproducible contributor commands and run strict validation.

## 2. Deliver the roles and handoff

- [x] 2.1 Add versioned Designer instructions and document both entry paths, peer-chat launch and manual handoff. Keep requirements in the target project.
- [x] 2.2 Give the Coordinator a compact handoff with the accepted revision and paths. Cover delegated decisions, reporting better alternatives, and early escalation when acceptance is impossible or delay would cause substantial avoidable rework.

## 3. Bind the agreement to the run

- [x] 3.1 Extend the helper, handoff and verification lifecycle for run-specific files and accepted revisions. Preserve older runs and the single-file path.
- [x] 3.2 Exercise matching files after unrelated commits, pre-start drift, post-start revision and evidence invalidation, verifier references and legacy behaviour in temporary Git repositories.

## 4. Verify through normal entry points

- [x] 4.1 Run the helper suite and strict OpenSpec validation using the factory's installed CLI.
- [x] 4.2 Exercise the OpenSpec handoff in a fresh Coordinator chat and the plain Markdown route in a project without OpenSpec. Distinguish actual sessions from fixture checks and report the evidence and any gaps.

## Delivery evidence

The fresh user-facing Coordinator received the four accepted paths and their
digest. The initial design revision contained only those files. The Coordinator used the pinned v0.2 workflow to
dispatch a fresh Builder and capture the full helper suite, strict local
OpenSpec validation and the Git comparison with that revision.

Two temporary Git projects exercised the implemented CLI at `df514ba`.
`openspec-handoff` bound the four names after HEAD advanced. It captured the agreement check and strict validation. `markdown-handoff`
captured the check for a single Markdown requirement with OpenSpec absent. These are fixture
commands. The Builder and Verifiers used separate fresh Codex sessions.
The user opened the Coordinator conversation with the handoff. Automatic
creation of a peer chat by a Designer was not exercised in this delivery.

The local execution records are `designer-bootstrap`, `openspec-handoff`
and `markdown-handoff`. Their captured output, candidate revisions and imported
verifier reports are available separately from the tracked change documents.
