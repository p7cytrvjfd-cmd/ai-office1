"""Durable supervised learning cycles over the existing evidence and budget gates."""
import argparse
from contextlib import closing, nullcontext
import json
from uuid import uuid4

from .hypothesis import HypothesisEngine
from .scene_benchmark import PROTOCOL, case_spec
from .skills import SkillRegistry, canonical, digest, amount, text_ok, _case_list


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS learning_cycles(
            id TEXT PRIMARY KEY,
            project_id TEXT NOT NULL REFERENCES projects(id),
            inbox_id TEXT NOT NULL UNIQUE REFERENCES research_inbox(id),
            skill_id TEXT NOT NULL REFERENCES skills(id),
            baseline TEXT NOT NULL REFERENCES skill_versions(id),
            generation INTEGER NOT NULL,
            config TEXT NOT NULL, config_digest TEXT NOT NULL,
            paused INTEGER NOT NULL DEFAULT 0 CHECK(paused IN (0,1)),
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS learning_events(
            seq INTEGER PRIMARY KEY AUTOINCREMENT, cycle_id TEXT NOT NULL REFERENCES learning_cycles(id),
            kind TEXT NOT NULL, payload TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    """)


class LearningRuntime:
    """Local operator control plane. Never treats a model proposal as authority."""
    def __init__(self,company):
        self.company,self.db=company,company.db
        self.registry=SkillRegistry(company)
        self.hypotheses=HypothesisEngine(company)

    def _event(self,cycle,kind,payload):
        self.db.execute("INSERT INTO learning_events(cycle_id,kind,payload) VALUES(?,?,?)",
                        (cycle,kind,canonical(payload)))

    def enroll(self,actor,inbox,skill_id,cases,*,training,provider,hypothesis_model,experiment_model,
               min_wins,max_total_micros):
        if actor!="owner":
            raise PermissionError("Owner required")
        if provider not in ("openai","openrouter") or not all(text_ok(v,200) for v in (hypothesis_model,experiment_model)):
            raise ValueError("Explicit supported provider and model routes required")
        if not isinstance(cases,list) or not 3<=len(cases)<=6:
            raise ValueError("Supply 3–6 private scene holdouts")
        cases=sorted([case_spec(c) for c in cases],key=digest)
        holdout=_case_list([digest(c) for c in cases])
        training=_case_list(training)
        if set(training)&set(holdout):
            raise ValueError("Training and holdout overlap")
        if type(min_wins) is not int or not 1<=min_wins<=len(cases) or not amount(max_total_micros) or max_total_micros==0:
            raise ValueError("Explicit positive experiment budget and minimum wins required")
        config={"cases":cases,"holdout":holdout,"training":training,"provider":provider,
                "hypothesis_model":hypothesis_model,"experiment_model":experiment_model,
                "min_wins":min_wins,"max_total_micros":max_total_micros,"protocol":PROTOCOL}
        with self.company._transaction():
            lead,skill,source,base,_=self.hypotheses._context(inbox,skill_id)
            if skill["specialist"]!="engineer":
                raise ValueError("Initial runtime supports engineering scene skills only")
            if self.db.execute("SELECT 1 FROM hypothesis_runs WHERE inbox_id=?",(inbox,)).fetchone():
                raise ValueError("Lead already has an inference attempt")
            self._fresh_cases(skill_id,holdout)
            ident=uuid4().hex
            self.db.execute("""
                INSERT INTO learning_cycles(id,project_id,inbox_id,skill_id,baseline,generation,config,config_digest)
                VALUES(?,?,?,?,?,?,?,?)
            """,(ident,lead["project_id"],inbox,skill_id,base["id"],skill["generation"],canonical(config),digest(config)))
            self._event(ident,"learning.enrolled",{"config_sha256":digest(config),"observation":source["event_seq"]})
            return ident

    def _fresh_cases(self,skill,holdout):
        for key in holdout:
            if self.db.execute("SELECT 1 FROM skill_holdouts WHERE skill_id=? AND case_digest=?",(skill,key)).fetchone():
                raise ValueError("Holdout already exposed")

    def _load(self,cycle):
        row=self.db.execute("SELECT * FROM learning_cycles WHERE id=?",(cycle,)).fetchone()
        if not row:
            raise KeyError(cycle)
        config=json.loads(row["config"])
        if digest(config)!=row["config_digest"]:
            raise ValueError("Cycle configuration changed")
        return row,config

    def _status(self,cycle):
        row,cfg=self._load(cycle)
        db=self.db
        skill=self.registry._skill(row["skill_id"])
        result={"cycle":cycle,"project":row["project_id"],"inbox":row["inbox_id"],
                "skill":row["skill_id"],"baseline":row["baseline"],"paused":bool(row["paused"]),
                "config_sha256":row["config_digest"],"hypothesis":None,"candidate":None,
                "trial":None,"acquisition":None,"report_task":None}
        def stage(state,action=None,**extra):
            return {**result,"state":state,"next_action":action,**extra}
        if skill["project_id"]!=row["project_id"]:
            return stage("invalid_scope")
        h=db.execute("SELECT * FROM hypothesis_runs WHERE inbox_id=?",(row["inbox_id"],)).fetchone()
        trial=None
        if h:
            result["hypothesis"]=h["id"]
            result["candidate"]=h["candidate"]
            if (h["project_id"],h["skill_id"],h["baseline"],h["generation"],h["provider"],h["model"])!=(
                row["project_id"],row["skill_id"],row["baseline"],row["generation"],cfg["provider"],cfg["hypothesis_model"]):
                return stage("foreign_attempt")
            if h["candidate"]:
                trial=db.execute("SELECT * FROM skill_trials WHERE challenger=?",(h["candidate"],)).fetchone()
                if trial:
                    result["trial"]=trial["id"]
                    _,plan=self.registry._trial(trial["id"])
                    expected={"skill":row["skill_id"],"baseline":row["baseline"],"challenger":h["candidate"],
                              "generation":row["generation"],**{k:cfg[k] for k in
                              ("training","holdout","min_wins","max_total_micros","protocol")}}
                    if any(plan[k]!=v for k,v in expected.items()):
                        return stage("foreign_trial")
                    # A previous promotion is not silently repeated after rollback.
                    promoted=db.execute("""
                        SELECT 1 FROM skill_events WHERE skill_id=? AND kind='skill.promoted'
                         AND json_valid(payload) AND json_extract(payload,'$.trial')=?
                    """,(row["skill_id"],trial["id"])).fetchone()
                    if promoted:
                        return stage("promoted" if skill["active_version"]==h["candidate"] else "superseded")
        if skill["active_version"]!=row["baseline"] or skill["generation"]!=row["generation"]:
            return stage("stale_baseline")
        self.registry._version(row["baseline"],row["skill_id"])
        if not h:
            lead=db.execute("SELECT state FROM research_inbox WHERE id=?",(row["inbox_id"],)).fetchone()
            if not lead or lead["state"]!="pending":
                return stage("lead_closed")
            return stage("ready_hypothesis","generate")
        if h["state"]=="running":
            return stage("hypothesis_running")
        if h["state"] in ("failed","abandoned","rejected"):
            return stage("hypothesis_"+h["state"])
        if h["state"]=="proposed":
            bill=None
            if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='inference_reservations'").fetchone():
                bill=db.execute("SELECT state FROM inference_reservations WHERE attempt_id=?",(h["id"],)).fetchone()
            if not bill or bill["state"]!="settled":
                return stage("billing_review_required")
            return stage("awaiting_hypothesis_decision","convert")
        if h["state"]!="converted" or not h["candidate"]:
            return stage("invalid_hypothesis")
        if not trial:
            return stage("ready_trial","freeze_trial")
        acq=db.execute("SELECT * FROM acquisition_runs WHERE trial_id=?",(trial["id"],)).fetchone()
        if not acq:
            if trial["report_submission"] or db.execute("SELECT 1 FROM scene_experiments WHERE trial_id=?",(trial["id"],)).fetchone():
                return stage("external_report_not_runtime")
            return stage("ready_experiment","experiment")
        result["acquisition"]=acq["id"]
        if (acq["provider"],acq["model"],acq["project_id"])!=(cfg["provider"],cfg["experiment_model"],row["project_id"]):
            return stage("foreign_acquisition")
        if acq["state"]!="completed":
            return stage("experiment_"+acq["state"])
        report=db.execute("SELECT * FROM scene_experiments WHERE trial_id=?",(trial["id"],)).fetchone()
        if not report:
            return stage("missing_report")
        result["report_task"]=report["task_id"]
        task=self.company.task(report["task_id"])
        if task["evidence"]!=report["submission"] or task["state"]=="revision":
            return stage("report_rejected_or_replaced")
        if task["state"]!="completed":
            return stage("awaiting_report_review",report_state=task["state"])
        if not trial["report_submission"]:
            return stage("ready_report_registration","record_report")
        if (trial["report_task"],trial["report_submission"])!=(report["task_id"],report["submission"]):
            return stage("foreign_report")
        outcome=json.loads(trial["outcome"])
        if outcome.get("eligible") is not True:
            return stage("no_improvement",outcome=outcome)
        return stage("awaiting_promotion","promote",outcome=outcome)

    def status(self,actor,cycle):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            return self._status(cycle)

    def overview(self,actor,project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            cycles=[]
            for row in self.db.execute("SELECT id FROM learning_cycles WHERE project_id=? ORDER BY rowid DESC LIMIT 100",(project,)):
                try:
                    cycles.append(self._status(row["id"]))
                except (ValueError,KeyError,TypeError):
                    cycles.append({"cycle":row["id"],"state":"invalid_evidence","next_action":None})
            return {"project":project,"cycles":cycles,"limit":100}

    def pause(self,actor,cycle,paused):
        if actor!="owner":
            raise PermissionError("Owner required")
        if type(paused) is not bool:
            raise ValueError("Explicit pause state required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            self._load(cycle)
            self.db.execute("UPDATE learning_cycles SET paused=? WHERE id=?",(int(paused),cycle))
            self._event(cycle,"learning.paused",{"paused":paused})

    def _admit(self,actor,cycle):
        if actor!="owner":
            raise PermissionError("Owner required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            row,cfg=self._load(cycle)
            state=self._status(cycle)
            policy=self.db.execute("SELECT enabled FROM research_policies WHERE project_id=?",(row["project_id"],)).fetchone()
            if row["paused"] or not policy or not policy["enabled"]:
                return row,cfg,{**state,"blocked":"paused_or_research_disabled"}
            return row,cfg,state

    def tick(self,actor,cycle,*,allow_provider_calls=False,gateway_factory=None):
        """Advance at most one stage. Explicit approval gates never advance here."""
        from .gateway import configured_gateway
        from .experiment_runner import run
        from .research_scheduler import busy
        row,cfg,state=self._admit(actor,cycle)
        if state.get("blocked"):
            return state
        action=state["next_action"]
        if action in ("convert","promote",None):
            return state
        if action in ("generate","experiment"):
            if allow_provider_calls is not True:
                return {**state,"blocked":"provider_permission_required"}
            if busy(self.db):
                return {**state,"blocked":"production_or_research_busy"}
            factory=gateway_factory or configured_gateway
            gateway=factory(cfg["provider"])
            if gateway.provider_name!=cfg["provider"] or gateway.retries!=0:
                raise ValueError("Gateway differs from cycle configuration")
            # Re-read after constructing gateway; downstream operations also enforce their own gates.
            _,_,current=self._admit(actor,cycle)
            if current!=state:
                return {**current,"blocked":"cycle_changed_replan"}
            if action=="generate":
                with self.company._transaction():
                    self._fresh_cases(row["skill_id"],cfg["holdout"])
                self.hypotheses.generate(actor,row["inbox_id"],row["skill_id"],gateway,cfg["hypothesis_model"],
                                         allow_provider_calls=True)
            else:
                run(self.company,actor,state["trial"],cfg["cases"],gateway,cfg["experiment_model"],
                    allow_provider_calls=True)
        elif action=="freeze_trial":
            self.registry.plan(actor,row["skill_id"],state["candidate"],training=cfg["training"],holdout=cfg["holdout"],
                               min_wins=cfg["min_wins"],max_total_micros=cfg["max_total_micros"],protocol=cfg["protocol"])
        elif action=="record_report":
            report=self.db.execute("SELECT * FROM scene_experiments WHERE trial_id=?",(state["trial"],)).fetchone()
            self.registry.record_report(actor,state["trial"],report["task_id"],report["submission"])
        return self.status(actor,cycle)

    def decide(self,actor,cycle,action):
        """Only explicit owner action may convert a proposal or promote a skill."""
        _,_,state=self._admit(actor,cycle)
        if state.get("blocked") or action not in ("convert","promote") or state["next_action"]!=action:
            raise ValueError("Requested decision is not currently available")
        if action=="convert":
            self.hypotheses.convert(actor,state["hypothesis"])
        else:
            self.registry.promote(actor,state["trial"])
        return self.status(actor,cycle)


def main():
    from .core import CompanyOS
    from .experiment import read_json
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("enroll")
    p.add_argument("--inbox",required=True)
    p.add_argument("--skill",required=True)
    p.add_argument("--cases",required=True)
    p.add_argument("--training",required=True,help="JSON list of training case digests, possibly empty")
    p.add_argument("--provider",choices=("openai","openrouter"),required=True)
    p.add_argument("--hypothesis-model",required=True)
    p.add_argument("--experiment-model",required=True)
    p.add_argument("--min-wins",type=int,required=True)
    p.add_argument("--max-total-micros",type=int,required=True)
    for name in ("status","tick","pause","resume","convert","promote"):
        p=sub.add_parser(name)
        p.add_argument("--cycle",required=True)
        if name=="tick":
            p.add_argument("--allow-provider-calls",action="store_true")
    sub.add_parser("overview").add_argument("--project",required=True)
    args=parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        runtime=LearningRuntime(company)
        if args.command=="enroll":
            result={"cycle":runtime.enroll("owner",args.inbox,args.skill,read_json(args.cases,32000),
                    training=read_json(args.training,16000),provider=args.provider,hypothesis_model=args.hypothesis_model,
                    experiment_model=args.experiment_model,min_wins=args.min_wins,max_total_micros=args.max_total_micros)}
        elif args.command=="overview":
            result=runtime.overview("owner",args.project)
        elif args.command=="tick":
            result=runtime.tick("owner",args.cycle,allow_provider_calls=args.allow_provider_calls)
        elif args.command in ("convert","promote"):
            result=runtime.decide("owner",args.cycle,args.command)
        else:
            if args.command in ("pause","resume"):
                runtime.pause("owner",args.cycle,args.command=="pause")
            result=runtime.status("owner",args.cycle)
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
