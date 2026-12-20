"""Local creative case memory and supervised production compiler.

No implicit provider calls, cross-project retrieval or promotion of historical claims.
"""
import argparse
from contextlib import closing
import json
from pathlib import Path
from uuid import uuid4

from .skills import canonical, digest, text_ok

PROTOCOL = "ordo.creative.learning.v1"
BATCH_PREFIX = "creative-learning:"
FAMILIES = ("material_cinematics", "kinetic_typography",
            "interface_choreography", "spatial_product_presentation")
# Generic production practices, not conclusions of a controlled experiment.
PRACTICES = {
    "source-provenance": "Research sources, permissions and verified facts; list missing assets and claims.",
    "creative-intent": "Define audience, message, visual hierarchy and original artistic direction.",
    "tool-capability": "Probe required tools, versions and rendering capabilities; report blockers.",
    "persistent-object": "Track object identity, anchors and causal changes across shots; avoid disconnected slides.",
    "camera-light": "Give each shot a purpose; motivate camera, focus, lighting and movement.",
    "material-integrity": "Preserve verified geometry, colors and material response; label approximations; no invented internals or tests.",
    "semantic-interface": "Connect interface transformations to real actions, inputs and outcomes.",
    "typography": "Choreograph readable typography with purposeful rhythm and hierarchy.",
    "spatial-product": "Maintain coherent perspective, scale, parallax and spatial continuity.",
    "styleframe-animatic": "Review actual styleframes and real motion animatic before final render.",
    "visual-evidence": "Inspect actual artifacts and seams; record concrete defects and fixes, not log-only approval.",
    "format-layout": "Compose each output aspect ratio independently; check text and subject placement.",
}
COMMON = ("source-provenance", "creative-intent", "tool-capability",
          "persistent-object", "camera-light", "styleframe-animatic", "visual-evidence", "format-layout")
DOMAIN = {
    "material_cinematics": ("material-integrity", "spatial-product"),
    "kinetic_typography": ("typography",),
    "interface_choreography": ("semantic-interface", "typography"),
    "spatial_product_presentation": ("spatial-product", "material-integrity"),
}
WEIGHTS = {"source_accuracy":15, "art_direction":15, "composition":10,
           "motion_continuity":20, "material_spatial_quality":15, "lighting_camera":10,
           "typography":5, "technical_finish":10}
MAX_PRIVATE_BYTES = 256_000


