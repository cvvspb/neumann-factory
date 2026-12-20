"""Project-local Observer inbox and transactional review bookkeeping."""
from contextlib import contextmanager
import fcntl
import os
from pathlib import Path
import re
import uuid

from .common import atomic, digest, encoded, git, local, now, read_json, require

SETTING = "neumannFactory.observerFeedback"
THRESHOLD = 10
BATCH_SIZE = 12
ID = re.compile(r"OBS-[1-9][0-9]*")
TOKEN = re.compile(r"[0-9a-f]{32}")
DECISION = re.compile(r"\A(go|defer|dismiss)[ \t]+(OBS-[1-9][0-9]*)(?=$|[.](?:\s|$)|\r?\n)", re.I)
PUBLIC_FIELDS = ("key", "reason", "scope", "preserve", "example", "expected", "uncertainty")
SCOPE_FIELDS = ("scope", "preserve", "example", "expected")
ASSESSMENTS = {"improvement", "recurrence", "insufficient"}


def enabled(root):
    result = git(root, "config", "--local", "--get-all", SETTING, ok=False)
    return result.returncode == 0 and result.stdout == b"true\n"


def enable(root, value):
    git(root, "config", "--local", "--replace-all", SETTING, "true" if value else "false")


def storage(root, kind="feedback"):
    common = git(root, "rev-parse", "--path-format=absolute", "--git-common-dir").stdout
    directory = Path(os.fsdecode(common.removesuffix(b"\n"))).resolve()
    return local(directory, "neumann-factory/.agent/runs/" + kind)


@contextmanager
def locked(directory, name="lock", *, nonblocking=False):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    with local(directory, name).open("a") as lock:
        mode = fcntl.LOCK_EX | (fcntl.LOCK_NB if nonblocking else 0)
        fcntl.flock(lock, mode)
        yield lock


def read(path, default=None):
    return read_json(path) if path.exists() else default


def save(path, value):
    atomic(path, encoded(value) + b"\n")


