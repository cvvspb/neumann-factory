## 1. Add the Harbor setup

- [ ] 1.1 Add the six tasks with their public checks, licences and provenance.
- [ ] 1.2 Add the launcher, the export and the round runner, with tests for what runs without Harbor.
- [ ] 1.3 Rewrite `evaluation/README.md`.

## 2. Remove the old tool

- [ ] 2.1 Remove the runner, driver, grader, relay, configuration, cases, Dockerfile and their tests and fixtures.
- [ ] 2.2 Update `AGENTS.md`, `README.md`, `GLOSSARY.md`, `TODO.md`, the guides, `.gitignore`, `.gitattributes` and the tests that import or list the old files.

## 3. Check

- [ ] 3.1 Grade the reference fix and the unchanged checkout of all six tasks from the new location.
- [ ] 3.2 Run the Factory and a plain agent on one task from the new location.