def initialize(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS creative_case_imports(
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
            payload TEXT NOT NULL, sha256 TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(project_id,sha256));
        CREATE TABLE IF NOT EXISTS creative_learning_plans(
            id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
            payload TEXT NOT NULL, sha256 TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(project_id,sha256));
    """)


def is_compiled_task(db, task_id):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='production_stages'").fetchone():
        return False
    return bool(db.execute("""
        SELECT 1 FROM production_stages s JOIN production_batches b ON b.id=s.batch_id
        JOIN creative_learning_plans p ON p.project_id=b.project_id
        WHERE s.task_id=? AND b.request_key=? || p.sha256
    """, (task_id,BATCH_PREFIX)).fetchone())


def assess_rubric(rubric):
    """Validate a human auditor's explicit observation, not an automated vision result."""
    fields = {"scores","notes","coverage","visual_inspected","critical_issues"}
    if not isinstance(rubric,dict) or set(rubric)!=fields:
        raise ValueError("Supply exact rubric fields")
    scores,notes = rubric["scores"],rubric["notes"]
    if not isinstance(scores,dict) or set(scores)!=set(WEIGHTS):
        raise ValueError("All motion scoring dimensions required")
    if any(type(s) not in (int,float) or not 0<=s<=10 for s in scores.values()):
        raise ValueError("Scores must be finite numbers from 0 to 10")
    if not isinstance(notes,dict) or set(notes)!=set(WEIGHTS) or any(not text_ok(n,800) for n in notes.values()):
        raise ValueError("Every score requires a concrete observation")
    if type(rubric["visual_inspected"]) is not bool or not text_ok(rubric["coverage"],1600):
        raise ValueError("Explicit inspection attestation and coverage required")
    issues = rubric["critical_issues"]
    if not isinstance(issues,list) or len(issues)>20 or any(not text_ok(i,800) for i in issues):
        raise ValueError("Invalid critical issues")
    score = round(sum(scores[k]*w for k,w in WEIGHTS.items())/10,2)
    gate = ("blocked" if issues else "unverified" if not rubric["visual_inspected"]
            else "revise" if score<85 or min(scores.values())<7 else "pass")
    return {"protocol":PROTOCOL,"score":score,"gate":gate,
            "basis":"auditor_attestation_not_automated_vision","rubric":rubric}


class CreativeLearning:
    """Trusted local owner workflow; actor strings are not authentication."""
    def __init__(self,company):
        self.company,self.db = company,company.db

    def _project(self,actor,project):
        if actor!="owner":
            raise PermissionError("Local owner required")
        if not self.db.execute("SELECT 1 FROM projects WHERE id=?",(project,)).fetchone():
            raise KeyError(project)

    def import_case(self,actor,project,seed):
        """Import the v1 prototype seed without upgrading reported outcomes into evidence."""
        self._project(actor,project)
        if not isinstance(seed,dict) or seed.get("schema_version")!=1:
            raise ValueError("Expected original v1 seed")
        if not isinstance(seed.get("case"),dict) or not text_ok(seed["case"].get("id"),200):
            raise ValueError("Case identity required")
        rules=seed.get("principles")
        if not isinstance(rules,list) or len(rules)>100:
            raise ValueError("Invalid principles")
        for rule in rules:
            if not isinstance(rule,dict) or not all(text_ok(rule.get(k),2000) for k in ("id","scope","status","rule","check")):
                raise ValueError("Invalid imported rule")
            if not isinstance(rule.get("tags"),list) or len(rule["tags"])>32 or any(not text_ok(t,100) for t in rule["tags"]):
                raise ValueError("Invalid rule tags")
        payload={"protocol":PROTOCOL,"visibility":"private_local_project",
                 "evidence_status":"historical_unverified","seed":seed}
        raw=canonical(payload)
        if len(raw.encode())>MAX_PRIVATE_BYTES:
            raise ValueError("Private import exceeds size limit")
        sha=digest(payload)
        with self.company._transaction():
            old=self.db.execute("SELECT id FROM creative_case_imports WHERE project_id=? AND sha256=?",
                                (project,sha)).fetchone()
            if old:
                return old["id"]
            ident=uuid4().hex
            self.db.execute("INSERT INTO creative_case_imports(id,project_id,payload,sha256) VALUES(?,?,?,?)",
                            (ident,project,raw,sha))
            return ident

    def local_case(self,actor,project,case):
        self._project(actor,project)
        row=self.db.execute("SELECT * FROM creative_case_imports WHERE id=? AND project_id=?",
                            (case,project)).fetchone()
        if not row:
            raise KeyError(case)
        payload=json.loads(row["payload"])
        if digest(payload)!=row["sha256"]:
            raise ValueError("Case integrity mismatch")
        return payload

    def compile(self,actor,project,brief,families,*,local_case=None):
        """Freeze neutral practices and brief; optionally inspect private guidance locally.

        The local case is never written to the provider-facing plan or production batch.
        """
        self._project(actor,project)
        if not text_ok(brief,650):
            raise ValueError("Provide a concise brief (up to 650 UTF-8 bytes)")
        if not isinstance(families,list) or not families or any(f not in FAMILIES for f in families) or len(set(families))!=len(families):
            raise ValueError("Select distinct supported motion families")
        families=sorted(families)
        keys=list(dict.fromkeys((*COMMON,*(r for f in families for r in DOMAIN[f]))))
        practices=[{"id":k,"instruction":PRACTICES[k],"status":"production_guideline"} for k in keys]
        batch_brief=brief.strip()+"\nProduction requirements:\n"+"\n".join("- "+p["instruction"] for p in practices)
        if len(batch_brief)>2000:
            raise ValueError("Compiled brief exceeds production limit; shorten brief or narrow families")
        plan={"protocol":PROTOCOL,"project":project,"brief":brief.strip(),"families":families,
              "practices":practices,"batch_brief":batch_brief,"status":"preproduction_only"}
        sha=digest(plan)
        private=None
        if local_case is not None:
            imported=self.local_case(actor,project,local_case)
            seed=imported["seed"]
            scopes={"universal","motion"}
            if any(f in families for f in ("material_cinematics","spatial_product_presentation")):
                scopes.add("cgi")
            if "interface_choreography" in families:
                scopes.add("ui_motion")
            rules=[r for r in seed["principles"] if r["scope"] in scopes]
            case_specific=[r for r in seed["principles"] if r["status"]=="project_specific"]
            private={"case":seed["case"],"evidence_status":imported["evidence_status"],
                     "historical_guidelines":[r for r in rules if r["status"] in ("owner_directive","project_specific")],
                     "unvalidated_hypotheses":[r for r in rules if r["status"]=="candidate"],
                     "case_specific_requirements_for_separate_review":case_specific,
                     "warning":"Historical guidance remains local and is not validated or queued."}
        with self.company._transaction():
            old=self.db.execute("SELECT id FROM creative_learning_plans WHERE project_id=? AND sha256=?",
                                (project,sha)).fetchone()
            ident=old["id"] if old else uuid4().hex
            if not old:
                self.db.execute("INSERT INTO creative_learning_plans(id,project_id,payload,sha256) VALUES(?,?,?,?)",
                                (ident,project,canonical(plan),sha))
        result={"id":ident,"sha256":sha,"plan":plan}
        if private is not None:
            result["local_only_reference"]=private
        return result

    def enqueue(self,actor,project,plan_id,sha,*,authorize_brief_disclosure=False):
        """Reuse existing reviewed preproduction DAG; no provider call on enqueue."""
        self._project(actor,project)
        if authorize_brief_disclosure is not True:
            raise PermissionError("Explicit approval required: brief and existing project context may reach a configured provider")
        row=self.db.execute("SELECT * FROM creative_learning_plans WHERE project_id=? AND id=?",
                            (project,plan_id)).fetchone()
        if not row:
            raise KeyError(plan_id)
        plan=json.loads(row["payload"])
        if digest(plan)!=row["sha256"] or sha!=row["sha256"]:
            raise ValueError("Approve exact unchanged plan digest")
        from .batch import BatchProduction
        return BatchProduction(self.company).create(actor,project,BATCH_PREFIX+sha,plan["batch_brief"],1)


def main():
    from .core import CompanyOS
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    sub=parser.add_subparsers(dest="command",required=True)
    imp=sub.add_parser("import-case")
    imp.add_argument("--project",required=True)
    imp.add_argument("--seed",required=True)
    comp=sub.add_parser("compile")
    comp.add_argument("--project",required=True)
    comp.add_argument("--brief-file",required=True)
    comp.add_argument("--family",choices=FAMILIES,action="append",required=True)
    comp.add_argument("--local-case")
    launch=sub.add_parser("enqueue")
    launch.add_argument("--project",required=True)
    launch.add_argument("--plan",required=True)
    launch.add_argument("--sha256",required=True)
    launch.add_argument("--authorize-brief-disclosure",action="store_true")
    args=parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        service=CreativeLearning(company)
        if args.command=="import-case":
            path=Path(args.seed)
            if path.stat().st_size>MAX_PRIVATE_BYTES:
                raise ValueError("Private import exceeds size limit")
            result={"case_id":service.import_case("owner",args.project,json.loads(path.read_text(encoding="utf-8")))}
        elif args.command=="compile":
            result=service.compile("owner",args.project,Path(args.brief_file).read_text(encoding="utf-8"),
                                   args.family,local_case=args.local_case)
        else:
            result={"batch":service.enqueue("owner",args.project,args.plan,args.sha256,
                                            authorize_brief_disclosure=args.authorize_brief_disclosure)}
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
