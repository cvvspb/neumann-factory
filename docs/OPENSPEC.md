# OpenSpec for factory contributors

Use the project-local CLI for substantive changes to the Factory. From the
Factory root with Node 24 and pnpm 11.19.0, install the pinned development tools
and set `change` to an active change in your checkout.

```sh
pnpm install --frozen-lockfile
pnpm spec --version
pnpm spec list
change=your-active-change
pnpm spec status --change "$change"
pnpm spec validate "$change" --strict
```

The repository already includes the spec-driven project configuration, first made
with `pnpm spec init . --tools none --no-animation`. New clones can start with the
install command above. The Python helper and projects attached to it need only
Python and Git.

**Draft.** The [Designer](../roles/designer.md) uses `pnpm spec new change <name>` in the
feature worktree and drafts the proposal, behavioural deltas and any binding design
choices there. `tasks.md` is the editable checklist, outside the agreement.

**Deliver.** The Coordinator cites the active proposal
[in the original assignment](../workflows/change.md#deliver-an-accepted-change).

**Land only the specs.** When the user asks for it, strictly validate the active change
with the local CLI first. Then follow the
[spec-only procedure](OPERATING_GUIDE.md#merge-accepted-specs-on-request). The script runs
the configured checks on the candidate, including `pnpm spec validate --all --strict`.

**Land the change.** After the last run, `tools/land.py prepare --run` syncs the deltas into
`openspec/specs/` and archives the change in the detached candidate. Earlier handoffs
remain available at their recorded revisions.
[Landing procedure](OPERATING_GUIDE.md#land-and-clean-up-your-feature)
