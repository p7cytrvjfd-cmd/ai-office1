"""Authorized analytics imports and descriptive, source-local view growth."""
import argparse
from contextlib import closing, nullcontext
from fractions import Fraction
import json
import re
import time
from uuid import uuid4

from .skills import canonical, digest, text_ok

PLATFORMS=("instagram","tiktok","telegram","youtube","other")
RIGHTS=("owned_export","licensed_export")
METRICS=("views","likes","comments","shares")
MAX_SOURCES=20
MAX_ITEMS=1000
MAX_OBSERVATIONS=10000
MAX_BATCH=500
DAY=86400


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS social_sources(
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
            platform TEXT NOT NULL, name TEXT NOT NULL, niche TEXT NOT NULL,
            rights TEXT NOT NULL, authorization_note TEXT NOT NULL,
            view_definition TEXT NOT NULL, expires INTEGER NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('active','revoked')),
            UNIQUE(project_id,name));
        CREATE TABLE IF NOT EXISTS social_items(
            source_id TEXT NOT NULL REFERENCES social_sources(id),
            item_key TEXT NOT NULL, published INTEGER NOT NULL,
            PRIMARY KEY(source_id,item_key));
        CREATE TABLE IF NOT EXISTS social_observations(
            source_id TEXT NOT NULL, item_key TEXT NOT NULL, observed INTEGER NOT NULL,
            payload TEXT NOT NULL, sha256 TEXT NOT NULL, batch_sha256 TEXT NOT NULL,
            PRIMARY KEY(source_id,item_key,observed),
            FOREIGN KEY(source_id,item_key) REFERENCES social_items(source_id,item_key) ON DELETE CASCADE);
        CREATE TABLE IF NOT EXISTS social_events(
            seq INTEGER PRIMARY KEY AUTOINCREMENT, source_id TEXT NOT NULL REFERENCES social_sources(id),
            kind TEXT NOT NULL, payload TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    """)


def _timestamp(v):
    if type(v) is not int or not 1<=v<=253402300799:
        raise ValueError("Timestamp must be UTC Unix seconds")
    return v


def observation(data,now):
    if not isinstance(data,dict) or set(data)!={"item_key","published","observed",*METRICS}:
        raise ValueError("Exact observation fields required")
    key=data["item_key"]
    if not isinstance(key,str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,100}",key):
        raise ValueError("Use a bounded pseudonymous item key")
    published,observed=_timestamp(data["published"]),_timestamp(data["observed"])
    if not published<=observed<=now:
        raise ValueError("Invalid publication/observation time")
    if any(data[k] is not None and (type(data[k]) is not int or not 0<=data[k]<=10**12) for k in METRICS):
        raise ValueError("Metrics must be nonnegative integer counts or null")
    if all(data[k] is None for k in METRICS):
        raise ValueError("At least one observed metric required")
    return dict(data)


class SocialIntelligence:
    def __init__(self,company):
        self.company,self.db=company,company.db

    def _project(self,project):
        if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
            raise KeyError(project)

    def _source(self,source):
        row=self.db.execute("SELECT * FROM social_sources WHERE id=?",(source,)).fetchone()
        if not row:
            raise KeyError(source)
        return row

    def _event(self,source,kind,payload):
        self.db.execute("INSERT INTO social_events(source_id,kind,payload) VALUES(?,?,?)",
                        (source,kind,canonical(payload)))

    def register(self,actor,project,*,platform,name,niche,rights,authorization_note,view_definition,retention_days):
        if actor!="owner":
            raise PermissionError("Owner required")
        if platform not in PLATFORMS or rights not in RIGHTS:
            raise ValueError("Supported platform and authorized export required")
        if not all(text_ok(v,n) for v,n in ((name,100),(niche,100),(authorization_note,1000),(view_definition,200))):
            raise ValueError("Name, niche, permission reference and metric definition required")
        if type(retention_days) is not int or not 1<=retention_days<=365:
            raise ValueError("Retention must be 1–365 days")
        with self.company._transaction():
            self._project(project)
            if self.db.execute("SELECT count(*) FROM social_sources WHERE project_id=?",(project,)).fetchone()[0]>=MAX_SOURCES:
                raise ValueError("Source limit reached")
            if self.db.execute("SELECT 1 FROM social_sources WHERE project_id=? AND name=?",(project,name.strip())).fetchone():
                raise ValueError("Source name already exists")
            ident=uuid4().hex
            self.db.execute("INSERT INTO social_sources VALUES(?,?,?,?,?,?,?,?,?,'active')",
                            (ident,project,platform,name.strip(),niche.strip(),rights,authorization_note.strip(),
                             view_definition.strip(),int(time.time())+retention_days*DAY))
            self._event(ident,"social.registered",{"rights":rights,"retention_days":retention_days})
            return ident

    def ingest(self,actor,source,rows):
        if actor!="owner":
            raise PermissionError("Owner required")
        if not isinstance(rows,list) or not 1<=len(rows)<=MAX_BATCH:
            raise ValueError("Import 1–500 observations")
        now=int(time.time())
        clean=[observation(r,now) for r in rows]
        batch=digest(clean)
        inserted=0
        with self.company._transaction():
            s=self._source(source)
            if s["state"]!="active" or s["expires"]<=int(time.time()):
                raise ValueError("Source authorization inactive or expired")
            for r in clean:
                key=r["item_key"]
                item=self.db.execute("SELECT published FROM social_items WHERE source_id=? AND item_key=?",(source,key)).fetchone()
                if item and item["published"]!=r["published"]:
                    raise ValueError("Publication identity changed")
                if not item:
                    self.db.execute("INSERT INTO social_items VALUES(?,?,?)",(source,key,r["published"]))
                old=self.db.execute("SELECT payload,sha256 FROM social_observations WHERE source_id=? AND item_key=? AND observed=?",
                                    (source,key,r["observed"])).fetchone()
                if old:
                    if old["sha256"]!=digest(r) or old["payload"]!=canonical(r):
                        raise ValueError("Conflicting or damaged observation")
                    continue
                self.db.execute("INSERT INTO social_observations VALUES(?,?,?,?,?,?)",
                                (source,key,r["observed"],canonical(r),digest(r),batch))
                inserted+=1
            items=self.db.execute("SELECT count(*) FROM social_items WHERE source_id=?",(source,)).fetchone()[0]
            count=self.db.execute("SELECT count(*) FROM social_observations WHERE source_id=?",(source,)).fetchone()[0]
            if items>MAX_ITEMS or count>MAX_OBSERVATIONS:
                raise ValueError("Source storage limit exceeded")
            if inserted:
                self._event(source,"social.imported",{"batch_sha256":batch,"inserted":inserted})
        return {"source":source,"inserted":inserted,"batch_sha256":batch}

    def revoke(self,actor,source):
        if actor!="owner":
            raise PermissionError("Owner required")
        with self.company._transaction():
            self._source(source)
            self.db.execute("UPDATE social_sources SET state='revoked' WHERE id=?",(source,))
            self.db.execute("DELETE FROM performance_pilots WHERE source_id=?",(source,))
            self.db.execute("DELETE FROM creative_campaigns WHERE source_id=?",(source,))
            self.db.execute("DELETE FROM social_items WHERE source_id=?",(source,))
            self._event(source,"social.revoked",{"observations_deleted":True})

    def purge_expired(self,actor,project):
        if actor!="owner":
            raise PermissionError("Owner required")
        with self.company._transaction():
            self._project(project)
            sources=self.db.execute("SELECT id FROM social_sources WHERE project_id=? AND state='active' AND expires<=?",
                                    (project,int(time.time()))).fetchall()
            for s in sources:
                self.db.execute("DELETE FROM performance_pilots WHERE source_id=?",(s["id"],))
                self.db.execute("DELETE FROM creative_campaigns WHERE source_id=?",(s["id"],))
                self.db.execute("DELETE FROM social_items WHERE source_id=?",(s["id"],))
                self.db.execute("UPDATE social_sources SET state='revoked' WHERE id=?",(s["id"],))
                self._event(s["id"],"social.expired_purged",{"observations_deleted":True})
            return len(sources)

    def _measure(self,s,now,*,limit=20):
        """Only adjacent valid, sufficiently separated observations; do not bridge a reset."""
        grouped={}
        for row in self.db.execute("""
            SELECT o.*,i.published FROM social_observations o JOIN social_items i
            ON i.source_id=o.source_id AND i.item_key=o.item_key
            WHERE o.source_id=? ORDER BY o.item_key,o.observed DESC
        """,(s["id"],)):
            grouped.setdefault(row["item_key"],[]).append(row)
        results=[]
        for key,rows in grouped.items():
            record={"item_key":key,"published":rows[0]["published"],"observed":rows[0]["observed"],
                    "metrics":None,"state":"insufficient_observations","growth_per_hour":None,
                    "delta_views":None,"interval_seconds":None,"evidence":[]}
            def decode(row):
                data=json.loads(row["payload"])
                if (digest(data)!=row["sha256"] or data["item_key"]!=key or
                    data["observed"]!=row["observed"] or data["published"]!=row["published"]):
                    raise ValueError("Observation integrity mismatch")
                return observation(data,now)
            try:
                latest=decode(rows[0])
                record["metrics"]={k:latest[k] for k in METRICS}
                record["evidence"]=[rows[0]["sha256"]]
                if now-latest["observed"]>7*DAY:
                    record["state"]="stale"
                elif latest["views"] is None:
                    record["state"]="views_unknown"
                elif len(rows)>1:
                    prev=decode(rows[1])
                    elapsed=latest["observed"]-prev["observed"]
                    record["interval_seconds"]=elapsed
                    record["evidence"].append(rows[1]["sha256"])
                    if prev["views"] is None:
                        record["state"]="views_unknown"
                    elif latest["views"]<prev["views"]:
                        record["state"]="counter_decreased"
                    elif not 3600<=elapsed<=7*DAY:
                        record["state"]="interval_out_of_range"
                    else:
                        delta=latest["views"]-prev["views"]
                        record.update(state="measured",delta_views=delta,
                                      growth_per_hour=round(delta*3600/elapsed,3))
            except (ValueError,KeyError,TypeError):
                record.update(state="invalid_evidence",metrics=None,growth_per_hour=None,
                              delta_views=None,evidence=[])
            results.append(record)
        # Descriptive ordering only within a single fixed source/niche/metric definition.
        measured=[r for r in results if r["state"]=="measured"]
        measured.sort(key=lambda r:(-Fraction(r["delta_views"]*3600,r["interval_seconds"]),r["item_key"]))
        other=sorted((r for r in results if r["state"]!="measured"),key=lambda r:(-r["observed"],r["item_key"]))
        return {"items":len(results),"measured":len(measured),"ranking":measured[:limit],
                "unranked":other[:limit],"list_limit":limit}

    def overview(self,actor,project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with (nullcontext() if self.db.in_transaction else self.company._transaction()):
            self._project(project)
            now=int(time.time())
            sources=[]
            for row in self.db.execute("SELECT * FROM social_sources WHERE project_id=? ORDER BY name,id",(project,)):
                data={k:row[k] for k in ("id","platform","name","niche","rights","view_definition","expires","state")}
                if row["state"]=="active" and row["expires"]<=now:
                    data["state"]="expired"
                if data["state"]=="active":
                    data.update(self._measure(row,now))
                else:
                    data.update(items=None,measured=None,ranking=[],unranked=[],list_limit=20)
                sources.append(data)
            return {"project":project,"sources":sources,"origin":"operator_imported_analytics",
                    "as_of":now,"comparison":"adjacent_observations_within_source_only"}


def read_rows(path):
    with open(path,"rb") as f:
        raw=f.read(512001)
    if len(raw)>512000:
        raise ValueError("Import exceeds 512 KB")
    return json.loads(raw)


def main():
    from .core import CompanyOS
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    p=sub.add_parser("register")
    p.add_argument("--project",required=True)
    p.add_argument("--platform",choices=PLATFORMS,required=True)
    p.add_argument("--name",required=True)
    p.add_argument("--niche",required=True)
    p.add_argument("--rights",choices=RIGHTS,required=True)
    p.add_argument("--authorization-note",required=True)
    p.add_argument("--view-definition",required=True)
    p.add_argument("--retention-days",type=int,required=True)
    p=sub.add_parser("import")
    p.add_argument("--source",required=True)
    p.add_argument("--file",required=True)
    sub.add_parser("revoke").add_argument("--source",required=True)
    for name in ("status","purge-expired"):
        sub.add_parser(name).add_argument("--project",required=True)
    args=parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        social=SocialIntelligence(company)
        if args.command=="register":
            result={"source":social.register("owner",args.project,platform=args.platform,name=args.name,
                niche=args.niche,rights=args.rights,authorization_note=args.authorization_note,
                view_definition=args.view_definition,retention_days=args.retention_days)}
        elif args.command=="import":
            result=social.ingest("owner",args.source,read_rows(args.file))
        elif args.command=="revoke":
            social.revoke("owner",args.source)
            result={"revoked":args.source}
        elif args.command=="purge-expired":
            result={"purged_sources":social.purge_expired("owner",args.project)}
        else:
            result=social.overview("owner",args.project)
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
