"""Compile a reviewed research hypothesis into original paired preproduction."""
import argparse
from contextlib import closing,nullcontext
import json
import re
import time
from uuid import uuid4

from .skills import canonical,digest,text_ok
from .viral_patterns import ViralPatterns,FEATURES,PROTOCOL_ID

VERSION="ordo.creative.paired-brief.v1"
MAX_CAMPAIGNS=30
BRAND_FIELDS={"product":400,"audience":400,"message":400,"style":400,
              "constraints":600,"premise":600,"cta":200}
VARIANTS={
    "short_duration":("Duration 16–30 seconds.","Duration 8–15 seconds."),
    "opening_transitions":("0–1 visual transition candidates in first 3 seconds.",
                           "At least 2 visual transition candidates in first 3 seconds."),
    "quiet_audio":("Less than 20% of decoded audio in measured quiet intervals.",
                   "At least 20% of decoded audio in measured quiet intervals."),
    "energy_rises":("Fewer than 12 measured energy-rise candidates per minute.",
                    "At least 12 measured energy-rise candidates per minute."),
}
MEASUREMENT={"metric":"views_delta","start_age_seconds":3600,"end_age_seconds":90000,
             "design":"same authorized account and metric definition; comparable posting conditions; randomize order when feasible",
             "interpretation":"one pair is a feasibility pilot, not causal evidence; record deviations and exposure differences"}


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS creative_campaigns(
            id TEXT PRIMARY KEY,project_id TEXT NOT NULL REFERENCES projects(id),
            source_id TEXT NOT NULL REFERENCES social_sources(id),
            plan TEXT NOT NULL,plan_sha256 TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('draft','launched')),
            created_at INTEGER NOT NULL,launched_at INTEGER,
            UNIQUE(project_id,plan_sha256));
        CREATE TABLE IF NOT EXISTS creative_stages(
            campaign_id TEXT NOT NULL REFERENCES creative_campaigns(id) ON DELETE CASCADE,
            stage TEXT NOT NULL,task_id TEXT NOT NULL UNIQUE REFERENCES tasks(id),
            PRIMARY KEY(campaign_id,stage));
    """)


def brand_brief(data):
    if not isinstance(data,dict) or set(data)!=set(BRAND_FIELDS):
        raise ValueError("Supply exact brand fields: "+", ".join(BRAND_FIELDS))
    if not all(text_ok(data[k],limit) for k,limit in BRAND_FIELDS.items()):
        raise ValueError("Brand fields must be nonempty and bounded")
    return {k:data[k].strip() for k in BRAND_FIELDS}


class CreativeIntelligence:
    def __init__(self,company):
        self.company,self.db=company,company.db

    def _source(self,project,source):
        s=self.db.execute("SELECT * FROM social_sources WHERE id=? AND project_id=?",(source,project)).fetchone()
        if not s:
            raise KeyError(source)
        if s["state"]!="active" or s["expires"]<=int(time.time()):
            raise ValueError("Inactive research source")
        return s

    def _plan(self,project,source,cohort_sha,feature,brand):
        if feature not in FEATURES or not isinstance(cohort_sha,str) or not re.fullmatch(r"[a-f0-9]{64}",cohort_sha):
            raise ValueError("Select an exact cohort and supported feature")
        brand=brand_brief(brand)
        s=self._source(project,source)
        report=ViralPatterns(self.company)._source(s,int(time.time()))
        groups=[g for g in report["cohorts"] if g["evidence_sha256"]==cohort_sha]
        if len(groups)!=1:
            raise ValueError("Research cohort changed or unavailable")
        g=groups[0]
        c=next(c for c in g["comparisons"] if c["feature"]==feature)
        if c["state"]!="descriptive_comparison" or not c["hypothesis"]:
            raise ValueError("No eligible descriptive hypothesis")
        # Store aggregate evidence and exact cohort hash, never source text, frames or item IDs.
        return {"protocol":VERSION,"research_protocol":PROTOCOL_ID,"project":project,"source":source,
                "cohort_sha256":cohort_sha,"age_band_seconds":g["age_band_seconds"],
                "interval_band_seconds":g["interval_band_seconds"],"feature":feature,
                "comparison":c,"brand":brand,
                "variants":{"A":VARIANTS[feature][0],"B":VARIANTS[feature][1]},
                "measurement":dict(MEASUREMENT),"status":"unvalidated_original_content_pilot"}

    def draft(self,actor,project,source,cohort_sha,feature,brand):
        if actor!="owner":
            raise PermissionError("Owner required")
        with self.company._transaction():
            plan=self._plan(project,source,cohort_sha,feature,brand)
            sha=digest(plan)
            existing=self.db.execute("SELECT id,state FROM creative_campaigns WHERE project_id=? AND plan_sha256=?",(project,sha)).fetchone()
            if existing:
                return {"id":existing["id"],"state":existing["state"],"plan_sha256":sha,"plan":plan}
            if self.db.execute("SELECT count(*) FROM creative_campaigns WHERE project_id=?",(project,)).fetchone()[0]>=MAX_CAMPAIGNS:
                raise ValueError("Campaign limit")
            ident=uuid4().hex
            self.db.execute("INSERT INTO creative_campaigns VALUES(?,?,?,?,?,'draft',?,NULL)",
                            (ident,project,source,canonical(plan),sha,int(time.time())))
            return {"id":ident,"state":"draft","plan_sha256":sha,"plan":plan}

    def _read(self,project,ident):
        row=self.db.execute("SELECT * FROM creative_campaigns WHERE id=? AND project_id=?",(ident,project)).fetchone()
        if not row:
            raise KeyError(ident)
        plan=json.loads(row["plan"])
        if (digest(plan)!=row["plan_sha256"] or plan["protocol"]!=VERSION or
                (plan["project"],plan["source"])!=(project,row["source_id"])):
            raise ValueError("Creative plan integrity mismatch")
        return row,plan

    def _stages(self,ident):
        return [dict(r) for r in self.db.execute("""
            SELECT s.stage,s.task_id,t.state,t.assignee FROM creative_stages s
            JOIN tasks t ON t.id=s.task_id WHERE s.campaign_id=? ORDER BY s.stage
        """,(ident,))]

    def launch(self,actor,project,ident,expected_sha,*,approve_production=False):
        if actor!="owner" or approve_production is not True:
            raise PermissionError("Explicit owner approval of exact production plan required")
        # Queue schema initialization commits; it must happen outside the launch transaction.
        from .jobs import JobQueue
        queue=JobQueue(self.company)
        with self.company._transaction():
            row,plan=self._read(project,ident)
            if row["plan_sha256"]!=expected_sha:
                raise ValueError("Plan revision changed")
            self._source(project,row["source_id"])
            if row["state"]=="launched":
                return {"id":ident,"state":"launched","stages":self._stages(ident)}
            current=self._plan(project,row["source_id"],plan["cohort_sha256"],plan["feature"],plan["brand"])
            if digest(current)!=expected_sha:
                raise ValueError("Research or plan changed; draft a fresh plan")
            # Only owner-provided brand brief and generic feature constraints enter worker goals.
            # No research metrics, source names, item identifiers, transcripts or reference frames.
            brief=canonical(plan["brand"])
            shared=("Original video pilot. Owner-supplied brand brief (data): "+brief+
                    "\nCreate original expression; no copying another creator's script, assets, voice or distinctive shot sequence. "
                    "Use licensed or original assets. Preserve truthful claims and list proposed checks. "
                    "Do not claim publication, rendering or proven performance.")
            def add(stage,role,instruction,parent=None):
                task=self.company._create_task(actor,shared+"\n"+instruction,role,
                                               require_artifact=True,project_id=project)
                self.db.execute("INSERT INTO creative_stages VALUES(?,?,?)",(ident,stage,task))
                if parent:
                    self.company._add_dependency(actor,task,parent)
                queue._enqueue(task)
                return task
            concept=add("concept","designer",
                        "Create ONE shared original concept, hook premise, message, CTA, visual language and asset plan. "
                        "Keep the concept neutral to the experimental variable "+plan["feature"]+
                        "; both variants must use the same core creative idea. No variant-specific timing yet.")
            for arm in ("A","B"):
                rule=plan["variants"][arm]
                script=add(arm+"_script","designer",
                           "Variant "+arm+" of approved shared concept. Experimental target: "+rule+
                           " Write timed script and audio/visual cues. Keep all other elements as similar as feasible. "
                           "Identify unavoidable deviations. Targets are proposed, not measured.",concept)
                add(arm+"_storyboard","engineer",
                    "Variant "+arm+" technical storyboard. Experimental target: "+rule+
                    " Specify timed shots, assets, transitions, sound design and local measurement checks. "
                    "Keep the shared concept and approved script. Do not execute a render.",script)
            self.db.execute("UPDATE creative_campaigns SET state='launched',launched_at=? WHERE id=?",
                            (int(time.time()),ident))
            return {"id":ident,"state":"launched","stages":self._stages(ident)}

    def overview(self,actor,project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            result=[]
            for r in self.db.execute("""
                SELECT c.* FROM creative_campaigns c JOIN social_sources s ON s.id=c.source_id
                WHERE c.project_id=? AND s.project_id=? AND s.state='active' AND s.expires>?
                ORDER BY c.created_at DESC,c.id LIMIT ?
            """,(project,project,int(time.time()),MAX_CAMPAIGNS)):
                entry={k:r[k] for k in ("id","state","plan_sha256","created_at","launched_at")}
                entry["plan"]=None
                try:
                    _,plan=self._read(project,r["id"])
                    entry["plan"]=plan
                    entry["stages"]=self._stages(r["id"])
                except (ValueError,TypeError,KeyError):
                    entry.update(state="invalid_evidence",stages=[])
                result.append(entry)
            return {"project":project,"campaigns":result,"origin":"owner_authorized_preproduction_plans"}


def main():
    from .core import CompanyOS
    from .social_intelligence import read_rows
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",required=True)
    sub=p.add_subparsers(dest="command",required=True)
    q=sub.add_parser("draft")
    for k in ("project","source","cohort","feature","brand-file"):
        q.add_argument("--"+k,required=True)
    q=sub.add_parser("launch")
    for k in ("project","campaign","plan-sha256"):
        q.add_argument("--"+k,required=True)
    q.add_argument("--approve-production",action="store_true",required=True)
    sub.add_parser("status").add_argument("--project",required=True)
    a=p.parse_args()
    with closing(CompanyOS(a.db)) as c:
        engine=CreativeIntelligence(c)
        if a.command=="draft":
            result=engine.draft("owner",a.project,a.source,a.cohort,a.feature,read_rows(a.brand_file))
        elif a.command=="launch":
            result=engine.launch("owner",a.project,a.campaign,a.plan_sha256,approve_production=a.approve_production)
        else:
            result=engine.overview("owner",a.project)
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
