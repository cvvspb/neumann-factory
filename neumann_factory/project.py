"""Read the project, its Git candidate and the selected Factory revision."""
import functools
import hashlib
from io import BytesIO
import json
import math
import os
from pathlib import Path
import re
from stat import S_ISREG
import uuid

from .common import FACTORY_ROOT, Refused, atomic, checkout, digest, encoded, git, local, read_json, require, slug
from .role import RUN_ROLES, validate_entries

VERSION_POLICY_KEY = "neumannFactory.versionPolicy"
CHECK_DIRECTORY_PROBLEM = "Unavailable check working directory for "
PACKAGE_SOURCES = tuple(
    f"neumann_factory/{module}.py"
    for module in ("__init__", "common", "project", "role", "run", "session", "capture", "evidence", "tracing", "agents",
                   "observer")
)
HELPER_SOURCES = ("neumann-factory", *PACKAGE_SOURCES)
REGULAR_FILE = (b"100644 blob ", b"100755 blob ")  # How a Git tree lists one. A symlink is a blob too.
DEFINITIONS = ["AGENTS.md", "workflows/change.md"] + ["roles/" + role + ".md" for role in RUN_ROLES]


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
    slug(config.get("project_id"))
    require(isinstance(config.get("framework_ref"), str)
            and re.fullmatch(r"(?:[0-9a-f]{40}|[0-9a-f]{64})", config["framework_ref"]),
            "framework_ref must be a full Factory commit ID.", "Run init to fill a missing pin.")
    paths = _document_paths(root, config.get("documents"))
    if require_documents:
        for path in paths:
            require(local(root, path).is_file(), "Missing canonical document: " + path)
    checks = config.get("checks")
    require(isinstance(checks, list) and checks, "No verification command is configured.")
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
    dirty = hashlib.sha256()
    if not status:
        return {"commit": head, "status": status, "dirty_fingerprint": dirty.hexdigest()}
    # By default, `git diff` rewrites the index after a file was touched, even without optional locks.
    dirty.update(git(root, "-c", "diff.autoRefreshIndex=false", "diff", "--no-ext-diff", "--no-textconv", "--binary",
                     "HEAD", "--").stdout)
    for raw in git(root, "ls-files", "--others", "--exclude-standard", "-z").stdout.split(b"\0"):
        if raw:
            path = root / os.fsdecode(raw)
            dirty.update(raw + b"\0")
            if path.is_symlink():
                dirty.update(os.fsencode(os.readlink(path)))
            elif not raw.endswith(b"/"):    # Git lists an untracked repository as a folder and stops there.
                dirty.update(path.read_bytes())
    return {"commit": head, "status": status, "dirty_fingerprint": dirty.hexdigest()}


def resolve_commit(root, revision):
    result = git(root, "rev-parse", "--verify", "--end-of-options", revision + "^{commit}", ok=False)
    require(result.returncode == 0, "Unknown Git revision: " + revision)
    return result.stdout.decode().strip()


def _read_commit_file(root, path, revision):
    # Compare the original blob bytes, including line endings, at the exact path.
    entry = git(root, "--literal-pathspecs", "ls-tree", "-z", revision, "--", str(Path(path))).stdout
    if not entry:
        return None
    require(entry.startswith(REGULAR_FILE),
            "No regular file at revision " + revision + ": " + path)
    blob = entry.split(b"\t", 1)[0].split()[2].decode()
    return git(root, "cat-file", "blob", blob).stdout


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


@functools.cache
def _read_factory_files(framework, revision):
    """Read the Factory's code and definitions at a full commit ID once. A path without a file there gives None."""
    paths = (*HELPER_SOURCES, *DEFINITIONS)
    request = "".join(f"{revision}:{path}\n" for path in paths).encode()
    stream = BytesIO(git(framework, "cat-file", "--batch", stdin=request).stdout)
    files = {}
    for path in paths:
        header = stream.readline().split()
        files[path] = None
        if len(header) == 3 and header[1] != b"missing":
            data = stream.read(int(header[2]))
            require(stream.read(1) == b"\n", f"Incomplete Factory source at {revision}: {path}")
            files[path] = data if header[1] == b"blob" else None
    return files


