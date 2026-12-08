"""Predeclared paired own-content pilot with reviewable, source-bound outcomes."""
import argparse
from contextlib import closing,nullcontext
import json
import re
import time

from .skills import canonical,digest,text_ok
from .creative_intelligence import CreativeIntelligence,MEASUREMENT
from .social_intelligence import observation
from .viral_patterns import _video,_audio

PROTOCOL="ordo.media.performance.v1"


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS performance_pilots(
            campaign_id TEXT PRIMARY KEY REFERENCES creative_campaigns(id) ON DELETE CASCADE,
            source_id TEXT NOT NULL REFERENCES social_sources(id),
            plan TEXT NOT NULL,plan_sha256 TEXT NOT NULL,registered_at INTEGER NOT NULL,
            outcome TEXT,outcome_sha256 TEXT,review TEXT);
        CREATE TABLE IF NOT EXISTS performance_items(
            campaign_id TEXT NOT NULL REFERENCES performance_pilots(campaign_id) ON DELETE CASCADE,
            arm TEXT NOT NULL CHECK(arm IN ('A','B')),source_id TEXT NOT NULL,item_key TEXT NOT NULL,
            PRIMARY KEY(campaign_id,arm), UNIQUE(source_id,item_key),
            FOREIGN KEY(source_id,item_key) REFERENCES social_items(source_id,item_key) ON DELETE CASCADE);
    """)


class PerformanceIntelligence:
    def __init__(self,company):
        self.company,self.db=company,company.db
        self.creative=CreativeIntelligence(company)

    def _approved(self,project,campaign):
        stages=self.creative._stages(campaign)
        if {s["stage"] for s in stages}!={"concept","A_script","B_script","A_storyboard","B_storyboard"}:
            raise ValueError("Complete paired preproduction required")
        result={}
        for s in stages:
            t=self.company.task(s["task_id"])
            p=self.company.task_project(t["id"])
            if not p or p["id"]!=project or t["state"]!="completed" or not t["evidence"]:
                raise ValueError("All five stages require approval")
            sha=self.company._verified_artifact(t["id"],t["evidence"])["digest"]
            approval=self.db.execute("""
                SELECT payload FROM events WHERE task_id=? AND actor='owner' AND kind='task.approved'
                ORDER BY seq DESC LIMIT 1
            """,(t["id"],)).fetchone()
            if not approval or json.loads(approval["payload"])!={"submission":t["evidence"],"sha256":sha}:
                raise ValueError("Approval evidence mismatch")
            result[s["stage"]]={"task":t["id"],"submission":t["evidence"],"sha256":sha}
        return result

    def _source(self,project,source):
        s=self.creative._source(project,source)
        if s["rights"]!="owned_export":
            raise ValueError("Own authorized analytics required")
        return s

    def register(self,actor,project,campaign,source,media_hashes,*,conditions,approve_pilot=False):
        if actor!="owner" or approve_pilot is not True:
            raise PermissionError("Explicit owner pilot approval required")
        if (not isinstance(media_hashes,dict) or set(media_hashes)!={"A","B"}
                or any(not isinstance(v,str) or not re.fullmatch(r"[a-f0-9]{64}",v) for v in media_hashes.values())
                or media_hashes["A"]==media_hashes["B"] or not text_ok(conditions,1200)):
            raise ValueError("Two distinct final media hashes and conditions required")
        with self.company._transaction():
            c,plan=self.creative._read(project,campaign)
            self.creative._source(project,c["source_id"])
            s=self._source(project,source)
            if c["state"]!="launched" or plan["measurement"]!=MEASUREMENT:
                raise ValueError("Launched supported creative plan required")
            registered=int(time.time())
            data={"protocol":PROTOCOL,"project":project,"campaign":campaign,"creative_sha256":c["plan_sha256"],
                  "source":source,"platform":s["platform"],"view_definition":s["view_definition"],
                  "feature":plan["feature"],"media":media_hashes,"approved":self._approved(project,campaign),
                  "conditions":conditions.strip(),"measurement":dict(MEASUREMENT)}
            sha=digest(data)
            if self.db.execute("SELECT 1 FROM performance_pilots WHERE campaign_id=?",(campaign,)).fetchone():
                raise ValueError("Pilot already registered")
            self.db.execute("INSERT INTO performance_pilots VALUES(?,?,?,?,?,NULL,NULL,NULL)",
                            (campaign,source,canonical(data),sha,registered))
            return {"campaign":campaign,"plan_sha256":sha,"registered_at":registered}

    def _read(self,project,campaign):
        c,creative=self.creative._read(project,campaign)
        self.creative._source(project,c["source_id"])
        r=self.db.execute("SELECT * FROM performance_pilots WHERE campaign_id=?",(campaign,)).fetchone()
        if not r:
            raise KeyError(campaign)
        plan=json.loads(r["plan"])
        s=self._source(project,r["source_id"])
        if (digest(plan)!=r["plan_sha256"] or plan["protocol"]!=PROTOCOL
                or (plan["project"],plan["campaign"],plan["source"],plan["creative_sha256"])!=(project,campaign,r["source_id"],c["plan_sha256"])
                or plan["measurement"]!=MEASUREMENT or plan["feature"]!=creative["feature"]
                or plan["view_definition"]!=s["view_definition"] or plan["platform"]!=s["platform"]
                or plan["approved"]!=self._approved(project,campaign)):
            raise ValueError("Pilot evidence changed")
        return r,plan

    def _item(self,r,plan,arm,item):
        source=r["source_id"]
        v=self.db.execute("""
            SELECT v.*,i.published FROM video_measurements v JOIN social_items i
            ON i.source_id=v.source_id AND i.item_key=v.item_key WHERE v.source_id=? AND v.item_key=?
        """,(source,item)).fetchone()
        if not v or v["published"]<=r["registered_at"] or v["rights"]!="owned_media" or v["media_sha256"]!=plan["media"][arm]:
            raise ValueError("Post-registration owned publication and matching measured media required")
        duration,features=_video(v)
        audio_sha=None
        if plan["feature"] in ("quiet_audio","energy_rises"):
            a=self.db.execute("SELECT * FROM audio_measurements WHERE source_id=? AND item_key=?",(source,item)).fetchone()
            if not a:
                raise ValueError("Audio measurement required")
            features.update(_audio(a,v))
            audio_sha=a["report_sha256"]
        if features.get(plan["feature"])!=(arm=="B"):
            raise ValueError("Measured feature does not match assigned arm")
        if plan["feature"]=="short_duration" and not ((16000<=duration<=30000) if arm=="A" else (8000<=duration<=15000)):
            raise ValueError("Duration outside approved variant")
        return v,{"video_sha256":v["report_sha256"],"audio_sha256":audio_sha}

    def bind(self,actor,project,campaign,arm,item):
        if actor!="owner":
            raise PermissionError("Owner required")
        if arm not in ("A","B") or not text_ok(item,100):
            raise ValueError("Explicit arm and item required")
        with self.company._transaction():
            r,plan=self._read(project,campaign)
            self._item(r,plan,arm,item)
            if self.db.execute("SELECT 1 FROM performance_items WHERE (campaign_id=? AND arm=?) OR (source_id=? AND item_key=?)",
                               (campaign,arm,r["source_id"],item)).fetchone():
                raise ValueError("Arm or publication already bound")
            if r["outcome"] is not None:
                raise ValueError("Outcome already frozen")
            self.db.execute("INSERT INTO performance_items VALUES(?,?,?,?)",(campaign,arm,r["source_id"],item))

    def _outcome(self,r,plan):
        bindings=self.db.execute("SELECT * FROM performance_items WHERE campaign_id=? ORDER BY arm",(r["campaign_id"],)).fetchall()
        if len(bindings)!=2:
            raise ValueError("Both publications required")
        arms={}
        for b in bindings:
            if b["source_id"]!=r["source_id"]:
                raise ValueError("Publication source changed")
            v,evidence=self._item(r,plan,b["arm"],b["item_key"])
            start=v["published"]+plan["measurement"]["start_age_seconds"]
            end=v["published"]+plan["measurement"]["end_age_seconds"]
            rows=self.db.execute("""
                SELECT * FROM social_observations WHERE source_id=? AND item_key=? AND observed BETWEEN ? AND ?
                ORDER BY observed
            """,(b["source_id"],b["item_key"],start,end)).fetchall()
            if len(rows)<2 or rows[0]["observed"]!=start or rows[-1]["observed"]!=end:
                raise ValueError("Exact 1h and 25h observations required")
            counts=[]
            hashes=[]
            for row in rows:
                data=observation(json.loads(row["payload"]),int(time.time()))
                if (digest(data)!=row["sha256"] or data["item_key"]!=b["item_key"]
                        or data["published"]!=v["published"] or data["observed"]!=row["observed"]
                        or data["views"] is None):
                    raise ValueError("Invalid observation evidence")
                counts.append(data["views"])
                hashes.append(row["sha256"])
            if any(a>b for a,b in zip(counts,counts[1:])):
                raise ValueError("View counter decreased")
            arms[b["arm"]]={"item_key":b["item_key"],"start_views":counts[0],"end_views":counts[-1],
                "delta":counts[-1]-counts[0],"published":v["published"],"observation_sha256":hashes,**evidence}
        delta=arms["B"]["delta"]-arms["A"]["delta"]
        return {"protocol":PROTOCOL,"plan_sha256":r["plan_sha256"],"arms":arms,"difference_B_minus_A":delta,
                "observed_direction":"B" if delta>0 else "A" if delta<0 else "tie",
                "interpretation":"descriptive_single_pair_only","promotion_eligible":False}

    def record(self,actor,project,campaign,*,deviations):
        if actor!="owner":
            raise PermissionError("Owner required")
        if not text_ok(deviations,1200):
            raise ValueError("Record deviations and exposure differences, including unknowns")
        with self.company._transaction():
            r,plan=self._read(project,campaign)
            if r["outcome"] is not None:
                raise ValueError("Outcome already frozen")
            result={**self._outcome(r,plan),"deviations":deviations.strip()}
            sha=digest(result)
            self.db.execute("UPDATE performance_pilots SET outcome=?,outcome_sha256=? WHERE campaign_id=?",
                            (canonical(result),sha,campaign))
            return {"outcome":result,"outcome_sha256":sha}

    def _verified(self,r,plan):
        result=json.loads(r["outcome"])
        if digest(result)!=r["outcome_sha256"] or result!={**self._outcome(r,plan),"deviations":result["deviations"]}:
            raise ValueError("Outcome evidence changed")
        return result

    def review(self,actor,project,campaign,expected_sha,*,accepted,reason):
        if actor!="auditor":
            raise PermissionError("Independent auditor required")
        if type(accepted) is not bool or not text_ok(reason,1000):
            raise ValueError("Explicit verdict and reason required")
        with self.company._transaction():
            r,plan=self._read(project,campaign)
            if r["review"] is not None or r["outcome"] is None or r["outcome_sha256"]!=expected_sha:
                raise ValueError("Exact unreviewed outcome required")
            self._verified(r,plan)
            self.db.execute("UPDATE performance_pilots SET review=? WHERE campaign_id=?",
                            (canonical({"accepted":accepted,"reason":reason.strip(),"outcome_sha256":expected_sha}),campaign))

    def overview(self,actor,project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            output=[]
            now=int(time.time())
            for row in self.db.execute("""
                SELECT p.* FROM performance_pilots p JOIN creative_campaigns c ON c.id=p.campaign_id
                JOIN social_sources s ON s.id=p.source_id JOIN social_sources r ON r.id=c.source_id
                WHERE c.project_id=? AND s.project_id=? AND r.project_id=? AND s.state='active' AND r.state='active'
                AND s.expires>? AND r.expires>? ORDER BY p.registered_at DESC,p.campaign_id
            """,(project,project,project,now,now)):
                d={"campaign":row["campaign_id"],"plan_sha256":row["plan_sha256"],"registered_at":row["registered_at"],
                   "state":"registered","plan":None,"outcome":None,"review":None}
                try:
                    r,plan=self._read(project,row["campaign_id"])
                    d["plan"]=plan
                    d["bindings"]=[dict(b) for b in self.db.execute("SELECT arm,item_key FROM performance_items WHERE campaign_id=? ORDER BY arm",(row["campaign_id"],))]
                    if r["outcome"] is not None:
                        d["outcome"]=self._verified(r,plan)
                        d["outcome_sha256"]=r["outcome_sha256"]
                        d["state"]="awaiting_review"
                        if r["review"]:
                            verdict=json.loads(r["review"])
                            if verdict["outcome_sha256"]!=r["outcome_sha256"] or type(verdict["accepted"]) is not bool:
                                raise ValueError("Review mismatch")
                            d["review"]=verdict
                            d["state"]="reviewed_observation" if verdict["accepted"] else "rejected"
                except (ValueError,KeyError,TypeError):
                    d.update(state="invalid_evidence",plan=None,outcome=None,review=None)
                output.append(d)
            return {"project":project,"pilots":output,"origin":"owner_registered_single_pair_observations"}


def main():
    from .core import CompanyOS
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--db",required=True)
    sub=p.add_subparsers(dest="command",required=True)
    for name in ("register","bind","record","status"):
        q=sub.add_parser(name)
        q.add_argument("--project",required=True)
        if name!="status":
            q.add_argument("--campaign",required=True)
        if name=="register":
            for arg in ("source","a-sha256","b-sha256","conditions"):
                q.add_argument("--"+arg,required=True)
            q.add_argument("--approve-pilot",action="store_true",required=True)
        elif name=="bind":
            q.add_argument("--arm",choices=("A","B"),required=True)
            q.add_argument("--item",required=True)
        elif name=="record":
            q.add_argument("--deviations",required=True)
    a=p.parse_args()
    with closing(CompanyOS(a.db)) as c:
        engine=PerformanceIntelligence(c)
        if a.command=="register":
            result=engine.register("owner",a.project,a.campaign,a.source,{"A":a.a_sha256,"B":a.b_sha256},
                                   conditions=a.conditions,approve_pilot=a.approve_pilot)
        elif a.command=="bind":
            engine.bind("owner",a.project,a.campaign,a.arm,a.item)
            result={"bound":a.arm}
        elif a.command=="record":
            result=engine.record("owner",a.project,a.campaign,deviations=a.deviations)
        else:
            result=engine.overview("owner",a.project)
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
