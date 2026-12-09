"""Durable execution queue for specialist work."""
import json
from uuid import uuid4

from .core import CompanyOS
from .browser_checks import CSS, PROFILES
from .container_checks import PROFILE, SOURCE


class JobQueue:
    def __init__(self, company: CompanyOS):
        self.company, self.db = company, company.db
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS work_jobs(
                seq INTEGER PRIMARY KEY AUTOINCREMENT, id TEXT UNIQUE NOT NULL,
                task_id TEXT NOT NULL REFERENCES tasks(id), actor TEXT NOT NULL,
                previous_state TEXT NOT NULL, previous_evidence TEXT,
                status TEXT NOT NULL, submission TEXT REFERENCES submissions(id));
            CREATE UNIQUE INDEX IF NOT EXISTS one_active_work_job ON work_jobs(task_id)
                WHERE status IN ('queued','running');
            CREATE TABLE IF NOT EXISTS workspace_jobs(
                job_id TEXT PRIMARY KEY REFERENCES work_jobs(id), snapshot TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS workspace_check_plans(
                job_id TEXT PRIMARY KEY REFERENCES workspace_jobs(job_id), profile TEXT NOT NULL);
        """)

    def enqueue(self, task_id, *, snapshot=None, check=None):
        with self.company._transaction():
            return self._enqueue(task_id, snapshot=snapshot, check=check)

    def _enqueue(self, task_id, *, snapshot=None, check=None):
        if check is not None:
            expected = CSS if check in PROFILES else SOURCE if check == PROFILE else None
            if not expected or not snapshot or set(json.loads(snapshot)) != {expected}:
                raise ValueError("Select a registered profile and its exact source file")
            if check == PROFILE and not self.company.task_project(task_id):
                raise ValueError("Container checks require a project")
        existing = self.db.execute(
            """SELECT id,(SELECT snapshot FROM workspace_jobs WHERE job_id=work_jobs.id) AS snapshot,
               (SELECT profile FROM workspace_check_plans WHERE job_id=work_jobs.id) AS profile
               FROM work_jobs WHERE task_id=? AND status IN ('queued','running')""", (task_id,)
        ).fetchone()
        if existing:
            if existing["snapshot"] != snapshot or existing["profile"] != check:
                raise ValueError("Task already has a job with different inputs")
            return existing["id"]
        task = self.company.task(task_id)
        if task["state"] not in {"queued", "revision"}:
            raise ValueError("Task must be queued or returned for revision")
        job_id = uuid4().hex
        self.db.execute("""INSERT INTO work_jobs(id,task_id,actor,previous_state,previous_evidence,status)
            VALUES(?,?,?,?,?,'queued')""", (job_id, task_id, task["assignee"], task["state"], task["evidence"]))
        if snapshot is not None:
            self.db.execute("INSERT INTO workspace_jobs VALUES(?,?)", (job_id, snapshot))
        if check is not None:
            self.db.execute("INSERT INTO workspace_check_plans VALUES(?,?)", (job_id, check))
        self.company._event(task_id, "owner", "work.queued", {"job": job_id, "assignee": task["assignee"],
                            "mode": "workspace" if snapshot is not None else "markdown",
                            **({"check": check} if check else {})})
        return job_id

    def claim(self, actor, provider, model, *, workspace=False, job_id=None, route_guard=None):
        if route_guard is not None and job_id is None:
            raise ValueError("Routing requires exact job identity")
        with self.company._transaction():
            waiting = self.db.execute("""SELECT * FROM work_jobs WHERE actor=? AND status='queued'
                AND EXISTS(SELECT 1 FROM workspace_jobs WHERE job_id=work_jobs.id)=?
                AND (? IS NULL OR id=?) ORDER BY seq""",
                (actor, int(workspace), job_id, job_id)).fetchall()
            for row in waiting:
                job = dict(row)
                task = self.company.task(job["task_id"])
                if task["state"] != job["previous_state"] or task["evidence"] != job["previous_evidence"]:
                    self._stop(job, "stale")
                    continue
                if not self.company.dependencies_ready(task["id"]):
                    continue
                if route_guard is not None:
                    self.company._event(task["id"], "owner", "work.routed", route_guard())
                revision = task["evidence"] if task["state"] == "revision" else None
                self.company._start(actor, task["id"], revision)
                self.db.execute("UPDATE work_jobs SET status='running' WHERE id=?", (job["id"],))
                self.company._event(task["id"], actor, "work.claimed",
                                    {"job": job["id"], "provider": provider, "model": model})
                return job, task, self.company.task_project(task["id"])
        return None

    def complete(self, job_id, artifact, usage):
        if not isinstance(artifact, bytes) or not 0 < len(artifact) <= 1048576:
            raise ValueError("Invalid artifact size")
        with self.company._transaction():
            job = self._running(job_id)
            version = self.company._store_artifact(job["actor"], job["task_id"], artifact)
            self.db.execute("UPDATE work_jobs SET status='submitted',submission=? WHERE id=?", (version, job["id"]))
            self.company._event(job["task_id"], job["actor"], "work.submitted",
                                {"job": job["id"], "submission": version, **usage})
            return version

    def _running(self, job_id):
        row = self.db.execute("SELECT * FROM work_jobs WHERE id=? AND status='running'", (job_id,)).fetchone()
        if row is None:
            raise ValueError("Job is no longer the active execution")
        return row

    def _stop(self, job, status, metadata=None):
        if job["status"] == "running":
            self.db.execute("""UPDATE tasks SET state=? WHERE id=? AND state='running'
                            AND evidence IS ?""", (job["previous_state"], job["task_id"], job["previous_evidence"]))
        self.db.execute("UPDATE work_jobs SET status=? WHERE id=?", (status, job["id"]))
        self.company._event(job["task_id"], "owner" if status == "abandoned" else job["actor"],
                            "work." + status, {"job": job["id"], **(metadata or {})})

    def fail(self, job_id, error, usage):
        with self.company._transaction():
            row = self.db.execute("SELECT * FROM work_jobs WHERE id=? AND status='running'", (job_id,)).fetchone()
            if row:
                self._stop(row, "failed", {"error": error, **usage})

    def abandon(self, job_id):
        with self.company._transaction():
            job = self.db.execute("SELECT * FROM work_jobs WHERE id=? AND status IN ('queued','running')",
                                  (job_id,)).fetchone()
            if job is None:
                raise ValueError("Job is no longer queued or running")
            self._stop(job, "abandoned")
