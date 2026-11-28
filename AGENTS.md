# Maintaining Neumann Factory

Neumann Factory (`neumann-factory`) v0.2 is a reusable, local, file-based coordination
framework. Use this repository's
local OpenSpec workflow for substantive changes. Read the accepted proposal,
behavioural deltas and binding design choices under `openspec/changes/`.
`docs/IMPLEMENTATION_PLAN.md` records the historical v0.2 baseline. Read it, `README.md`
and [the operating guide](docs/OPERATING_GUIDE.md) before a substantial change.
Contributor setup and strict validation commands are in `docs/OPENSPEC.md`.
Consumer projects use their own conventions.

Keep the helper in one Python standard-library file. Use the installed runtime
for agents and tools. Do not introduce a scheduler, database, provider layer,
permanent observer or automatic policy updates. Record justified future work in
`TODO.md` with a trigger.

Preserve unrelated work. Never move project requirements into `.agent/`.
Factory workflow records belong in ignored `.agent/runs/`. Only the coordinator
writes run state, and agents return isolated reports. Keep evaluation results in
ignored `evaluation/results/`. Reports are claims. Captured commands are evidence.
Do not weaken acceptance to get a pass.

Run `python3 -m unittest discover -s tests -v` for helper changes. Use temporary
Git repositories. Document actual sessions separately from fixture checks.
No remote publication or deployment is implied.
