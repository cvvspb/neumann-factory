"""Export a detached Factory revision: export_factory.py REPOSITORY COMMIT OUTPUT-DIR"""
from pathlib import Path
import subprocess
import sys


def export(repository, revision, output):
    def git(*args):
        return subprocess.check_output(["git", "-C", repository, *args])

    commit = git("rev-parse", "--verify", "--end-of-options", revision + "^{commit}").decode().strip()
    output.mkdir()
    subprocess.run(["git", "init", "-q", output], check=True)
    # Keep the original commit and root tree for revision checks, but leave
    # excluded subtrees and the parent history outside the object store.
    def copy_object(kind, oid):
        data = git("cat-file", kind, oid)
        written = subprocess.check_output(["git", "-C", output, "hash-object", "-w", "-t", kind, "--stdin"], input=data)
        if written.strip().decode() != oid:
            raise ValueError(f"Object ID changed for {oid}")
        return data

    copy_object("commit", commit)
    for entry in git("ls-tree", "-rtz", commit).split(b"\0"):
        if not entry:
            continue
        header, name = entry.decode().split("\t", 1)
        if name.split("/")[0] in {"evaluation", "openspec", "tests"}:
            continue
        mode, kind, oid = header.split()
        data = copy_object(kind, oid)
        if kind == "blob":
            path = output / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if mode == "120000":
                path.symlink_to(data.decode())
            else:
                path.write_bytes(data)
                path.chmod(int(mode, 8) & 0o777)
    copy_object("tree", git("rev-parse", commit + "^{tree}").decode().strip())
    (output / ".git/shallow").write_text(commit + "\n")
    (output / ".git/HEAD").write_text(commit + "\n")
    return commit


if __name__ == "__main__":
    print(export(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])))
