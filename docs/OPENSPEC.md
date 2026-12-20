# OpenSpec for factory contributors

Use the project-local CLI for substantive changes to the factory. From the
factory root with Node 24 and pnpm 11.19.0, install the pinned development tools
and set `change` to an active change in your checkout.

```sh
pnpm install --frozen-lockfile
pnpm spec --version
pnpm spec list
change=your-active-change
pnpm spec status --change "$change"
pnpm spec validate "$change" --strict
```

The initial setup used `pnpm spec init . --tools none --no-animation`.
The repository includes the resulting spec-driven project configuration. New
clones can start with the install command above. The CLI works directly from
the terminal. The Python helper and projects attached to it can run with just
Python and Git.

Once the problem and one success example are clear, the Designer creates or
reuses a dedicated feature worktree before the first spec write. From that
worktree, use `pnpm spec new change <name>` to create a substantive Factory
change and draft its proposal, behavioural deltas and any binding design
choices. Leave a paused draft available at its worktree path and commit a
draft checkpoint only on request.

When the user accepts the specs, the Designer commits the agreed files on the
feature branch or identifies the existing commit containing their accepted
versions. Hand the existing worktree, its base and branches, the accepted
revision and exact binding paths to a fresh Coordinator. `tasks.md` stays
editable as delivery guidance outside the binding inputs.

An actionable accepted spec can go straight to the Coordinator. Supply the
accepted project revision and exact binding paths. The Coordinator uses the
supplied dedicated feature worktree or records a committed base on the intended
target branch with those exact spec versions and creates a dedicated feature
worktree before `start`. The accepted revision can precede the base. The primary
checkout's branch and local work stay intact. Record the revision and exact
paths, including the active proposal, in the original assignment passed to
`start FILE`. [Change workflow](../workflows/change.md)

The Designer lands accepted specs on `main` only on explicit request. Check
that the candidate contains only the agreed spec changes relative to the
current target tip. Strictly validate the active change with the local CLI.
Run the configured project checks on the clean, committed candidate, including
`pnpm spec validate --all --strict`. Use the shared branch lock, tip check and
linear-history guard. Report the landing revision or blocker and retain the
feature worktree.
[Spec-only merge procedure](OPERATING_GUIDE.md#merge-accepted-specs-on-request)

Keep the change active while its bounded runs are being verified. When the
whole delivery is accepted, `tools/land.py prepare` syncs the deltas into
`openspec/specs/` and archives the change in the detached candidate. For a
manual delivery, use `pnpm spec archive <name>` there. Review the combined
diff before running the required checks, including
`pnpm spec validate --all --strict`. Earlier handoffs remain available at their
recorded revisions. [Local delivery procedure](OPERATING_GUIDE.md#land-and-clean-up-your-feature)
