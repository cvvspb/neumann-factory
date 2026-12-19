## Boundary

Select checks when preparing the actual landing, outside the branch lock.
Use the recorded target and detached candidate IDs. A manual README edit
needs no delivery run. A run that already exists still owes its configured
checks and review. A spec change or archive cannot qualify.

## Scope and evidence

Require both a nonempty diff and a linear incoming history confined to
ordinary edits of the exact root file. Inspect paths without rename
detection. Distinguish normal full verification from a failed check.
Report the commit pair, commands, outcomes and reason for skipping checks.
The existing procedure retains the output and rechecks the tip under lock.

## Local links

Use Git objects from the candidate so ignored files and a case-insensitive
filesystem cannot satisfy a link. Check Markdown file and directory targets
and heading fragments, including same-page links. Keep the check offline.
