"""Trace a finished run from its saved files. Delivery does not use this module."""
from datetime import datetime, timezone
import json
import os
import subprocess
import uuid

from .agents import RUNTIMES, Activity, read_activity
from .common import TERMINAL, Refused, checkout, encoded, git, local, read_json, require

EU_LANGSMITH_API = "https://eu.api.smith.langchain.com"
EU_LANGSMITH_SITE = "https://eu.smith.langchain.com/"
LANGSMITH_ACCOUNTS = ("LANGSMITH_API_KEY", "LANGCHAIN_API_KEY", "LANGSMITH_WORKSPACE_ID")
PROVIDERS = {"codex": "openai", "claude-code": "anthropic"}
UPLOAD_SIZE = 100           # spans in one request
TIME_LIMIT = 60             # seconds for one request


def build(run):
    """Return the trace of a finished run as plain data, without the content of any conversation.

    The IDs follow from the run, so tracing it again gives the same ones.
    """
    facts, phase = run.facts, run.progress.phase
    require(phase in TERMINAL, f"Run {facts.run_id} is still {phase}. Only a finished run can be traced.")
    damage = run.damage
    require(not damage, f"Run {facts.run_id} is damaged. " + "; ".join(damage))
    identity = _identify(uuid.NAMESPACE_URL, f"neumann-factory:{facts.project_id}:{facts.run_id}")
    return {"id": identity, "project_id": facts.project_id, "run_id": facts.run_id,
            "factory_versions": run.factory_versions, "outcome": phase,
            "started_at": facts.created_at, "finished_at": run.updated_at,
            # The reason of a step can quote the user or the Coordinator, so it stays in the run.
            "steps": [{"id": _identify(identity, f"step {number}"), "event": entry["event"], "at": entry["at"]}
                      for number, entry in enumerate(run.timeline)],
            "workers": [_describe_worker(run, identity, item) for item in run.sessions.summary().invocations]}


def upload(run, trace):
    """Send a run's trace to the EU LangSmith project of its checkout.

    Return the link, or None if LangSmith accepted the trace but gave no link.
    """
    project, profile = _find_destination(run)
    spans = list(_spans(trace, project))
    for first in range(0, len(spans), UPLOAD_SIZE):
        _call_langsmith(profile, "api", "runs/batch", "-X", "POST", "--input", "-",
                        payload={"post": spans[first:first + UPLOAD_SIZE]})
    try:
        url = json.loads(_call_langsmith(
            profile, "--format", "json", "runs", "get-url", "--project", project, "--run-id", trace["id"],
            "--trace-id", trace["id"], "--start-time", trace["started_at"]))["url"]
        return url if url.startswith(EU_LANGSMITH_SITE) else None
    except (Refused, ValueError, KeyError, TypeError, AttributeError):
        return None


def _identify(parent, name):
    """Derive an ID. A name from a worker's output can hold characters that UTF-8 cannot encode."""
    return str(uuid.uuid5(uuid.UUID(str(parent)), name.encode("utf-8", "backslashreplace").decode()))


def _describe_worker(run, trace_id, item):
    capture = run.sessions.read_capture(item["invocation_id"])
    identity = _identify(trace_id, "worker " + item["invocation_id"])
    runtime = item["requested"]["runtime"]
    started, finished = (value and datetime.fromisoformat(value)
                         for value in (capture["started_at"], capture["finished_at"]))
    if started:
        activity = read_activity(runtime, capture["session_id"], capture["resumed"], capture["stdout"], started, finished)
    else:
        activity = Activity((), "unknown", {}, "The start of this turn was not saved.")
    reported = capture["observed"].get("model", "unknown")
    return {"id": identity, "invocation_id": item["invocation_id"], "role": item["role"], "runtime": runtime,
            "model": activity.model if reported == "unknown" else reported,
            "assignment": capture["assignment_id"], "attempt": capture["attempt"], "outcome": item["outcome"],
            **{key: capture[key] for key in ("started_at", "finished_at", "duration_ms")},
            "tokens": activity.tokens, "no_steps_because": activity.problem,
            "steps": [{"id": _identify(identity, step["key"]),
                       **{key: value for key, value in step.items() if key != "key"}} for step in activity.steps]}


