"""Resolve role settings and supply the instructions and arguments for a launch."""
import json
import os
from pathlib import Path
import re

from .common import Refused, digest, git, local, read_json, require

RUN_ROLES = ("designer", "coordinator", "builder", "verifier", "observer")
ROLE_DEFAULTS = {
    role: {"runtime": "codex", "model": "gpt-6.2-sol", "effort": "high"}
    for role in ("designer", "coordinator", "builder", "observer", "explorer", "architect")
}
ROLE_DEFAULTS["verifier"] = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
ROLE_FIELDS = ("runtime", "model", "effort")
RUNTIMES = {"codex", "claude-code"}
MODEL_ALIASES = {"default", "best", "opus", "sonnet", "haiku", "opusplan"}
ROLE_DEFAULTS_KEY = "neumannFactory.roleDefaultsFile"
STALE_SELECTION = ("Role settings or Factory revision changed since pre-launch resolution. Resolve again "
                   "with role-settings --role coordinator and open a fresh Coordinator before starting.")


def validate_entries(entries, source, require_runtime=False):
    require(isinstance(entries, dict), f"{source}.roles must be an object.")
    for role, entry in entries.items():
        require(role in ROLE_DEFAULTS, f"{source}.roles: unknown role {role!r}.")
        name = f"{source}.roles.{role}"
        require(isinstance(entry, dict) and entry, f"{name} must be a nonempty object.")
        require(entry.keys() <= set(ROLE_FIELDS), f"{name} supports runtime, model and effort.")
        require(not require_runtime or "runtime" in entry, f"{name}.runtime is required.")
        if "runtime" in entry:
            require(isinstance(entry["runtime"], str) and entry["runtime"] in RUNTIMES,
                    f"{name}.runtime must be codex or claude-code.")
        if "model" in entry:
            require(isinstance(entry["model"], str)
                    and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:/-]{0,127}", entry["model"])
                    and entry["model"].lower() not in MODEL_ALIASES | {"unknown"},
                    f"{name}.model must be a concrete model ID.")
        if "effort" in entry:
            require(isinstance(entry["effort"], str)
                    and re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", entry["effort"])
                    and entry["effort"] not in {"default", "unknown"},
                    f"{name}.effort must be an explicit reasoning effort.")
    return entries


def read_settings(path, label):
    try:
        return read_json(path)
    except (OSError, ValueError) as error:
        raise Refused(f"Cannot load {label} from {path}: {error}") from error


def read_overrides(path, label, require_runtime=False):
    data = read_settings(path, label)
    require(isinstance(data, dict) and data.keys() == {"roles"},
            f"{label} must contain a roles object: {path}")
    return validate_entries(data["roles"], f"{label} ({path})", require_runtime)


def read_installation_defaults(framework):
    setting = git(framework, "config", "--local", "--null", "--get-all", ROLE_DEFAULTS_KEY, ok=False)
    if setting.returncode == 1 and not setting.stderr:
        return {}
    require(setting.returncode == 0 and setting.stdout.count(b"\0") == 1,
            f"Set exactly one {ROLE_DEFAULTS_KEY} in the Factory checkout {framework}.")
    path = Path(os.fsdecode(setting.stdout.rstrip(b"\0")))
    require(path.is_absolute(), f"{ROLE_DEFAULTS_KEY} must name an absolute JSON path: {path}")
    return read_overrides(path, ROLE_DEFAULTS_KEY, require_runtime=True)


def resolve_roles(project, installation, caller, roles=RUN_ROLES):
    """Resolve runtime first. Inherit model and effort only within that runtime."""
    result = {}
    for role in roles:
        override = caller.get(role, {})
        defaults = [
            ("project", project.get(role, {})),
            ("installation", installation.get(role, {})),
            ("shipped", ROLE_DEFAULTS[role]),
        ]
        default_runtime = next(entry["runtime"] for _, entry in defaults if "runtime" in entry)
        runtime = override.get("runtime", default_runtime)
        require(runtime == default_runtime or "model" in override,
                f"{role}: a caller runtime switch to {runtime} requires a concrete model ID.")
        layers = [("caller", override), *((source, entry) for source, entry in defaults
                                          if entry.get("runtime") == runtime)]
        chosen, sources = {}, {}
        for field in ROLE_FIELDS:
            for source, entry in layers:
                if field in entry:
                    chosen[field], sources[field] = entry[field], source
                    break
            require(field in chosen, f"{role}: supply an explicit {field} for runtime {runtime} before launch.")
        result[role] = {**chosen, "sources": sources}
    return result


def get_requested_settings(selection):
    return {field: selection[field] for field in ROLE_FIELDS}


