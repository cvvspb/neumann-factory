"""Read the project, its Git candidate and the selected Factory revision."""
import hashlib
import json
import math
import os
from pathlib import Path
import re
import uuid

from .common import FACTORY_ROOT, atomic, digest, encoded, git, local, read_json, require, slug
from .role import RUN_ROLES, validate_entries

VERSION_POLICY_KEY = "neumannFactory.versionPolicy"
MAX_RUN_REPAIRS = 4
PACKAGE_SOURCES = tuple(
    f"neumann_factory/{module}.py"
    for module in ("__init__", "common", "project", "role", "run", "session", "evidence", "tracing", "claude")
)
HELPER_SOURCES = ("neumann-factory", *PACKAGE_SOURCES)
DEFINITIONS = ["AGENTS.md", "workflows/change.md"] + ["roles/" + role + ".md" for role in RUN_ROLES]


def validate_config(root, config):
    require(isinstance(config, dict) and config.get("format_version") == 1,
            "Unsupported project configuration format.")
    slug(config.get("project_id"))
    require(isinstance(config.get("framework_ref"), str) and config["framework_ref"],
            "framework_ref must name a committed framework revision.")
    docs = config.get("documents")
    require(isinstance(docs, dict) and docs.get("requirements"), "Reference authoritative requirements.")
    for paths in docs.values():
        require(isinstance(paths, list), "Document groups must be arrays of relative file paths.")
        for path in paths:
            require(isinstance(path, str) and Path(path).parts and Path(path).parts[0] != ".agent",
                    "Canonical documents must live outside .agent/.")
            require(local(root, path).is_file(), "Missing canonical document: " + path)
    checks = config.get("checks")
    require(isinstance(checks, list) and checks, "Configure at least one verification command.")
    ids = []
    for check in checks:
        require(isinstance(check, dict), "Each check must be an object.")
        ids.append(slug(check.get("id")))
        argv = check.get("argv")
        require(isinstance(argv, list) and argv and all(isinstance(x, str) and x for x in argv),
                "Checks need nonempty argument arrays; shell strings are unsupported.")
        require(isinstance(check.get("cwd"), str) and local(root, check["cwd"]).is_dir(),
                "Each check needs an existing project-relative cwd.")
        timeout = check.get("timeout_seconds")
        require(type(timeout) in (float, int) and math.isfinite(timeout) and timeout > 0,
                "Each check needs a positive finite timeout_seconds.")
    require(len(ids) == len(set(ids)), "Duplicate check IDs.")
    require(isinstance(config.get("execution_scope"), dict) and
            all(config["execution_scope"].get(k) for k in ("allowed", "escalate")),
            "execution_scope must define allowed work and escalation rules or references.")
    limit = config.get("repair_limit", 2)
    require(type(limit) is int and 0 <= limit <= MAX_RUN_REPAIRS, "repair_limit must be 0–4.")
    validate_entries(config.get("roles", {}), ".agent/project.json", require_runtime=True)
    return config


def verify_run_storage(root):
    require(git(root, "check-ignore", "-q", "--no-index", ".agent/runs/probe", ok=False).returncode == 0,
            "Add the exact /.agent/runs/ ignore rule before using execution records.")
    require(git(root, "check-ignore", "-q", "--no-index", ".agent/project.json", ok=False).returncode == 1,
            ".agent/project.json must remain trackable; narrow broad ignore rules explicitly.")
    require(not git(root, "ls-files", "--", ".agent/runs/").stdout,
            "Execution files are already tracked. Resolve this explicitly; no files were untracked.")


def initialize(args, root, framework):
    target = local(root, ".agent/project.json")
    source = Path(args.config) if args.config else target
    require(source.is_file(), "Provide --config with your document references and checks.")
    config = validate_config(root, read_json(source))
    ref = args.ref or config["framework_ref"]
    revision = git(framework, "rev-parse", "--verify", ref + "^{commit}").stdout.decode().strip()
    config["framework_ref"] = revision
    if target.exists():
        require(read_json(target) == config, "Existing .agent/project.json differs; preserved unchanged.")
    ignore = local(root, ".gitignore")
    before = ignore.read_bytes() if ignore.exists() else b""
    require(git(root, "check-ignore", "-q", "--no-index", ".agent/project.json", ok=False).returncode == 1,
            "Existing ignore rules hide .agent/project.json; narrow them explicitly before attaching.")
    require(not git(root, "ls-files", "--", ".agent/runs/").stdout,
            "Execution storage contains tracked files; resolve explicitly before attaching.")
    local(root, ".agent/runs")
    if b"/.agent/runs/" not in before.splitlines():
        atomic(ignore, before + (b"\n" if before and not before.endswith(b"\n") else b"") + b"/.agent/runs/\n")
    if not target.exists():
        atomic(target, json.dumps(config, indent=2).encode() + b"\n")
    verify_run_storage(root)
    return {"project_id": config["project_id"], "framework_revision": revision, "config": str(target)}


def read_candidate(root):
    head = git(root, "rev-parse", "--verify", "HEAD").stdout.decode().strip()
    status = git(root, "status", "--porcelain=v1", "--untracked-files=all",
                 "--ignore-submodules=none").stdout.decode(errors="replace")
    dirty = hashlib.sha256(git(root, "diff", "--binary", "HEAD", "--").stdout)
    for raw in git(root, "ls-files", "--others", "--exclude-standard", "-z").stdout.split(b"\0"):
        if raw:
            path = root / os.fsdecode(raw)
            dirty.update(raw + b"\0")
            dirty.update(os.fsencode(os.readlink(path)) if path.is_symlink() else path.read_bytes())
    return {"commit": head, "status": status, "dirty_fingerprint": dirty.hexdigest()}


