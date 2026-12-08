"""Read-only project dashboard projection for the authenticated local portal."""
from contextlib import nullcontext
import json

from .competency import CompetencyEngine
from .knowledge_graph import graph
from .learning import LearningRuntime
from .orchestrator import Orchestrator
from .research_scheduler import _has_table
from .model_router import ModelRouter
from .command_control import controls
from .communication import Communication
from .social_intelligence import SocialIntelligence
from .video_understanding import VideoUnderstanding
from .semantic_video import SemanticVideo
from .audio_intelligence import AudioIntelligence
from .viral_patterns import ViralPatterns
from .creative_intelligence import CreativeIntelligence
from .performance import PerformanceIntelligence

LIMIT=100


def snapshot(company,actor,project):
    if actor not in ("owner","auditor"):
        raise PermissionError("Owner or auditor required")
    db=company.db
    with (nullcontext() if db.in_transaction else company._transaction()):
        p=db.execute("SELECT id,name FROM projects WHERE id=?",(project,)).fetchone()
        if not p:
            raise KeyError(project)
        tasks={r["state"]:r["n"] for r in db.execute("""
            SELECT t.state,count(*) AS n FROM tasks t JOIN project_tasks x ON x.task_id=t.id
            WHERE x.project_id=? GROUP BY t.state
        """,(project,))}
        queue=[]
        if _has_table(db,"work_jobs"):
            queue=[dict(r) for r in db.execute("""
                SELECT j.id,j.task_id,j.actor,j.status,t.goal FROM work_jobs j
                JOIN project_tasks p ON p.task_id=j.task_id JOIN tasks t ON t.id=j.task_id
                WHERE p.project_id=? ORDER BY j.seq DESC LIMIT ?
            """,(project,LIMIT))]
        budget=None
        if _has_table(db,"project_budgets"):
            b=db.execute("SELECT limit_micros,reserve_micros FROM project_budgets WHERE project_id=?",(project,)).fetchone()
            if b:
                totals=db.execute("""
                    SELECT coalesce(sum(CASE WHEN state='settled' THEN charged_micros ELSE 0 END),0) AS spent,
                           coalesce(sum(CASE WHEN state!='settled' THEN reserved_micros ELSE 0 END),0) AS held,
                           count(CASE WHEN state!='settled' THEN 1 END) AS unresolved
                    FROM inference_reservations WHERE project_id=?
                """,(project,)).fetchone()
                budget={**dict(b),**dict(totals),"available":b["limit_micros"]-totals["spent"]-totals["held"],
                        "scope":"tracked_project_reservations_only"}
        routes=[]
        router=ModelRouter(company)
        for r in db.execute("SELECT * FROM routing_models WHERE project_id=? ORDER BY specialist,workload,provider,model",(project,)):
            stats=router._stats(r)
            stats.pop("evidence")
            routes.append({**dict(r),**stats})
        research_policy=db.execute("SELECT enabled,interval_seconds,daily_ticks FROM research_policies WHERE project_id=?",(project,)).fetchone()
        inbox=[dict(r) for r in db.execute("""
            SELECT id,kind,state,source_key FROM research_inbox WHERE project_id=? ORDER BY rowid DESC LIMIT ?
        """,(project,LIMIT))]
        learning=LearningRuntime(company).overview(actor,project)
        dispatch=Orchestrator(company)
        history=dispatch.history(actor,project)["steps"]
        history=[{k:r[k] for k in ("id","action","state","created_at","plan_intact","result")} for r in history]
        try:
            knowledge=graph(company,actor,project)
        except ValueError:
            knowledge={"nodes":[],"edges":[],"error":"graph_invalid_or_limit_exceeded",
                       "node_count":None,"edge_count":None}
        return {"project":dict(p),"tasks":tasks,"queue":queue,"budget":budget,"routes":routes,
                "research":{"policy":dict(research_policy) if research_policy else None,"inbox":inbox},
                "learning":learning["cycles"],"competency":CompetencyEngine(company).profile(actor,project)["assessments"],
                "dispatch":{"plan":dispatch.plan(actor,project),"history":history},"knowledge":knowledge,
                "communication":Communication(company).overview(actor,project),
                "social":SocialIntelligence(company).overview(actor,project),
                "video":VideoUnderstanding(company).overview(actor,project),
                "semantic_video":SemanticVideo(company).overview(actor,project),
                "audio_intelligence":AudioIntelligence(company).overview(actor,project),
                "viral_patterns":ViralPatterns(company).overview(actor,project),
                "creative_intelligence":CreativeIntelligence(company).overview(actor,project),
                "performance":PerformanceIntelligence(company).overview(actor,project),
                "controls":controls(company,project,learning["cycles"]) if actor=="owner" else None,
                "list_limit":LIMIT,"origin":"local_database_snapshot"}
