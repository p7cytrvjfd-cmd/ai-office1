"""Evidence-linked organizational memory, scoped to a project and specialist."""
import argparse
from contextlib import closing
import hashlib
import json
import re
from uuid import uuid4

KINDS = ("episodic","failure","procedural","semantic","owner","visual","organizational","working")
MAX_CONTEXT_BYTES = 4000
MAX_ENTRIES = 5


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS memory_observations(
            event_seq INTEGER PRIMARY KEY REFERENCES events(seq),
            project_id TEXT NOT NULL REFERENCES projects(id),
            task_id TEXT NOT NULL REFERENCES tasks(id),
            specialist TEXT NOT NULL,
            kind TEXT NOT NULL CHECK(kind IN ('accepted','rejected')),
            submission TEXT NOT NULL REFERENCES submissions(id),
            digest TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS memory_records(
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            specialist TEXT NOT NULL,
            kind TEXT NOT NULL,
            title TEXT NOT NULL,
            body TEXT NOT NULL,
            tags TEXT NOT NULL,
            source_event INTEGER NOT NULL REFERENCES memory_observations(event_seq),
            previous TEXT REFERENCES memory_records(id),
            state TEXT NOT NULL CHECK(state IN ('candidate','approved','retired','rejected')),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE INDEX IF NOT EXISTS memory_scope ON memory_records(project_id,specialist,state);
        CREATE TABLE IF NOT EXISTS memory_events(
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            record_id TEXT NOT NULL REFERENCES memory_records(id),
            actor TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS memory_contexts(
            job_id TEXT PRIMARY KEY,
            task_id TEXT NOT NULL REFERENCES tasks(id),
            snapshot TEXT NOT NULL,
            digest TEXT NOT NULL);
    """)


def _event(db, record, actor, kind, payload):
    db.execute("INSERT INTO memory_events(record_id,actor,kind,payload) VALUES(?,?,?,?)",
               (record,actor,kind,json.dumps(payload,ensure_ascii=False)))


def _observation(company, event):
    """Derive an observation only from real review/approval events and intact bytes."""
    if event["kind"] == "task.approved" and event["actor"] == "owner":
        kind = "accepted"
    elif event["kind"] == "task.reviewed" and event["actor"] == "auditor":
        kind = "rejected"
    else:
        return None
    data = json.loads(event["payload"])
    if kind == "rejected" and data.get("accepted") is not False:
        return None
    submission = data.get("submission")
    if not submission:
        return None  # Legacy evidence references are not sufficient.
    project = company.task_project(event["task_id"])
    if not project:
        return None
    artifact = company._verified_artifact(event["task_id"],submission)
    if kind == "accepted" and data.get("sha256") != artifact["digest"]:
        raise ValueError("Approval digest mismatch")
    return (event["seq"],project["id"],event["task_id"],company.task(event["task_id"])["assignee"],
            kind,submission,artifact["digest"])


def capture(company, task_id):
    """Called in the task transaction. Repeated collection is idempotent."""
    db = company.db
    events = db.execute("""
        SELECT * FROM events WHERE task_id=? AND kind IN ('task.reviewed','task.approved')
        ORDER BY seq
    """,(task_id,)).fetchall()
    count = 0
    for event in events:
        if db.execute("SELECT 1 FROM memory_observations WHERE event_seq=?",(event["seq"],)).fetchone():
            continue
        observation = _observation(company,event)
        if observation:
            count += db.execute("INSERT INTO memory_observations VALUES(?,?,?,?,?,?,?)",observation).rowcount
    return count


def words(text):
    return set(re.findall(r"[^\W_]{2,}",text.casefold(),flags=re.UNICODE))


def _valid_text(text, maximum):
    return isinstance(text,str) and 0 < len(text.strip().encode("utf-8")) <= maximum


class Memory:
    """Trusted internal service; identities are assertions, not authentication."""
    def __init__(self, company):
        self.company,self.db = company,company.db

    def collect(self, actor, project):
        """Backfill existing task events; fail closed on damaged evidence."""
        if actor != "owner":
            raise PermissionError("Owner required")
        with self.company._transaction():
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            return sum(capture(self.company,r["task_id"]) for r in self.db.execute(
                "SELECT task_id FROM project_tasks WHERE project_id=?",(project,)).fetchall())

    def _source(self, event_seq):
        row = self.db.execute("SELECT * FROM memory_observations WHERE event_seq=?",(event_seq,)).fetchone()
        if not row:
            raise ValueError("An observed outcome is required")
        source = self.company._verified_artifact(row["task_id"],row["submission"])
        if source["digest"] != row["digest"]:
            raise ValueError("Source evidence changed")
        return row

    def observations(self, actor, project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with self.company._transaction():
            result = []
            for row in self.db.execute("""
                SELECT o.*,e.payload,e.created_at,t.goal FROM memory_observations o
                JOIN events e ON e.seq=o.event_seq JOIN tasks t ON t.id=o.task_id
                WHERE o.project_id=? ORDER BY o.event_seq
            """,(project,)):
                self._source(row["event_seq"])
                data = dict(row)
                data["payload"] = json.loads(data["payload"])
                result.append(data)
            return result

    def propose(self, actor, event_seq, kind, title, body, tags, *, previous=None):
        """A proposal is a hypothesis, never automatically usable as knowledge."""
        if kind not in KINDS or not _valid_text(title,200) or not _valid_text(body,1800):
            raise ValueError("Invalid memory record")
        if not isinstance(tags,list) or not 1 <= len(tags) <= 12 or any(not _valid_text(t,80) for t in tags):
            raise ValueError("Supply bounded search tags")
        with self.company._transaction():
            source = self._source(event_seq)
            if actor not in ("owner",source["specialist"]):
                raise PermissionError("Only owner or source specialist may propose")
            if kind == "owner" and actor != "owner":
                raise PermissionError("Only owner may propose owner preferences")
            if kind == "failure" and source["kind"] != "rejected":
                raise ValueError("Failure memory requires rejection evidence")
            if previous is not None:
                old = self._record(previous)
                if (old["project_id"],old["specialist"],old["kind"],old["state"]) != (
                        source["project_id"],source["specialist"],kind,"approved"):
                    raise ValueError("Revision must replace approved memory in the same scope")
            record = uuid4().hex
            self.db.execute("""
                INSERT INTO memory_records(id,project_id,specialist,kind,title,body,tags,source_event,previous,state)
                VALUES(?,?,?,?,?,?,?,?,?,'candidate')
            """,(record,source["project_id"],source["specialist"],kind,title.strip(),body.strip(),
                 json.dumps(tags,ensure_ascii=False),event_seq,previous))
            _event(self.db,record,actor,"memory.proposed",{"source_event":event_seq})
            return record

    def _record(self, record):
        row = self.db.execute("SELECT * FROM memory_records WHERE id=?",(record,)).fetchone()
        if not row:
            raise KeyError(record)
        return row

    def decide(self, actor, record, accepted, reason):
        if actor != "owner":
            raise PermissionError("Owner approval required")
        if type(accepted) is not bool or not _valid_text(reason,1500):
            raise ValueError("Explicit verdict and rationale required")
        with self.company._transaction():
            row = self._record(record)
            if row["state"] != "candidate":
                raise ValueError("Only a candidate can be decided")
            self._source(row["source_event"])
            if accepted and row["previous"]:
                old = self._record(row["previous"])
                if old["state"] != "approved":
                    raise ValueError("Previous version is no longer active")
                self.db.execute("UPDATE memory_records SET state='retired' WHERE id=?",(old["id"],))
                _event(self.db,old["id"],actor,"memory.superseded",{"by":record})
            self.db.execute("UPDATE memory_records SET state=? WHERE id=?",
                            ("approved" if accepted else "rejected",record))
            _event(self.db,record,actor,"memory.decided",{"accepted":accepted,"reason":reason})

    def retire(self, actor, record, reason):
        if actor != "owner":
            raise PermissionError("Owner required")
        if not _valid_text(reason,1500):
            raise ValueError("Reason required")
        with self.company._transaction():
            if self._record(record)["state"] != "approved":
                raise ValueError("Only approved records may be retired")
            self.db.execute("UPDATE memory_records SET state='retired' WHERE id=?",(record,))
            _event(self.db,record,actor,"memory.retired",{"reason":reason})

    def retrieve(self, actor, task_id):
        """Same project AND same specialist, lexical relevance, bounded approved records."""
        task = self.company.task(task_id)
        if actor not in ("owner","auditor",task["assignee"]):
            raise PermissionError("No access to task memory")
        project = self.company.task_project(task_id)
        if not project:
            return []
        query = words(task["goal"])
        candidates = []
        for row in self.db.execute("""
            SELECT * FROM memory_records
            WHERE project_id=? AND specialist=? AND state='approved'
        """,(project["id"],task["assignee"])):
            try:
                self._source(row["source_event"])
            except ValueError:
                continue
            score = len(query & words(row["title"]+" "+row["tags"]+" "+row["body"]))
            if score:
                candidates.append((score,dict(row)))
        candidates.sort(key=lambda p:(-p[0],p[1]["id"]))
        results = []
        for score,row in candidates:
            entry = {k:row[k] for k in ("id","kind","title","body","source_event")}
            proposed = results+[entry]
            if len(json.dumps(proposed,ensure_ascii=False).encode()) <= MAX_CONTEXT_BYTES:
                results = proposed
            if len(results) == MAX_ENTRIES:
                break
        return results

    def freeze_context(self, actor, job_id, task_id, *, max_bytes=MAX_CONTEXT_BYTES):
        """Record exactly the selected memory sent to this specialist attempt."""
        with self.company._transaction():
            task = self.company.task(task_id)
            job = self.db.execute("SELECT * FROM work_jobs WHERE id=?",(job_id,)).fetchone()
            if not job or job["task_id"] != task_id or job["status"] != "running" or actor != task["assignee"] or actor != job["actor"]:
                raise PermissionError("Active assignee claim required")
            if self.db.execute("SELECT 1 FROM memory_contexts WHERE job_id=?",(job_id,)).fetchone():
                raise ValueError("Memory context already frozen")
            entries = self.retrieve(actor,task_id)
            while entries and len(json.dumps(entries,ensure_ascii=False).encode()) > max_bytes:
                entries.pop()
            snapshot = json.dumps(entries,ensure_ascii=False,sort_keys=True)
            digest = hashlib.sha256(snapshot.encode()).hexdigest()
            self.db.execute("INSERT INTO memory_contexts VALUES(?,?,?,?)",(job_id,task_id,snapshot,digest))
            if entries:
                self.company._event(task_id,actor,"memory.context_frozen",
                                    {"job":job_id,"sha256":digest,"records":[e["id"] for e in entries]})
            return entries

    def status(self, actor, project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        records = [dict(r) for r in self.db.execute(
            "SELECT * FROM memory_records WHERE project_id=? ORDER BY rowid",(project,))]
        for row in records:
            row["tags"] = json.loads(row["tags"])
        return {"observations":self.observations(actor,project),"records":records}


def main():
    from .core import CompanyOS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub = parser.add_subparsers(dest="command",required=True)
    for command in ("collect","status"):
        sub.add_parser(command).add_argument("--project",required=True)
    p = sub.add_parser("propose")
    p.add_argument("--event",type=int,required=True)
    p.add_argument("--kind",choices=KINDS,required=True)
    p.add_argument("--title",required=True)
    p.add_argument("--body",required=True)
    p.add_argument("--tag",action="append",required=True)
    p.add_argument("--previous")
    p = sub.add_parser("decide")
    p.add_argument("--record",required=True)
    p.add_argument("--verdict",choices=("accept","reject"),required=True)
    p.add_argument("--reason",required=True)
    p = sub.add_parser("retire")
    p.add_argument("--record",required=True)
    p.add_argument("--reason",required=True)
    args = parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        memory = Memory(company)
        if args.command == "collect":
            result = {"collected":memory.collect("owner",args.project)}
        elif args.command == "status":
            result = memory.status("owner",args.project)
        elif args.command == "propose":
            result = {"record":memory.propose("owner",args.event,args.kind,args.title,args.body,args.tag,previous=args.previous)}
        elif args.command == "decide":
            memory.decide("owner",args.record,args.verdict=="accept",args.reason)
            result = {"record":args.record}
        else:
            memory.retire("owner",args.record,args.reason)
            result = {"record":args.record}
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__ == "__main__":
    main()
