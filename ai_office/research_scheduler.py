"""Bounded idle research ticks; persistent inbox, explicit network opt-in."""
import argparse
from contextlib import closing, nullcontext
from datetime import datetime, timezone
import json
import time
from uuid import uuid4

from .research import discover, repo_name
from .skills import canonical, text_ok


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS research_policies(
            project_id TEXT PRIMARY KEY REFERENCES projects(id),
            enabled INTEGER NOT NULL CHECK(enabled IN (0,1)),
            interval_seconds INTEGER NOT NULL,
            daily_ticks INTEGER NOT NULL,
            public_query TEXT);
        CREATE TABLE IF NOT EXISTS research_ticks(
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
            started INTEGER NOT NULL, day TEXT NOT NULL,
            kind TEXT NOT NULL, state TEXT NOT NULL,
            query TEXT, result TEXT);
        CREATE UNIQUE INDEX IF NOT EXISTS single_research_tick
            ON research_ticks(state) WHERE state='running';
        CREATE TABLE IF NOT EXISTS research_inbox(
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
            kind TEXT NOT NULL, source_key TEXT NOT NULL,
            payload TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
            UNIQUE(project_id,kind,source_key));
    """)


def _has_table(db,name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone() is not None


def busy(db, *, ignore_hypothesis=None, ignore_acquisition=None):
    """Conservative global admission check; not a preemptive resource lock."""
    if db.execute("SELECT 1 FROM tasks WHERE state IN ('queued','running','revision') LIMIT 1").fetchone():
        return "production_tasks"
    for table,condition,reason in (
        ("work_jobs","status IN ('queued','running')","production_jobs"),
        ("native_render_jobs","state IN ('queued','running')","render_jobs"),
        ("inference_reservations","state IN ('reserved','uncertain')","unresolved_inference"),
    ):
        if _has_table(db,table) and db.execute(f"SELECT 1 FROM {table} WHERE {condition} LIMIT 1").fetchone():
            return reason
    if _has_table(db,"hypothesis_runs") and db.execute(
            "SELECT 1 FROM hypothesis_runs WHERE state='running' AND id IS NOT ? LIMIT 1",
            (ignore_hypothesis,)).fetchone():
        return "hypothesis_in_progress"
    if _has_table(db,"acquisition_runs") and db.execute(
            "SELECT 1 FROM acquisition_runs WHERE state='running' AND id IS NOT ? LIMIT 1",
            (ignore_acquisition,)).fetchone():
        return "acquisition_in_progress"
    if _has_table(db,"communication_turns") and db.execute(
            "SELECT 1 FROM communication_turns WHERE state='running' LIMIT 1").fetchone():
        return "consultation_in_progress"
    if _has_table(db,"semantic_video_runs") and db.execute(
            "SELECT 1 FROM semantic_video_runs WHERE state='running' LIMIT 1").fetchone():
        return "semantic_video_in_progress"
    return None


class ResearchScheduler:
    def __init__(self,company):
        self.company,self.db=company,company.db

    def configure(self,actor,project,*,interval_seconds,daily_ticks,public_query=None):
        if actor!="owner":
            raise PermissionError("Owner required")
        if type(interval_seconds) is not int or not 60<=interval_seconds<=86400:
            raise ValueError("Interval must be 60–86400 seconds")
        if type(daily_ticks) is not int or not 1<=daily_ticks<=24:
            raise ValueError("Daily tick limit must be 1–24")
        if public_query is not None and not text_ok(public_query,200):
            raise ValueError("Use a short public search query, no confidential data")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            self.db.execute("""
                INSERT INTO research_policies VALUES(?,0,?,?,?)
                ON CONFLICT(project_id) DO UPDATE SET enabled=0,
                  interval_seconds=excluded.interval_seconds,daily_ticks=excluded.daily_ticks,
                  public_query=excluded.public_query
            """,(project,interval_seconds,daily_ticks,public_query))

    def enable(self,actor,project,enabled):
        if actor!="owner":
            raise PermissionError("Owner required")
        if type(enabled) is not bool:
            raise ValueError("Explicit enable/disable required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            if not self.db.execute("UPDATE research_policies SET enabled=? WHERE project_id=?",
                                   (int(enabled),project)).rowcount:
                raise KeyError(project)

    def _inbox(self,project,kind,key,payload):
        ident=uuid4().hex
        cursor=self.db.execute("""
            INSERT OR IGNORE INTO research_inbox(id,project_id,kind,source_key,payload)
            VALUES(?,?,?,?,?)
        """,(ident,project,kind,key,canonical(payload)))
        return ident if cursor.rowcount else None

    def _offline(self,project):
        # Only observed, intact rejected artifacts. No inferred cause or invented lesson.
        for row in self.db.execute("""
            SELECT o.* FROM memory_observations o
            WHERE o.project_id=? AND o.kind='rejected'
              AND NOT EXISTS(SELECT 1 FROM research_inbox i WHERE i.project_id=o.project_id
                AND i.kind='investigate_failure' AND i.source_key=CAST(o.event_seq AS TEXT))
            ORDER BY o.event_seq LIMIT 50
        """,(project,)):
            try:
                intact=self.company._verified_artifact(row["task_id"],row["submission"])["digest"]==row["digest"]
            except ValueError:
                intact=False
            if intact:
                return ("investigate_failure",str(row["event_seq"]),
                        {"event_seq":row["event_seq"],"task":row["task_id"],
                         "specialist":row["specialist"],"submission":row["submission"]})
        # Measured gaps take priority over unscreened external leads.
        from .competency import CompetencyEngine
        gap=CompetencyEngine(self.company).next_gap(project)
        if gap:
            return gap
        # Sources need manual independent screening, not an automatic positive verdict.
        row=self.db.execute("""
            SELECT s.id,s.sha256 FROM research_sources s WHERE s.project_id=? AND s.state='discovered'
              AND NOT EXISTS(SELECT 1 FROM research_inbox i WHERE i.project_id=s.project_id
                AND i.kind='screen_source' AND i.source_key=s.id)
            ORDER BY s.rowid LIMIT 1
        """,(project,)).fetchone()
        if row:
            return ("screen_source",row["id"],{"source":row["id"],"sha256":row["sha256"]})
        return None

    def tick(self,actor,project,*,allow_network=False,search=discover):
        if actor!="owner":
            raise PermissionError("Owner required")
        if type(allow_network) is not bool:
            raise ValueError("Explicit network permission required")
        now=int(time.time())
        day=datetime.fromtimestamp(now,timezone.utc).date().isoformat()
        with self.company._transaction():
            policy=self.db.execute("SELECT * FROM research_policies WHERE project_id=?",(project,)).fetchone()
            if not policy or not policy["enabled"]:
                return {"state":"disabled"}
            reason=busy(self.db)
            if reason:
                return {"state":"deferred","reason":reason}
            if self.db.execute("SELECT 1 FROM research_ticks WHERE state='running'").fetchone():
                return {"state":"deferred","reason":"research_in_progress"}
            previous=self.db.execute("SELECT max(started) FROM research_ticks WHERE project_id=?",(project,)).fetchone()[0]
            if previous is not None and now-previous<policy["interval_seconds"]:
                return {"state":"deferred","reason":"interval"}
            count=self.db.execute("SELECT count(*) FROM research_ticks WHERE project_id=? AND day=?",
                                  (project,day)).fetchone()[0]
            if count>=policy["daily_ticks"]:
                return {"state":"deferred","reason":"daily_limit"}
            offline=self._offline(project)
            if not offline and not (allow_network and policy["public_query"]):
                return {"state":"idle","reason":"no_local_opportunity"}
            ident=uuid4().hex
            kind="offline" if offline else "github_discovery"
            query=None if offline else policy["public_query"]
            self.db.execute("INSERT INTO research_ticks VALUES(?,?,?,?,?,'running',?,NULL)",
                            (ident,project,now,day,kind,query))
            if offline:
                item=self._inbox(project,*offline)
                result={"inbox":[item] if item else [],"kind":kind}
                self.db.execute("UPDATE research_ticks SET state='completed',result=? WHERE id=?",
                                (canonical(result),ident))
                return {"state":"completed","tick":ident,**result}
        # No network or sleeping inside a database transaction. One public search, no retries.
        try:
            hits=search(query,limit=5)
            if not isinstance(hits,list) or len(hits)>5:
                raise ValueError("Unexpected discovery result")
            candidates=[]
            for hit in hits:
                if not isinstance(hit,dict) or set(hit)!={"repository","description"}:
                    raise ValueError("Unexpected discovery item")
                name=repo_name(hit["repository"])
                description=hit["description"]
                if not isinstance(description,str) or len(description.encode())>2000:
                    raise ValueError("Invalid discovery description")
                candidates.append((name,description))
        except Exception as exc:
            with self.company._transaction():
                self.db.execute("""
                    UPDATE research_ticks SET state='failed',result=? WHERE id=? AND state='running'
                """,(canonical({"error":type(exc).__name__}),ident))
            return {"state":"failed","tick":ident,"error":type(exc).__name__}
        with self.company._transaction():
            active=self.db.execute("SELECT state FROM research_ticks WHERE id=?",(ident,)).fetchone()
            if not active or active["state"]!="running":
                return {"state":"fenced","tick":ident}
            policy=self.db.execute("SELECT enabled,public_query FROM research_policies WHERE project_id=?",(project,)).fetchone()
            if not policy["enabled"] or policy["public_query"]!=query:
                self.db.execute("UPDATE research_ticks SET state='discarded',result=? WHERE id=?",
                                (canonical({"reason":"policy_changed"}),ident))
                return {"state":"discarded","tick":ident}
            items=[]
            for name,description in candidates:
                item=self._inbox(project,"pin_repository",name.casefold(),
                                 {"repository":name,"description":description,"origin":"github_search_lead"})
                if item:
                    items.append(item)
            result={"inbox":items,"kind":kind}
            self.db.execute("UPDATE research_ticks SET state='completed',result=? WHERE id=?",
                            (canonical(result),ident))
            return {"state":"completed","tick":ident,**result}

    def recover(self,actor,tick,*,process_stopped):
        if actor!="owner":
            raise PermissionError("Owner required")
        if process_stopped is not True:
            raise ValueError("Confirm original process has stopped")
        with self.company._transaction():
            if not self.db.execute("""
                UPDATE research_ticks SET state='abandoned',result=? WHERE id=? AND state='running'
            """,(canonical({"operator_confirmed_stopped":True}),tick)).rowcount:
                raise ValueError("No running tick")

    def dismiss(self,actor,item,reason):
        if actor!="owner":
            raise PermissionError("Owner required")
        if not text_ok(reason,1000):
            raise ValueError("Reason required")
        with self.company._transaction():
            row=self.db.execute("SELECT payload FROM research_inbox WHERE id=? AND state='pending'",(item,)).fetchone()
            if not row:
                raise ValueError("Pending inbox item required")
            payload=json.loads(row["payload"])
            payload["disposition_reason"]=reason.strip()
            self.db.execute("UPDATE research_inbox SET state='dismissed',payload=? WHERE id=?",
                            (canonical(payload),item))

    def status(self,actor,project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with self.company._transaction():
            policy=self.db.execute("SELECT * FROM research_policies WHERE project_id=?",(project,)).fetchone()
            if not policy:
                raise KeyError(project)
            return {"policy":dict(policy),"busy":busy(self.db),
                    "ticks":[dict(r) for r in self.db.execute(
                        "SELECT * FROM research_ticks WHERE project_id=? ORDER BY started,id",(project,))],
                    "inbox":[{**dict(r),"payload":json.loads(r["payload"])} for r in self.db.execute(
                        "SELECT * FROM research_inbox WHERE project_id=? ORDER BY rowid",(project,))]}


def main():
    from .core import CompanyOS
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    for name in ("configure","enable","disable","tick","loop","status"):
        p=sub.add_parser(name)
        p.add_argument("--project",required=True)
        if name=="configure":
            p.add_argument("--interval-seconds",type=int,required=True)
            p.add_argument("--daily-ticks",type=int,required=True)
            p.add_argument("--public-query")
        if name in ("tick","loop"):
            p.add_argument("--allow-network",action="store_true")
        if name=="loop":
            p.add_argument("--iterations",type=int,required=True)
            p.add_argument("--poll-seconds",type=int,default=60)
    p=sub.add_parser("recover")
    p.add_argument("--tick",required=True)
    p.add_argument("--process-stopped",action="store_true",required=True)
    p=sub.add_parser("dismiss")
    p.add_argument("--item",required=True)
    p.add_argument("--reason",required=True)
    args=parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        scheduler=ResearchScheduler(company)
        if args.command=="configure":
            scheduler.configure("owner",args.project,interval_seconds=args.interval_seconds,
                                daily_ticks=args.daily_ticks,public_query=args.public_query)
        elif args.command in ("enable","disable"):
            scheduler.enable("owner",args.project,args.command=="enable")
        elif args.command=="tick":
            print(json.dumps(scheduler.tick("owner",args.project,allow_network=args.allow_network)))
            return
        elif args.command=="loop":
            if not 1<=args.iterations<=120 or not 10<=args.poll_seconds<=3600:
                raise ValueError("Bounded loop: 1–120 iterations, 10–3600 seconds between polls")
            for i in range(args.iterations):
                result=scheduler.tick("owner",args.project,allow_network=args.allow_network)
                print(json.dumps(result),flush=True)
                if result["state"]=="disabled":
                    break
                if i+1<args.iterations:
                    time.sleep(args.poll_seconds)
            return
        elif args.command=="recover":
            scheduler.recover("owner",args.tick,process_stopped=args.process_stopped)
            return
        elif args.command=="dismiss":
            scheduler.dismiss("owner",args.item,args.reason)
            return
        print(json.dumps(scheduler.status("owner",args.project),ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
