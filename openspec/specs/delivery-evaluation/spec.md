# Delivery evaluation

## Purpose

Compare how solvers deliver the same accepted change from a common starting point. Use repeatable grading to assess correctness without human rescue and report elapsed time and cost separately.

## Requirements

### Requirement: Compare any contestant on the same task

The evaluation SHALL hold each case as one self-contained Harbor task with a brief, a
pinned image, a reference fix and hidden tests. Every contestant SHALL start from the
same checkout with the same brief and time limit. The operator SHALL name the agent, model and
effort of each contestant, and no file of the evaluation SHALL choose a model by default.

#### Scenario: Compare a model with and without the Factory

- **WHEN** the operator runs a plain agent and the Factory on one task, both with a model they name
- **THEN** both get the same checkout, brief and time limit
- **AND** the plain run needs nothing from the Factory

#### Scenario: Add a task for another project

- **WHEN** a contributor adds a task folder
- **THEN** it can be run and graded without a change to the launcher or the round runner

### Requirement: Grade with hidden tests

A task SHALL be graded by its published tests after the agent has ended. A pass SHALL require
every named test to have run and passed. The reference fix and the hidden tests SHALL stay out of
reach of the agent, including through the Factory installation. A new or changed task SHALL
count only after its reference fix has passed and its unchanged checkout has failed.

#### Scenario: An expected test did not run

- **WHEN** the test command succeeds but a named test has no passing result
- **THEN** the trial does not pass

#### Scenario: The Factory repository holds the solutions

- **WHEN** a Factory revision is exported for a contestant
- **THEN** the export and its Git objects contain no reference fix and no hidden test

### Requirement: Run any Factory revision without following its files

The evaluation SHALL run the Factory through its commands and its Coordinator role and workflow. The
export SHALL take the revision's tracked files except the evaluation, the specs and the tests, without
a list of Factory modules. Saved run records SHALL be read only for the report.

#### Scenario: A revision adds, renames or removes a module

- **WHEN** a Factory revision changes the files of its package
- **THEN** it can be exported and run without a change to the evaluation

#### Scenario: A revision changes its run record

- **WHEN** the launcher cannot read the records of a finished run
- **THEN** the result says that they could not be read
- **AND** the trial, its grade and the token count of the Codex sessions stand

### Requirement: Show which model did the work

The operator SHALL set the runtime, model and effort of the Builder and the Verifier for a Factory
contestant, and the Coordinator SHALL be told to keep them. The result SHALL show the requested and
observed settings of every worker turn, and the model and effort that every Codex session logged.
A missing observation SHALL be shown as unknown. Token use and cost SHALL cover every session.

#### Scenario: A worker ran on another model

- **WHEN** the Coordinator dispatched a worker with settings other than the chosen ones
- **THEN** the result marks that turn as not chosen, and its grade stays available

#### Scenario: A role uses Claude Code

- **WHEN** a role is set to Claude Code
- **THEN** the launcher refuses to start without the separate subscription token
- **AND** it passes on what the operator says the user approved to send
- **AND** the usage of the Claude turns is counted under their own model

### Requirement: Run a round of contestants and tasks

The round runner SHALL run the chosen contestants on the chosen tasks, with a limit on how many run at
once. It SHALL finish one task for every contestant before it starts the next task, as far as the limit
allows. A repeated call SHALL keep trials that have a result and run the missing ones. It SHALL
report a trial that ended with an error apart from a trial that failed its tests.

#### Scenario: An interrupted round continues

- **WHEN** the operator starts the same round again after an interruption
- **THEN** finished trials are kept and only the others run

#### Scenario: A trial could not be graded

- **WHEN** a trial ends with an error of the environment or the agent's launch
- **THEN** the round names it as an error and continues with the others