# LangSmith


def _find_destination(run):
    """Return the LangSmith project and CLI profile that the project's checkout configures."""
    root, values = _find_checkout(run), []
    for name in ("langsmithEuProject", "langsmithProfile"):
        setting = git(root, "config", "--local", "--get", "neumannFactory." + name, ok=False)
        values.append(setting.stdout.decode().strip())
        require(setting.returncode == 0 and values[-1],
                f"The Git setting neumannFactory.{name} is missing in {root}.", "Set it to upload traces.")
    return values


def _find_checkout(run):
    """Return the run's checkout, or the current one of the same project once the run outlived its own."""
    for path in (run.root, None):
        try:
            root = checkout(path)
            if read_json(local(root, ".agent/project.json"))["project_id"] == run.facts.project_id:
                return root
        except (OSError, ValueError, KeyError, TypeError, Refused):
            continue
    raise Refused(f"The checkout of this run is gone: {run.root}.",
                  f"To upload its trace, run this command inside a checkout of project {run.facts.project_id}.")


def _call_langsmith(profile, *args, payload=None):
    env = {key: value for key, value in os.environ.items() if key not in LANGSMITH_ACCOUNTS}
    env.update(LANGSMITH_ENDPOINT=EU_LANGSMITH_API, LANGSMITH_PROFILE=profile)
    try:
        result = subprocess.run(["langsmith", *args], env=env, capture_output=True, timeout=TIME_LIMIT,
                                input=b"" if payload is None else encoded(payload))
    except subprocess.TimeoutExpired:
        raise Refused(f"The LangSmith CLI gave no answer within {TIME_LIMIT} seconds.") from None
    except OSError as error:
        raise Refused(f"The LangSmith CLI did not start: {error}") from error
    said = result.stderr.decode(errors="replace").strip()[-500:]
    require(result.returncode == 0, f"The LangSmith CLI ended with exit status {result.returncode}. {said}".strip())
    return result.stdout


def _spans(trace, project):
    """Yield a span for the run and for everything in it, each after its parent."""
    def span(item, parent, name, kind, started, finished, *, error=None, **metadata):
        start = datetime.fromisoformat(started).astimezone(timezone.utc)
        order = start.strftime("%Y%m%dT%H%M%S%fZ") + item["id"]
        return {"id": item["id"], "trace_id": trace["id"], "session_name": project, "name": name, "run_type": kind,
                "start_time": started, "end_time": finished or started,     # LangSmith shows no end as still running.
                "inputs": {}, "outputs": {key: value for key, value in item.items() if key not in ("steps", "workers")},
                "extra": {"metadata": {"project_id": trace["project_id"], "run_id": trace["run_id"], **metadata}},
                "dotted_order": f"{parent['dotted_order']}.{order}" if parent else order,
                **({"parent_run_id": parent["id"]} if parent else {}), **({"error": error} if error else {})}

    root = span(trace, None, "Factory run " + trace["run_id"], "chain", trace["started_at"], trace["finished_at"])
    yield root
    for step in trace["steps"]:
        yield span(step, root, step["event"], "chain", step["at"], step["at"])
    for worker in trace["workers"]:
        turn = span(worker, root, f"{RUNTIMES[worker['runtime']]} {worker['role']} · "
                                  f"assignment {worker['assignment']}, attempt {worker['attempt']}", "chain",
                    worker["started_at"] or trace["started_at"], worker["finished_at"],
                    error=None if worker["outcome"] == "registered" else f"The turn ended as {worker['outcome']}.")
        yield turn
        for step in worker["steps"]:
            times = step["started_at"], step["finished_at"]
            if step["kind"] == "response":
                yield span(step, turn, "Model response", "llm", *times,
                           ls_provider=PROVIDERS[worker["runtime"]], ls_model_name=step["model"])
            else:
                yield span(step, turn, step["name"], "tool", *times,
                           error="The runtime reported a tool error." if step["outcome"] == "error" else None)
