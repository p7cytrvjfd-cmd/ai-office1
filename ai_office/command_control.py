"""Owner-only, optimistic and atomic local controls. No external calls."""
import json

from .budget import BudgetLedger
from .hypothesis import parse_proposal
from .learning import LearningRuntime
from .research_scheduler import ResearchScheduler, _has_table
from .skills import digest


def _budget(company,project):
    db=company.db
    row=db.execute("SELECT limit_micros,reserve_micros FROM project_budgets WHERE project_id=?",(project,)).fetchone() if _has_table(db,"project_budgets") else None
    if not row:
        return None
    totals=db.execute("""
        SELECT coalesce(sum(CASE WHEN state='settled' THEN charged_micros ELSE 0 END),0) AS spent,
               coalesce(sum(CASE WHEN state!='settled' THEN reserved_micros ELSE 0 END),0) AS held
        FROM inference_reservations WHERE project_id=?
    """,(project,)).fetchone()
    return {**dict(row),**dict(totals)}


def _research(company,project):
    row=company.db.execute("SELECT enabled,interval_seconds,daily_ticks,public_query FROM research_policies WHERE project_id=?",(project,)).fetchone()
    return dict(row) if row else None


def _cycle(company,project,cycle):
    db=company.db
    row=db.execute("SELECT project_id FROM learning_cycles WHERE id=?",(cycle,)).fetchone()
    if not row or row["project_id"]!=project:
        raise KeyError(cycle)
    runtime=LearningRuntime(company)
    state=runtime.status("owner",cycle)
    result={"state":state,"decision":None}
    policy=_research(company,project)
    result["research_enabled"]=bool(policy and policy["enabled"])
    if state.get("paused") or not result["research_enabled"]:
        return result
    action=state.get("next_action")
    if action=="convert":
        h=db.execute("SELECT proposal,proposal_sha256,request,request_sha256 FROM hypothesis_runs WHERE id=?",(state["hypothesis"],)).fetchone()
        proposal=parse_proposal(h["proposal"])
        request=json.loads(h["request"])
        if digest(proposal)!=h["proposal_sha256"] or digest(request)!=h["request_sha256"]:
            raise ValueError("Proposal evidence changed")
        result["decision"]={"action":"convert","proposal":proposal,"proposal_sha256":h["proposal_sha256"],
                            "request_sha256":h["request_sha256"]}
    elif action=="promote":
        registry=runtime.registry
        trial,plan=registry._trial(state["trial"])
        skill=registry._skill(trial["skill_id"])
        report,sha=registry._report(trial["report_task"],trial["report_submission"],skill)
        from .experiment import verify
        from .skills import evaluate
        verify(company,trial["id"],trial["report_task"],trial["report_submission"],report)
        outcome=evaluate(plan,report)
        if sha!=trial["report_digest"] or outcome!=json.loads(trial["outcome"]) or not outcome["eligible"]:
            raise ValueError("Report evidence changed")
        result["decision"]={"action":"promote","baseline":registry._version(trial["baseline"],skill["id"])["practice"],
                            "candidate":registry._version(trial["challenger"],skill["id"])["practice"],
                            "report_sha256":sha,"plan_sha256":trial["plan_digest"],"outcome":outcome,"report":report}
    return result


def _resource(data):
    return {"value":data,"revision":digest(data)}


def controls(company,project,cycles):
    items={}
    for c in cycles:
        try:
            items[c["cycle"]]=_resource(_cycle(company,project,c["cycle"]))
        except (ValueError,KeyError,TypeError):
            items[c["cycle"]]={"value":None,"revision":None}
    return {"budget":_resource(_budget(company,project)),"research":_resource(_research(company,project)),
            "cycles":items}


def apply(company,actor,project,data):
    if actor!="owner":
        raise PermissionError("Owner required")
    if not isinstance(data,dict) or set(data)!={"action","revision","args"} or not isinstance(data["args"],dict):
        raise ValueError("Explicit action, revision and args required")
    action,args=data["action"],data["args"]
    if not isinstance(action,str):
        raise ValueError("Invalid action")
    schemas={"budget":{"limit_micros","reserve_micros"},
             "research_configure":{"interval_seconds","daily_ticks","public_query"},
             "research_enable":{"enabled"},"cycle_pause":{"cycle","paused"},
             "cycle_decide":{"cycle","decision"}}
    if action not in schemas or set(args)!=schemas[action]:
        raise ValueError("Unsupported action or arguments")
    if not isinstance(data["revision"],str) or len(data["revision"])!=64:
        raise ValueError("Snapshot revision required")
    # Ledger constructor may initialize tables, so construct before opening transaction.
    ledger=BudgetLedger(company) if action=="budget" else None
    with company._transaction():
        if not company.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
            raise KeyError(project)
        if action=="budget":
            current=_budget(company,project)
        elif action.startswith("research_"):
            current=_research(company,project)
        else:
            if not isinstance(args["cycle"],str):
                raise ValueError("Cycle ID required")
            current=_cycle(company,project,args["cycle"])
        if digest(current)!=data["revision"]:
            raise ValueError("State changed; refresh before deciding")
        if action=="budget":
            ledger.configure(actor,project,args["limit_micros"],args["reserve_micros"])
        elif action=="research_configure":
            ResearchScheduler(company).configure(actor,project,**args)
        elif action=="research_enable":
            ResearchScheduler(company).enable(actor,project,args["enabled"])
        elif action=="cycle_pause":
            LearningRuntime(company).pause(actor,args["cycle"],args["paused"])
        else:
            decision=current["decision"]
            if not decision or args["decision"]!=decision["action"]:
                raise ValueError("Explicit available decision required")
            LearningRuntime(company).decide(actor,args["cycle"],args["decision"])
        return {"applied":action,"project":project}
