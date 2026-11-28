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

Create a substantive factory change with `pnpm spec new change <name>`. Draft
its proposal, behavioural deltas and any binding design choices in the change
directory. Discuss and accept those files, commit them and hand their paths and
revision to the Coordinator. Track delivery in `tasks.md`. See the
[change workflow](../workflows/change.md).

Keep the change active while its bounded runs are being verified. When the whole
delivery is accepted, run `pnpm spec archive <name>` to sync the deltas into
`openspec/specs/` and archive the change. Review the resulting diff and run
`pnpm spec validate --all --strict`. Earlier handoffs can still be read at
their recorded revisions.
