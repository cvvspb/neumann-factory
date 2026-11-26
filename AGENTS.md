# Maintaining Neumann Factory

Neumann Factory (`neumann-factory`) v0.2 is a reusable, local, file-based coordination
framework. The agreed scope and
acceptance criteria are in `docs/IMPLEMENTATION_PLAN.md`; commands are in
`README.md`. Read both before a substantial change.

Keep the helper in one Python standard-library file. Use the installed runtime
for agents and tools. Do not introduce a scheduler, database, provider layer,
permanent observer or automatic policy updates. Record justified future work in
`TODO.md` with a trigger.

Preserve unrelated work. Never move project requirements into `.agent/`.
Execution records belong in ignored `.agent/runs/`. Only the coordinator writes
run state; agents return isolated reports. Reports are claims, captured commands
are evidence. Do not weaken acceptance to get a pass.

Run `python3 -m unittest discover -s tests -v` for helper changes. Use temporary
Git repositories. Document actual sessions separately from fixture checks.
No remote publication or deployment is implied.
