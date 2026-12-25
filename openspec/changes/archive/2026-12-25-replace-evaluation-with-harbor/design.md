# Binding choices

- **Source.** Start from `harbor-trial/` at commit `307b1d0` in this repository. The
  44 runs used those files. Keep their behaviour unless this change says otherwise.
- **Tasks are committed.** `evaluation/tasks/` holds the six task folders exactly as
  `convert_cases.py` at `307b1d0` writes them from this change's base, with the two
  changes below. The converter itself is not kept, and neither is `evaluation/cases/`.
  Each task folder is complete, because Harbor uploads only that folder.
- **Public check.** `task.toml` of each task gains `public_check` in `[metadata]`, an argument
  list that runs in the task's checkout. For Django it is the list in `public-check.json`. The
  Ansible lists there point at `/workspace`, where the old tool mounted the checkout. In these
  images the checkout is `/app`, so the list uses `/app/lib`, `/app/test/lib` and `/app/test`, as
  the 44 runs did. `round.py` reads the list there and passes it to contestants with `check`
  set. Its settings lose `checks`.
- **Skipped tests.** The converter's `tests/test.sh` for Django is this project's own wrapper, not
  a published file. It trusted the upstream resolution, which ignores skipped tests. It now also
  requires that every named check passed. The published files and `grade_django.py` keep their
  bytes. The Ansible wrapper already requires a pass for every named test.
- **Licences.** The licence texts for the published Django and Ansible files stay with the tasks.
- **Export by exclusion.** `export_factory.py` exports every tracked file of the revision
  except `evaluation/`, `openspec/` and `tests/`. It uses no list of Factory files, and
  only the standard library. The export still reports the revision it came from, as
  `factory_install` in `evaluation/delivery.py` does, without the excluded contents or
  their Git objects.
- **Loose tie.** The launcher uses the paths of the Coordinator role and the workflow, the
  commands `init`, `start`, `dispatch` and `complete`, and an overrides file. It reads
  run records only after the agent has ended, for the report. If a record cannot be read,
  the result says so and the trial and its grade stand.
- **Models are observed.** For every Codex session the result's metadata names the model
  and effort from that session's own log. For every worker turn it names the requested
  and observed settings, as today. Sessions without this information are marked unknown.
- **No default model.** Nothing in `evaluation/` picks a model. The guide's examples name some.
- **Old results.** Leave `evaluation/results/` alone. It is ignored by Git and holds the user's
  records.
- **Archived changes** stay as they are, also where they link to files that go.
