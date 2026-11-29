# Design decisions

## Store one default per role

The four sources use the same role entries, with one runtime, model and
reasoning effort per configured role. The shipped Factory defaults provide a
complete entry for each of the five roles. Use the defaults from the relevant
Factory revision. Installation defaults, project defaults and caller overrides
can supply only the entries and fields they need. Project defaults live in
`.agent/project.json`. The initial shipped values are

```json
{
  "roles": {
    "designer": {
      "runtime": "codex",
      "model": "gpt-6.2-sol",
      "effort": "high"
    },
    "coordinator": {
      "runtime": "codex",
      "model": "gpt-6.2-sol",
      "effort": "high"
    },
    "builder": {
      "runtime": "codex",
      "model": "gpt-6.2-sol",
      "effort": "high"
    },
    "verifier": {
      "runtime": "claude-code",
      "model": "claude-opus-5-5",
      "effort": "high"
    },
    "observer": {
      "runtime": "codex",
      "model": "gpt-6.2-sol",
      "effort": "high"
    }
  }
}
```

## Select installation defaults

Read `neumannFactory.roleDefaultsFile` from the local Git configuration of
the Factory checkout. The setting points to a JSON file by absolute path.
A missing setting leaves the shipped defaults in effect. A configured file
that cannot be read or validated produces an actionable error. Edit the file
to change installation-level choices for future runs. Set or remove its path
in the Factory checkout as follows.

```sh
git -C "$FACTORY" config --local neumannFactory.roleDefaultsFile \
  "$HOME/.config/neumann-factory/role-defaults.json"

git -C "$FACTORY" config --local --unset neumannFactory.roleDefaultsFile
```

## Resolve overrides before launch

Use the highest applicable value in this order.

1. Caller override for this run
2. Project default in `.agent/project.json`
3. Installation default selected by local Git config
4. Shipped Factory default

Each project or installation role entry must name its `runtime`, even if
it changes only the model or effort. Select the runtime by precedence first.
Fill omitted model and effort fields from lower entries for that same runtime.

A caller can override only the model or effort for the selected runtime.
A caller switching runtimes must name a concrete model for the new runtime.
Resolve a concrete model ID, such as `gpt-6.2-sol` or `claude-opus-5-5`, and an
explicit effort before launch. Ask the caller to supply any unresolved setting.

New attachments use the shipped defaults. Existing attachments can adopt them
by updating their Factory pin to a revision with this capability. Earlier run
records without saved role settings keep their existing launch behaviour.

Read project defaults before launch. For a delivery run, the Coordinator
saves the resulting per-role settings and their sources in the run record.
Repairs, new assignments and a fresh Coordinator resuming that run use the
saved selection. Edits to project or installation defaults affect new runs.
Existing project configuration drift and reconciliation rules still apply.

## Choose settings before opening a session

The Designer and Coordinator can run in peer chats. An automated caller
can also launch the Coordinator directly in an installed runtime. The
caller selects settings before opening a session. A fresh Coordinator
resuming a run uses the saved Coordinator selection.
An initial Designer normally precedes the delivery run and uses the choices
available when that chat opens. A one-off Designer choice is therefore made
before entry. The Design handoff can carry Coordinator launch settings, as
well as the choices the Coordinator needs for the upcoming run. When the host
requires manual chat creation or model selection, present the requested
settings in the opening instructions so the operator can set them before
starting the chat. On resume, the saved choice must be available before the
fresh Coordinator opens.

If the user assigns the Coordinator role to a chat that is already open,
the host has already selected its settings. Before starting a new
interactive run, compare the chat's available settings with the resolved
Coordinator choice. If a setting differs or is unknown, the user can
confirm the app's current runtime, model ID and effort and adopt them as a
caller override for the Coordinator alone. Open a fresh Coordinator with
the intended settings when the user cannot confirm the current choice.
Record user-confirmed selections separately from runtime observations.
Leave unavailable observations unknown. On resume, use the saved
Coordinator settings and open a suitable fresh session if the current
chat cannot establish or apply those settings.

An automated caller opens the Coordinator in its resolved runtime, applies
the model and effort through that runtime's launch controls, and passes the
same run overrides to the Coordinator for recording at `start` and for later
worker dispatch. The evaluation driver owns launch and evidence collection
for its model-matched comparison.

The Coordinator applies the saved settings to the Builder, Verifier and
advisory Observer through the installed runtime's launch controls. The
launcher supplies the saved model ID and effort when each session starts.
Use the runtime's native controls to validate and apply the concrete model ID
and effort. The runtime owns the model requests within that session. If the
launch path cannot apply a requested setting or the runtime rejects it,
surface the role, setting and reason before retrying that role. The same
saved choice can be retried when access returns.
Changing a saved runtime, model or effort requires a new bounded run. If
the user chooses new settings, account for any surviving workers and cancel
the old run using the existing workflow. Preserve its settings and evidence.
Use the existing `start --reason` to record the predecessor run ID and why
it was replaced. The replacement can start from a suitable committed
candidate and gets fresh checks and verification. Use the existing
per-run repair allowance and the existing user scope decision when a
repair budget is exhausted.

For a Claude Code worker, the Coordinator reads the saved settings from `run.json`
and passes the role, model ID and effort to the existing `capture-claude`
command. Use its local session capture and the existing report import. For
the shipped Verifier, the model and effort arguments are
`--model claude-opus-5-5 --effort high`.

## Keep selection and session observations distinct

Record the selected runtime and the requested and observed model ID and
effort separately for each session. If runtime evidence reports a different
model or effort from the saved selection, record both values and block the
role's result. Keep an omitted observation unknown and retain the requested
value. The Coordinator owns run state and uses existing host or launch capture
records as session evidence.

For a Designer chat before a run, state the requested settings in the launch
instructions. The handoff can reference available host session evidence.
Existing verifier evidence and completion rules continue to apply.

## Delegate the launch interface

The Coordinator can choose the exact config keys, override syntax and method
for retrieving settings before launch. Reuse the project attachment, run
record and existing runtime routes. Exercise the normal entry points in a
temporary project. Record a real peer-chat launch and worker dispatch
separately from fixtures, and identify any runtime fields that cannot be
observed.

## Implementation choices

- **Prefer one machine-readable override input.** A structured input can be
  reused by pre-launch resolution and `start`. Independent flags per role are
  simpler for a single override but become harder to pass through an automated
  caller. The pre-launch path must cover an unattached evaluation checkout
  whose Coordinator will initialise the attachment after launch. When
  configuration is present, check that resolution at `start` agrees with what
  the caller used before opening the Coordinator. Keep the accepted-input
  fingerprint and reconciliation rules in place.
- **Use the installed runtime's native worker controls.** Prefer per-spawn
  settings where available, or use native agent definitions.
