## Context

A worker can run for a long time. The Coordinator may need to inspect the
run or save a checkpoint while that worker is running.

This decision supersedes the requirement in `extract-factory-modules` to
keep both executable names. It retains the module boundaries and revision
checks from that change.

## Goals / Non-Goals

Give the Coordinator one Factory command for launching a Claude Code session.
Keep the existing choice of when to launch and when to import its output.
Leave native Codex dispatch, evidence rules and the run format unchanged.

## Decisions

- Run reads the current assignment and validates the run and pinned sources.
  Session builds the role-specific task, starts the capture and later validates
  its association with a report. The Claude module handles the process,
  its stream and the capture files.
- Launch reads one snapshot without the Coordinator write lock. Only
  `checkpoint --session-capture` admits the finished invocation to run state.
  It rechecks run, assignment and attempt so a late result cannot be applied
  to a new attempt.
- Tracing retries reuse an existing capture and never start a worker. Keep
  the optional adapter out of the ordinary command path.
- Remove the old executable and update callers together. There is no
  compatibility alias.

## Risks / Trade-offs

A caller using the previous executable must switch commands. The command
examples, tracing adapter and isolated launch tests exercise the new path.
