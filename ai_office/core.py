from __future__ import annotations

import hashlib
import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import uuid4

from .browser_checks import planned, recorded
from .management import initialize as initialize_management, authorize_assignment
from .memory import initialize as initialize_memory, capture as capture_memory
from .skills import initialize as initialize_skills
from .experiment import initialize as initialize_experiments
from .research import initialize as initialize_research
from .research_scheduler import initialize as initialize_research_scheduler
from .competency import initialize as initialize_competency
from .hypothesis import initialize as initialize_hypotheses
from .experiment_runner import initialize as initialize_acquisition
from .model_router import initialize as initialize_routing
from .learning import initialize as initialize_learning
from .orchestrator import initialize as initialize_dispatch
from .communication import initialize as initialize_communication
from .social_intelligence import initialize as initialize_social
from .video_understanding import initialize as initialize_video
from .semantic_video import initialize as initialize_semantic_video
from .audio_intelligence import initialize as initialize_audio
from .creative_intelligence import initialize as initialize_creative
from .performance import initialize as initialize_performance
from .creative_learning import initialize as initialize_creative_learning


@dataclass(frozen=True)
class Employee:
    id: str
    office: str
    role: str


EMPLOYEES = {
    e.id: e for e in (
        Employee("dev-ceo", "development", "ceo"),
        Employee("design-ceo", "design", "ceo"),
        Employee("engineer", "development", "specialist"),
        Employee("designer", "design", "specialist"),
        Employee("auditor", "governance", "auditor"),
    )
}


