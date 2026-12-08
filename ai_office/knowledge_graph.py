"""Project-scoped, read-only provenance graph of recorded organizational knowledge."""
import argparse
from collections import deque
from contextlib import closing, nullcontext
import hashlib
import json

from .skills import digest

MAX_NODES = 3000
MAX_EDGES = 12000


class Projection:
    def __init__(self):
        self.nodes = {}
        self.edges = []
        self._seen = set()

    def node(self, kind, identity, label, **data):
        key = f"{kind}/{identity}"
        if key not in self.nodes:
            if len(self.nodes) >= MAX_NODES:
                raise ValueError("Project graph exceeds pilot node limit")
            self.nodes[key] = {"id": key, "kind": kind, "title": str(label)[:200], "data": data}
        return key

    def edge(self, source, target, relation, table, identity):
        # Missing endpoints indicate invalid or out-of-scope relations, not permission to load them.
        if source not in self.nodes or target not in self.nodes:
            return
        key = (source, target, relation, table, str(identity))
        if key in self._seen:
            return
        if len(self.edges) >= MAX_EDGES:
            raise ValueError("Project graph exceeds pilot edge limit")
        self._seen.add(key)
        self.edges.append({"source":source,"target":target,"relation":relation,
                           "provenance":{"table":table,"record":str(identity)}})

    def result(self, project):
        return {"project":project,"nodes":list(self.nodes.values()),"edges":self.edges,
                "origin":"recorded_project_relations","node_count":len(self.nodes),"edge_count":len(self.edges)}


def _valid_artifact(company, task, submission, expected):
    try:
        return company._verified_artifact(task,submission)["digest"] == expected
    except (ValueError,KeyError):
        return False


def _build(company, project):
    db = company.db
    p = db.execute("SELECT id,name FROM projects WHERE id=?",(project,)).fetchone()
    if not p:
        raise KeyError(project)
    g = Projection()
    root = g.node("project",project,p["name"])
    tasks = db.execute("""
        SELECT t.id,t.goal,t.assignee,t.state,t.evidence FROM tasks t
        JOIN project_tasks x ON x.task_id=t.id WHERE x.project_id=? ORDER BY t.id
    """,(project,))
    for t in tasks:
        task = g.node("task",t["id"],t["goal"],state=t["state"])
        employee = g.node("employee",t["assignee"],t["assignee"])
        g.edge(root,task,"contains","project_tasks",t["id"])
        g.edge(employee,task,"assigned_to","tasks",t["id"])

    for row in db.execute("""
        SELECT d.task_id,d.prerequisite FROM task_dependencies d
        JOIN project_tasks x ON x.task_id=d.task_id WHERE x.project_id=?
        ORDER BY d.task_id,d.prerequisite
    """,(project,)):
        g.edge("task/"+row["task_id"],"task/"+row["prerequisite"],
               "depends_on","task_dependencies",row["task_id"]+":"+row["prerequisite"])

    for o in db.execute("SELECT * FROM memory_observations WHERE project_id=? ORDER BY event_seq",(project,)):
        task = "task/"+o["task_id"]
        if task not in g.nodes:
            continue
        intact = _valid_artifact(company,o["task_id"],o["submission"],o["digest"])
        artifact = g.node("artifact",o["submission"],"Evidence version",sha256=o["digest"],intact=intact)
        obs = g.node("observation",o["event_seq"],o["kind"],outcome=o["kind"],intact=intact)
        g.edge(task,artifact,"submitted_version","submissions",o["submission"])
        g.edge(obs,artifact,"observed_version","memory_observations",o["event_seq"])
        g.edge(obs,task,"observed_task","memory_observations",o["event_seq"])

    memories = db.execute("SELECT * FROM memory_records WHERE project_id=? ORDER BY id",(project,)).fetchall()
    for m in memories:
        source = g.nodes.get("observation/"+str(m["source_event"]))
        intact = bool(source and source["data"]["intact"])
        node = g.node("memory",m["id"],m["title"],category=m["kind"],state=m["state"],
                      source_intact=intact,usable=m["state"]=="approved" and intact)
        g.edge(node,"observation/"+str(m["source_event"]),"derived_from","memory_records",m["id"])
        g.edge("employee/"+m["specialist"],node,"scoped_memory","memory_records",m["id"])
    for m in memories:
        if m["previous"]:
            g.edge("memory/"+m["id"],"memory/"+m["previous"],"revises","memory_records",m["id"])

    skills = db.execute("SELECT * FROM skills WHERE project_id=? ORDER BY id",(project,))
    for s in skills:
        skill = g.node("skill",s["id"],s["name"],generation=s["generation"])
        employee = g.node("employee",s["specialist"],s["specialist"])
        g.edge(root,skill,"contains","skills",s["id"])
        g.edge(employee,skill,"scoped_skill","skills",s["id"])
        versions = db.execute("SELECT * FROM skill_versions WHERE skill_id=? ORDER BY id",(s["id"],)).fetchall()
        for v in versions:
            source = g.nodes.get("observation/"+str(v["source_event"]))
            intact = digest(v["practice"]) == v["digest"] and (
                v["source_event"] is None or bool(source and source["data"]["intact"]))
            version = g.node("version",v["id"],"Practice version",active=v["id"]==s["active_version"],
                             intact=intact,sha256=v["digest"])
            g.edge(skill,version,"has_version","skill_versions",v["id"])
            if v["source_event"] is not None:
                g.edge(version,"observation/"+str(v["source_event"]),"motivated_by","skill_versions",v["id"])
        for v in versions:
            if v["parent"]:
                g.edge("version/"+v["id"],"version/"+v["parent"],"revises","skill_versions",v["id"])
        if s["active_version"]:
            g.edge(skill,"version/"+s["active_version"],"active_version","skills",s["id"])

        for trial in db.execute("SELECT * FROM skill_trials WHERE skill_id=? ORDER BY id",(s["id"],)):
            try:
                plan_intact = digest(json.loads(trial["plan"])) == trial["plan_digest"]
                outcome = json.loads(trial["outcome"]) if trial["outcome"] else None
            except (ValueError,TypeError):
                plan_intact,outcome = False,None
            report_intact = bool(trial["report_submission"] and _valid_artifact(
                company,trial["report_task"],trial["report_submission"],trial["report_digest"]))
            node = g.node("trial",trial["id"],"Paired experiment",plan_intact=plan_intact,
                          report_intact=report_intact,reported_eligible=outcome.get("eligible") if isinstance(outcome,dict) else None)
            g.edge(skill,node,"evaluated_by","skill_trials",trial["id"])
            for side in ("baseline","challenger"):
                g.edge(node,"version/"+trial[side],side,"skill_trials",trial["id"])
            if trial["report_task"]:
                g.edge(node,"task/"+trial["report_task"],"report_task","skill_trials",trial["id"])
            experiment = db.execute("SELECT task_id,submission,evidence,evidence_sha256 FROM scene_experiments WHERE trial_id=?",
                                    (trial["id"],)).fetchone()
            if experiment:
                try:
                    intact = digest(json.loads(experiment["evidence"]))==experiment["evidence_sha256"]
                except (ValueError,TypeError):
                    intact = False
                measurement = g.node("experiment",trial["id"],"Offline scene checks",evidence_intact=intact,
                                     origin="offline_checks_of_operator_supplied_outputs")
                g.edge(node,measurement,"measured_by","scene_experiments",trial["id"])
                g.edge(measurement,"task/"+experiment["task_id"],"report_task","scene_experiments",trial["id"])

    for source in db.execute("SELECT * FROM research_sources WHERE project_id=? ORDER BY id",(project,)):
        try:
            snapshot = json.loads(source["snapshot"])
            intact = digest(snapshot)==source["sha256"]
            label = snapshot["repository"] if intact else "Invalid research metadata"
        except (ValueError,TypeError,KeyError):
            snapshot,intact,label = {},False,"Invalid research metadata"
        node = g.node("research",source["id"],label,state=source["state"],intact=intact,
                      revision=snapshot.get("revision") if intact else None,origin=source["origin"])
        g.edge(root,node,"research_candidate","research_sources",source["id"])
        for h in db.execute("SELECT * FROM research_hypotheses WHERE source_id=? ORDER BY id",(source["id"],)):
            if "skill/"+h["skill_id"] not in g.nodes or "version/"+h["candidate"] not in g.nodes:
                continue
            hypothesis = g.node("hypothesis",h["id"],"Research hypothesis",state="proposed")
            g.edge(hypothesis,node,"references","research_hypotheses",h["id"])
            g.edge(hypothesis,"observation/"+str(h["source_event"]),"addresses","research_hypotheses",h["id"])
            g.edge(hypothesis,"version/"+h["candidate"],"proposes","research_hypotheses",h["id"])
    return g.result(project)


