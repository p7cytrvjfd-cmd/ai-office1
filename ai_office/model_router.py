"""Project-scoped evidence-based routing for text/scene specialist jobs."""
import argparse
from contextlib import closing, nullcontext
from fractions import Fraction
import json

from .skills import canonical, digest, text_ok

PROVIDERS=("openai","openrouter")
SCOPES=(("engineer","markdown"),("designer","markdown"),("engineer","scene"))
MAX_ROUTES=8
MAX_SAMPLES=50


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS routing_policies(
            project_id TEXT NOT NULL REFERENCES projects(id), specialist TEXT NOT NULL,
            workload TEXT NOT NULL, min_samples INTEGER NOT NULL, min_pass_bp INTEGER NOT NULL,
            PRIMARY KEY(project_id,specialist,workload));
        CREATE TABLE IF NOT EXISTS routing_models(
            project_id TEXT NOT NULL, specialist TEXT NOT NULL, workload TEXT NOT NULL,
            provider TEXT NOT NULL, model TEXT NOT NULL, resolved_model TEXT NOT NULL,
            enabled INTEGER NOT NULL, bootstrap INTEGER NOT NULL,
            PRIMARY KEY(project_id,specialist,workload,provider,model),
            FOREIGN KEY(project_id,specialist,workload)
                REFERENCES routing_policies(project_id,specialist,workload));
        CREATE TABLE IF NOT EXISTS routing_events(
            seq INTEGER PRIMARY KEY AUTOINCREMENT, project_id TEXT NOT NULL REFERENCES projects(id),
            payload TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    """)


def _table(db,name):
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?",(name,)).fetchone()


def _scope(specialist,workload):
    if (specialist,workload) not in SCOPES:
        raise ValueError("Unsupported specialist/workload scope")


class ModelRouter:
    def __init__(self,company):
        self.company,self.db=company,company.db

    def configure(self,actor,project,specialist,workload,*,min_samples,min_pass_bp):
        if actor!="owner":
            raise PermissionError("Owner required")
        _scope(specialist,workload)
        if type(min_samples) is not int or not 3<=min_samples<=MAX_SAMPLES:
            raise ValueError("Minimum reviewed tasks must be 3–50")
        if type(min_pass_bp) is not int or not 1<=min_pass_bp<=10000:
            raise ValueError("Pass threshold must be 1–10000 basis points")
        with self.company._transaction():
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            self.db.execute("""
                INSERT INTO routing_policies VALUES(?,?,?,?,?)
                ON CONFLICT(project_id,specialist,workload) DO UPDATE SET
                    min_samples=excluded.min_samples,min_pass_bp=excluded.min_pass_bp
            """,(project,specialist,workload,min_samples,min_pass_bp))
            self._event(project,{"kind":"policy","specialist":specialist,"workload":workload,
                                 "min_samples":min_samples,"min_pass_bp":min_pass_bp})

    def _event(self,project,payload):
        self.db.execute("INSERT INTO routing_events(project_id,payload) VALUES(?,?)",(project,canonical(payload)))

    def model(self,actor,project,specialist,workload,provider,model,*,resolved_model,enabled=True,bootstrap=False):
        if actor!="owner":
            raise PermissionError("Owner required")
        _scope(specialist,workload)
        if provider not in PROVIDERS or not text_ok(model,200) or not text_ok(resolved_model,200):
            raise ValueError("Explicit supported provider, requested and expected resolved model required")
        if type(enabled) is not bool or type(bootstrap) is not bool or bootstrap and not enabled:
            raise ValueError("Explicit route flags required")
        scope=(project,specialist,workload)
        with self.company._transaction():
            if not self.db.execute("""
                SELECT 1 FROM routing_policies WHERE project_id=? AND specialist=? AND workload=?
            """,scope).fetchone():
                raise ValueError("Configure scope policy first")
            count=self.db.execute("""
                SELECT count(*) FROM routing_models WHERE project_id=? AND specialist=? AND workload=?
                    AND NOT(provider=? AND model=?)
            """,(*scope,provider,model)).fetchone()[0]
            if count>=MAX_ROUTES:
                raise ValueError("Route limit reached")
            if bootstrap:
                self.db.execute("UPDATE routing_models SET bootstrap=0 WHERE project_id=? AND specialist=? AND workload=?",scope)
            self.db.execute("""
                INSERT INTO routing_models VALUES(?,?,?,?,?,?,?,?)
                ON CONFLICT(project_id,specialist,workload,provider,model) DO UPDATE SET
                    resolved_model=excluded.resolved_model,enabled=excluded.enabled,bootstrap=excluded.bootstrap
            """,(*scope,provider,model,resolved_model,int(enabled),int(bootstrap)))
            self._event(project,{"kind":"route","specialist":specialist,"workload":workload,"provider":provider,
                                 "model":model,"resolved_model":resolved_model,"enabled":enabled,"bootstrap":bootstrap})

    def _stats(self,route):
        from .batch import is_scene_task
        db=self.db
        result={"samples":0,"accepted":0,"pass_rate_bp":None,"mean_cost_micros":None,
                "total_cost_micros":0,"evidence":[]}
        if not _table(db,"work_jobs") or not _table(db,"inference_reservations"):
            return result
        # Use recent reviewed, submitted, budgeted attempts only, one per task per route.
        rows=db.execute("""
            SELECT o.*,j.id AS job,r.charged_micros,e.payload AS usage
            FROM memory_observations o
            JOIN work_jobs j ON j.task_id=o.task_id AND j.submission=o.submission AND j.status='submitted'
            JOIN inference_reservations r ON r.attempt_id=j.id AND r.task_id=o.task_id
                 AND r.project_id=o.project_id AND r.state='settled'
            JOIN events e ON e.task_id=o.task_id AND e.kind='work.submitted'
                 AND json_valid(e.payload) AND json_extract(e.payload,'$.job')=j.id
            WHERE o.project_id=? AND o.specialist=? AND j.actor=o.specialist
                AND r.provider=? AND r.model=?
                AND NOT EXISTS(SELECT 1 FROM workspace_jobs w WHERE w.job_id=j.id)
            ORDER BY o.event_seq DESC LIMIT 1000
        """,(route["project_id"],route["specialist"],route["provider"],route["model"])).fetchall()
        seen=set()
        for row in rows:
            if row["task_id"] in seen:
                continue
            workload="scene" if is_scene_task(self.company,row["task_id"]) else "markdown"
            if workload!=route["workload"]:
                continue
            usage=json.loads(row["usage"])
            if usage.get("provider")!=route["provider"] or usage.get("model")!=route["resolved_model"]:
                continue
            try:
                artifact=self.company._verified_artifact(row["task_id"],row["submission"])
                if artifact["digest"]!=row["digest"]:
                    continue
            except (ValueError,KeyError):
                continue
            seen.add(row["task_id"])
            result["samples"]+=1
            result["accepted"]+=int(row["kind"]=="accepted")
            result["total_cost_micros"]+=row["charged_micros"]
            result["evidence"].append({"event":row["event_seq"],"job":row["job"],
                                       "submission":row["submission"],"sha256":row["digest"]})
            if len(seen)>=MAX_SAMPLES:
                break
        if seen:
            result["pass_rate_bp"]=result["accepted"]*10000//len(seen)
            result["mean_cost_micros"]=(result["total_cost_micros"]+len(seen)-1)//len(seen)
        return result

    def _plan(self,job_id):
        from .batch import is_scene_task
        db=self.db
        if not _table(db,"work_jobs"):
            raise KeyError(job_id)
        job=db.execute("SELECT * FROM work_jobs WHERE id=?",(job_id,)).fetchone()
        if not job:
            raise KeyError(job_id)
        task=self.company.task(job["task_id"])
        project=self.company.task_project(task["id"])
        workload="scene" if is_scene_task(self.company,task["id"]) else "markdown"
        result={"job":job_id,"task":task["id"],"project":project["id"] if project else None,
                "specialist":job["actor"],"workload":workload,"routes":[],"selected":None}
        def block(reason):
            return {**result,"state":"blocked","reason":reason}
        if not project:
            return block("project_required")
        if job["status"]!="queued" or task["state"]!=job["previous_state"] or task["evidence"]!=job["previous_evidence"]:
            return block("job_not_ready")
        if db.execute("SELECT 1 FROM workspace_jobs WHERE job_id=?",(job_id,)).fetchone():
            return block("workspace_not_supported")
        if not self.company.dependencies_ready(task["id"]):
            return block("dependencies_pending")
        scope=(project["id"],job["actor"],workload)
        policy=db.execute("SELECT * FROM routing_policies WHERE project_id=? AND specialist=? AND workload=?",scope).fetchone()
        if not policy:
            return block("policy_missing")
        if not _table(db,"project_budgets"):
            return block("budget_missing")
        cap=db.execute("SELECT * FROM project_budgets WHERE project_id=?",(project["id"],)).fetchone()
        if not cap:
            return block("budget_missing")
        totals=db.execute("""
            SELECT coalesce(sum(CASE WHEN state='settled' THEN charged_micros ELSE 0 END),0),
                   count(CASE WHEN state!='settled' THEN 1 END)
            FROM inference_reservations WHERE project_id=?
        """,(project["id"],)).fetchone()
        if totals[1] or totals[0]+cap["reserve_micros"]>cap["limit_micros"]:
            return block("budget_blocked")
        result["policy"]={"min_samples":policy["min_samples"],"min_pass_bp":policy["min_pass_bp"]}
        for route in db.execute("""
            SELECT * FROM routing_models WHERE project_id=? AND specialist=? AND workload=? AND enabled=1
            ORDER BY provider,model
        """,scope):
            stats=self._stats(route)
            n=stats["samples"]
            state=("unproven" if n<policy["min_samples"] else
                   "qualified" if stats["accepted"]*10000>=policy["min_pass_bp"]*n else "below_target")
            result["routes"].append({"provider":route["provider"],"model":route["model"],
                "resolved_model":route["resolved_model"],"bootstrap":bool(route["bootstrap"]),
                "state":state,**stats})
        eligible=[r for r in result["routes"] if r["state"]=="qualified"]
        if eligible:
            eligible.sort(key=lambda r:(-Fraction(r["accepted"],r["samples"]),
                                         Fraction(r["total_cost_micros"],r["samples"]),r["provider"],r["model"]))
            selected,reason=eligible[0],"reviewed_quality_then_cost"
        else:
            # Never bootstrap a route that already failed the configured sample/quality gate.
            fallback=[r for r in result["routes"] if r["bootstrap"] and r["state"]=="unproven"]
            if not fallback:
                return block("no_qualified_or_bootstrap_route")
            selected,reason=fallback[0],"owner_bootstrap_unproven"
        return {**result,"state":"ready","reason":reason,
                "selected":{k:selected[k] for k in ("provider","model","resolved_model","state")}}

    def plan(self,actor,job_id):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            return self._plan(job_id)

    def execute(self,actor,job_id,*,allow_provider_calls=False,gateway_factory=None):
        from .gateway import configured_gateway
        from .budget import BudgetLedger
        from .jobs import JobQueue
        from .worker import execute_one
        if actor!="owner" or allow_provider_calls is not True:
            raise PermissionError("Explicit owner authorization required")
        queue=JobQueue(self.company)
        ledger=BudgetLedger(self.company)
        decision=self.plan(actor,job_id)
        if decision["state"]!="ready":
            raise ValueError("Routing blocked: "+decision["reason"])
        route=decision["selected"]
        factory=gateway_factory or configured_gateway
        gateway=factory(route["provider"])
        if gateway.provider_name!=route["provider"] or gateway.retries!=0:
            raise ValueError("Gateway does not match authorized route")
        def guard():
            current=self._plan(job_id)
            if current!=decision:
                raise ValueError("Routing decision changed; replan")
            return {"decision":current,"sha256":digest(current)}
        return execute_one(queue,gateway,decision["specialist"],route["model"],budget=ledger,
                           job_id=job_id,route_guard=guard,expected_model=route["resolved_model"])


def main():
    from .core import CompanyOS
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    for name in ("configure","model"):
        p=sub.add_parser(name)
        p.add_argument("--project",required=True)
        p.add_argument("--specialist",choices=("engineer","designer"),required=True)
        p.add_argument("--workload",choices=("markdown","scene"),required=True)
        if name=="configure":
            p.add_argument("--min-samples",type=int,required=True)
            p.add_argument("--min-pass-bp",type=int,required=True)
        else:
            p.add_argument("--provider",choices=PROVIDERS,required=True)
            p.add_argument("--model",required=True)
            p.add_argument("--resolved-model",required=True)
            p.add_argument("--disable",action="store_true")
            p.add_argument("--bootstrap",action="store_true")
    for name in ("plan","run"):
        p=sub.add_parser(name)
        p.add_argument("--job",required=True)
        if name=="run":
            p.add_argument("--allow-provider-calls",action="store_true",required=True)
    args=parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        router=ModelRouter(company)
        if args.command=="configure":
            router.configure("owner",args.project,args.specialist,args.workload,
                             min_samples=args.min_samples,min_pass_bp=args.min_pass_bp)
            result={"configured":args.project}
        elif args.command=="model":
            router.model("owner",args.project,args.specialist,args.workload,args.provider,args.model,
                         resolved_model=args.resolved_model,enabled=not args.disable,bootstrap=args.bootstrap)
            result={"configured":args.model}
        elif args.command=="plan":
            result=router.plan("owner",args.job)
        else:
            result=router.execute("owner",args.job,allow_provider_calls=args.allow_provider_calls)
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