class Inbox:
    def __init__(self, root):
        self.directory = storage(root)
        self.path = local(self.directory, "inbox.json")

    @contextmanager
    def change(self):
        with locked(self.directory):
            data = self.read()
            yield data
            save(self.path, data)

    def read(self):
        return read(self.path, {"events": {}, "review_count": 0, "proposals": {}, "reviews": [], "next_id": 1})

    def accounted(self, identifier):
        return local(self.directory, "accounted/" + digest(identifier.encode()))

    def position_file(self, session):
        return local(self.directory, "positions/" + digest(session.encode()) + ".json")

    def record(self, identifier, **event):
        with self.change() as data:
            if not self.accounted(identifier).exists():
                data["events"].setdefault(identifier, {"at": now(), **event})

    def received_turn(self, identifier, session, role, revision, reference, *, pending=False):
        with self.change() as data:
            if self.accounted(identifier).exists() or identifier in data["events"]:
                return False
            file = self.position_file(session)
            cursor = read(file, {"observed": 0, "reviewed": 0})
            position = cursor["observed"] + 1
            save(file, {**cursor, "observed": position})
            at = now()
            if not pending:
                # A new eligible submit closes earlier input boundaries in this chat.
                # A duplicate never advances them, and this turn still awaits its own boundary.
                for event in data["events"].values():
                    if event["kind"] == "turn" and event.get("session") == session and not event["ready"]:
                        event.update(ready=True, finished_at=at)
            data["events"][identifier] = {
                "at": at, "kind": "pending" if pending else "turn", "session": session, "position": position, "role": role,
                "revision": revision, "reference": reference, "ready": False,
            }
            return True

    def settle(self, identifier, observed, *, ended=False):
        with self.change() as data:
            event = data["events"].get(identifier)
            if event is None or event.get("settled"):
                return False
            if event["kind"] == "pending" and not observed:
                data["events"].pop(identifier)
                return False
            event.update(kind="turn", ready=True, settled=True, due=ended, finished_at=now())
            return observed

    def finish_turn(self, session, turn=None, *, ended=False):
        with self.change() as data:
            for event in data["events"].values():
                if event["kind"] == "turn" and event.get("session") == session and (turn is None or event["reference"]["turn"] == turn):
                    if not event["ready"]:
                        event.update(ready=True, finished_at=now())
                    if ended:
                        event["due"] = True

    def batch(self):
        events = sorted(((ref, item) for ref, item in self.read()["events"].items() if item["kind"] != "pending"),
                        key=lambda item: item[1]["at"])
        if (sum(event["kind"] == "turn" for _, event in events) < THRESHOLD
                and not any(event.get("due") for _, event in events)):
            return {}
        selected, waiting = {}, set()
        for identifier, event in events:
            chat = event.get("session")
            if not event.get("ready", True):
                waiting.add(chat)
            elif chat not in waiting:
                selected[identifier] = event
            if len(selected) == BATCH_SIZE:
                break
        return selected

    def return_review(self, batch, returned, assessments):
        with self.change() as data:
            for identifier, event in batch.items():
                require(data["events"].get(identifier) is not None, "Review batch no longer available.")
                data["events"].pop(identifier)
                save(self.accounted(identifier), {"position": event.get("position"), "at": now()})
                if event.get("session"):
                    file = self.position_file(event["session"])
                    cursor = read(file)
                    save(file, {**cursor, "reviewed": event["position"]})
            data["review_count"] += len(batch)
            report = {"at": now(), "events": list(batch), "gap": returned["gap"]}
            for identifier, assessment in assessments.items():
                item = data["proposals"][identifier]
                if assessment["status"] != "insufficient" or "follow_up" not in item:
                    item["follow_up"] = {"at": now(), **assessment,
                                         "sources": {ref: batch[ref] for ref in assessment["evidence"]}}
            if returned["finding"]:
                finding = returned["finding"]
                sources = {ref: batch[ref] for ref in finding["evidence"]}
                report["proposal"] = self._propose(data, {**finding, "sources": sources})
            data["reviews"] = (data["reviews"] + [report])[-20:]

    def _propose(self, data, finding):
        signature = digest(encoded([finding[field].casefold().strip() for field in SCOPE_FIELDS]))
        for previous in data["proposals"].values():
            similar = previous["key"] == finding["key"] or previous["signature"] == signature
            if not similar or previous["status"] == "superseded":
                continue
            if previous["status"] in {"dismissed", "approved"} or previous["signature"] == signature:
                return previous["id"]
            if previous["status"] in {"ready", "offered", "deferred"}:
                previous["status"] = "superseded"
        identifier = f'OBS-{data["next_id"]}'
        data["next_id"] += 1
        data["proposals"][identifier] = {**finding, "id": identifier, "status": "ready",
                                          "signature": signature, "at": now()}
        return identifier

    def offer(self, emit, resolve_review):
        with self.change() as data:
            proposal = next((item for item in sorted(data["proposals"].values(), key=lambda p: int(p["id"][4:]))
                             if item["status"] == "ready"), None)
            if proposal:
                review = resolve_review()
                if emit(notice(proposal, review)):
                    proposal.update(status="offered", offered_at=now(), offered_review=review)
                    return proposal["id"]
        return None

    def show(self, identifier, enabled, resolve_review):
        with self.change() as data:
            proposal = data["proposals"].get(identifier)
            require(proposal is not None, "Unknown feedback proposal.")
            review = None
            if enabled and proposal["status"] in {"ready", "offered", "deferred"}:
                review = resolve_review()
                if proposal["status"] != "ready" and proposal.get("offered_review") != review:
                    proposal = self._revise(data, proposal)
                if proposal["status"] == "ready":
                    proposal.update(status="offered", offered_at=now(), offered_review=review)
            return {"notice": notice(proposal, review), "status": proposal["status"]}

    def _revise(self, data, proposal):
        proposal["status"] = "superseded"
        finding = {field: proposal[field] for field in (*PUBLIC_FIELDS, "evidence", "sources")}
        identifier = self._propose(data, finding)
        proposal["superseded_by"] = identifier
        return data["proposals"][identifier]

    def report_handoff(self, emit):
        with self.change() as data:
            for item in data["proposals"].values():
                request = item.get("coordinator_request")
                if request and request["id"] != item.get("request_reported"):
                    if emit(f'{item["id"]} · Factory Coordinator needs your decision. {request["text"]}'):
                        item["request_reported"] = request["id"]
                    break
                if item.get("delivery") == "manual" and not item.get("manual_reported"):
                    if emit(f'{item["id"]} · Background launch unavailable. Use feedback handoff {item["id"]}.'):
                        item["manual_reported"] = True
                    break

    def decision_allowed(self, message):
        match = DECISION.match(message.strip())
        item = self.read()["proposals"].get(match[2].upper()) if match else None
        return item is not None and item["status"] in {"offered", "deferred", "approved"}

    def decide(self, message, resolve_review):
        match = DECISION.match(message.strip())
        if match is None:
            return None
        action, identifier = match[1].lower(), match[2].upper()
        with self.change() as data:
            item = data["proposals"].get(identifier)
            if item is None or item["status"] not in {"offered", "deferred", "approved"}:
                return None
            if item["status"] == "approved":
                return item if action == "go" else None
            if action == "go":
                review = resolve_review()
                if item.get("offered_review") != review:
                    self._revise(data, item)
                    return None
                item.update(status="approved", handoff=uuid.uuid4().hex, delivery="queued",
                            approval={"batch": identifier, "decision": f"Go {identifier}", "review": review})
            else:
                item["status"] = {"defer": "deferred", "dismiss": "dismissed"}[action]
            item["decision_at"] = now()
            return item

    def revise_handoff(self, proposal):
        with self.change() as data:
            item = data["proposals"][proposal["id"]]
            if (item["status"] == "approved" and item["handoff"] == proposal["handoff"]
                    and item["delivery"] == proposal["delivery"]):
                self._revise(data, item)

    def update_delivery(self, identifier, expected, **fields):
        with self.change() as data:
            item = data["proposals"][identifier]
            if item["delivery"] not in expected:
                return False
            item.update(fields)
            return True

    def inspect(self, identifier=None):
        data = self.read()
        if identifier:
            require(ID.fullmatch(identifier) and identifier in data["proposals"], "Unknown feedback proposal.")
            return {"proposal": data["proposals"][identifier]}
        return {"proposals": list(data["proposals"].values()), "unreviewed": len(data["events"]),
                "reviewed": data["review_count"], "recent_reviews": data["reviews"][-5:]}