class CompanyOS:
    """Trusted internal control plane. Do not expose actor IDs as authentication."""

    def __init__(self, path: str = ":memory:"):
        self.db = sqlite3.connect(path, isolation_level=None)
        self.db.row_factory = sqlite3.Row
        self.db.execute("PRAGMA foreign_keys=ON")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS tasks(
                id TEXT PRIMARY KEY, goal TEXT NOT NULL,
                assignee TEXT NOT NULL, state TEXT NOT NULL,
                evidence TEXT, review TEXT
            );
            CREATE TABLE IF NOT EXISTS events(
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                task_id TEXT NOT NULL REFERENCES tasks(id),
                actor TEXT NOT NULL, kind TEXT NOT NULL,
                payload TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS artifact_required(
                task_id TEXT PRIMARY KEY REFERENCES tasks(id)
            );
            CREATE TABLE IF NOT EXISTS submissions(
                id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id),
                digest TEXT NOT NULL, content BLOB NOT NULL
            );
            CREATE INDEX IF NOT EXISTS submissions_by_task ON submissions(task_id);
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY, name TEXT NOT NULL, brief TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS task_dependencies (
                task_id TEXT NOT NULL REFERENCES tasks(id),
                prerequisite TEXT NOT NULL REFERENCES tasks(id),
                PRIMARY KEY(task_id, prerequisite), CHECK(task_id != prerequisite)
            );
            CREATE TABLE IF NOT EXISTS project_tasks (
                task_id TEXT PRIMARY KEY REFERENCES tasks(id),
                project_id TEXT NOT NULL REFERENCES projects(id)
            );
        """)
        initialize_management(self.db)
        initialize_memory(self.db)
        initialize_skills(self.db)
        initialize_experiments(self.db)
        initialize_research(self.db)
        initialize_research_scheduler(self.db)
        initialize_competency(self.db)
        initialize_hypotheses(self.db)
        initialize_acquisition(self.db)
        initialize_routing(self.db)
        initialize_learning(self.db)
        initialize_dispatch(self.db)
        initialize_communication(self.db)
        initialize_social(self.db)
        initialize_video(self.db)
        initialize_semantic_video(self.db)
        initialize_audio(self.db)
        initialize_creative(self.db)
        initialize_performance(self.db)
        initialize_creative_learning(self.db)

    @contextmanager
    def _transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
        except BaseException:
            self.db.rollback()
            raise
        else:
            self.db.commit()

    def _event(self, task_id, actor, kind, payload):
        self.db.execute(
            "INSERT INTO events(task_id,actor,kind,payload) VALUES(?,?,?,?)",
            (task_id, actor, kind, json.dumps(payload, ensure_ascii=False)),
        )

    def task(self, task_id: str) -> dict:
        row = self.db.execute("SELECT * FROM tasks WHERE id=?", (task_id,)).fetchone()
        if row is None:
            raise KeyError(task_id)
        return dict(row)

    def create_project(self, actor, name, brief=""):
        if actor != "owner":
            raise PermissionError("Owner required")
        if not isinstance(name, str) or not 1 <= len(name.strip()) <= 100 or not isinstance(brief, str) or len(brief) > 2000:
            raise ValueError("Invalid project name or brief")
        project_id = uuid4().hex
        self.db.execute("INSERT INTO projects VALUES(?,?,?)", (project_id, name.strip(), brief.strip()))
        return project_id

    def task_project(self, task_id):
        row = self.db.execute("""SELECT p.* FROM projects p JOIN project_tasks a ON p.id=a.project_id
                              WHERE a.task_id=?""", (task_id,)).fetchone()
        return dict(row) if row else None

    def create_task(self, actor: str, goal: str, assignee: str, *, require_artifact: bool = False,
                    project_id: str | None = None) -> str:
        with self._transaction():
            return self._create_task(actor, goal, assignee, require_artifact=require_artifact,
                                     project_id=project_id)

    def _create_task(self, actor: str, goal: str, assignee: str, *, require_artifact: bool = False,
                    project_id: str | None = None) -> str:
        if type(require_artifact) is not bool:
            raise ValueError("Explicit boolean required for artifact policy")
        employee = EMPLOYEES.get(assignee)
        if employee is None or employee.role != "specialist":
            raise ValueError("Task must be assigned to a registered specialist")
        if not isinstance(goal, str) or not goal.strip():
            raise ValueError("Goal is required")
        task_id = uuid4().hex
        if project_id is not None and not self.db.execute("SELECT 1 FROM projects WHERE id=?", (project_id,)).fetchone():
            raise ValueError("Unknown project")
        authorize_assignment(self.db, project_id, actor, assignee, require_artifact)
        self.db.execute(
            "INSERT INTO tasks(id,goal,assignee,state) VALUES(?,?,?,?)",
            (task_id, goal, assignee, "queued"),
        )
        if require_artifact:
            self.db.execute("INSERT INTO artifact_required VALUES(?)", (task_id,))
        if project_id is not None:
            self.db.execute("INSERT INTO project_tasks VALUES(?,?)", (task_id, project_id))
        self._event(task_id, actor, "task.created", {
            "assignee": assignee, "goal": goal, "require_artifact": require_artifact,
            **({"project": project_id} if project_id else {}),
        })
        return task_id

    def add_dependency(self, actor: str, task_id: str, prerequisite: str):
        with self._transaction():
            self._add_dependency(actor, task_id, prerequisite)

    def _add_dependency(self, actor: str, task_id: str, prerequisite: str):
        """Owner-approved edge in a project DAG, before downstream execution."""
        if actor != "owner":
            raise PermissionError("Owner required to authorize artifact handoff")
        task, parent = self.task(task_id), self.task(prerequisite)
        project = self.task_project(task_id)
        if not project or project != self.task_project(prerequisite):
            raise ValueError("Dependencies must belong to the same project")
        if task["state"] != "queued" or task["evidence"] is not None:
            raise ValueError("Dependencies must be declared before execution")
        self._check_work_owns_task(task_id)
        if not self._requires_artifact(prerequisite):
            raise ValueError("Prerequisite must require managed evidence")
        cycle = self.db.execute("""
            WITH RECURSIVE ancestors(id) AS (
                SELECT ? UNION
                SELECT d.prerequisite FROM task_dependencies d
                JOIN ancestors a ON d.task_id=a.id
            ) SELECT 1 FROM ancestors WHERE id=?
        """, (prerequisite, task_id)).fetchone()
        if cycle:
            raise ValueError("Dependency would create a cycle")
        cursor = self.db.execute(
            "INSERT OR IGNORE INTO task_dependencies VALUES(?,?)", (task_id, prerequisite))
        if cursor.rowcount:
            self._event(task_id, actor, "dependency.added", {"prerequisite": prerequisite})

    def dependency_inputs(self, actor: str, task_id: str) -> list[dict]:
        """Expose only explicitly approved, intact prerequisite versions to assignee."""
        task = self.task(task_id)
        if actor not in ("owner", "auditor", task["assignee"]):
            raise PermissionError("No access to dependency inputs")
        inputs = []
        for row in self.db.execute("""
            SELECT t.id,t.goal,t.state,t.evidence FROM task_dependencies d
            JOIN tasks t ON t.id=d.prerequisite WHERE d.task_id=? ORDER BY t.id
        """, (task_id,)):
            if row["state"] != "completed":
                raise ValueError("Prerequisite must be approved before execution")
            artifact = self._verified_artifact(row["id"], row["evidence"])
            inputs.append({"task": row["id"], "goal": row["goal"],
                           "submission": row["evidence"], "sha256": artifact["digest"],
                           "content": artifact["content"]})
        return inputs

    def dependencies_ready(self, task_id: str) -> bool:
        return not self.db.execute("""
            SELECT 1 FROM task_dependencies d JOIN tasks t ON t.id=d.prerequisite
            WHERE d.task_id=? AND t.state!='completed' LIMIT 1
        """, (task_id,)).fetchone()

    def start(self, actor: str, task_id: str, *, revision_of: str | None = None):
        with self._transaction():
            self._check_work_owns_task(task_id)
            self._start(actor, task_id, revision_of)

    def _check_work_owns_task(self, task_id):
        if self.db.execute("SELECT 1 FROM sqlite_master WHERE name='work_jobs'").fetchone() and self.db.execute(
            "SELECT 1 FROM work_jobs WHERE task_id=? AND status IN ('queued','running')", (task_id,)
        ).fetchone():
            raise ValueError("Task has an active specialist job")

    def _start(self, actor, task_id, revision_of=None):
        task = self.task(task_id)
        if actor != task["assignee"]:
            raise PermissionError("Only assignee may start")
        if task["state"] not in ("queued", "revision"):
            raise ValueError("Task is not ready")
        self.dependency_inputs(actor, task_id)
        if revision_of is not None and (task["state"] != "revision" or task["evidence"] != revision_of):
            raise ValueError("The selected submission must be the current revision")
        self.db.execute("UPDATE tasks SET state='running' WHERE id=?", (task_id,))
        self._event(task_id, actor, "task.started", {"revision_of": revision_of} if revision_of else {})

    def submit(self, actor: str, task_id: str, evidence: str):
        if not evidence.strip():
            raise ValueError("Evidence reference is required")
        with self._transaction():
            self._check_work_owns_task(task_id)
            self._check_submission(actor, task_id)
            if self._requires_artifact(task_id):
                raise ValueError("This task requires submit_artifact")
            self._submit_for_review(actor, task_id, evidence, {})

    def _requires_artifact(self, task_id):
        return self.db.execute("SELECT 1 FROM artifact_required WHERE task_id=?", (task_id,)).fetchone() is not None

    def _check_submission(self, actor, task_id):
        task = self.task(task_id)
        if actor != task["assignee"]:
            raise PermissionError("Only assignee may submit")
        if task["state"] != "running":
            raise ValueError("Task must be running")

    def _submit_for_review(self, actor, task_id, evidence, metadata):
        self.db.execute("UPDATE tasks SET state='review', evidence=?, review=NULL WHERE id=?",
                        (evidence, task_id))
        self._event(task_id, actor, "task.submitted", {"evidence": evidence, **metadata})

    def submit_artifact(self, actor: str, task_id: str, content: bytes) -> str:
        if not isinstance(content, bytes) or not 0 < len(content) <= 1048576:
            raise ValueError("Supply 1 to 1048576 bytes of evidence")
        with self._transaction():
            self._check_work_owns_task(task_id)
            return self._store_artifact(actor, task_id, content)

    def _store_artifact(self, actor, task_id, content):
        self._check_submission(actor, task_id)
        self.db.execute("INSERT OR IGNORE INTO artifact_required VALUES(?)", (task_id,))
        submission = uuid4().hex
        digest = hashlib.sha256(content).hexdigest()
        self.db.execute("INSERT INTO submissions VALUES(?,?,?,?)", (submission, task_id, digest, content))
        self._submit_for_review(actor, task_id, submission, {"sha256": digest, "bytes": len(content)})
        return submission

    def _verified_artifact(self, task_id, submission):
        row = self.db.execute("SELECT digest,content FROM submissions WHERE task_id=? AND id=?",
                              (task_id, submission)).fetchone()
        if row is None or hashlib.sha256(row["content"]).hexdigest() != row["digest"]:
            raise ValueError("Missing or damaged evidence")
        return row

    def read_artifact(self, actor: str, task_id: str, submission: str) -> bytes:
        if actor not in ("owner", "auditor", self.task(task_id)["assignee"]):
            raise PermissionError("No access to this task's evidence")
        return self._verified_artifact(task_id, submission)["content"]

    def review(self, actor: str, task_id: str, accepted: bool, reason: str, *, submission: str | None = None):
        with self._transaction():
            self._review(actor, task_id, accepted, reason, submission)

    def _review(self, actor, task_id, accepted, reason, submission):
        if actor != "auditor":
            raise PermissionError("Independent auditor required")
        if type(accepted) is not bool or not reason.strip():
            raise ValueError("Explicit verdict and reason required")
        task = self.task(task_id)
        if task["state"] != "review":
            raise ValueError("Task is not awaiting review")
        metadata = {"accepted": accepted, "reason": reason}
        if self._requires_artifact(task_id):
            if task["evidence"] != submission or submission is None:
                raise ValueError("Verdict must identify the current submission")
            metadata["submission"] = submission
            if accepted:
                profile = planned(self.db, submission)
                if profile and (recorded(self.db, task_id, submission, profile) or {}).get("outcome") != "passed":
                    raise ValueError("The planned workspace check must pass before acceptance")
                metadata["sha256"] = self._verified_artifact(task_id, submission)["digest"]
        state = "awaiting_owner" if accepted else "revision"
        self.db.execute("UPDATE tasks SET state=?, review=? WHERE id=?", (state, reason, task_id))
        self._event(task_id, actor, "task.reviewed", metadata)
        if not accepted:
            capture_memory(self,task_id)

    def approve(self, actor: str, task_id: str):
        if actor != "owner":
            raise PermissionError("Owner approval required")
        with self._transaction():
            task = self.task(task_id)
            if task["state"] != "awaiting_owner":
                raise ValueError("Independent acceptance required first")
            metadata = {}
            if self._requires_artifact(task_id):
                digest = self._verified_artifact(task_id, task["evidence"])["digest"]
                verdict = self.db.execute(
                    "SELECT payload FROM events WHERE task_id=? AND kind='task.reviewed' "
                    "AND actor='auditor' ORDER BY seq DESC LIMIT 1", (task_id,)
                ).fetchone()
                review = json.loads(verdict["payload"]) if verdict else {}
                if (review.get("accepted") is not True or review.get("sha256") != digest
                        or review.get("submission") != task["evidence"]):
                    raise ValueError("Artifact does not match the auditor's acceptance")
                metadata = {"submission": task["evidence"], "sha256": digest}
            self.db.execute("UPDATE tasks SET state='completed' WHERE id=?", (task_id,))
            self._event(task_id, actor, "task.approved", metadata)
            capture_memory(self,task_id)

    def events(self, task_id: str) -> list[dict]:
        return [
            {**dict(row), "payload": json.loads(row["payload"])}
            for row in self.db.execute(
                "SELECT * FROM events WHERE task_id=? ORDER BY seq", (task_id,)
            )
        ]

    def close(self):
        self.db.close()