def read_pinned_helper(framework, revision, *, definitions=False):
    """Read the Factory at a commit, which must match the code that is running."""
    require(re.fullmatch(r"[0-9a-f]{40,64}", revision), "framework_ref is not a full commit ID.", "Pin it using init.")
    git(framework, "rev-parse", "--verify", revision + "^{commit}")
    paths = (*HELPER_SOURCES, *DEFINITIONS) if definitions else HELPER_SOURCES
    committed = _read_factory_files(framework.resolve(), revision)
    sources = {path: committed[path] for path in paths}
    for path, data in sources.items():
        require(data is not None, f"Missing Factory source at {revision}: {path}")
    for path in HELPER_SOURCES:
        detail = "" if path == "neumann-factory" else f" ({path})"
        require(local(FACTORY_ROOT, path).read_bytes() == sources[path],
                f"Helper differs from selected Factory revision {revision}{detail}.",
                f"In the Factory checkout, run 'git worktree add --detach /path/to/factory-at-revision {revision}' and "
                "invoke that worktree's neumann-factory with the same project and run arguments.")
    return sources


@functools.cache
def _running_sources():
    """Hash the running code once. Its files can change while a worker runs."""
    return {path: digest(local(FACTORY_ROOT, path).read_bytes()) for path in HELPER_SOURCES}


@functools.cache
def _committed_files():
    """Return the running Factory's own commit and the hashes of its code there. None outside Git."""
    try:
        root = checkout(FACTORY_ROOT)
    except Refused:
        return None
    commit = resolve_commit(root, "HEAD")
    for entry in git(root, "--literal-pathspecs", "ls-tree", "-z", commit, "--", *HELPER_SOURCES).stdout.split(b"\0"):
        require(not entry or entry.startswith(REGULAR_FILE),
                f"No regular file at revision {commit}: " + os.fsdecode(entry.partition(b"\t")[2]))
    committed = _read_factory_files(root.resolve(), commit)
    return commit, {path: digest(committed[path] or b"") for path in HELPER_SOURCES}


def running_revision(started_with, inputs):
    """Return the commit of the running Factory. Any version can continue a run if it is committed."""
    running, committed = _running_sources(), _committed_files()
    if committed is None:
        recorded = {entry["source"]: entry["sha256"] for entry in inputs if entry["role"] == "framework"}
        require(all(recorded.get(path) == sha256 for path, sha256 in running.items()),
                f"The running Factory differs from the version that started the run and is not a Git checkout: {FACTORY_ROOT}")
        return started_with
    commit, files = committed
    changed = [path for path, sha256 in running.items() if files[path] != sha256]
    require(not changed, "The running Factory has uncommitted changes: " + ", ".join(changed))
    return commit


def read_project_configuration(root, *, require_documents=True, require_check_directories=True):
    raw = local(root, ".agent/project.json").read_bytes()
    return validate_config(root, json.loads(raw), require_documents=require_documents,
                           require_check_directories=require_check_directories), raw


def read_project_inputs(root, configuration=None, *, guide_problems=None):
    """Read project inputs and optionally collect unavailable ordinary guides."""
    if configuration is None:
        configuration = read_project_configuration(root, require_documents=False)
    config, raw = configuration
    entries = [("configuration", ".agent/project.json", raw)]
    paths = _document_paths(root, config["documents"])
    for path in sorted(paths):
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
    return config, entries


def fingerprint_inputs(revision, manifest):
    return digest(encoded({"framework_revision": revision, "files": sorted(manifest)}))


def read_inputs(root, framework, revision, configuration=None, *, guide_problems=None):
    helper = read_pinned_helper(framework, revision, definitions=True)
    config, entries = read_project_inputs(root, configuration, guide_problems=guide_problems)
    entries.extend(("framework", path, data) for path, data in helper.items())
    return config, entries


def require_committed_input_changes(root, commit, entries, snapshot):
    """Ensure updated snapshots come from the candidate commit. A guide that is no longer listed needs none."""
    before = {item["source"]: item["sha256"] for item in snapshot if item["role"] != "framework"}
    for _, path, data in sorted(entries):
        if digest(data) != before.get(path):
            require(data == _read_commit_file(root, path, commit),
                    "Project input change must be committed in the candidate: " + path)


def describe_configuration_changes(before, after):
    """Show each check and setting that differs, with its old and new value."""
    def items(config):
        checks = {f"check {check['id']}": effective_check(check) for check in config["checks"]}
        return {**{key: value for key, value in config.items() if key != "checks"}, **checks}

    def shown(value):
        return "none" if value is None else json.dumps(value, sort_keys=True)

    old, new = items(before), items(after)
    return [f"{name}: {shown(old.get(name))} -> {shown(new.get(name))}"
            for name in sorted(old.keys() | new.keys()) if old.get(name) != new.get(name)]


def review_base(root, starting_commit, candidate):
    """Return where the reviewed work begins, including commits made before the run started.

    That is where the candidate left local main. Work done on main itself begins at the run.
    """
    shared = git(root, "merge-base", "refs/heads/main", candidate, ok=False)
    base = shared.stdout.decode().strip()
    return base if shared.returncode == 0 and base != candidate else starting_commit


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
