"""Resolve role settings and supply the instructions and arguments for a launch."""
import json
from pathlib import Path
import re

from .common import Refused, digest, local, require

RUN_ROLES = ("designer", "coordinator", "builder", "verifier", "observer")
ROLE_DEFAULTS = {
    role: {"runtime": "codex", "model": "gpt-6.2-sol", "effort": "high"}
    for role in ("designer", "coordinator", "builder", "observer", "explorer", "architect")
}
ROLE_DEFAULTS["verifier"] = {"runtime": "claude-code", "model": "claude-opus-5-5", "effort": "high"}
ROLE_FIELDS = ("runtime", "model", "effort")
RUNTIMES = {"codex", "claude-code"}
MODEL_ALIASES = {"default", "best", "opus", "sonnet", "haiku", "opusplan"}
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


def read_settings(path, label, *, object_pairs_hook=None):
    try:
        return json.loads(path.read_bytes(), object_pairs_hook=object_pairs_hook)
    except (OSError, ValueError) as error:
        raise Refused(f"Cannot load {label} from {path}: {error}") from error


def read_overrides(path, label, require_runtime=False):
    data = read_settings(path, label)
    require(isinstance(data, dict) and data.keys() == {"roles"},
            f"{label} must contain a roles object: {path}")
    return validate_entries(data["roles"], f"{label} ({path})", require_runtime)


def read_user_defaults(path):
    try:
        path.lstat()  # Report dangling symlinks as unreadable.
    except FileNotFoundError:
        return {}
    require(path.is_file(), f"Cannot load user defaults from {path}: expected a regular file.")
    return read_overrides(path, "user defaults", require_runtime=True)


def resolve_roles(project, caller, roles=RUN_ROLES):
    """Resolve runtime first. Inherit model and effort only within that runtime."""
    user_path = Path.home() / ".config/neumann-factory/role-defaults.json"
    user = read_user_defaults(user_path)
    result = {}
    for role in roles:
        override = caller.get(role, {})
        defaults = [
            ("project", project.get(role, {})),
            ("user", user.get(role, {})),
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
            else:
                origin = f" ({user_path})" if user.get(role, {}).get("runtime") == runtime else ""
                raise Refused(f"{role}{origin}: supply an explicit {field} for runtime {runtime} before launch.")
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


def selection_output(revision, selections, selected_role):
    result = {"framework_revision": revision, "role_settings": selections}
    if selected_role and selections:
        result["role"] = selected_role
        result["argv"] = build_runtime_arguments(selections[selected_role])
    return result


def _selection_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"Duplicate selection key {key!r}.")
        result[key] = value
    return result


def _caller_fields(settings, label):
    require(isinstance(settings, dict) and settings.keys() == set(RUN_ROLES),
            f"{label} must include settings for every delivery role.")
    fields = set(ROLE_FIELDS)
    caller = {}
    for name, entry in settings.items():
        require(isinstance(entry, dict) and entry.keys() == fields | {"sources"},
                f"{label}: {name} must include runtime, model, effort and sources.")
        sources = entry["sources"]
        require(isinstance(sources, dict) and sources.keys() == fields
                and all(source in ("caller", "project", "user", "shipped") for source in sources.values()),
                f"{label}: invalid field sources for {name}.")
        override = {field: entry[field] for field in ROLE_FIELDS if sources[field] == "caller"}
        if override:
            caller[name] = override
    return validate_entries(caller, label)


def resolve_for_start(config, revision, path):
    """Recover caller choices and compare the selection with fresh resolution."""
    project = config.get("roles", {})
    if path is None:
        return resolve_roles(project, {})
    label = f"Coordinator role settings ({path})"
    supplied = read_settings(path, "Coordinator role settings", object_pairs_hook=_selection_object)
    require(isinstance(supplied, dict) and supplied.keys() == {"framework_revision", "role_settings", "role", "argv"}
            and supplied["role"] == "coordinator",
            f"{label} must be the resolved output of role-settings --role coordinator.")
    require(supplied["framework_revision"] == revision, STALE_SELECTION)
    caller = _caller_fields(supplied["role_settings"], label)
    selections = resolve_roles(project, caller)
    require(supplied == selection_output(revision, selections, "coordinator"), STALE_SELECTION)
    return selections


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
