"""Read the project, its Git candidate and the selected Factory revision."""
import hashlib
from io import BytesIO
import json
import math
import os
from pathlib import Path
import re
from stat import S_ISREG
import uuid

from .common import FACTORY_ROOT, Refused, atomic, digest, encoded, git, local, read_json, require, slug
from .role import ROLE_DEFAULTS, validate_entries

VERSION_POLICY_KEY = "neumannFactory.versionPolicy"
CHECK_DIRECTORY_PROBLEM = "Unavailable check working directory for "
AGREEMENT_ROLES = {"change", "binding"}
PACKAGE_SOURCES = tuple(
    f"neumann_factory/{module}.py"
    for module in ("__init__", "common", "project", "role", "run", "session", "evidence", "tracing", "claude",
                   "feedback", "feedback_hosts")
)
HELPER_SOURCES = ("neumann-factory", *PACKAGE_SOURCES)
DEFINITIONS = ["AGENTS.md", "workflows/change.md"] + ["roles/" + role + ".md" for role in ROLE_DEFAULTS]


def effective_check(check):
    """Use the same defaults for validation, execution and captured evidence."""
    return {"cwd": ".", "timeout_seconds": 300, **check}


def _validate_check_cwd(cwd):
    require(isinstance(cwd, str) and cwd and "\0" not in cwd
            and not Path(cwd).is_absolute() and ".." not in Path(cwd).parts,
            "Each check needs a valid project-relative cwd.")


def require_check_directory(root, definition):
    """Resolve the configured cwd without accepting symlinks or a fallback."""
    cwd = definition["cwd"]
    _validate_check_cwd(cwd)
    try:
        directory = local(root, cwd)
        require(directory.is_dir() and os.access(directory, os.X_OK),
                "Expected an accessible directory.")
    except (OSError, Refused) as error:
        raise Refused(f"{CHECK_DIRECTORY_PROBLEM}{definition['id']} ({cwd}). {error}") from error
    return directory


def check_directory_problems(root, checks):
    problems = []
    for check in checks:
        try:
            require_check_directory(root, effective_check(check))
        except Refused as error:
            problems.append(str(error))
    return problems


def _document_paths(root, documents):
    require(isinstance(documents, list) and documents,
            "documents must be a nonempty list of project-relative file paths.")
    paths = set()
    for path in documents:
        require(isinstance(path, str) and Path(path).parts and not Path(path).is_absolute()
                and ".." not in Path(path).parts and "\0" not in path
                and Path(path).parts[0] not in {".agent", ".git"},
                "Canonical documents must be files outside .agent/ and .git/.")
        paths.add(str(Path(path)))
    if os.path.lexists(root / "AGENTS.md"):
        paths.add("AGENTS.md")
    return paths


def validate_config(root, config, *, require_documents=True, require_check_directories=True):
    require(isinstance(config, dict), "Project configuration must be an object.")
    require("repair_limit" not in config,
            "Remove the obsolete repair_limit setting from .agent/project.json. New runs use a fixed allowance.")
    slug(config.get("project_id"))
    require(isinstance(config.get("framework_ref"), str)
            and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", config["framework_ref"]),
            "framework_ref must be a full Factory commit ID. Run init to fill a missing pin.")
    paths = _document_paths(root, config.get("documents"))
    if require_documents:
        for path in paths:
            require(local(root, path).is_file(), "Missing canonical document: " + path)
    checks = config.get("checks")
    require(isinstance(checks, list) and checks, "Configure at least one verification command.")
    ids = []
    for check in checks:
        require(isinstance(check, dict), "Each check must be an object.")
        check = effective_check(check)
        ids.append(slug(check.get("id")))
        argv = check.get("argv")
        require(isinstance(argv, list) and argv and all(isinstance(x, str) and x and "\0" not in x for x in argv),
                "Checks need nonempty argument arrays; shell strings are unsupported.")
        if require_check_directories:
            require_check_directory(root, check)
        else:
            _validate_check_cwd(check["cwd"])
        timeout = check["timeout_seconds"]
        require(type(timeout) in (float, int) and math.isfinite(timeout) and timeout > 0,
                "Each check needs a positive finite timeout_seconds.")
    require(len(ids) == len(set(ids)), "Duplicate check IDs.")
    validate_entries(config.get("roles", {}), ".agent/project.json", require_runtime=True)
    return config


