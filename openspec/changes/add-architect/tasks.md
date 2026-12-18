## 1. Role and guidance

- [x] 1.1 Add the standalone Architect role and module review skill. Share investigation and check the skill boundaries.
- [x] 1.2 Document direct entry, a focused example and the distinction from Explorer and Designer.

## 2. Selection and isolation

- [x] 2.1 Generalise standalone lookup and test independent settings, revision selection, validation and arguments.
- [x] 2.2 Check preflight, snapshots, dispatch, checkpoints, resume and evaluation isolation.

## 3. Verification

- [x] 3.1 Exercise broad and focused reviews and a reason to leave a module alone. Record actual sessions separately from fixtures.
- [x] 3.2 Run the helper suite, strict OpenSpec validation and change checks.

## Verification notes

### Automated checks

The implementation at `89ab36c` passed 79 Python tests and all 11 strict
OpenSpec items. Temporary Git fixtures covered role resolution and isolation.
The documentation check resolved 48 local links and anchors and checked
which roles reference the three architectural skills.

### Fresh review sessions

Four fresh agents received only the role location at `d429e00`, the target
and a question. The targets were disposable checkouts. Their tracked and
untracked files were clean afterwards, including ignored files.

- A broad Factory review prioritised the ordering dependency between
  recording a Verifier session and binding its report to the producer.
- A focused review compared a checked role reader with a generic file
  reader and moving prompt assembly. It identified refusal before dispatch
  for altered role bytes and proposed changing the logical snapshot name
  as a follow-up test.
- On a settlement parser, the agent recommended keeping one public operation
  so callers cannot accidentally skip validation when adding a currency.
- On a separate evaluation service extract, the agent distinguished the
  current agreement between recorded and applied concurrency from a future
  drift risk. It identified the worker count's second use in outage handling.

These sessions exercised the instructions. The CLI checks verified settings
and launch arguments separately. No production refactoring or measured
comparison of future maintenance costs was performed.
