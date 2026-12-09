"""Bounded project dispatcher for existing production and supervised learning queues."""
import argparse
from contextlib import closing, nullcontext
import json
from uuid import uuid4
from dataclasses import asdict

from .skills import canonical, digest
from .model_router import ModelRouter
from .learning import LearningRuntime
from .research_scheduler import ResearchScheduler, busy, _has_table
from . import browser_checks, container_checks
from .browser_checks import planned, recorded


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS dispatch_steps(
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
            action TEXT NOT NULL, plan TEXT NOT NULL, plan_digest TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('running','completed','failed','abandoned')),
            result TEXT, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE UNIQUE INDEX IF NOT EXISTS one_dispatch_running
            ON dispatch_steps(state) WHERE state='running';
    """)


class Orchestrator:
    def __init__(self,company):
        self.company,self.db=company,company.db
        self.router=ModelRouter(company)
        self.learning=LearningRuntime(company)

    def _plan(self,project,media_auditor_model=None):
        db=self.db
        if not db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
            raise KeyError(project)
        result={"project":project,"action":None,"blockers":[],"reviews":[]}
        def blocked(reason):
            return {**result,"state":"blocked","reason":reason}
        def ready(action,identity,permission,**data):
            return {**result,"state":"ready","action":action,"identity":identity,
                    "permission":permission,**data}
        if db.execute("SELECT 1 FROM dispatch_steps WHERE state='running'").fetchone():
            return blocked("dispatcher_in_progress")
        reviews=db.execute("""
            SELECT t.id,t.state,t.evidence FROM tasks t JOIN project_tasks p ON p.task_id=t.id
            WHERE p.project_id=? AND t.state IN ('review','awaiting_owner') ORDER BY t.id LIMIT 100
        """,(project,)).fetchall()
        result["reviews"]=[{"kind":"task",**dict(row)} for row in reviews]
        if _has_table(db,"native_render_jobs"):
            result["reviews"] += [{"kind":"render",**dict(row)} for row in db.execute("""
                SELECT r.id,r.state,r.video_digest FROM native_render_jobs r
                JOIN project_tasks p ON p.task_id=r.task_id
                WHERE p.project_id=? AND r.state IN ('review','awaiting_owner') ORDER BY r.seq LIMIT 100
            """,(project,))]
        # Do not start another dispatch while an interrupted downstream process is still claimed.
        for table,field in (("work_jobs","status"),("native_render_jobs","state"),
                            ("hypothesis_runs","state"),("acquisition_runs","state"),("research_ticks","state"),
                            ("communication_turns","state"),("semantic_video_runs","state")):
            if _has_table(db,table) and db.execute(
                    f"SELECT 1 FROM {table} WHERE {field}='running' LIMIT 1").fetchone():
                return blocked("active_"+table)
        if _has_table(db,"inference_reservations") and db.execute("""
            SELECT 1 FROM inference_reservations WHERE project_id=? AND state!='settled' LIMIT 1
        """,(project,)).fetchone():
            return blocked("billing_review_required")
        if media_auditor_model and _has_table(db, "production_stages"):
            from .audit import media_review_available

            candidates = db.execute("""SELECT t.id,t.evidence FROM production_stages s
                JOIN production_batches b ON b.id=s.batch_id JOIN tasks t ON t.id=s.task_id
                WHERE b.project_id=? AND s.stage='concept' AND t.state='review' AND t.evidence IS NOT NULL
                ORDER BY t.rowid LIMIT 100""", (project,)).fetchall()
            for candidate in candidates:
                if media_review_available(db, candidate["evidence"]):
                    return ready("media_audit", candidate["evidence"], "provider",
                                 task=candidate["id"], model=media_auditor_model)
        # Only existing queued jobs are authorized. Never auto-enqueue a task or retry a failure.
        if _has_table(db,"work_jobs"):
            jobs=db.execute("""
                SELECT j.id FROM work_jobs j JOIN project_tasks p ON p.task_id=j.task_id
                WHERE p.project_id=? AND j.status='queued' ORDER BY j.seq LIMIT 101
            """,(project,)).fetchall()
            for job in jobs[:100]:
                decision=self.router._plan(job["id"])
                if decision["state"]=="ready":
                    return ready("specialist",job["id"],"provider",route=decision["selected"])
                result["blockers"].append({"kind":"job","id":job["id"],"reason":decision["reason"]})
            if len(jobs)>100:
                return blocked("production_scan_limit")
        if _has_table(db,"native_render_jobs"):
            render=db.execute("""
                SELECT r.id,r.task_id,r.submission FROM native_render_jobs r
                JOIN project_tasks p ON p.task_id=r.task_id
                WHERE p.project_id=? AND r.state='queued' ORDER BY r.seq LIMIT 1
            """,(project,)).fetchone()
            if render:
                return ready("render",render["id"],"render",task=render["task_id"],
                             submission=render["submission"])
        # Global production priority applies even when another project is selected.
        reason=busy(db)
        if reason:
            return blocked(reason)
        policy=db.execute("SELECT enabled,public_query FROM research_policies WHERE project_id=?",
                          (project,)).fetchone()
        if not policy or not policy["enabled"]:
            return {**result,"state":"waiting" if result["reviews"] else "idle","reason":"research_disabled"}
        cycles=self.learning.overview("owner",project)["cycles"]
        for cycle in cycles:
            if cycle.get("paused"):
                continue
            action=cycle.get("next_action")
            if action in ("generate","experiment","freeze_trial","record_report"):
                return ready("learning",cycle["cycle"],"provider" if action in ("generate","experiment") else None,
                             stage=action)
            if action in ("convert","promote") or cycle["state"]=="awaiting_report_review":
                result["reviews"].append({"kind":"learning","id":cycle["cycle"],"state":cycle["state"]})
            elif cycle["state"] not in ("promoted","superseded","no_improvement"):
                result["blockers"].append({"kind":"learning","id":cycle["cycle"],"reason":cycle["state"]})
        # The scheduler itself checks interval, quota and existing opportunity deduplication.
        return ready("research",project,None,network_optional=bool(policy["public_query"]))

    def plan(self,actor,project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            return self._plan(project)

    def _finish(self,ident,state,result):
        with self.company._transaction():
            if not self.db.execute("""
                UPDATE dispatch_steps SET state=?,result=? WHERE id=? AND state='running'
            """,(state,canonical(result),ident)).rowcount:
                raise ValueError("Dispatch attempt fenced")

    def _workspace_plan(self, scope, approval, auditor, queue):
        from . import workspace_review
        from .workspace import _prepare, content_hash

        db = self.db
        if db.execute("SELECT 1 FROM dispatch_steps WHERE state='running'").fetchone():
            return {"state": "blocked", "reason": "dispatcher_in_progress"}
        row = db.execute("""SELECT w.*, p.project_id, c.profile FROM work_jobs w
            JOIN project_tasks p ON p.task_id=w.task_id JOIN workspace_check_plans c ON c.job_id=w.id
            WHERE w.id=?""", (scope.job,)).fetchone()
        if not row or (row["project_id"], row["actor"]) != (scope.project, scope.actor):
            raise ValueError("Select a workspace job in the approved project")
        profile = row["profile"]
        if profile not in (*browser_checks.PROFILES, container_checks.PROFILE):
            raise ValueError("Select a supported workspace check profile")
        if not auditor.strip() or len(auditor) > 200 or auditor in {scope.model, scope.resolved_model}:
            raise ValueError("Specify a distinct auditor model")
        task = self.company.task(row["task_id"])
        result = {"state": "ready", "scope": asdict(scope), "task": task["id"], "job": scope.job,
                  "approval": approval, "auditor": auditor, "profile": profile}
        if row["status"] == "queued":
            if not self.company.dependencies_ready(task["id"]):
                return {**result, "state": "blocked", "reason": "dependencies_pending"}
            plan, _, _ = _prepare(queue, scope)
            if plan["sha256"] != approval:
                raise ValueError("Workspace job no longer matches the approved preview")
            return {**result, "action": "workspace_edit", "permission": "provider"}
        if row["status"] != "submitted":
            return {**result, "state": "blocked", "reason": "job_" + row["status"]}
        version = row["submission"]
        authorized = any(e["kind"] == "work.routed" and e["payload"].get("job") == scope.job
                         and e["payload"].get("sha256") == approval
                         and e["payload"].get("check") == profile
                         and all(e["payload"].get(k) == v for k, v in asdict(scope).items())
                         for e in self.company.events(task["id"]))
        if not authorized:
            raise ValueError("Submitted workspace job does not match the approved preview")
        result["submission"] = version
        if task["state"] != "review" or task["evidence"] != version:
            return {**result, "state": "waiting", "task_state": task["state"]}
        if planned(db, version) != profile:
            raise ValueError("Workspace check changed")
        check = recorded(db, task["id"], version, profile)
        if not check:
            permission = "container" if profile == container_checks.PROFILE else "browser"
            return {**result, "action": "workspace_check", "permission": permission}
        if check["outcome"] == "failed":
            return {**result, "action": "workspace_revision", "report_sha256": check["report_sha256"]}
        packet = workspace_review.packet(self.company, task["id"], version)
        fingerprint = content_hash(workspace_review.serialize(packet))
        if _has_table(db, "workspace_reviews"):
            prior = db.execute("SELECT status FROM workspace_reviews WHERE packet_sha256=?", (fingerprint,)).fetchone()
            if prior:
                return {**result, "state": "waiting", "reason": "audit_" + prior["status"]}
        return {**result, "action": "workspace_audit", "permission": "provider", "packet_sha256": fingerprint}

    def run_workspace(self, actor, scope, approval, auditor, *, allow_provider_calls=False,
                      allow_container=False, allow_browser=False, max_steps=3, gateway_factory=None):
        from . import workspace_review
        from .budget import BudgetLedger
        from .gateway import configured_gateway
        from .jobs import JobQueue
        from .workspace import run_authorized, workspace_schema

        if actor != "owner":
            raise PermissionError("Owner required")
        if type(max_steps) is not int or not 1 <= max_steps <= 3:
            raise ValueError("Select 1–3 workspace steps")
        permissions = {"provider": allow_provider_calls, "container": allow_container, "browser": allow_browser}
        if any(type(flag) is not bool for flag in permissions.values()):
            raise ValueError("Explicit boolean permissions required")
        queue = JobQueue(self.company)
        budget = BudgetLedger(self.company)
        def openrouter(format):
            if gateway_factory is not None:
                return gateway_factory("openrouter", response_format=format)
            gateway = configured_gateway("openrouter", response_format=format)
            gateway.provider.options["provider"] = {
                "max_price": {"prompt": 2, "completion": 8},
                "require_parameters": True, "allow_fallbacks": False,
            }
            return gateway

        steps = []
        for _ in range(max_steps):
            with self.company._transaction():
                plan = self._workspace_plan(scope, approval, auditor, queue)
                if plan["state"] != "ready":
                    steps.append(plan)
                    break
                permission = plan.get("permission")
                if permission and not permissions[permission]:
                    steps.append({**plan, "state": "blocked", "reason": permission + "_permission_required"})
                    break
                ident = uuid4().hex
                self.db.execute("""INSERT INTO dispatch_steps(id,project_id,action,plan,plan_digest,state)
                    VALUES(?,?,?,?,?,'running')""",
                    (ident, scope.project, plan["action"], canonical(plan), digest(plan)))
            action, task = plan["action"], plan["task"]
            profile = plan["profile"]
            try:
                if action == "workspace_edit":
                    gateway = openrouter(workspace_schema())
                    result = run_authorized(queue, gateway, scope, approval, allow_provider_calls=True,
                                            run_browser_check=False)
                    summary = {"submission": result["submission"]}
                elif action == "workspace_check":
                    if profile == container_checks.PROFILE:
                        result = container_checks.run_check(self.company, task, plan["submission"])
                    else:
                        result = browser_checks.run_check(self.company, task, plan["submission"], profile)
                    summary = {"outcome": result["outcome"], "report_sha256": result["report_sha256"]}
                elif action == "workspace_revision":
                    with self.company._transaction():
                        check = recorded(self.db, task, plan["submission"], profile)
                        if (not check or check["outcome"] != "failed"
                                or check["report_sha256"] != plan["report_sha256"]):
                            raise ValueError("Workspace check verdict changed")
                        report = json.loads(check["report"])
                        if profile == container_checks.PROFILE:
                            failures = [f"{case['name']}: {case['error']}" for case in report["checks"] if not case["passed"]]
                        else:
                            failures = report["failures"]
                        self.company._review("auditor", task, False, f"{profile} failed\n" + "\n".join(failures),
                                             plan["submission"])
                    summary = {"outcome": "revision"}
                else:
                    gateway = openrouter(workspace_review.response_format())
                    if gateway.provider_name != "openrouter":
                        raise ValueError("Expected OpenRouter audit gateway")
                    result = workspace_review.review_workspace(
                        self.company, gateway, task, plan["submission"], auditor,
                        budget=budget, expected_packet=plan["packet_sha256"], excluded_model=scope.resolved_model)
                    summary = {"outcome": result["outcome"], "packet_sha256": result["packet_sha256"]}
            except Exception as exc:
                self._finish(ident, "failed", {"error": type(exc).__name__})
                steps.append({"state": "failed", "action": action, "step": ident, "error": type(exc).__name__})
                break
            self._finish(ident, "completed", summary)
            steps.append({"state": "completed", "action": action, "step": ident, "result": summary})
        return {"project": scope.project, "job": scope.job, "steps": steps}

    def step(self,actor,project,*,allow_provider_calls=False,allow_render=False,allow_network=False,
             gateway_factory=None,media_auditor_model=None):
        from .render_queue import RenderQueue, execute_one as render_one
        if actor!="owner":
            raise PermissionError("Owner required")
        if any(type(v) is not bool for v in (allow_provider_calls,allow_render,allow_network)):
            raise ValueError("Explicit boolean permissions required")
        if media_auditor_model is not None and (not isinstance(media_auditor_model, str)
                or not media_auditor_model.strip() or len(media_auditor_model) > 200):
            raise ValueError("Specify an explicit media auditor model")
        with self.company._transaction():
            plan=self._plan(project,media_auditor_model)
            if plan["state"]!="ready":
                return plan
            if plan["permission"]=="provider" and not allow_provider_calls:
                return {**plan,"state":"blocked","reason":"provider_permission_required"}
            if plan["permission"]=="render" and not allow_render:
                return {**plan,"state":"blocked","reason":"render_permission_required"}
            ident=uuid4().hex
            self.db.execute("""
                INSERT INTO dispatch_steps(id,project_id,action,plan,plan_digest,state)
                VALUES(?,?,?,?,?,'running')
            """,(ident,project,plan["action"],canonical(plan),digest(plan)))
        try:
            action,key=plan["action"],plan["identity"]
            if action=="specialist":
                current=self.router.plan(actor,key)
                if current["project"]!=project or current["state"]!="ready" or current["selected"]!=plan["route"]:
                    raise ValueError("Route changed before execution")
                result=self.router.execute(actor,key,allow_provider_calls=True,gateway_factory=gateway_factory)
                summary={"job":key,"submission":result["submission"]} if result else {"state":"no_claim"}
            elif action=="media_audit":
                from .audit import inspect_submission, response_format
                from .gateway import configured_gateway

                if gateway_factory is None:
                    gateway = configured_gateway("openrouter", response_format=response_format(media=True))
                    gateway.provider.options["provider"] = {
                        "max_price": {"prompt": 2, "completion": 8},
                        "require_parameters": True, "allow_fallbacks": False,
                    }
                else:
                    gateway = gateway_factory("openrouter")
                result = inspect_submission(self.company, gateway, "auditor", plan["task"], key,
                                            plan["model"], media_project=project)
                summary = {"submission": key, "outcome": result["outcome"]}
            elif action=="render":
                queue=RenderQueue(self.company)
                result=render_one(queue,job_id=key,project_id=project)
                summary={"job":key,"state":result["state"]} if result else {"state":"no_claim"}
            elif action=="learning":
                current=self.learning.status(actor,key)
                if current["project"]!=project or current["next_action"]!=plan["stage"]:
                    raise ValueError("Learning stage changed before execution")
                result=self.learning.tick(actor,key,allow_provider_calls=allow_provider_calls,
                                          gateway_factory=gateway_factory)
                summary={"cycle":key,"state":result["state"],"next_action":result["next_action"],
                         **({"blocked":result["blocked"]} if result.get("blocked") else {})}
            else:
                summary=ResearchScheduler(self.company).tick(actor,project,allow_network=allow_network)
            # No raw prompts, model responses or artifacts are copied to dispatcher logs.
            self._finish(ident,"completed",summary)
            return {"state":"completed","step":ident,"action":action,"identity":key,"result":summary}
        except Exception as exc:
            self._finish(ident,"failed",{"error":type(exc).__name__})
            return {"state":"failed","step":ident,"action":plan["action"],"error":type(exc).__name__}

    def run(self,actor,project,*,max_steps=1,allow_provider_calls=False,allow_render=False,
            allow_network=False,gateway_factory=None,media_auditor_model=None):
        if actor!="owner":
            raise PermissionError("Owner required")
        if type(max_steps) is not int or not 1<=max_steps<=20:
            raise ValueError("Select 1–20 steps")
        steps=[]
        for _ in range(max_steps):
            result=self.step(actor,project,allow_provider_calls=allow_provider_calls,
                             allow_render=allow_render,allow_network=allow_network,gateway_factory=gateway_factory,
                             media_auditor_model=media_auditor_model)
            steps.append(result)
            if result["state"]!="completed":
                break
            inner=result["result"]
            if inner.get("blocked") or inner.get("state") in (
                    "idle","disabled","deferred","failed","discarded","fenced","no_claim"):
                break
        return {"project":project,"steps":steps,"limit":max_steps}

    def recover(self,actor,step,*,process_stopped):
        if actor!="owner" or process_stopped is not True:
            raise PermissionError("Owner must confirm old process stopped")
        with self.company._transaction():
            if not self.db.execute("""
                UPDATE dispatch_steps SET state='abandoned',result=? WHERE id=? AND state='running'
            """,(canonical({"process_stopped":True}),step)).rowcount:
                raise ValueError("No running dispatch step")
        # Downstream claims and billing remain independently fenced until recovered.

    def history(self,actor,project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            rows=[]
            for r in self.db.execute("SELECT * FROM dispatch_steps WHERE project_id=? ORDER BY rowid DESC LIMIT 100",(project,)):
                data=dict(r)
                data["plan"]=json.loads(r["plan"])
                data["plan_intact"]=digest(data["plan"])==r["plan_digest"]
                data["result"]=json.loads(r["result"]) if r["result"] else None
                rows.append(data)
            return {"project":project,"steps":rows}


def main():
    from .core import CompanyOS
    from .workspace import WorkspaceScope
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    for name in ("plan","run","history"):
        p=sub.add_parser(name)
        p.add_argument("--project",required=True)
        if name=="run":
            p.add_argument("--max-steps",type=int,default=1)
            p.add_argument("--allow-provider-calls",action="store_true")
            p.add_argument("--allow-render",action="store_true")
            p.add_argument("--allow-network",action="store_true")
            p.add_argument("--media-auditor-model")
    p=sub.add_parser("recover")
    p.add_argument("--step",required=True)
    p.add_argument("--process-stopped",action="store_true",required=True)
    p=sub.add_parser("workspace-run")
    for name in ("project","job","model","auditor-model","approve-sha256"):
        p.add_argument("--"+name,required=True)
    p.add_argument("--actor",choices=("engineer","designer"),default="engineer")
    p.add_argument("--resolved-model")
    p.add_argument("--max-steps",type=int,default=3)
    p.add_argument("--allow-provider-calls",action="store_true")
    p.add_argument("--allow-container",action="store_true")
    p.add_argument("--allow-browser",action="store_true")
    args=parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        controller=Orchestrator(company)
        if args.command=="run":
            result=controller.run("owner",args.project,max_steps=args.max_steps,
                                  allow_provider_calls=args.allow_provider_calls,
                                  allow_render=args.allow_render,allow_network=args.allow_network,
                                  media_auditor_model=args.media_auditor_model)
        elif args.command=="workspace-run":
            scope=WorkspaceScope(args.project,args.job,args.actor,args.model,args.resolved_model or args.model)
            result=controller.run_workspace("owner",scope,args.approve_sha256,args.auditor_model,
                                            max_steps=args.max_steps,allow_provider_calls=args.allow_provider_calls,
                                            allow_container=args.allow_container,allow_browser=args.allow_browser)
        elif args.command=="recover":
            controller.recover("owner",args.step,process_stopped=args.process_stopped)
            result={"abandoned":args.step}
        elif args.command=="plan":
            result=controller.plan("owner",args.project)
        else:
            result=controller.history("owner",args.project)
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