def resolve_commit(root, revision):
    result = git(root, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}", ok=False)
    require(result.returncode == 0, "Unknown accepted project revision: " + revision)
    return result.stdout.decode().strip()


def _read_change_input(root, path, revision):
    source = local(root, path)
    parts = Path(path).parts
    require(parts and parts[0] not in {".agent", ".git"},
            "Expected an authoritative project file outside .agent/ and .git/: " + path)
    require(source.is_file(), "Missing accepted working-tree file: " + path)
    data = source.read_bytes()
    if revision:
        # Use the Git blob's original bytes, including line endings. Limit the
        # comparison to a regular file at this exact path in the accepted tree.
        name = str(Path(path))
        entry = git(root, "--literal-pathspecs", "ls-tree", "-z", revision, "--", name).stdout
        require(entry.startswith((b"100644 blob ", b"100755 blob ")),
                "No regular file at accepted revision " + revision + ": " + path)
        blob = entry.split(b"\t", 1)[0].split()[2].decode()
        require(data == git(root, "cat-file", "blob", blob).stdout,
                "File differs from accepted revision " + revision + ": " + path)
    return data


def read_change_inputs(root, agreement):
    revision = agreement.get("accepted_revision")
    change = agreement["change"]
    entries = [("change", change, _read_change_input(root, change, revision))]
    for path in agreement.get("binding_files", []):
        entries.append(("binding", path, _read_change_input(root, path, revision)))
    return entries


def select_framework_revision(framework, config):
    setting = git(framework, "config", "--local", "--null", "--get-all", VERSION_POLICY_KEY, ok=False)
    if setting.returncode == 1 and not setting.stderr:
        return config.get("framework_ref") or resolve_commit(framework, "HEAD")
    require(setting.returncode == 0 and setting.stdout == b"latest\0",
            f"Set exactly one {VERSION_POLICY_KEY}=latest in the Factory checkout {framework}, "
            "or unset the key to restore the default.")
    main = git(framework, "show-ref", "--verify", "--hash", "refs/heads/main", ok=False)
    revision = main.stdout.decode().strip()
    require(main.returncode == 0 and git(framework, "cat-file", "-t", revision, ok=False).stdout == b"commit\n",
            f"{VERSION_POLICY_KEY}=latest requires a local refs/heads/main commit in {framework}.")
    return revision


def read_pinned_helper(framework, revision):
    """Compare the entire executing helper with Git and reuse those bytes for snapshots."""
    require(re.fullmatch(r"[0-9a-f]{40,64}", revision), "Pin framework_ref to a full commit using init.")
    git(framework, "rev-parse", "--verify", revision + "^{commit}")
    sources = {}
    for path in HELPER_SOURCES:
        data = git(framework, "show", revision + ":" + path).stdout
        detail = "" if path == "neumann-factory" else f" ({path})"
        require(local(FACTORY_ROOT, path).read_bytes() == data,
                f"Helper differs from selected Factory revision {revision}{detail}. In the Factory checkout, run "
                f"'git worktree add --detach /path/to/factory-at-revision {revision}' and invoke that "
                "worktree's neumann-factory with the same project and run arguments.")
        sources[path] = data
    return sources


def verify_dispatch_sources(state):
    """Check the shared modules against the run, even from a standalone launcher copy."""
    recorded = {entry["source"]: entry["sha256"] for entry in state["inputs"]
                if entry["role"] == "framework" and entry["source"].startswith("neumann_factory/")}
    if not recorded:
        return  # Runs created by the single-file helper have no package snapshot.
    for path in PACKAGE_SOURCES:
        require(digest(local(FACTORY_ROOT, path).read_bytes()) == recorded.get(path),
                f"Helper differs from selected Factory revision {state['framework_revision']} ({path}). "
                "Use the matching Factory checkout to launch this worker.")


def read_project_configuration(root):
    raw = local(root, ".agent/project.json").read_bytes()
    return validate_config(root, json.loads(raw)), raw


def read_inputs(root, framework, agreement, revision, configuration=None):
    config, raw = configuration if configuration is not None else read_project_configuration(root)
    helper = read_pinned_helper(framework, revision)
    entries = [("configuration", ".agent/project.json", raw)]
    paths = {p for group in config["documents"].values() for p in group}
    if local(root, "AGENTS.md").exists():
        paths.add("AGENTS.md")
    for path in sorted(paths):
        entries.append(("document", path, local(root, path).read_bytes()))
    entries.extend(read_change_inputs(root, agreement))
    entries.extend(("framework", path, data) for path, data in helper.items())
    for path in DEFINITIONS:
        entries.append(("framework", path, git(framework, "show", revision + ":" + path).stdout))
    manifest = sorted([role, path, digest(data)] for role, path, data in entries)
    fingerprint = digest(encoded({"framework_revision": revision, "files": manifest}))
    return config, entries, fingerprint


def save_snapshot(run, entries):
    prefix = "inputs/" + uuid.uuid4().hex[:12]
    manifest = []
    for role, path, data in entries:
        destination = prefix + "/" + role + "/" + path
        file = local(run, destination)
        file.parent.mkdir(parents=True, exist_ok=True)
        with file.open("xb") as out:
            out.write(data)
        manifest.append({"role": role, "source": path, "path": destination, "sha256": digest(data)})
    return manifest
