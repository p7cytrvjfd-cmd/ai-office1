"""Versioned practices and supervised paired evaluation. No autonomous promotion."""
import argparse
from contextlib import closing, nullcontext
import hashlib
import json
import re
from uuid import uuid4

from .memory import words

ROLES = ("engineer","designer")
MAX_CONTEXT = 3000


def canonical(value):
    return json.dumps(value,sort_keys=True,ensure_ascii=False,allow_nan=False)


def digest(value):
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def text_ok(value, limit):
    return isinstance(value,str) and 0 < len(value.strip().encode()) <= limit


def amount(value):
    return type(value) is int and 0 <= value <= 100_000_000


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS skills(
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
            specialist TEXT NOT NULL, name TEXT NOT NULL, tags TEXT NOT NULL,
            active_version TEXT, generation INTEGER NOT NULL DEFAULT 0,
            UNIQUE(project_id,specialist,name));
        CREATE TABLE IF NOT EXISTS skill_versions(
            id TEXT PRIMARY KEY, skill_id TEXT NOT NULL REFERENCES skills(id),
            parent TEXT REFERENCES skill_versions(id), practice TEXT NOT NULL,
            digest TEXT NOT NULL, source_event INTEGER REFERENCES memory_observations(event_seq));
        CREATE TABLE IF NOT EXISTS skill_trials(
            id TEXT PRIMARY KEY, skill_id TEXT NOT NULL REFERENCES skills(id),
            baseline TEXT NOT NULL REFERENCES skill_versions(id),
            challenger TEXT NOT NULL UNIQUE REFERENCES skill_versions(id),
            generation INTEGER NOT NULL, plan TEXT NOT NULL, plan_digest TEXT NOT NULL,
            report_task TEXT REFERENCES tasks(id), report_submission TEXT REFERENCES submissions(id),
            report_digest TEXT, outcome TEXT);
        CREATE TABLE IF NOT EXISTS skill_holdouts(
            skill_id TEXT NOT NULL REFERENCES skills(id), case_digest TEXT NOT NULL,
            PRIMARY KEY(skill_id,case_digest));
        CREATE TABLE IF NOT EXISTS skill_events(
            seq INTEGER PRIMARY KEY AUTOINCREMENT, skill_id TEXT NOT NULL REFERENCES skills(id),
            actor TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS skill_contexts(
            job_id TEXT PRIMARY KEY, task_id TEXT NOT NULL REFERENCES tasks(id),
            snapshot TEXT NOT NULL, digest TEXT NOT NULL);
    """)


def _case_list(values):
    if not isinstance(values,list) or len(values)>100 or any(
        not isinstance(v,str) or not re.fullmatch(r"[a-f0-9]{64}",v) for v in values
    ) or len(set(values)) != len(values):
        raise ValueError("Use distinct SHA-256 digests of benchmark cases")
    return sorted(values)


def evaluate(plan, report):
    """Pure policy evaluation of independently recorded measurements, not a runner."""
    if not isinstance(report,dict) or set(report) != {"plan_sha256","cases"}:
        raise ValueError("Invalid report fields")
    if report["plan_sha256"] != digest(plan):
        raise ValueError("Report does not bind to the frozen plan")
    rows = report["cases"]
    if not isinstance(rows,list) or len(rows) != len(plan["holdout"]):
        raise ValueError("All paired holdout results required")
    seen, wins, regressions, critical, base_cost, new_cost = set(),0,0,0,0,0
    for row in rows:
        if not isinstance(row,dict) or set(row) != {"case","baseline","challenger"}:
            raise ValueError("Invalid paired result")
        case = row["case"]
        if not isinstance(case,str) or case not in plan["holdout"] or case in seen:
            raise ValueError("Unexpected or duplicate case")
        seen.add(case)
        for side in ("baseline","challenger"):
            item = row[side]
            if not isinstance(item,dict) or set(item) != {"passed","critical","cost_micros"}:
                raise ValueError("Invalid measurement")
            if type(item["passed"]) is not bool or type(item["critical"]) is not bool or not amount(item["cost_micros"]):
                raise ValueError("Measurements must be explicit and bounded")
            if item["critical"] and item["passed"]:
                raise ValueError("Critical failure cannot pass")
        a,b = row["baseline"],row["challenger"]
        wins += int(b["passed"] and not a["passed"])
        regressions += int(a["passed"] and not b["passed"])
        critical += int(b["critical"])
        base_cost += a["cost_micros"]
        new_cost += b["cost_micros"]
    return {"wins":wins,"regressions":regressions,"critical":critical,
            "baseline_cost_micros":base_cost,"challenger_cost_micros":new_cost,
            "eligible":wins>=plan["min_wins"] and regressions==0 and critical==0
                       and base_cost+new_cost<=plan["max_total_micros"]}


class SkillRegistry:
    """Trusted internal operator interface, not authentication."""

    def __init__(self,company):
        self.company,self.db = company,company.db

    def _event(self,skill,actor,kind,payload):
        self.db.execute("INSERT INTO skill_events(skill_id,actor,kind,payload) VALUES(?,?,?,?)",
                        (skill,actor,kind,canonical(payload)))

    def _skill(self,skill):
        row = self.db.execute("SELECT * FROM skills WHERE id=?",(skill,)).fetchone()
        if not row:
            raise KeyError(skill)
        return row

    def _version(self,version,skill):
        row = self.db.execute("SELECT * FROM skill_versions WHERE id=? AND skill_id=?",(version,skill)).fetchone()
        if not row or digest(row["practice"]) != row["digest"]:
            raise ValueError("Missing or modified skill version")
        if row["source_event"] is not None:
            self._source(row["source_event"],self._skill(skill))
        return row

    def _source(self,event,skill):
        row = self.db.execute("SELECT * FROM memory_observations WHERE event_seq=?",(event,)).fetchone()
        if not row or row["project_id"] != skill["project_id"] or row["specialist"] != skill["specialist"]:
            raise ValueError("Source observation outside skill scope")
        if self.company._verified_artifact(row["task_id"],row["submission"])["digest"] != row["digest"]:
            raise ValueError("Source observation changed")
        return row

    def register(self,actor,project,specialist,name,tags,practice):
        if actor != "owner":
            raise PermissionError("Owner required to establish baseline")
        if specialist not in ROLES or not text_ok(name,120) or not text_ok(practice,1800):
            raise ValueError("Invalid practice")
        if not isinstance(tags,list) or not 1<=len(tags)<=12 or any(not text_ok(t,80) for t in tags):
            raise ValueError("Bounded tags required")
        with self.company._transaction():
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            skill,version = uuid4().hex,uuid4().hex
            self.db.execute("INSERT INTO skills(id,project_id,specialist,name,tags) VALUES(?,?,?,?,?)",
                            (skill,project,specialist,name.strip(),canonical(tags)))
            self.db.execute("INSERT INTO skill_versions VALUES(?,?,NULL,?,?,NULL)",
                            (version,skill,practice.strip(),digest(practice.strip())))
            self.db.execute("UPDATE skills SET active_version=? WHERE id=?",(version,skill))
            self._event(skill,actor,"skill.baseline",{"version":version})
            return skill

    def propose(self,actor,skill,source_event,practice):
        with self.company._transaction():
            return self._propose(actor,skill,source_event,practice)

    def _propose(self,actor,skill,source_event,practice):
        if not text_ok(practice,1800):
            raise ValueError("Bounded practice required")
        s = self._skill(skill)
        if actor not in ("owner",s["specialist"]):
            raise PermissionError("Owner or scoped specialist required")
        self._source(source_event,s)
        base = self._version(s["active_version"],skill)
        if digest(practice.strip()) == base["digest"]:
            raise ValueError("Challenger must differ from baseline")
        version = uuid4().hex
        self.db.execute("INSERT INTO skill_versions VALUES(?,?,?,?,?,?)",
                        (version,skill,base["id"],practice.strip(),digest(practice.strip()),source_event))
        self._event(skill,actor,"skill.proposed",{"version":version,"baseline":base["id"],"source_event":source_event})
        return version

    def plan(self,actor,skill,challenger,*,training,holdout,min_wins,max_total_micros,protocol):
        if actor != "owner":
            raise PermissionError("Owner required to freeze trial")
        training,holdout = _case_list(training),_case_list(holdout)
        if len(holdout)<3 or set(training)&set(holdout):
            raise ValueError("At least three distinct holdouts, disjoint from training")
        if type(min_wins) is not int or not 1<=min_wins<=len(holdout) or not amount(max_total_micros):
            raise ValueError("Explicit improvement and cost thresholds required")
        if not text_ok(protocol,1500):
            raise ValueError("Describe model, runner, conditions and scoring protocol")
        with self.company._transaction():
            s = self._skill(skill)
            base = self._version(s["active_version"],skill)
            candidate = self._version(challenger,skill)
            if candidate["parent"] != base["id"]:
                raise ValueError("Candidate was not proposed against current baseline")
            if self.db.execute("SELECT 1 FROM skill_trials WHERE challenger=?",(challenger,)).fetchone():
                raise ValueError("Challenger already has a frozen trial")
            for case in holdout:
                if self.db.execute("SELECT 1 FROM skill_holdouts WHERE skill_id=? AND case_digest=?",(skill,case)).fetchone():
                    raise ValueError("Previously exposed holdout must not be reused")
            plan = {"skill":skill,"baseline":base["id"],"baseline_sha256":base["digest"],
                    "challenger":challenger,"challenger_sha256":candidate["digest"],
                    "generation":s["generation"],"training":training,"holdout":holdout,
                    "min_wins":min_wins,"max_total_micros":max_total_micros,"protocol":protocol.strip()}
            trial = uuid4().hex
            self.db.execute("""
                INSERT INTO skill_trials(id,skill_id,baseline,challenger,generation,plan,plan_digest)
                VALUES(?,?,?,?,?,?,?)
            """,(trial,skill,base["id"],challenger,s["generation"],canonical(plan),digest(plan)))
            self.db.executemany("INSERT INTO skill_holdouts VALUES(?,?)",[(skill,c) for c in holdout])
            self._event(skill,actor,"skill.trial_frozen",{"trial":trial,"plan_sha256":digest(plan)})
            return trial,plan

    def _trial(self,trial):
        row = self.db.execute("SELECT * FROM skill_trials WHERE id=?",(trial,)).fetchone()
        if not row:
            raise KeyError(trial)
        plan = json.loads(row["plan"])
        if digest(plan) != row["plan_digest"]:
            raise ValueError("Frozen plan changed")
        for field in ("baseline","challenger"):
            version = self._version(row[field],row["skill_id"])
            if plan[field]!=row[field] or version["digest"]!=plan[field+"_sha256"]:
                raise ValueError("Trial version changed")
        return row,plan

    def _report(self,task,submission,skill):
        t = self.company.task(task)
        project = self.company.task_project(task)
        if not project or project["id"] != skill["project_id"] or t["state"]!="completed" or t["evidence"]!=submission:
            raise ValueError("Report must be an approved artifact of the same project")
        artifact = self.company._verified_artifact(task,submission)
        if len(artifact["content"])>100000:
            raise ValueError("Report too large")
        approval = self.db.execute("""
            SELECT payload FROM events WHERE task_id=? AND actor='owner' AND kind='task.approved'
            ORDER BY seq DESC LIMIT 1
        """,(task,)).fetchone()
        data = json.loads(approval["payload"]) if approval else {}
        if data.get("submission")!=submission or data.get("sha256")!=artifact["digest"]:
            raise ValueError("Report does not match recorded acceptance")
        return json.loads(artifact["content"]),artifact["digest"]

    def record_report(self,actor,trial,task,submission):
        if actor != "owner":
            raise PermissionError("Owner required")
        with self.company._transaction():
            row,plan = self._trial(trial)
            if row["report_submission"] is not None:
                raise ValueError("Trial report is immutable")
            skill = self._skill(row["skill_id"])
            report,sha = self._report(task,submission,skill)
            if plan["protocol"] == "ordo.scene-contract.v1":
                from .experiment import verify
                verify(self.company,trial,task,submission,report)
            result = evaluate(plan,report)
            self.db.execute("""
                UPDATE skill_trials SET report_task=?,report_submission=?,report_digest=?,outcome=? WHERE id=?
            """,(task,submission,sha,canonical(result),trial))
            self._event(skill["id"],actor,"skill.trial_recorded",{"trial":trial,"report_sha256":sha,**result})
            return result

    def promote(self,actor,trial):
        if actor != "owner":
            raise PermissionError("Owner required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            row,plan = self._trial(trial)
            skill = self._skill(row["skill_id"])
            if skill["active_version"]!=row["baseline"] or skill["generation"]!=row["generation"]:
                raise ValueError("Stale trial; active version or generation changed")
            if not row["report_submission"]:
                raise ValueError("Accepted trial report required")
            report,sha = self._report(row["report_task"],row["report_submission"],skill)
            if plan["protocol"] == "ordo.scene-contract.v1":
                from .experiment import verify
                verify(self.company,trial,row["report_task"],row["report_submission"],report)
            result = evaluate(plan,report)
            if sha!=row["report_digest"] or result!=json.loads(row["outcome"]) or not result["eligible"]:
                raise ValueError("No eligible intact improvement report")
            self.db.execute("UPDATE skills SET active_version=?,generation=generation+1 WHERE id=?",
                            (row["challenger"],skill["id"]))
            self._event(skill["id"],actor,"skill.promoted",{"trial":trial,"version":row["challenger"],"previous":row["baseline"]})

    def rollback(self,actor,skill,reason):
        if actor!="owner":
            raise PermissionError("Owner required")
        if not text_ok(reason,1000):
            raise ValueError("Reason required")
        with self.company._transaction():
            s = self._skill(skill)
            # Permit rollback even if the active version's source was damaged.
            current = self.db.execute("SELECT * FROM skill_versions WHERE id=? AND skill_id=?",
                                      (s["active_version"],skill)).fetchone()
            if not current or not current["parent"]:
                raise ValueError("No earlier version")
            previous = self._version(current["parent"],skill)
            self.db.execute("UPDATE skills SET active_version=?,generation=generation+1 WHERE id=?",
                            (previous["id"],skill))
            self._event(skill,actor,"skill.rolled_back",{"from":current["id"],"to":previous["id"],"reason":reason})

    def freeze_context(self,actor,job_id,task_id,*,max_bytes=MAX_CONTEXT):
        with self.company._transaction():
            task = self.company.task(task_id)
            job = self.db.execute("SELECT task_id,actor,status FROM work_jobs WHERE id=?",(job_id,)).fetchone()
            if not job or job["task_id"]!=task_id or job["actor"]!=actor or task["assignee"]!=actor or job["status"]!="running":
                raise PermissionError("Active assignee claim required")
            project = self.company.task_project(task_id)
            selected = []
            if project:
                query = words(task["goal"])
                choices = []
                for skill in self.db.execute("SELECT * FROM skills WHERE project_id=? AND specialist=?",
                                             (project["id"],actor)):
                    score = len(query & words(skill["name"]+" "+skill["tags"]))
                    if not score:
                        continue
                    try:
                        version = self._version(skill["active_version"],skill["id"])
                    except ValueError:
                        continue
                    choices.append((score,{"skill":skill["id"],"name":skill["name"],"version":version["id"],
                                           "practice":version["practice"],"sha256":version["digest"]}))
                for _,entry in sorted(choices,key=lambda p:(-p[0],p[1]["skill"])):
                    if len(canonical(selected+[entry]).encode()) <= min(MAX_CONTEXT,max_bytes):
                        selected.append(entry)
                    if len(selected)==3:
                        break
            self.db.execute("INSERT INTO skill_contexts VALUES(?,?,?,?)",
                            (job_id,task_id,canonical(selected),digest(selected)))
            if selected:
                self.company._event(task_id,actor,"skills.context_frozen",
                                    {"job":job_id,"sha256":digest(selected),"versions":[e["version"] for e in selected]})
            return selected

    def status(self,actor,skill):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with self.company._transaction():
            return {"skill":dict(self._skill(skill)),
                    "versions":[dict(r) for r in self.db.execute("SELECT * FROM skill_versions WHERE skill_id=?",(skill,))],
                    "trials":[dict(r) for r in self.db.execute("SELECT * FROM skill_trials WHERE skill_id=?",(skill,))],
                    "events":[dict(r) for r in self.db.execute("SELECT * FROM skill_events WHERE skill_id=? ORDER BY seq",(skill,))]}


def main():
    from .core import CompanyOS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub = parser.add_subparsers(dest="command",required=True)
    for command in ("status","rollback"):
        p = sub.add_parser(command)
        p.add_argument("--skill",required=True)
        if command=="rollback":
            p.add_argument("--reason",required=True)
    for command in ("record-report","promote"):
        p = sub.add_parser(command)
        p.add_argument("--trial",required=True)
        if command=="record-report":
            p.add_argument("--task",required=True)
            p.add_argument("--submission",required=True)
    args = parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        registry = SkillRegistry(company)
        if args.command=="status":
            result = registry.status("owner",args.skill)
        elif args.command=="rollback":
            registry.rollback("owner",args.skill,args.reason)
            result = registry.status("owner",args.skill)
        elif args.command=="record-report":
            result = registry.record_report("owner",args.trial,args.task,args.submission)
        else:
            registry.promote("owner",args.trial)
            result = {"promoted":args.trial}
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
