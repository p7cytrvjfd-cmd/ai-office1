"""Deterministic project-scoped delegation. No model may grant itself authority."""
import argparse
from contextlib import closing
import json


# Fixed role profiles, not running AI employees. Existing specialists remain the executors.
REPORTS_TO = {
    "dev-ceo": "owner", "dev-coo": "dev-ceo",
    "dev-head": "dev-coo", "dev-lead": "dev-head", "engineer": "dev-lead",
    "design-ceo": "owner", "design-coo": "design-ceo",
    "design-head": "design-coo", "design-lead": "design-head", "designer": "design-lead",
}
MANAGERS = frozenset(REPORTS_TO) - {"engineer", "designer"}
MAX_TASKS = 1000


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS managed_projects(
            project_id TEXT PRIMARY KEY REFERENCES projects(id));
        CREATE TABLE IF NOT EXISTS management_grants(
            project_id TEXT NOT NULL REFERENCES managed_projects(project_id),
            manager TEXT NOT NULL,
            granted_by TEXT NOT NULL,
            task_limit INTEGER NOT NULL CHECK(task_limit > 0),
            used INTEGER NOT NULL DEFAULT 0 CHECK(used >= 0 AND used <= task_limit),
            active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
            PRIMARY KEY(project_id,manager));
        CREATE TABLE IF NOT EXISTS management_events(
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            project_id TEXT NOT NULL REFERENCES managed_projects(project_id),
            actor TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    """)


def _event(db, project, actor, kind, payload):
    db.execute("INSERT INTO management_events(project_id,actor,kind,payload) VALUES(?,?,?,?)",
               (project,actor,kind,json.dumps(payload,ensure_ascii=False)))


def is_managed(db, project):
    return project is not None and db.execute(
        "SELECT 1 FROM managed_projects WHERE project_id=?",(project,)).fetchone() is not None


def ancestry(actor):
    """Return actor-to-owner path, excluding owner."""
    path = []
    while actor in REPORTS_TO:
        path.append(actor)
        actor = REPORTS_TO[actor]
    return path


def _active_path(db, project, manager):
    if manager not in MANAGERS:
        raise PermissionError("Registered management role required")
    rows = []
    for actor in ancestry(manager):
        row = db.execute("""
            SELECT * FROM management_grants WHERE project_id=? AND manager=? AND active=1
        """,(project,actor)).fetchone()
        if not row or row["granted_by"] != REPORTS_TO[actor]:
            raise PermissionError("Every ancestor must have active delegated authority")
        rows.append(row)
    return rows


def authorize_assignment(db, project, actor, assignee, require_artifact):
    """Called inside the same transaction as creation; charge all ancestors."""
    if actor == "owner":
        return
    if not is_managed(db,project):
        # Preserve original legacy CEO assignments only outside managed projects.
        if actor == {"engineer":"dev-ceo","designer":"design-ceo"}.get(assignee):
            return
        raise PermissionError("Only owner or legacy office CEO may assign")
    if actor not in ancestry(assignee)[1:]:
        raise PermissionError("Assignment outside reporting hierarchy")
    if require_artifact is not True:
        raise ValueError("Managed assignments require stored evidence")
    rows = _active_path(db,project,actor)
    if any(row["used"] >= row["task_limit"] for row in rows):
        raise PermissionError("Delegated task limit exhausted")
    for row in rows:
        db.execute("UPDATE management_grants SET used=used+1 WHERE project_id=? AND manager=?",
                   (project,row["manager"]))
    _event(db,project,actor,"management.assignment_authorized",
           {"assignee":assignee,"charged_managers":[r["manager"] for r in rows]})


class Management:
    """Local trusted control plane, not authentication or an autonomous manager."""
    def __init__(self, company):
        self.company, self.db = company, company.db

    def enable(self, actor, project):
        if actor != "owner":
            raise PermissionError("Owner required")
        with self.company._transaction():
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            result = self.db.execute("INSERT OR IGNORE INTO managed_projects VALUES(?)",(project,))
            if result.rowcount:
                _event(self.db,project,actor,"management.enabled",{})

    def grant(self, actor, project, manager, task_limit):
        if manager not in MANAGERS or REPORTS_TO[manager] != actor:
            raise PermissionError("Grant only to a direct managerial report")
        if type(task_limit) is not int or not 1 <= task_limit <= MAX_TASKS:
            raise ValueError("Grant must authorize 1 to 1000 tasks")
        with self.company._transaction():
            if not is_managed(self.db,project):
                raise ValueError("Owner must enable managed mode first")
            if actor != "owner":
                parents = _active_path(self.db,project,actor)
                if any(task_limit > r["task_limit"] - r["used"] for r in parents):
                    raise ValueError("Grant exceeds remaining ancestor authority")
            existing = self.db.execute("""
                SELECT * FROM management_grants WHERE project_id=? AND manager=?
            """,(project,manager)).fetchone()
            if existing:
                if existing["active"] and existing["task_limit"] == task_limit:
                    return
                raise ValueError("Grants are immutable; revoked grants cannot be reinstated in this pilot")
            self.db.execute("""
                INSERT INTO management_grants(project_id,manager,granted_by,task_limit)
                VALUES(?,?,?,?)
            """,(project,manager,actor,task_limit))
            _event(self.db,project,actor,"management.granted",
                   {"manager":manager,"task_limit":task_limit})

    def revoke(self, actor, project, manager):
        if manager not in MANAGERS:
            raise ValueError("Unknown manager")
        if actor != "owner" and REPORTS_TO[manager] != actor:
            raise PermissionError("Owner or direct manager required")
        with self.company._transaction():
            if actor != "owner":
                _active_path(self.db,project,actor)
            result = self.db.execute("""
                UPDATE management_grants SET active=0
                WHERE project_id=? AND manager=? AND active=1
            """,(project,manager))
            if not result.rowcount:
                raise ValueError("No active grant")
            # Ancestor checks immediately invalidate all descendants without rewriting history.
            _event(self.db,project,actor,"management.revoked",{"manager":manager})

    def status(self, actor, project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with self.company._transaction():
            if not is_managed(self.db,project):
                raise ValueError("Project is not managed")
            grants = [dict(r) for r in self.db.execute("""
                SELECT * FROM management_grants WHERE project_id=? ORDER BY manager
            """,(project,))]
            for grant in grants:
                try:
                    path = _active_path(self.db,project,grant["manager"])
                except PermissionError:
                    grant.update(effective=False,remaining=0)
                else:
                    grant.update(effective=True,remaining=min(r["task_limit"]-r["used"] for r in path))
            events = [dict(r) for r in self.db.execute("""
                SELECT seq,actor,kind,payload,created_at FROM management_events
                WHERE project_id=? ORDER BY seq
            """,(project,))]
            for event in events:
                event["payload"] = json.loads(event["payload"])
            return {"project":project,"grants":grants,"events":events}

    def assign(self, actor, project, assignee, goal):
        """Create and enqueue atomically under delegated authority."""
        from .jobs import JobQueue
        queue = JobQueue(self.company)
        with self.company._transaction():
            if not is_managed(self.db,project):
                raise ValueError("Managed project required")
            task = self.company._create_task(actor,goal,assignee,
                                             require_artifact=True,project_id=project)
            job = queue._enqueue(task)
            return {"task":task,"job":job}


def main():
    from .core import CompanyOS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub = parser.add_subparsers(dest="command",required=True)
    for name in ("enable","grant","revoke","status","assign"):
        p = sub.add_parser(name)
        p.add_argument("--project",required=True)
        if name in ("grant","revoke","assign"):
            p.add_argument("--actor",required=True)
        if name in ("grant","revoke"):
            p.add_argument("--manager",required=True)
        if name == "grant":
            p.add_argument("--task-limit",required=True,type=int)
        if name == "assign":
            p.add_argument("--assignee",required=True,choices=("engineer","designer"))
            p.add_argument("--goal",required=True)
    args = parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        management = Management(company)
        if args.command == "enable":
            management.enable("owner",args.project)
        elif args.command == "grant":
            management.grant(args.actor,args.project,args.manager,args.task_limit)
        elif args.command == "revoke":
            management.revoke(args.actor,args.project,args.manager)
        elif args.command == "assign":
            print(json.dumps(management.assign(args.actor,args.project,args.assignee,args.goal),indent=2))
            return
        print(json.dumps(management.status("owner",args.project),indent=2))


if __name__ == "__main__":
    main()