def _check_attachment_storage(root):
    runs = local(root, ".agent/runs")
    require(not runs.exists() or runs.is_dir(), ".agent/runs must be a directory.")
    require(git(root, "check-ignore", "-q", "--no-index", ".agent/project.json", ok=False).returncode == 1,
            ".agent/project.json must remain trackable; narrow broad ignore rules explicitly.")
    require(not git(root, "ls-files", "--", ".agent/runs").stdout,
            "Execution files are already tracked. Resolve this explicitly; no files were untracked.")


def verify_run_storage(root):
    _check_attachment_storage(root)
    require(git(root, "check-ignore", "-q", "--no-index", ".agent/runs/probe", ok=False).returncode == 0,
            "Add the exact /.agent/runs/ ignore rule before using execution records.")


def _repository_id(root):
    # Git lists the main worktree first, even from a linked worktree.
    listing = git(root, "worktree", "list", "--porcelain", "-z").stdout
    primary = listing.split(b"\0", 1)[0].removeprefix(b"worktree ")
    name = Path(os.fsdecode(primary)).name
    identifier = re.sub(r"[^a-zA-Z0-9_-]+", "-", name).lstrip("-_")[:80]
    return identifier or "project-" + digest(os.fsencode(name))[:12]


def initialize(root, framework):
    target = local(root, ".agent/project.json")
    require(target.is_file(), "Create .agent/project.json with documents and checks before running init.")
    config = read_json(target)
    require(isinstance(config, dict), "Project configuration must be an object.")
    missing = {}
    if "project_id" not in config:
        missing["project_id"] = _repository_id(root)
    if "framework_ref" not in config:
        missing["framework_ref"] = select_framework_revision(framework, config)
    config.update(missing)
    validate_config(root, config)
    revision = config["framework_ref"]
    require(git(framework, "cat-file", "-t", revision, ok=False).stdout == b"commit\n",
            f"framework_ref is not a commit in the Factory checkout: {revision}")
    _check_attachment_storage(root)
    ignore = local(root, ".gitignore")
    before = ignore.read_bytes() if ignore.exists() else b""
    if b"/.agent/runs/" not in before.splitlines():
        atomic(ignore, before + (b"\n" if before and not before.endswith(b"\n") else b"") + b"/.agent/runs/\n")
    verify_run_storage(root)
    if missing:
        atomic(target, json.dumps(config, indent=2).encode() + b"\n")
    return {"project_id": config["project_id"], "framework_revision": revision, "config": str(target)}


def read_candidate(root):
    head = git(root, "rev-parse", "--verify", "HEAD").stdout.decode().strip()
    status = git(root, "status", "--porcelain=v1", "--untracked-files=all",
                 "--ignore-submodules=none").stdout.decode(errors="replace")
    dirty = hashlib.sha256(git(root, "diff", "--no-ext-diff", "--no-textconv", "--binary", "HEAD", "--").stdout)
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


def _read_commit_file(root, path, revision, *, allow_missing=False):
    # Compare the original blob bytes, including line endings, at the exact path.
    entry = git(root, "--literal-pathspecs", "ls-tree", "-z", revision, "--", str(Path(path))).stdout
    if not entry and allow_missing:
        return None
    require(entry.startswith((b"100644 blob ", b"100755 blob ")),
            "No regular file at revision " + revision + ": " + path)
    blob = entry.split(b"\t", 1)[0].split()[2].decode()
    return git(root, "cat-file", "blob", blob).stdout