def build_runtime_arguments(selection):
    """Translate the saved selection into the host's model and effort arguments."""
    model, effort = selection["model"], selection["effort"]
    if selection["runtime"] == "codex":
        return ["--model", model, "-c", f"model_reasoning_effort={json.dumps(effort)}"]
    return ["--model", model, "--effort", effort]


def get_observed_settings(args):
    return {field: getattr(args, field) or "unknown" for field in ROLE_FIELDS}


def find_setting_mismatches(selection, observations):
    """Report explicit differences and leave missing observations unknown."""
    return [f"{field}: requested {selection[field]}, observed {observations[field]}"
            for field in ROLE_FIELDS if observations[field] not in {"unknown", selection[field]}]


def verify_open_coordinator(selection, observations):
    differences = [f"{field}: requested {selection[field]}, observed {observations[field]}"
                   for field in ROLE_FIELDS if observations[field] != selection[field]]
    require(not differences, "Open Coordinator settings differ or are unknown (" + "; ".join(differences) +
            "). Confirm the app's complete settings for a new run or open a fresh Coordinator "
            "with the requested settings. A resumed run uses its saved selection.")


def read_preflight(path, revision):
    """Reject an obsolete Coordinator selection before reading the selected sources."""
    if path is None:
        return None
    preflight = read_settings(path, "Coordinator pre-launch selection")
    require(isinstance(preflight, dict) and preflight.get("framework_revision") == revision, STALE_SELECTION)
    return preflight


def resolve_for_start(framework, config, args, preflight):
    """Freeze settings for the run and reconcile the open or preselected Coordinator."""
    caller = read_overrides(args.role_overrides, "caller overrides") if args.role_overrides else {}
    installation = read_installation_defaults(framework)
    values = get_observed_settings(args)
    confirmed = None
    require(not args.coordinator_confirmed or args.coordinator_open,
            "--coordinator-confirmed applies only to an already-open Coordinator.")
    if args.coordinator_confirmed:
        confirmation = read_overrides(args.coordinator_confirmed, "user-confirmed Coordinator settings",
                                 require_runtime=True)
        require(confirmation.keys() == {"coordinator"} and confirmation["coordinator"].keys() == set(ROLE_FIELDS),
                "Confirm the complete runtime, model and effort for the Coordinator alone.")
        confirmed = confirmation["coordinator"]
        differences = find_setting_mismatches(confirmed, values)
        require(not differences, "User-confirmed settings conflict with runtime observations (" +
                "; ".join(differences) + "). Open a fresh Coordinator with the intended settings.")
        caller = {**caller, "coordinator": confirmed}
    selections = resolve_roles(config.get("roles", {}), installation, caller)
    if args.coordinator_open and confirmed is None:
        verify_open_coordinator(selections["coordinator"], values)
    if args.coordinator_selection:
        require(preflight.get("role") == "coordinator"
                and preflight.get("argv") == build_runtime_arguments(selections["coordinator"])
                and isinstance(preflight.get("role_settings"), dict)
                and preflight["role_settings"].keys() == selections.keys()
                and all(isinstance(entry, dict) and all(entry.get(field) == selections[role][field]
                          for field in ROLE_FIELDS) for role, entry in preflight["role_settings"].items()),
                STALE_SELECTION)
    return selections, values, confirmed


def select_worker(state, args):
    """Resolve the requested Claude role and check explicit options against the saved selection."""
    role = args.role or {"building": "builder", "verifying": "verifier"}.get(state["phase"], "worker")
    selection = state.get("role_settings", {}).get(role)
    if selection:
        require(selection["runtime"] == "claude-code",
                f"{role}: saved runtime is {selection['runtime']}; launch the saved selection in that runtime.")
        for field in ("model", "effort"):
            provided = getattr(args, field)
            require(provided is None or provided == selection[field],
                    f"{role}: saved {field} is {selection[field]}, received {provided}. "
                    "Use the saved settings or start a new bounded run.")
    return role, selection


def read_instructions(run, state, role):
    """Read the exact role snapshot for this run, or the generic worker instructions."""
    # Keep the generic worker available for assignments outside the Factory roles.
    if role == "worker":
        instructions = (b"Act as a generic worker. Base and conditional skills: none. "
                        b"Read a skill named for your task when needed. Report an unavailable skill, "
                        b"block a step whose procedure is explicitly mandatory and continue independent work.")
    else:
        source = f"roles/{role}.md"
        snapshot = next((item for item in state["inputs"]
                         if item["role"] == "framework" and item["source"] == source), None)
        require(snapshot is not None, f"Missing pinned role: {source}")
        instructions = local(run, snapshot["path"]).read_bytes()
        require(digest(instructions) == snapshot["sha256"], f"Pinned role has changed: {source}")
    return instructions
