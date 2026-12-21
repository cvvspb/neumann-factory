# Maintaining Neumann Factory

Neumann Factory (`neumann-factory`) is a reusable, local, file-based coordination
framework. Use this repository's local OpenSpec workflow for substantive changes.
Read the accepted proposal, behavioural deltas and binding design choices under
`openspec/changes/`.
`docs/IMPLEMENTATION_PLAN.md` records the historical baseline. Read it, `README.md`
and [the operating guide](docs/OPERATING_GUIDE.md) before a substantial change.
Contributor setup and strict validation commands are in `docs/OPENSPEC.md`.
Consumer projects use their own conventions.

For any landing on this repository's `main`, including a manual update, use
the [shared landing procedure](docs/OPERATING_GUIDE.md#land-and-clean-up-your-feature).
Use `tools/land.py` for a full delivery and record the Coordinator's review of
the exact combined candidate, including after a clean rebase.
Fast-forward to the exact checked candidate from the current tip, with zero
merge commits in the newly introduced history.

For edits confined to the root `README.md`, use the
[README landing checks](docs/OPERATING_GUIDE.md#readme-only-landing-checks).
Run only the diff and local link checks when the tool confirms the scope.
Keep the full checks for other changes, including other Markdown files.

Maintain backwards compatibility only when explicitly requested. When
replacing a Factory interface, remove the old one and update affected callers,
role instructions, documentation, specs and tests in the same change. This
includes CLI commands and flags. Avoid compatibility wrappers and aliases.

Keep the Factory CLI and its Python modules standard-library only. Put
reusable logic in `neumann_factory/`. When adding runtime modules, cover them
in revision checks, snapshots and isolated evaluation.
Use the installed runtime for agents and tools. Do not introduce a scheduler,
database, provider layer, permanent observer or automatic policy updates.
Record justified future work in `TODO.md` with a trigger.

Preserve unrelated work. Never move project requirements into `.agent/`.
Factory workflow records belong in ignored `.agent/runs/`. Only the coordinator
writes run state, and agents return isolated reports. Keep evaluation results in
ignored `evaluation/results/`. Reports are claims. Captured commands are evidence.
Do not weaken acceptance to get a pass.

Run `python3 tools/run_tests.py` for helper changes. Put a test in the module for
its area. Use temporary Git repositories. Document actual sessions separately from fixture checks.
No remote publication or deployment is implied.
