"""Owner-authorized, durable production batches; text preproduction only."""
import argparse
from contextlib import closing
import json
from uuid import uuid4

from .core import CompanyOS
from .jobs import JobQueue


STAGES = (
    ("concept", "designer", "Write one distinct short video concept and hook. Specify audience, visual premise and differentiator."),
    ("script", "designer", "Expand the approved concept into a timed script, narration or on-screen text, shot descriptions and transitions."),
    ("storyboard", "engineer", "Translate the approved script into a shot-by-shot technical storyboard: durations, camera, objects, materials, lighting, motion and required assets. Do not execute a render."),
)
MAX_ITEMS = 100
SCENE_INSTRUCTION = (
    "Convert the approved storyboard into one bounded native Blender preview scene. "
    "Use only primitive geometry and the specified JSON contract. Do not claim to render. "
    "This is a technical approximation of one shot, not the complete video."
)


def is_scene_task(company, task_id):
    if not company.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='production_stages'").fetchone():
        return False
    return company.db.execute("SELECT 1 FROM production_stages WHERE task_id=? AND stage='scene'", (task_id,)).fetchone() is not None



class BatchProduction:
    """Internal control plane. Actor identity must be authenticated by the caller."""

    def __init__(self, company):
        self.company = company
        self.db = company.db
        self.queue = JobQueue(company)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS production_batches(
                id TEXT PRIMARY KEY, project_id TEXT NOT NULL REFERENCES projects(id),
                request_key TEXT NOT NULL, brief TEXT NOT NULL, item_count INTEGER NOT NULL,
                UNIQUE(project_id, request_key));
            CREATE TABLE IF NOT EXISTS production_stages(
                batch_id TEXT NOT NULL REFERENCES production_batches(id),
                item_no INTEGER NOT NULL, stage TEXT NOT NULL, stage_no INTEGER NOT NULL,
                task_id TEXT UNIQUE NOT NULL REFERENCES tasks(id),
                PRIMARY KEY(batch_id,item_no,stage_no));
        """)

    def create(self, actor, project_id, request_key, brief, count):
        """Compile and enqueue every text stage in one transaction, without inference."""
        if actor != "owner":
            raise PermissionError("Only owner may authorize a batch")
        if type(count) is not int or not 1 <= count <= MAX_ITEMS:
            raise ValueError("Batch size must be 1 to 100")
        if not isinstance(brief, str) or not 1 <= len(brief.strip()) <= 2000:
            raise ValueError("Supply a nonempty brief of at most 2000 characters")
        if not isinstance(request_key, str) or not 1 <= len(request_key.strip()) <= 128:
            raise ValueError("Supply a stable request key of at most 128 characters")
        brief, request_key = brief.strip(), request_key.strip()
        with self.company._transaction():
            existing = self.db.execute(
                "SELECT * FROM production_batches WHERE project_id=? AND request_key=?",
                (project_id, request_key)).fetchone()
            if existing:
                if existing["brief"] != brief or existing["item_count"] != count:
                    raise ValueError("Request key already belongs to different inputs")
                return existing["id"]
            if not self.db.execute("SELECT 1 FROM projects WHERE id=?", (project_id,)).fetchone():
                raise ValueError("Unknown project")
            batch_id = uuid4().hex
            self.db.execute("INSERT INTO production_batches VALUES(?,?,?,?,?)",
                            (batch_id, project_id, request_key, brief, count))
            for item in range(1, count + 1):
                previous = None
                for stage_no, (stage, assignee, instruction) in enumerate(STAGES, 1):
                    goal = f"Video {item}/{count} | {stage}\nBatch brief: {brief}\n{instruction}"
                    task = self.company._create_task(actor, goal, assignee,
                                                     require_artifact=True, project_id=project_id)
                    self.db.execute("INSERT INTO production_stages VALUES(?,?,?,?,?)",
                                    (batch_id, item, stage, stage_no, task))
                    if previous is not None:
                        self.company._add_dependency(actor, task, previous)
                    self.queue._enqueue(task)
                    self.company._event(task, actor, "production.stage_created",
                                        {"batch": batch_id, "item": item, "stage": stage})
                    previous = task
            return batch_id

    def extend_scenes(self, actor, batch_id):
        """Opt-in scene tasks for every item; existing preproduction batches stay compatible."""
        if actor != "owner":
            raise PermissionError("Only owner may authorize scene generation")
        with self.company._transaction():
            batch = self.db.execute("SELECT * FROM production_batches WHERE id=?", (batch_id,)).fetchone()
            if batch is None:
                raise KeyError(batch_id)
            storyboard = self.db.execute("""
                SELECT item_no,task_id FROM production_stages
                WHERE batch_id=? AND stage='storyboard' ORDER BY item_no
            """, (batch_id,)).fetchall()
            if len(storyboard) != batch["item_count"]:
                raise ValueError("Incomplete batch structure")
            results = []
            for item in storyboard:
                existing = self.db.execute("""
                    SELECT task_id FROM production_stages
                    WHERE batch_id=? AND item_no=? AND stage='scene'
                """, (batch_id,item["item_no"])).fetchone()
                if existing:
                    results.append(existing["task_id"])
                    continue
                goal = f"Video {item['item_no']}/{batch['item_count']} | scene\nBatch brief: {batch['brief']}\n{SCENE_INSTRUCTION}"
                task = self.company._create_task(actor, goal, "engineer",
                                                 require_artifact=True, project_id=batch["project_id"])
                self.db.execute("INSERT INTO production_stages VALUES(?,?,?,?,?)",
                                (batch_id,item["item_no"],"scene",len(STAGES)+1,task))
                self.company._add_dependency(actor,task,item["task_id"])
                self.queue._enqueue(task)
                self.company._event(task,actor,"production.stage_created",
                                    {"batch":batch_id,"item":item["item_no"],"stage":"scene"})
                results.append(task)
            return results

    def status(self, actor, batch_id):
        if actor not in ("owner", "auditor"):
            raise PermissionError("Batch overview requires owner or auditor")
        # Use one read transaction for a consistent overview.
        with self.company._transaction():
            row = self.db.execute("SELECT * FROM production_batches WHERE id=?", (batch_id,)).fetchone()
            if row is None:
                raise KeyError(batch_id)
            stages = [dict(r) for r in self.db.execute("""
                SELECT s.item_no,s.stage,s.stage_no,s.task_id,t.state,t.assignee,t.evidence,
                (SELECT status FROM work_jobs j WHERE j.task_id=t.id ORDER BY seq DESC LIMIT 1) AS job_status
                FROM production_stages s JOIN tasks t ON t.id=s.task_id
                WHERE s.batch_id=? ORDER BY s.item_no,s.stage_no
            """, (batch_id,))]
            totals = {}
            for stage in stages:
                stage["blocked"] = not self.company.dependencies_ready(stage["task_id"])
                state = stage["state"]
                totals[state] = totals.get(state, 0) + 1
            finished = sum(s["stage"] == STAGES[-1][0] and s["state"] == "completed" for s in stages)
            scenes = sum(s["stage"] == "scene" and s["state"] == "completed" for s in stages)
            return {**dict(row), "stage_counts": totals, "completed_storyboards": finished,
                    "completed_scenes": scenes, "stages": stages}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("--project", required=True)
    create.add_argument("--request-key", required=True)
    create.add_argument("--brief", required=True)
    create.add_argument("--count", type=int, required=True)
    extend = sub.add_parser("extend-scenes")
    extend.add_argument("--batch", required=True)
    status = sub.add_parser("status")
    status.add_argument("--batch", required=True)
    args = parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        production = BatchProduction(company)
        if args.command == "create":
            batch = production.create("owner", args.project, args.request_key, args.brief, args.count)
        else:
            batch = args.batch
            if args.command == "extend-scenes":
                production.extend_scenes("owner",batch)
        print(json.dumps(production.status("owner", batch), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
