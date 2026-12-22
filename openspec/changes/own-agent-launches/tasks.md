## 1. One module for both CLIs

- [x] 1.1 Add `agents.py` with unit tests against its interface.
- [x] 1.2 Move worker dispatch, the Observer review, the handoff and the
  feedback chat onto it, and remove the replaced code.
- [x] 1.4 Decode captured Claude Code sessions there for tracing.
- [x] 1.3 Include it in revision checks and snapshots.

## 2. Coverage and guidance

- [x] 2.1 Test the handoff launcher for a started, an unavailable and an
  unidentified Coordinator.
- [x] 2.2 Restore the `stop_group` tests.
- [x] 2.3 Update `AGENTS.md` and the operating guide.
