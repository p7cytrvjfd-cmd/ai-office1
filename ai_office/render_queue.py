"""Supervised native render queue, bound to approved scene submissions."""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path
import tempfile
from uuid import uuid4

from .core import CompanyOS
from .native_render import render, validate
from .creative_learning import assess_rubric, is_compiled_task

MAX_VIDEO = 64 * 1024 * 1024
MAX_STORAGE = 256 * 1024 * 1024


def scene_from_bytes(raw):
    if len(raw) > 65536:
        raise ValueError("Scene exceeds 64 KiB")
    return validate(json.loads(raw))


class RenderQueue:
    """Trusted local service; actor IDs are not authentication."""

    def __init__(self, company):
        self.company = company
        self.db = company.db
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS native_render_jobs(
                seq INTEGER PRIMARY KEY AUTOINCREMENT,
                id TEXT UNIQUE NOT NULL,
                task_id TEXT NOT NULL REFERENCES tasks(id),
                submission TEXT NOT NULL UNIQUE REFERENCES submissions(id),
                scene_digest TEXT NOT NULL,
                state TEXT NOT NULL,
                claim TEXT,
                error TEXT,
                video BLOB,
                video_digest TEXT,
                metadata TEXT,
                verdict TEXT
            );
            CREATE UNIQUE INDEX IF NOT EXISTS single_native_render
                ON native_render_jobs(state) WHERE state='running';
        """)

    def _job(self, job_id):
        row = self.db.execute("SELECT * FROM native_render_jobs WHERE id=?", (job_id,)).fetchone()
        if row is None:
            raise KeyError(job_id)
        return row

    def _scene(self, task_id, submission):
        task = self.company.task(task_id)
        if task["state"] != "completed" or task["evidence"] != submission or not self.company._requires_artifact(task_id):
            raise ValueError("Current scene must be independently reviewed and owner-approved")
        row = self.company._verified_artifact(task_id, submission)
        event = self.db.execute("""
            SELECT payload FROM events WHERE task_id=? AND actor='owner' AND kind='task.approved'
            ORDER BY seq DESC LIMIT 1
        """, (task_id,)).fetchone()
        approval = json.loads(event["payload"]) if event else {}
        if approval.get("submission") != submission or approval.get("sha256") != row["digest"]:
            raise ValueError("Scene does not match recorded approval")
        return scene_from_bytes(row["content"]), row["digest"]

    def enqueue(self, actor, task_id, submission):
        if actor != "owner":
            raise PermissionError("Owner must authorize render")
        with self.company._transaction():
            _, digest = self._scene(task_id, submission)
            old = self.db.execute("SELECT id FROM native_render_jobs WHERE submission=?", (submission,)).fetchone()
            if old:
                return old["id"]
            job = uuid4().hex
            self.db.execute("""
                INSERT INTO native_render_jobs(id,task_id,submission,scene_digest,state)
                VALUES(?,?,?,?,'queued')
            """, (job, task_id, submission, digest))
            self.company._event(task_id, actor, "render.queued", {"job": job, "scene": submission})
            return job

    def enqueue_batch(self, actor, batch_id):
        """Explicitly authorize the currently approved scenes of a known batch."""
        if actor != "owner":
            raise PermissionError("Owner must authorize batch rendering")
        if not self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='production_batches'").fetchone():
            raise KeyError(batch_id)
        if not self.db.execute("SELECT 1 FROM production_batches WHERE id=?", (batch_id,)).fetchone():
            raise KeyError(batch_id)
        rows = self.db.execute("""
            SELECT t.id,t.evidence FROM production_stages s JOIN tasks t ON t.id=s.task_id
            WHERE s.batch_id=? AND s.stage='scene' AND t.state='completed'
            ORDER BY s.item_no
        """, (batch_id,)).fetchall()
        # Each enqueue is independently durable and idempotent.
        return [self.enqueue(actor,row["id"],row["evidence"]) for row in rows]

    def claim(self, actor, *, job_id=None, project_id=None):
        if actor != "owner":
            raise PermissionError("Local operator required")
        with self.company._transaction():
            if self.db.execute("SELECT 1 FROM native_render_jobs WHERE state='running'").fetchone():
                return None
            for row in self.db.execute("""
                SELECT r.* FROM native_render_jobs r
                WHERE r.state='queued' AND (? IS NULL OR r.id=?)
                AND (? IS NULL OR EXISTS(SELECT 1 FROM project_tasks p
                     WHERE p.task_id=r.task_id AND p.project_id=?)) ORDER BY r.seq
            """,(job_id,job_id,project_id,project_id)).fetchall():
                try:
                    scene, digest = self._scene(row["task_id"], row["submission"])
                    if digest != row["scene_digest"]:
                        raise ValueError("Scene changed")
                except (ValueError, KeyError):
                    self.db.execute("UPDATE native_render_jobs SET state='failed',error='InvalidScene' WHERE id=?", (row["id"],))
                    self.company._event(row["task_id"], actor, "render.failed", {"job": row["id"], "error": "InvalidScene"})
                    continue
                token = uuid4().hex
                self.db.execute("UPDATE native_render_jobs SET state='running',claim=? WHERE id=?", (token, row["id"]))
                self.company._event(row["task_id"], actor, "render.claimed", {"job": row["id"]})
                return row["id"], token, scene
            return None

    def _running(self, job, token):
        row = self._job(job)
        if row["state"] != "running" or not token or row["claim"] != token:
            raise ValueError("Stale render claim")
        return row

    def complete(self, actor, job, token, video, metadata):
        """Trusted render worker only; metadata is checked against the scene."""
        if actor != "owner":
            raise PermissionError("Local operator required")
        if not isinstance(video, bytes) or not 0 < len(video) <= MAX_VIDEO:
            raise ValueError("Invalid video size")
        digest = hashlib.sha256(video).hexdigest()
        with self.company._transaction():
            row = self._running(job, token)
            scene, source = self._scene(row["task_id"], row["submission"])
            if source != row["scene_digest"]:
                raise ValueError("Scene changed")
            canonical = json.dumps(scene, sort_keys=True, allow_nan=False).encode()
            if (metadata.get("sha256") != digest or metadata.get("bytes") != len(video)
                    or metadata.get("scene_sha256") != hashlib.sha256(canonical).hexdigest()
                    or metadata.get("codec") != "h264" or metadata.get("fps") != 24
                    or metadata.get("width") != 960 or metadata.get("height") != 540
                    or type(metadata.get("duration")) not in (int, float)
                    or not abs(metadata["duration"] - scene["seconds"]) <= 0.1):
                raise ValueError("Render metadata does not match artifact and scene")
            used = self.db.execute("SELECT coalesce(sum(length(video)),0) FROM native_render_jobs").fetchone()[0]
            if used + len(video) > MAX_STORAGE:
                raise ValueError("Local render storage quota exceeded")
            # Do not persist temporary filesystem paths or arbitrary metadata.
            info = {k: metadata[k] for k in ("sha256","bytes","scene_sha256","codec","fps","width","height","duration")}
            self.db.execute("""
                UPDATE native_render_jobs SET state='review',claim=NULL,video=?,video_digest=?,metadata=?
                WHERE id=?
            """, (video, digest, json.dumps(info, allow_nan=False), job))
            self.company._event(row["task_id"], actor, "render.submitted", {"job": job, "sha256": digest, "bytes": len(video)})
            return digest

    def fail(self, actor, job, token, error):
        if actor != "owner":
            raise PermissionError("Local operator required")
        if not isinstance(error, str) or not 1 <= len(error) <= 100:
            raise ValueError("Invalid error label")
        with self.company._transaction():
            row = self._running(job, token)
            self.db.execute("UPDATE native_render_jobs SET state='failed',claim=NULL,error=? WHERE id=?", (error, job))
            self.company._event(row["task_id"], actor, "render.failed", {"job": job, "error": error})

    def recover(self, actor, job, *, process_stopped):
        """Operator must verify the old process ended before unlocking a crash."""
        if actor != "owner":
            raise PermissionError("Owner required")
        if process_stopped is not True:
            raise ValueError("Confirm that the previous render process has stopped")
        with self.company._transaction():
            row = self._job(job)
            if row["state"] != "running":
                raise ValueError("Only interrupted running jobs can be recovered")
            self.db.execute("UPDATE native_render_jobs SET state='failed',claim=NULL,error='Interrupted' WHERE id=?", (job,))
            self.company._event(row["task_id"], actor, "render.recovered", {"job": job})

    def retry(self, actor, job):
        if actor != "owner":
            raise PermissionError("Owner required")
        with self.company._transaction():
            row = self._job(job)
            if row["state"] != "failed":
                raise ValueError("Only failed jobs may be retried")
            _, digest = self._scene(row["task_id"], row["submission"])
            if digest != row["scene_digest"]:
                raise ValueError("Scene changed")
            self.db.execute("UPDATE native_render_jobs SET state='queued',error=NULL WHERE id=?", (job,))
            self.company._event(row["task_id"], actor, "render.retried", {"job": job})

    def _video(self, row):
        video = row["video"]
        if not video or hashlib.sha256(video).hexdigest() != row["video_digest"]:
            raise ValueError("Missing or damaged video")
        return video

    def review(self, actor, job, digest, accepted, reason, *, creative_rubric=None):
        if actor != "auditor":
            raise PermissionError("Independent auditor required")
        if type(accepted) is not bool or not isinstance(reason, str) or not 1 <= len(reason.strip()) <= 2000:
            raise ValueError("Explicit verdict and reason required")
        with self.company._transaction():
            row = self._job(job)
            if row["state"] != "review" or row["video_digest"] != digest:
                raise ValueError("Verdict must match current video")
            self._video(row)
            verdict = {"sha256": digest, "accepted": accepted, "reason": reason}
            assessment = assess_rubric(creative_rubric) if creative_rubric is not None else None
            if accepted and is_compiled_task(self.db,row["task_id"]) and assessment is None:
                raise ValueError("Compiled creative render requires structured visual review")
            if assessment is not None:
                if accepted and assessment["gate"]!="pass":
                    raise ValueError("Creative visual gate did not pass")
                verdict["creative_assessment"] = assessment
            self.db.execute("UPDATE native_render_jobs SET state=?,verdict=? WHERE id=?",
                            ("awaiting_owner" if accepted else "rejected", json.dumps(verdict), job))
            self.company._event(row["task_id"], actor, "render.reviewed", {"job": job, **verdict})

    def approve(self, actor, job, digest):
        if actor != "owner":
            raise PermissionError("Owner required")
        with self.company._transaction():
            row = self._job(job)
            if row["state"] != "awaiting_owner" or row["video_digest"] != digest:
                raise ValueError("Independent review of this video required")
            self._video(row)
            verdict = json.loads(row["verdict"])
            if verdict.get("accepted") is not True or verdict.get("sha256") != digest:
                raise ValueError("Verdict mismatch")
            self.db.execute("UPDATE native_render_jobs SET state='completed' WHERE id=?", (job,))
            self.company._event(row["task_id"], actor, "render.approved", {"job": job, "sha256": digest})

    def export(self, actor, job, path):
        if actor not in ("owner", "auditor"):
            raise PermissionError("Owner or auditor required")
        row = self._job(job)
        data = self._video(row)
        with Path(path).open("xb") as handle:
            handle.write(data)
        return row["video_digest"]

    def status(self, actor, job):
        if actor not in ("owner", "auditor"):
            raise PermissionError("Owner or auditor required")
        row = dict(self._job(job))
        row.pop("video")
        row.pop("claim")
        for key in ("metadata", "verdict"):
            row[key] = json.loads(row[key]) if row[key] else None
        return row


def execute_one(queue, *, blender="blender", ffprobe="ffprobe", job_id=None, project_id=None):
    claimed = queue.claim("owner",job_id=job_id,project_id=project_id)
    if claimed is None:
        return None
    job, token, scene = claimed
    try:
        with tempfile.TemporaryDirectory(prefix="ordo-job-") as tmp:
            path = Path(tmp) / "video.mp4"
            metadata = render(scene, path, blender=blender, ffprobe=ffprobe)
            with path.open("rb") as handle:
                video = handle.read(MAX_VIDEO + 1)
            queue.complete("owner", job, token, video, metadata)
    except Exception as exc:
        queue.fail("owner", job, token, type(exc).__name__)
        raise
    return queue.status("owner", job)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True)
    sub = parser.add_subparsers(dest="command", required=True)
    enq = sub.add_parser("enqueue")
    enq.add_argument("--task", required=True)
    enq.add_argument("--submission", required=True)
    batch = sub.add_parser("enqueue-batch")
    batch.add_argument("--batch", required=True)
    run = sub.add_parser("run-one")
    run.add_argument("--allow-render", required=True, action="store_true")
    run.add_argument("--blender", default="blender")
    run.add_argument("--ffprobe", default="ffprobe")
    for name in ("status", "retry", "recover", "export", "review", "approve"):
        p = sub.add_parser(name)
        p.add_argument("--job", required=True)
        if name == "recover":
            p.add_argument("--process-stopped", required=True, action="store_true")
        if name == "export":
            p.add_argument("--output", required=True)
        if name in ("review", "approve"):
            p.add_argument("--sha256", required=True)
        if name == "review":
            p.add_argument("--verdict", choices=("accept","reject"), required=True)
            p.add_argument("--reason", required=True)
            p.add_argument("--creative-review-file")
    args = parser.parse_args()
    with closing(CompanyOS(args.db)) as company:
        queue = RenderQueue(company)
        if args.command == "enqueue":
            job = queue.enqueue("owner", args.task, args.submission)
        elif args.command == "enqueue-batch":
            print(json.dumps({"jobs":queue.enqueue_batch("owner",args.batch)},indent=2))
            return
        elif args.command == "run-one":
            print(json.dumps(execute_one(queue, blender=args.blender, ffprobe=args.ffprobe), indent=2))
            return
        else:
            job = args.job
            if args.command == "retry":
                queue.retry("owner", job)
            elif args.command == "recover":
                queue.recover("owner", job, process_stopped=args.process_stopped)
            elif args.command == "export":
                queue.export("owner", job, args.output)
            elif args.command == "review":
                # The trusted local operator records a separately obtained auditor verdict.
                queue.review("auditor", job, args.sha256, args.verdict == "accept", args.reason,
                             creative_rubric=(json.loads(Path(args.creative_review_file).read_text(encoding="utf-8"))
                                              if args.creative_review_file else None))
            elif args.command == "approve":
                queue.approve("owner", job, args.sha256)
        print(json.dumps(queue.status("owner", job), indent=2))


if __name__ == "__main__":
    main()