def verifier_review(runtime):
    review = {"runtime": runtime}
    if runtime == "claude-code":
        review.update(destination="Anthropic", material="specs, relevant source, diff and check evidence",
                      purpose="review and necessary rechecks")
    return review


def review_scope(review):
    return (f'this Factory change’s {review["material"]} to {review["destination"]} '
            f'via Claude Code for {review["purpose"]}')


def notice(proposal, review):
    actions = ""
    if review is not None:
        if review["runtime"] == "claude-code":
            actions += f' Go {proposal["id"]} also approves sending {review_scope(review)}.'
        actions += f' Reply go {proposal["id"]}, defer {proposal["id"]} or dismiss {proposal["id"]}.'
    elif proposal.get("superseded_by"):
        actions = f' Review scope changed. Use feedback show {proposal["superseded_by"]}.'
    return (f'{proposal["id"]} · {proposal["reason"]}\n'
            f'Change: {proposal["scope"]} Preserve: {proposal["preserve"]}\n'
            f'Example: {proposal["example"]} Expected: {proposal["expected"]}\n'
            f'Uncertainty: {proposal["uncertainty"]}\n'
            f'Target: local Factory main.{actions}')


def descends(root, older, newer):
    return git(root, "merge-base", "--is-ancestor", older, newer, ok=False).returncode == 0


def handoff_file(framework, token):
    require(isinstance(token, str) and TOKEN.fullmatch(token), "Invalid handoff reference.")
    return local(storage(framework, "feedback-handoffs"), token + ".json")


