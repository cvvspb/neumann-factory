"""Deliver optional tracing observations independently of run evidence."""
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

from .common import FACTORY_ROOT, Refused, encoded, git, require, runtime_identity, stop_group

LANGSMITH_PLUGIN = FACTORY_ROOT / "tracing/langsmith.py"


def retry_trace(project, run, directory, record, *, nest):
    """Load the optional bundled adapter only for an explicit retry."""
    require(tracing_plugin(project, run, retry=True) == "langsmith",
            "This retry needs the LangSmith tracing plugin selected in this checkout.")
    ignored = git(project, "check-ignore", "-q", "--no-index",
                  str(directory.relative_to(project)) + "/", ok=False)
    require(ignored.returncode == 0, "The capture directory must be ignored by Git.")
    spec = importlib.util.spec_from_file_location("langsmith_adapter", LANGSMITH_PLUGIN)
    adapter = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(adapter)
    if nest:
        return adapter.nest_dispatch(project, run, directory, record)
    return adapter.publish_saved_capture(project, directory, record)


def tracing_plugin(root, run, *, retry=False):
    setting = git(root, "config", "--local", "--get", "neumannFactory.tracingPlugin", ok=False)
    if setting.returncode == 1:
        # Saved operations and receipts predate explicit plugin selection.
        if retry or (run / "langsmith-run.json").is_file() or git(
            root, "config", "--local", "--get-regexp", r"^neumannfactory\.langsmith", ok=False
        ).stdout:
            return "langsmith"
        return None
    selection = os.fsdecode(setting.stdout.rstrip(b"\n"))
    if setting.returncode or not (selection in {"off", "langsmith"} or Path(selection).is_absolute()):
        print("Tracing disabled: neumannFactory.tracingPlugin needs off, langsmith or an absolute executable path.",
              file=sys.stderr)
        return None
    return None if selection == "off" else selection


def tracing_call(root, command, payload, timeout, *, reply=False, quiet=False, env=None):
    with subprocess.Popen(command, cwd=root, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE if reply else subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL if quiet else None, start_new_session=True) as process:
        try:
            output, _ = process.communicate(encoded(payload), timeout=timeout)
        except (subprocess.TimeoutExpired, KeyboardInterrupt):
            stop_group(process)
            raise
    require(process.returncode == 0, "exit status " + str(process.returncode))
    return json.loads(output) if reply and output else None


def observe(root, plugin, event, env=None):
    """Deliver one metadata observation outside run state and evidence."""
    if plugin is None:
        return {}
    bundled = plugin == "langsmith"
    command = [sys.executable, str(LANGSMITH_PLUGIN)] if bundled else [plugin]
    try:
        receipt = tracing_call(root, command, {"version": 1, **event}, 90 if bundled else 3,
                               reply=bundled, quiet=not bundled, env=env)
        return {"langsmith": receipt} if receipt else {}
    except (OSError, ValueError, Refused, subprocess.TimeoutExpired) as error:
        print(f"Tracing plugin {plugin} failed for {event['event']}: {error}", file=sys.stderr)
        return {}


def observe_run(root, run, state, event):
    plugin = tracing_plugin(root, run)
    assignment = state["assignments"][-1]
    data = {key: state[key] for key in ("project_id", "run_id", "framework_revision", "created_at", "phase")}
    data.update(event=event, timestamp=state["updated_at"], blocker_count=len(state["blockers"]),
                assignment_id=assignment["id"], attempt=assignment["attempt"])
    _, _, thread_id = runtime_identity()
    if thread_id:
        data["coordinator_chat_id"] = thread_id
    return observe(root, plugin, data)