def _read_change_input(root, path, revision):
    source = local(root, path)
    parts = Path(path).parts
    require(parts and parts[0] not in {".agent", ".git"},
            "Expected an authoritative project file outside .agent/ and .git/: " + path)
    require(source.is_file(), "Missing accepted working-tree file: " + path)
    data = source.read_bytes()
    if revision:
        require(data == _read_commit_file(root, path, revision),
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


def read_pinned_helper(framework, revision, *, definitions=False):
    """Read the fixed Factory paths in one Git batch for each checkout observation."""
    require(re.fullmatch(r"[0-9a-f]{40,64}", revision), "Pin framework_ref to a full commit using init.")
    git(framework, "rev-parse", "--verify", revision + "^{commit}")
    paths = (*HELPER_SOURCES, *DEFINITIONS) if definitions else HELPER_SOURCES
    request = "".join(f"{revision}:{path}\n" for path in paths).encode()
    stream = BytesIO(git(framework, "cat-file", "--batch", stdin=request).stdout)
    sources = {}
    for path in paths:
        header = stream.readline().split()
        require(len(header) == 3 and header[1] == b"blob", f"Missing Factory source at {revision}: {path}")
        sources[path] = stream.read(int(header[2]))
        require(stream.read(1) == b"\n", f"Incomplete Factory source at {revision}: {path}")
    for path in HELPER_SOURCES:
        detail = "" if path == "neumann-factory" else f" ({path})"
        require(local(FACTORY_ROOT, path).read_bytes() == sources[path],
                f"Helper differs from selected Factory revision {revision}{detail}. In the Factory checkout, run "
                f"'git worktree add --detach /path/to/factory-at-revision {revision}' and invoke that "
                "worktree's neumann-factory with the same project and run arguments.")
    return sources


def verify_dispatch_sources(state):
    """Check the running CLI and package against the run, even outside a Factory checkout."""
    recorded = {entry["source"]: entry["sha256"] for entry in state["inputs"]
                if entry["role"] == "framework"}
    for path in HELPER_SOURCES:
        require(digest(local(FACTORY_ROOT, path).read_bytes()) == recorded.get(path),
                f"Helper differs from selected Factory revision {state['framework_revision']} ({path}). "
                "Use the matching Factory checkout to launch this worker.")


def read_project_configuration(root, *, require_documents=True, require_check_directories=True):
    raw = local(root, ".agent/project.json").read_bytes()
    return validate_config(root, json.loads(raw), require_documents=require_documents,
                           require_check_directories=require_check_directories), raw


def read_run_configuration(root, run, state):
    """Validate current definitions separately from directory availability."""
    config, raw = read_project_configuration(root, require_documents=False, require_check_directories=False)
    saved = state["config"]
    if config.get("roles", {}) != saved.get("roles", {}):
        current_fields = {key: value for key, value in config.items() if key != "roles"}
        saved_fields = {key: value for key, value in saved.items() if key != "roles"}
        if encoded(current_fields) == encoded(saved_fields):
            snapshot = next((item for item in state["inputs"] if item["role"] == "configuration"), None)
            require(snapshot is not None, "Saved project configuration snapshot is missing.")
            return saved, local(run, snapshot["path"]).read_bytes()
    return config, raw


def read_project_inputs(root, agreement, configuration=None, *, guide_problems=None):
    """Read project inputs and optionally collect unavailable ordinary guides."""
    if configuration is None:
        configuration = read_project_configuration(root, require_documents=False)
    config, raw = configuration
    entries = [("configuration", ".agent/project.json", raw)]
    changes = read_change_inputs(root, agreement)
    paths = _document_paths(root, config["documents"])
    for path in sorted(paths - {str(Path(path)) for _, path, _ in changes}):
        try:
            document = local(root, path)
            require(S_ISREG(document.stat().st_mode), "Expected a regular project guide: " + path)
            data = document.read_bytes()
        except (OSError, Refused) as error:
            if isinstance(error, FileNotFoundError):
                problem = "Missing configured project guide: " + path
            else:
                problem = f"Unavailable configured project guide: {path}. {error}"
            if guide_problems is None:
                raise Refused(problem) from error
            guide_problems.append(problem)
        else:
            entries.append(("document", path, data))
    entries.extend(changes)
    return config, entries


def fingerprint_inputs(revision, manifest):
    return digest(encoded({"framework_revision": revision, "files": sorted(manifest)}))


def read_inputs(root, framework, agreement, revision, configuration=None, *, guide_problems=None):
    helper = read_pinned_helper(framework, revision, definitions=True)
    config, entries = read_project_inputs(root, agreement, configuration, guide_problems=guide_problems)
    entries.extend(("framework", path, data) for path, data in helper.items())
    fingerprint = fingerprint_inputs(revision, ((role, path, digest(data)) for role, path, data in entries))
    return config, entries, fingerprint


def require_committed_agreement(root, commit, entries):
    """Ensure the candidate contains the exact selected agreement blobs."""
    for role, path, data in entries:
        if role in AGREEMENT_ROLES:
            require(data == _read_commit_file(root, path, commit, allow_missing=True),
                    "Accepted agreement file must match the candidate commit: " + path)


def require_committed_document_changes(root, commit, entries, snapshot):
    """Ensure updated project guide snapshots come from the candidate commit."""
    before = {item["source"]: item["sha256"] for item in snapshot if item["role"] == "document"}
    current = {path: data for role, path, data in entries if role == "document"}
    for path in sorted(before.keys() | current.keys()):
        data = current.get(path)
        if data is None or digest(data) != before.get(path):
            require(data == _read_commit_file(root, path, commit, allow_missing=True),
                    "Project document change must be committed in the candidate: " + path)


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