def opening(framework, receipt):
    token = receipt["handoff"]
    scope = "\n".join(f'{field.title()}: {receipt["scope"][field]}' for field in SCOPE_FIELDS)
    approval = receipt["approval"]
    review = approval["review"]
    decision = f'The user explicitly replied “{approval["decision"]}” to the displayed Factory scope.'
    if review["runtime"] == "claude-code":
        decision += f' This approves sending {review_scope(review)}.'
    else:
        decision += ' The notice selected a Codex Verifier.'
    return f"""You own one explicitly approved Neumann Factory background handoff.

Factory repository: {framework}
Target: local main, observed at {receipt["base"]}
Handoff reference: {token}

{scope}

{decision}
Preserve this decision with the assignment. Compare it with the saved Verifier
and proposed dispatch on first use, resume and repair. Obtain an explicit
decision before sharing with a changed recipient or sharing additional material.
The host still applies its own permission requirements.

Read the Factory AGENTS.md, roles/coordinator.md and shared background workflow.
Claim this handoff with "feedback claim {token}" from the Factory repository.
Stop if another Coordinator owns it. Use a dedicated feature worktree from current
local main. Record this exact agreement in Factory OpenSpec before starting normal
verified delivery. Seek a new user decision for any material scope change. Use the
normal checked linear landing procedure. Pass "--feedback-handoff {token}" to
"tools/land.py land" to record the outcome before automatic cleanup. For a
manual landing, record the outcome from the feature worktree before cleanup:
"feedback outcome landing --run RUN_ID --handoff {token} --evidence FILE".
Record a stall or cancellation with the same run and handoff if delivery stops.
If a new user decision or approval blocks work, record a project-neutral question
with "feedback request {token} --message QUESTION" and stop the affected work.
No remote publication or deployment is authorized.
"""


def clean_text(value, *, optional=False):
    require(isinstance(value, str) and len(value) <= 180 and (value.strip() or optional)
            and not any(ord(char) < 32 or ord(char) == 127 for char in value),
            "Observer returned invalid or excessive text.")
    return value.strip()


def validate_review(returned, available, follow_up, sensitive):
    require(isinstance(returned, dict) and returned.keys() == {"finding", "gap", "follow_up"},
            "Observer did not return the review object.")
    gap = clean_text(returned["gap"], optional=True)
    finding = returned["finding"]
    if finding is not None:
        require(isinstance(finding, dict) and finding.keys() == set(PUBLIC_FIELDS) | {"evidence"},
                "Observer returned an incomplete finding.")
        evidence = finding["evidence"]
        require(isinstance(evidence, list) and 0 < len(evidence) <= BATCH_SIZE
                and all(isinstance(ref, str) and ref in available for ref in evidence),
                "Observer finding cites unavailable evidence.")
        fields = {field: clean_text(finding[field]) for field in PUBLIC_FIELDS}
        require(re.fullmatch(r"[a-z0-9][a-z0-9-]{1,79}", fields["key"]),
                "Observer finding needs a stable subject key.")
        for field in SCOPE_FIELDS:
            require(not any(path and path in fields[field] for path in sensitive),
                    "Observer included a private path in the Factory handoff.")
        finding = {**fields, "evidence": list(dict.fromkeys(evidence))}
    results = returned["follow_up"]
    require(isinstance(results, dict) and results.keys() <= follow_up.keys(),
            "Observer returned follow-up outside its brief.")
    assessments = {}
    for identifier, evidence in follow_up.items():
        result = results.get(identifier, {"status": "insufficient", "note": "No assessment for usable evidence.",
                                          "evidence": []})
        require(isinstance(result, dict) and result.keys() == {"status", "note", "evidence"}
                and result["status"] in ASSESSMENTS and isinstance(result["evidence"], list)
                and all(isinstance(ref, str) and ref in evidence for ref in result["evidence"])
                and (result["status"] == "insufficient" or result["evidence"]),
                "Observer follow-up lacks eligible evidence.")
        assessments[identifier] = {**result, "note": clean_text(result["note"])}
    if not available and not gap:
        gap = "No selected original evidence was available."
    return {"finding": finding, "gap": gap}, assessments
