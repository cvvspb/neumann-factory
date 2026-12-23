# Test coverage

At `506f66b` (2 December 2026), the main regression gap is **role behaviour and handoffs**. The helper and delivery evaluator have model-free suites. Several instruction changes have been exercised in live sessions, but few of those scenarios can be rerun from a fresh checkout.

## Coverage by testing surface

**Runnable** checks ship in the repo. **Recorded** checks were exercised at a particular revision. Paths and commands are relative to the repo root. Timings are local measurements unless marked as estimates.

- **Role instructions and skills**

  - **Check types** — Single-role behavioural evaluations with live models.
  - **Current coverage**

    - Designer interviews, draft pauses and skill selection have recorded live cases. [Designer comparison][designer] · [Skill checks][skills]
    - Builder scope, Verifier handling of missing evidence and Observer diagnosis have recorded live cases. [Demonstration][demo] · [Skill checks][skills]
  - **Planned coverage**

    - Make the recorded role decisions runnable. Give the Verifier both a correct candidate and a defective one.
  - **When and how** — Today, contributors run these cases manually for instruction changes. Once packaged, run the affected role’s case on demand after editing its instructions, skills or model selection.
  - **Approximate time** — Recorded Designer interviews took 33–97 seconds each. Allow a few minutes per planned role trial (estimate).
  - **Test paths** — Local Designer comparison fixtures in `.agent/runs/route-designer-lookups/artifacts/designer-comparison/fixtures/` (untracked). Proposed version-controlled role cases in `evaluation/scenarios/roles/`.

- **Shared workflow and handoffs**

  - **Check types** — Live end-to-end evaluations and Git integration tests.
  - **Current coverage**

    - The runnable delivery benchmark starts with an accepted brief, exercises Coordinator, Builder and Verifier, and independently grades the result. [Pilot record][pilot]
    - Designer handoff and fresh Coordinator recovery have recorded live sessions. [Handoff][handoff] · [Recovery][demo]
    - Landing a run, specs or README edits on local `main` has runnable Git fixtures. They cover moved targets, held locks, failed checks, interruption and retried cleanup. [Run][landing] · [Specs][landing-specs] · [README][landing-readme]
  - **Planned coverage**

    - Initial request through design acceptance, handoff, delivery, verification, landing and cleanup. A separate simulated user answers from a private brief. Grade the delivered change and the required workflow milestones independently.
    - Fresh Coordinator resume with stale evidence on an earlier commit.
  - **When and how** — Use `python3 evaluation/delivery.py compare` on demand for delivery comparisons. For the planned full-workflow case, run several baseline trials before refactoring. After the fast checks pass, the Coordinator launches one background trial on a landing candidate that changes the workflow, its roles or their models. [Benchmark commands][evaluation]
  - **Approximate time** — The recorded six-case delivery round took about 1 hour with two concurrent jobs. Budget tens of minutes for one small full-workflow trial (estimate).
  - **Test paths** — Accepted-delivery cases in `evaluation/cases/`. Proposed full-workflow and resume cases in `evaluation/scenarios/workflow/`.

- **Factory helper and CLI**

  - **Check types** — Model-free CLI integration and contract tests in temporary Git repos.
  - **Current coverage**

    - Project attachment, standalone and project-referenced agreements, checkout changes during building and candidate pinning at integration.
    - Development check reuse, verification drift, stale or altered evidence, interruption, repair limits and completion. [Helper tests][helper]
  - **When and how** — Run `python3 tools/run_tests.py` for helper changes. Name one or more modules, such as `test_repair`, to run only those. Resume earlier runs with their pinned helper.
  - **Approximate time** — About a minute for the full Python suite on an 8-core Mac, or up to half a minute for any one module.
  - **Test paths** — One module for each area in `tests/`, such as `tests/test_dispatch.py`, `tests/test_evidence.py` and `tests/test_repair.py`. Fixtures that several modules share are in `tests/factory_case.py`, `tests/landing_case.py`, `tests/run_records.py`, `tests/stand_in_agents.py` and `tests/commands.py`.

