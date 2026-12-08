"""Read-only GitHub discovery and supervised evidence-linked research hypotheses."""
import argparse
from contextlib import closing
from datetime import datetime, timezone
from http.client import HTTPSConnection
import json
import re
from urllib.parse import quote, urlencode
from uuid import uuid4

from .skills import SkillRegistry, canonical, digest, text_ok

REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}\Z")
SHA = re.compile(r"[a-f0-9]{40}\Z")


def github_json(path):
    """Fixed host, bounded public read, no credentials, redirects or retries."""
    connection = HTTPSConnection("api.github.com",timeout=15)
    try:
        connection.request("GET",path,headers={"User-Agent":"ORDO-Research/0.1",
                           "Accept":"application/vnd.github+json"})
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError("GitHub metadata request failed: HTTP "+str(response.status))
        raw = response.read(1_048_577)
        if len(raw)>1_048_576:
            raise ValueError("GitHub response too large")
        return json.loads(raw)
    finally:
        connection.close()


def repo_name(name):
    if not isinstance(name,str) or not REPO.fullmatch(name) or name.split("/")[1] in (".",".."):
        raise ValueError("Expected public owner/repository name")
    return name


def discover(query,limit=5,*,fetch=github_json):
    if not text_ok(query,200) or type(limit) is not int or not 1<=limit<=10:
        raise ValueError("Bounded search query and 1–10 results required")
    # Never include project data or credentials in a search query.
    data = fetch("/search/repositories?"+urlencode({"q":query+" is:public","per_page":limit,
                                                   "sort":"updated","order":"desc"}))
    items = data.get("items")
    if not isinstance(items,list):
        raise ValueError("Invalid GitHub search result")
    return [{"repository":repo_name(item["full_name"]),
             "description":str(item.get("description") or "")[:500]}
            for item in items[:limit] if item.get("private") is False]


def pin(repository,*,fetch=github_json):
    repository = repo_name(repository)
    meta = fetch("/repos/"+repository)
    name = repo_name(meta["full_name"])
    if name.casefold()!=repository.casefold() or meta.get("private") is not False:
        raise ValueError("Repository identity or visibility mismatch")
    branch = meta.get("default_branch")
    if not text_ok(branch,200):
        raise ValueError("Missing default branch")
    rev = fetch("/repos/"+name+"/commits/"+quote(branch,safe=""))
    license_meta = meta.get("license") or {}
    snapshot = {"repository":name,"revision":rev["sha"],
                "license":license_meta.get("spdx_id") or "UNKNOWN",
                "description":str(meta.get("description") or "")[:500],
                "archived":meta.get("archived"),
                "observed_at":datetime.now(timezone.utc).isoformat(timespec="seconds")}
    return validate_snapshot(snapshot)


