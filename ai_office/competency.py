"""Evidence-based skill assessment and bounded development priorities.

Scores describe observed performance of a practice under one protocol, not
a model's general intelligence or an employee's inherent ability.
"""
import argparse
from contextlib import closing, nullcontext
import json

from .skills import SkillRegistry, canonical, digest, evaluate, text_ok

MAX_TARGETS = 20
MAX_TRIALS = 10


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS competency_targets(
            skill_id TEXT NOT NULL REFERENCES skills(id), protocol TEXT NOT NULL,
            target_bp INTEGER NOT NULL CHECK(target_bp BETWEEN 1 AND 10000),
            minimum_cases INTEGER NOT NULL CHECK(minimum_cases BETWEEN 3 AND 100),
            PRIMARY KEY(skill_id,protocol));
        CREATE TABLE IF NOT EXISTS competency_events(
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            skill_id TEXT NOT NULL REFERENCES skills(id), actor TEXT NOT NULL,
            payload TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    """)


class CompetencyEngine:
    def __init__(self,company):
        self.company,self.db=company,company.db
        self.registry=SkillRegistry(company)

    def target(self,actor,skill_id,protocol,*,target_bp,minimum_cases):
        if actor!="owner":
            raise PermissionError("Owner required")
        if not text_ok(protocol,1500) or type(target_bp) is not int or not 1<=target_bp<=10000:
            raise ValueError("Specify protocol and target pass rate in basis points")
        if type(minimum_cases) is not int or not 3<=minimum_cases<=100:
            raise ValueError("Minimum sample must be 3–100 cases")
        protocol=protocol.strip()
        with self.company._transaction():
            skill=self.registry._skill(skill_id)
            count=self.db.execute("""
                SELECT count(*) FROM competency_targets c JOIN skills s ON s.id=c.skill_id
                WHERE s.project_id=? AND NOT(c.skill_id=? AND c.protocol=?)
            """,(skill["project_id"],skill_id,protocol)).fetchone()[0]
            if count>=MAX_TARGETS:
                raise ValueError("Project competency target limit reached")
            self.db.execute("""
                INSERT INTO competency_targets VALUES(?,?,?,?)
                ON CONFLICT(skill_id,protocol) DO UPDATE SET
                target_bp=excluded.target_bp,minimum_cases=excluded.minimum_cases
            """,(skill_id,protocol,target_bp,minimum_cases))
            self.db.execute("INSERT INTO competency_events(skill_id,actor,payload) VALUES(?,?,?)",
                            (skill_id,actor,canonical({"protocol":protocol,"target_bp":target_bp,
                                                      "minimum_cases":minimum_cases})))

    def _assessment(self,target):
        skill=self.registry._skill(target["skill_id"])
        version=skill["active_version"]
        common={"skill":skill["id"],"name":skill["name"],"specialist":skill["specialist"],
                "version":version,"protocol":target["protocol"],"target_bp":target["target_bp"],
                "minimum_cases":target["minimum_cases"],"origin":"reviewed_trial_reports",
                "model_attribution":"not_verified"}
        try:
            self.registry._version(version,skill["id"])
        except ValueError:
            return {**common,"state":"invalid_version","cases":0,"pass_rate_bp":None,
                    "critical":0,"trials":[],"excluded":0,"gap_bp":None}
        seen=set()
        passed=critical=excluded=0
        used=[]
        # Bounded recent reports for the current active practice only. Separate protocols.
        rows=self.db.execute("""
            SELECT id FROM skill_trials WHERE skill_id=? AND report_submission IS NOT NULL
              AND (baseline=? OR challenger=?)
              AND json_valid(plan) AND json_extract(plan,'$.protocol')=?
            ORDER BY rowid DESC LIMIT ?
        """,(skill["id"],version,version,target["protocol"],MAX_TRIALS)).fetchall()
        for entry in rows:
            try:
                trial,plan=self.registry._trial(entry["id"])
                if plan["protocol"]!=target["protocol"]:
                    raise ValueError("Protocol mismatch")
                report,sha=self.registry._report(trial["report_task"],trial["report_submission"],skill)
                if sha!=trial["report_digest"] or evaluate(plan,report)!=json.loads(trial["outcome"]):
                    raise ValueError("Trial report changed")
                if plan["protocol"]=="ordo.scene-contract.v1":
                    from .experiment import verify
                    verify(self.company,trial["id"],trial["report_task"],trial["report_submission"],report)
            except (ValueError,KeyError,TypeError,RecursionError):
                excluded+=1
                continue
            side="baseline" if trial["baseline"]==version else "challenger"
            added=0
            for row in report["cases"]:
                key=row["case"]
                if key in seen:
                    continue
                seen.add(key)
                added+=1
                passed+=int(row[side]["passed"])
                critical+=int(row[side]["critical"])
            if added:
                used.append({"trial":trial["id"],"side":side,"report_sha256":sha,"cases":added})
        n=len(seen)
        rate=(passed*10000)//n if n else None
        gap=max(0,target["target_bp"]-rate) if rate is not None else None
        if critical:
            state="critical_gap"
        elif n<target["minimum_cases"]:
            state="insufficient_evidence"
        elif gap:
            state="development_gap"
        else:
            state="target_met"
        return {**common,"state":state,"cases":n,"passed":passed,"critical":critical,
                "pass_rate_bp":rate,"gap_bp":gap,"trials":used,"excluded":excluded}

    def profile(self,actor,project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            targets=self.db.execute("""
                SELECT c.* FROM competency_targets c JOIN skills s ON s.id=c.skill_id
                WHERE s.project_id=? ORDER BY c.skill_id,c.protocol
            """,(project,)).fetchall()
            assessments=[self._assessment(t) for t in targets]
            return {"project":project,"assessments":assessments,
                    "scope":"active_practice_per_protocol","not_an_iq_score":True}

    def next_gap(self,project):
        """Internal scheduler read, one actionable gap; no self-granted authority."""
        if not self.db.in_transaction:
            raise RuntimeError("Use the scheduler admission transaction")
        gaps=[a for a in self.profile("owner",project)["assessments"]
              if a["state"] in ("critical_gap","development_gap")]
        gaps.sort(key=lambda a:(-int(a["state"]=="critical_gap"),-(a["gap_bp"] or 0),
                               a["skill"],a["protocol"]))
        for a in gaps:
            key=digest({"skill":a["skill"],"version":a["version"],"protocol":a["protocol"],
                        "target_bp":a["target_bp"],"minimum_cases":a["minimum_cases"],
                        "trials":a["trials"]})
            if not self.db.execute("""
                SELECT 1 FROM research_inbox WHERE project_id=? AND kind='competency_gap' AND source_key=?
            """,(project,key)).fetchone():
                return ("competency_gap",key,a)
        return None


def main():
    from .core import CompanyOS
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("target")
    p.add_argument("--skill",required=True)
    p.add_argument("--protocol",required=True)
    p.add_argument("--target-bp",required=True,type=int)
    p.add_argument("--minimum-cases",required=True,type=int)
    p=sub.add_parser("profile")
    p.add_argument("--project",required=True)
    args=parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        engine=CompetencyEngine(company)
        if args.command=="target":
            engine.target("owner",args.skill,args.protocol,target_bp=args.target_bp,
                          minimum_cases=args.minimum_cases)
            result={"configured":args.skill}
        else:
            result=engine.profile("owner",args.project)
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