- **Runtime integrations and tracing**

  - **Check types** — Model-free contract tests and live integration smoke checks.
  - **Current coverage**

    - Launch arguments, pinned prompts, session identity, traces of finished runs and their upload have runnable fixtures. The Codex session logs are written by hand and the LangSmith CLI is a stand-in. [Helper tests][helper]
    - Codex has a runnable runtime preflight. Codex-to-Claude Verifier dispatch has a recorded live session. [Preflight procedure][evaluation] · [Dispatch record][launch]
  - **Planned coverage**

    - A repeatable live Codex-to-Claude Verifier dispatch through the normal launcher.
  - **When and how** — Run the Python suite for launcher edits, and `test_agents` and `test_tracing` for edits to `tools/trace_run.py`. Use `python3 evaluation/delivery.py probe-runtime` to qualify a runtime before a scored comparison. Trigger the planned mixed-runtime check on demand after launcher or model-selection changes.
  - **Approximate time** — Fixtures share the Python suite timing above. Two recorded Codex preflights each took about 1½ minutes from checkout preparation through the last session. Allow a few minutes for the planned mixed-runtime check (estimate).
  - **Test paths** — `tests/test_agents.py`, `tests/test_dispatch.py`, `tests/test_tracing.py`, `tests/test_delivery.py`, `tests/test_delivery_pilot.py` and `tests/fixtures/`. The live Codex probe and its prompts are defined in `evaluation/codex_solver.py`.

- **Specifications and instruction references**

  - **Check types** — Static validation.
  - **Current coverage**

    - The project-local OpenSpec validator checks change and specification structure. [Validation guide][openspec]
    - The Python suite checks that local links and headings in the roles, workflow, skills, guides, glossary, `AGENTS.md` and README resolve. [Link check][landing-readme]
  - **When and how** — Run `pnpm spec validate --all --strict` after spec edits and during landing checks. Run `python3 tools/run_tests.py test_land_readme` after editing or moving instruction files.
  - **Approximate time** — About 1 second for OpenSpec with dependencies installed. The link check shares its module with the README landing tests, which take about half a minute.
  - **Test paths** — OpenSpec supplies its check through its CLI. The link check is `LinkCheckTests` in `tests/test_land_readme.py`.

- **Evaluation harness and graders**

  - **Check types** — Model-free unit tests, integration tests and grader calibration.
  - **Current coverage**

    - Frozen submissions, missing evidence, runtime qualification, parallel dispatch and cleanup have runnable Python tests. [Grader tests][grading] · [Pilot tests][qualification] · [Batch tests][batch]
    - Delivery graders replay reference and empty patches against expected outcomes. [Calibration procedure][evaluation]
  - **Planned coverage**

    - Test the workflow grader against known passes and failures. Check whether the simulated user answers and accepts consistently with its private brief. [Previous interview-script failure][designer]
  - **When and how** — Run `python3 -m unittest discover -s tests -p 'test_delivery*.py'` after harness edits. Use `python3 evaluation/delivery.py calibrate` when changing a case or its grader. Exercise the planned grader and user checks before relying on workflow scores.
  - **Approximate time** — About 14 seconds for the Python harness tests. With images already available, recorded Docker calibrations took about 4 minutes for Django case 11790 and 12 minutes for the Ansible sysctl case, including both replays.
  - **Test paths** — `tests/test_delivery.py`, `tests/test_delivery_pilot.py` and `tests/test_delivery_parallel.py`. Calibration cases in `evaluation/cases/`.

## Types of checks

| Check type | What it establishes |
| --- | --- |
| Static validation | Files and references satisfy structural rules that can be checked without executing the workflow. |
| Unit test | One deterministic rule produces the expected result for a controlled input. |
| Integration or contract test | Components agree at a boundary such as the CLI, Git, a worker executable or a grader. A fixture can stand in for an external runtime. |
| Grader calibration | The grader produces the expected results on known passing and failing inputs. |
| Single-role behavioural evaluation | A live model using the shipped role instructions makes an acceptable decision in a defined situation. |
| End-to-end evaluation | Multiple roles and tools produce the expected outcome across a workflow. The existing delivery benchmark measures task correctness across cases. |

The [evaluation guide][evaluation] gives complete live-run commands, case arguments and prerequisites.

[batch]: ../tests/test_delivery_parallel.py
[demo]: DEMONSTRATION.md
[designer]: ../openspec/changes/archive/2026-11-28-route-designer-lookups/tasks.md
[evaluation]: ../evaluation/README.md
[grading]: ../tests/test_delivery.py
[handoff]: ../openspec/changes/archive/2026-11-29-hand-off-designer-worktree/tasks.md
[helper]: ../tests/factory_case.py
[landing]: ../tests/test_land.py
[landing-readme]: ../tests/test_land_readme.py
[landing-specs]: ../tests/test_land_specs.py
[launch]: ../openspec/changes/archive/2026-11-29-configure-role-models/tasks.md
[openspec]: OPENSPEC.md
[pilot]: ../openspec/changes/archive/2026-11-29-extend-delivery-evaluation-pilot/tasks.md
[qualification]: ../tests/test_delivery_pilot.py
[skills]: ../openspec/changes/archive/2026-11-27-scope-skills-to-roles/tasks.md