def graph(company, actor, project):
    if actor not in ("owner","auditor"):
        raise PermissionError("Owner or auditor required")
    # The portal already opens a read transaction; CLI gets a consistent transaction here.
    with (nullcontext() if company.db.in_transaction else company._transaction()):
        return _build(company,project)


def neighborhood(company, actor, project, center, depth=2):
    if type(depth) is not int or not 0<=depth<=4:
        raise ValueError("Graph depth must be 0–4")
    data = graph(company,actor,project)
    nodes = {n["id"]:n for n in data["nodes"]}
    if center not in nodes:
        raise KeyError(center)
    neighbors = {key:set() for key in nodes}
    for edge in data["edges"]:
        a,b = edge["source"],edge["target"]
        neighbors[a].add(b)
        neighbors[b].add(a)
    visited = {center}
    queue = deque([(center,0)])
    while queue:
        node,distance = queue.popleft()
        if distance >= depth:
            continue
        for adjacent in sorted(neighbors[node]):
            if adjacent not in visited:
                visited.add(adjacent)
                queue.append((adjacent,distance+1))
    selected = [n for n in data["nodes"] if n["id"] in visited]
    edges = [e for e in data["edges"] if e["source"] in visited and e["target"] in visited]
    return {**data,"center":center,"depth":depth,"nodes":selected,"edges":edges,
            "node_count":len(selected),"edge_count":len(edges)}


def main():
    from .core import CompanyOS
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db",required=True)
    parser.add_argument("--project",required=True)
    parser.add_argument("--center")
    parser.add_argument("--depth",type=int,default=2)
    args = parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        result = (neighborhood(company,"owner",args.project,args.center,args.depth)
                  if args.center else graph(company,"owner",args.project))
        print(json.dumps(result,ensure_ascii=False,indent=2))


if __name__=="__main__":
    main()
