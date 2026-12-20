## Context

The starting assignment is the run's accepted agreement. The Factory's own
projects and consumers may still use versioned requirements. Developers and
reviewers read those sources using references in the agreement when applicable.

## Goals / Non-Goals

Keep one public input for the original agreement and one optional file for a
repair. Preserve all evidence gates, role provenance, review disclosure, existing
project checks and the repair allowance. The reusable CLI needs no project-specific
decision field, OpenSpec schema or parsing of arbitrary requirement prose.

## Decisions

- Save and check the original agreement separately from the mutable current-attempt
  reference, using ordinary Factory artifact integrity and tying its identity
  to checks and review. A repair retains original bytes and its provenance even
  when work switches to a new assignment or a focused brief.
- Keep the project attachment, guides, starting commit, integrated pin, captured
  checks and independent review. The Coordinator, Builder and Verifier follow the
  agreement's authoritative references and surface drift or inconsistency.
  Changing the accepted outcome requires a new run.
- Give the Factory-specific landing supervisor a safe means to identify one
  active OpenSpec change in the verified feature. Require validation against the
  verified source and retain existing pin, scope, target, review and archive checks.
  The project-specific selection belongs to the landing supervisor.
- Implementation details within these decisions are delegated. In-flight runs use
  the helper at their pinned revision.

## Risks / Trade-offs

- Losing a project-path gate moves requirement reconciliation to agents. The
  original saved instructions, including any precise revision and path references,
  stay available at every stage and can still be cited in review.
- A focused or later brief can accidentally omit binding requirements. Dispatch
  and native handoff keep the original agreement available alongside it.
