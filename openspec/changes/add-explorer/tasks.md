## 1. Instructions and operator guidance

- [x] 1.1 Write the Explorer role and two concise base skills. Review each procedure for a single owner and run investigation alone against a factual question without loading Explorer or explanation.
- [x] 1.2 Add a direct-entry example and clarify role boundaries in the introduction, glossary and operating guide. Verify the links from both the Factory and a consumer checkout. Check that Designer and delivery roles retain their skill defaults.

## 2. Direct launch

- [x] 2.1 Support independent Explorer settings and document the shipped choice. Test defaults, precedence, runtime switches, invalid settings, pinned revisions and launch arguments without requiring a run.
- [x] 2.2 Test delivery compatibility against new and existing runs, including Coordinator preflight, a refused run-based Explorer lookup and unchanged checkpoint and evaluation roles.

## 3. Behavioural verification

- [x] 3.1 Exercise broad orientation, redirection, an unavailable source and recovery after a change in disposable projects. Check factual claims and confirm that only an explicitly requested artefact persists.
- [x] 3.2 Verify that a fresh Explorer loads both skills from the selected revision. Record observed behaviour separately from fixture checks and any human trial results, using the criteria in design.md.
- [x] 3.3 Run the helper tests and strict OpenSpec validation. Report failures and any untested scenarios.

## Verification notes

- The helper suite exercised 74 tests, including four Explorer regressions.
  Strict OpenSpec validation covered all ten items. All 34 local links in
  the changed guidance resolved from both checkout contexts.
- In fresh sessions on disposable projects, Explorer read both base skills
  from the selected revision. Investigation alone identified a duplicate
  send during worker replacement. A separate two-connection SQLite simulation
  confirmed the prediction. Send callbacks simulated the external service.
- The first orientation omitted a next step. After tightening the explanation
  guidance, the repeat linked the risk to an unavailable release procedure.
  On redirection it traced one claim through replacement. On return to a
  changed revision it explained why startup now preserves claims and when
  manual recovery remains unsafe. Only the explicitly requested diagram
  appeared in the target. Its Mermaid source passed syntax validation.
- On a disposable Factory checkout, Explorer distinguished review judgement
  from completion checks and explained why identical output does not let
  the old review cover a new execution.
- These sessions tested agent behaviour. Human retention, time to a sound
  decision and the need to reopen sources remain unmeasured. The tests
  checked launch arguments without calling live provider APIs.
