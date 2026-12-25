# Maintaining Neumann Factory

Neumann Factory (`neumann-factory`) is a reusable, local, file-based coordination
framework. Use this repository's local OpenSpec workflow for substantive changes.
Read the accepted proposal, behavioural deltas and binding design choices under
`openspec/changes/`.
Read `README.md` and [the operating guide](docs/OPERATING_GUIDE.md) before a substantial change.
[Contributor setup and strict validation commands](docs/OPENSPEC.md) have their own file.
Consumer projects use their own conventions.

Every landing on this repository's `main` uses `tools/land.py` and the
[landing procedure](docs/OPERATING_GUIDE.md#land-and-clean-up-your-feature).
It lands a completed run, the specs of one change or edits to only the root
`README.md`. Any other change needs a run, including edits to other Markdown
files.

Maintain backwards compatibility only when explicitly requested. When
replacing a Factory interface, remove the old one and update affected callers,
role instructions, documentation, specs and tests in the same change. This
includes CLI commands and flags. Avoid compatibility wrappers and aliases.

Keep the Factory CLI and its Python modules standard-library only. Put
reusable logic in `neumann_factory/`. When adding runtime modules, cover them
in revision checks and snapshots. See the [evaluation guide](evaluation/README.md) for revision exports.
Launch agents through the installed Codex and Claude Code CLIs. Keep everything
specific to launching them and reading their output in
`neumann_factory/agents.py`. Do not add direct model API calls, a provider
registry or automatic model routing. Do not introduce a scheduler, database,
permanent observer or automatic policy updates.
Record justified future work in `TODO.md` with a trigger.

Preserve unrelated work. Never move project requirements into `.agent/`.
Factory workflow records belong in ignored `.agent/runs/`. Keep evaluation results
in ignored `evaluation/results/`. Do not weaken acceptance to get a pass.

Run `python3 tools/run_tests.py` for helper changes. Put a test in the module for
its area. Use temporary Git repositories. Document actual sessions separately from fixture checks.
No remote publication or deployment is implied.

## Where a rule goes

Write each rule once, in its home. Other files name it in a few words with a link.

| Home | Holds | Does not hold |
| --- | --- | --- |
| `roles/*.md` | What this agent is responsible for, decides and must never do | Commands with their options, the order of steps |
| `workflows/change.md` | The steps in order: who acts, with which command, and what must be true before the next step | How to judge something, how a command works inside |
| `docs/OPERATING_GUIDE.md` | Setup, each command and its options, what the Factory does with them, recovery | Who decides what |

- A run pins the roles and the workflow, not the guide. A prohibition, or a decision
  that only the user can make, therefore stands in a role or the workflow.
- Builder and Verifier get only their role. What several roles always need stands as a
  sentence in each of them.
- The steps of a design stand in `roles/designer.md`.
- A rule for maintaining this repository stands here.
