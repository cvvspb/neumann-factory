"""Run a round or resume it with the same settings: round.py SETTINGS OUTPUT"""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import subprocess
import sys


def public_check(task):
    import tomllib

    with (task / "task.toml").open("rb") as source:
        return tomllib.load(source)["metadata"]["public_check"]


def outcome(result):
    data = json.loads(result.read_text())
    if data.get("exception_info"):
        return "error"
    rewards = data.get("verifier_result") or {}
    reward = (rewards.get("rewards") or {}).get("reward")
    if reward is None:
        path = result.parent / "verifier/reward.txt"
        reward = path.read_text().strip()
    return {1: "pass", 0: "fail"}[float(reward)]


def trial(settings, output, contestant, task):
    job = f"{contestant['name']}--{task.name}"
    folder = output / job
    try:
        results = list(folder.glob("*/result.json"))
        if results:
            return job, "kept " + outcome(results[0])
        # Give Harbor a fresh job directory after an interruption.
        if folder.exists():
            archive = output / "interrupted" / job
            archive.mkdir(parents=True, exist_ok=True)
            folder.rename(archive / str(len(list(archive.iterdir()))))
        extra = ["--ak", "check=" + json.dumps(public_check(task))] if contestant.get("check") else []
        command = [*settings["harbor"], "run", "-p", str(task), "-o", str(output),
                   "--job-name", job, "-q", "-y", *settings["arguments"], *contestant["arguments"], *extra]
        with (output / f"{job}.log").open("ab") as log:
            done = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT)
        result = next(folder.glob("*/result.json"), None)
        if done.returncode or result is None:
            return job, f"error (exit {done.returncode}, see {job}.log)"
        return job, outcome(result)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        return job, f"error ({error})"


if __name__ == "__main__":
    settings, output = json.loads(Path(sys.argv[1]).read_text()), Path(sys.argv[2])
    output.mkdir(parents=True, exist_ok=True)
    root = Path(settings["tasks"])
    tasks = sorted(root / name for name in settings["include"]) if "include" in settings else sorted(
        path.parent for path in root.glob("*/task.toml"))
    with ThreadPoolExecutor(settings["jobs"]) as pool:
        for task in tasks:
            futures = [pool.submit(trial, settings, output, contestant, task)
                       for contestant in settings["contestants"]]
            for future in futures:
                job, status = future.result()
                print(job, status, flush=True)
