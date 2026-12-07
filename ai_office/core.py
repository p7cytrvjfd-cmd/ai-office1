from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from uuid import uuid4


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
        """)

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

    def create_task(self, actor: str, goal: str, assignee: str) -> str:
        employee = EMPLOYEES.get(assignee)
        if employee is None or employee.role != "specialist":
            raise ValueError("Task must be assigned to a registered specialist")
        if actor != "owner" and not (
            actor in EMPLOYEES and EMPLOYEES[actor].role == "ceo"
            and EMPLOYEES[actor].office == employee.office
        ):
            raise PermissionError("Only owner or the assignee's CEO may assign")
        if not goal.strip():
            raise ValueError("Goal is required")
        task_id = uuid4().hex
        with self._transaction():
            self.db.execute(
                "INSERT INTO tasks(id,goal,assignee,state) VALUES(?,?,?,?)",
                (task_id, goal, assignee, "queued"),
            )
            self._event(task_id, actor, "task.created", {"assignee": assignee, "goal": goal})
        return task_id

    def start(self, actor: str, task_id: str):
        with self._transaction():
            task = self.task(task_id)
            if actor != task["assignee"]:
                raise PermissionError("Only assignee may start")
            if task["state"] not in ("queued", "revision"):
                raise ValueError("Task is not ready")
            self.db.execute("UPDATE tasks SET state='running' WHERE id=?", (task_id,))
            self._event(task_id, actor, "task.started", {})

    def submit(self, actor: str, task_id: str, evidence: str):
        if not evidence.strip():
            raise ValueError("Evidence reference is required")
        with self._transaction():
            task = self.task(task_id)
            if actor != task["assignee"]:
                raise PermissionError("Only assignee may submit")
            if task["state"] != "running":
                raise ValueError("Task must be running")
            self.db.execute(
                "UPDATE tasks SET state='review', evidence=?, review=NULL WHERE id=?",
                (evidence, task_id),
            )
            self._event(task_id, actor, "task.submitted", {"evidence": evidence})

    def review(self, actor: str, task_id: str, accepted: bool, reason: str):
        if actor != "auditor":
            raise PermissionError("Independent auditor required")
        if type(accepted) is not bool or not reason.strip():
            raise ValueError("Explicit verdict and reason required")
        with self._transaction():
            task = self.task(task_id)
            if task["state"] != "review":
                raise ValueError("Task is not awaiting review")
            state = "awaiting_owner" if accepted else "revision"
            self.db.execute("UPDATE tasks SET state=?, review=? WHERE id=?", (state, reason, task_id))
            self._event(task_id, actor, "task.reviewed", {"accepted": accepted, "reason": reason})

    def approve(self, actor: str, task_id: str):
        if actor != "owner":
            raise PermissionError("Owner approval required")
        with self._transaction():
            if self.task(task_id)["state"] != "awaiting_owner":
                raise ValueError("Independent acceptance required first")
            self.db.execute("UPDATE tasks SET state='completed' WHERE id=?", (task_id,))
            self._event(task_id, actor, "task.approved", {})

    def events(self, task_id: str) -> list[dict]:
        return [
            {**dict(row), "payload": json.loads(row["payload"])}
            for row in self.db.execute(
                "SELECT * FROM events WHERE task_id=? ORDER BY seq", (task_id,)
            )
        ]

    def close(self):
        self.db.close()