def validate_snapshot(value):
    if not isinstance(value,dict) or set(value)!={"repository","revision","license","description","archived","observed_at"}:
        raise ValueError("Invalid snapshot fields")
    repo_name(value["repository"])
    if (not isinstance(value["revision"],str) or not SHA.fullmatch(value["revision"])
            or not text_ok(value["license"],100) or type(value["archived"]) is not bool
            or not isinstance(value["description"],str) or len(value["description"].encode())>2000
            or not text_ok(value["observed_at"],80)):
        raise ValueError("Invalid snapshot metadata")
    stamp = datetime.fromisoformat(value["observed_at"].replace("Z","+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Timezone required")
    return value


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS research_sources(
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
            snapshot TEXT NOT NULL, sha256 TEXT NOT NULL, origin TEXT NOT NULL,
            state TEXT NOT NULL CHECK(state IN ('discovered','screened','rejected')),
            screening TEXT, UNIQUE(project_id,sha256));
        CREATE TABLE IF NOT EXISTS research_hypotheses(
            id TEXT PRIMARY KEY, source_id TEXT NOT NULL REFERENCES research_sources(id),
            skill_id TEXT NOT NULL REFERENCES skills(id),
            candidate TEXT NOT NULL UNIQUE REFERENCES skill_versions(id),
            source_event INTEGER NOT NULL REFERENCES memory_observations(event_seq),
            rationale TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS research_events(
            seq INTEGER PRIMARY KEY AUTOINCREMENT,
            source_id TEXT NOT NULL REFERENCES research_sources(id),
            actor TEXT NOT NULL, kind TEXT NOT NULL, payload TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
    """)


class ResearchRegistry:
    """Trusted local control plane. Research notes grant no runtime authority."""

    def __init__(self,company):
        self.company,self.db = company,company.db

    def _event(self,source,actor,kind,payload):
        self.db.execute("INSERT INTO research_events(source_id,actor,kind,payload) VALUES(?,?,?,?)",
                        (source,actor,kind,canonical(payload)))

    def _source(self,source):
        row = self.db.execute("SELECT * FROM research_sources WHERE id=?",(source,)).fetchone()
        if not row:
            raise KeyError(source)
        snapshot = validate_snapshot(json.loads(row["snapshot"]))
        if digest(snapshot)!=row["sha256"]:
            raise ValueError("Research metadata changed")
        return row,snapshot

    def record(self,actor,project,snapshot,*,origin="operator_supplied"):
        if actor!="owner":
            raise PermissionError("Owner required")
        if origin not in ("operator_supplied","github_api_metadata"):
            raise ValueError("Unknown provenance label")
        snapshot = validate_snapshot(snapshot)
        sha = digest(snapshot)
        with self.company._transaction():
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
                raise KeyError(project)
            old = self.db.execute("SELECT id FROM research_sources WHERE project_id=? AND sha256=?",
                                  (project,sha)).fetchone()
            if old:
                return old["id"]
            source = uuid4().hex
            self.db.execute("""
                INSERT INTO research_sources(id,project_id,snapshot,sha256,origin,state)
                VALUES(?,?,?,?,?,'discovered')
            """,(source,project,canonical(snapshot),sha,origin))
            self._event(source,actor,"research.discovered",{"sha256":sha,"origin":origin})
            return source

    def screen(self,actor,source,accepted,*,license_note,security_note,relevance_note):
        if actor!="auditor":
            raise PermissionError("Independent auditor required")
        if type(accepted) is not bool or any(not text_ok(v,1200) for v in
                                             (license_note,security_note,relevance_note)):
            raise ValueError("Explicit screening and three evidence notes required")
        with self.company._transaction():
            row,snapshot = self._source(source)
            if row["state"]!="discovered":
                raise ValueError("Screening is immutable")
            if accepted and (snapshot["archived"] or snapshot["license"] in ("UNKNOWN","NOASSERTION")):
                raise ValueError("Archived or unclear-license candidate cannot pass this pilot")
            notes = {"accepted":accepted,"license_note":license_note,
                     "security_note":security_note,"relevance_note":relevance_note}
            self.db.execute("UPDATE research_sources SET state=?,screening=? WHERE id=?",
                            ("screened" if accepted else "rejected",canonical(notes),source))
            self._event(source,actor,"research.screened",notes)

    def hypothesize(self,actor,source,skill_id,source_event,practice,rationale):
        """Atomic research-to-challenger handoff; no automatic approval or install."""
        if actor!="owner":
            raise PermissionError("Owner required to authorize research hypothesis")
        if not text_ok(rationale,1800):
            raise ValueError("State why the source could address observed failure or improve practice")
        registry = SkillRegistry(self.company)
        with self.company._transaction():
            row,_ = self._source(source)
            if row["state"]!="screened":
                raise ValueError("Source must pass independent screening")
            skill = registry._skill(skill_id)
            if skill["project_id"]!=row["project_id"]:
                raise ValueError("Research and skill must belong to the same project")
            candidate = registry._propose(actor,skill_id,source_event,practice)
            hypothesis = uuid4().hex
            self.db.execute("INSERT INTO research_hypotheses VALUES(?,?,?,?,?,?)",
                            (hypothesis,source,skill_id,candidate,source_event,rationale.strip()))
            self._event(source,actor,"research.hypothesis",{"hypothesis":hypothesis,"skill":skill_id,
                                                         "candidate":candidate,"source_event":source_event})
            return {"hypothesis":hypothesis,"candidate":candidate}

    def status(self,actor,project):
        if actor not in ("owner","auditor"):
            raise PermissionError("Owner or auditor required")
        with self.company._transaction():
            sources = []
            for record in self.db.execute("SELECT id FROM research_sources WHERE project_id=? ORDER BY rowid",(project,)):
                row,snapshot = self._source(record["id"])
                item = dict(row)
                item["snapshot"] = snapshot
                item["screening"] = json.loads(row["screening"]) if row["screening"] else None
                item["hypotheses"] = [dict(r) for r in self.db.execute(
                    "SELECT * FROM research_hypotheses WHERE source_id=?",(row["id"],))]
                sources.append(item)
            return {"project":project,"sources":sources}


def main():
    from .core import CompanyOS
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub = parser.add_subparsers(dest="command",required=True)
    p = sub.add_parser("discover")
    p.add_argument("--query",required=True)
    p.add_argument("--limit",type=int,default=5)
    p.add_argument("--allow-network",required=True,action="store_true")
    p = sub.add_parser("pin")
    p.add_argument("--project",required=True)
    p.add_argument("--repository",required=True)
    p.add_argument("--allow-network",required=True,action="store_true")
    p = sub.add_parser("import")
    p.add_argument("--project",required=True)
    p.add_argument("--file",required=True)
    p = sub.add_parser("status")
    p.add_argument("--project",required=True)
    args = parser.parse_args()
    if args.command=="discover":
        print(json.dumps(discover(args.query,args.limit),ensure_ascii=False,indent=2))
        return
    with closing(CompanyOS(args.db)) as company:
        registry = ResearchRegistry(company)
        if args.command=="pin":
            result = {"source":registry.record("owner",args.project,pin(args.repository),origin="github_api_metadata")}
        elif args.command=="import":
            with Path(args.file).open("rb") as handle:
                raw = handle.read(65537)
            if len(raw)>65536:
                raise ValueError("Import too large")
            snapshots = json.loads(raw)
            if not isinstance(snapshots,list) or not 1<=len(snapshots)<=35:
                raise ValueError("Supply 1–35 snapshots")
            for snapshot in snapshots:
                validate_snapshot(snapshot)
            result = {"sources":[registry.record("owner",args.project,s) for s in snapshots]}
        else:
            result = registry.status("owner",args.project)
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
