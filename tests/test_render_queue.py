import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from ai_office.core import CompanyOS
from ai_office.render_queue import RenderQueue, execute_one

SCENE = {"seconds": 1, "objects": [{"shape":"cube","position":[0,0,0],"scale":[1,1,1],"color":[.5,.5,.5],"spin":1}]}
RAW = json.dumps(SCENE).encode()
# Fake video bytes only test state/metadata binding, not media decoding.
VIDEO = b"fixture bytes"
DIGEST = hashlib.sha256(VIDEO).hexdigest()
META = {"sha256":DIGEST,"bytes":len(VIDEO),
        "scene_sha256":hashlib.sha256(json.dumps(SCENE,sort_keys=True).encode()).hexdigest(),
        "codec":"h264","fps":24,"width":960,"height":540,"duration":1}


class RenderQueueTests(unittest.TestCase):
    def setUp(self):
        self.c = CompanyOS()
        self.addCleanup(self.c.close)
        self.q = RenderQueue(self.c)

    def scene(self, approve=True):
        task = self.c.create_task("owner","Scene","engineer",require_artifact=True)
        self.c.start("engineer",task)
        version = self.c.submit_artifact("engineer",task,RAW)
        if approve:
            self.c.review("auditor",task,True,"Scene reviewed",submission=version)
            self.c.approve("owner",task)
        return task, version

    def enqueue(self):
        return self.q.enqueue("owner",*self.scene())

    def test_approved_scene_only_and_idempotency(self):
        task, version = self.scene(False)
        with self.assertRaises(ValueError):
            self.q.enqueue("owner",task,version)
        self.c.review("auditor",task,True,"Reviewed",submission=version)
        self.c.approve("owner",task)
        with self.assertRaises(PermissionError):
            self.q.enqueue("engineer",task,version)
        job = self.q.enqueue("owner",task,version)
        self.assertEqual(self.q.enqueue("owner",task,version),job)

    def test_single_worker_retry_and_fencing(self):
        first, second = self.enqueue(), self.enqueue()
        job, token, _ = self.q.claim("owner")
        self.assertEqual(job,first)
        self.assertIsNone(self.q.claim("owner"))
        with self.assertRaises(ValueError):
            self.q.recover("owner",job,process_stopped=False)
        self.q.recover("owner",job,process_stopped=True)
        self.q.retry("owner",job)
        _, new, _ = self.q.claim("owner")
        self.assertNotEqual(token,new)
        with self.assertRaises(ValueError):
            self.q.complete("owner",job,token,VIDEO,META)
        self.q.fail("owner",job,new,"TestError")
        self.assertEqual(self.q.claim("owner")[0],second)

    def test_review_and_integrity(self):
        job = self.enqueue()
        _, token, _ = self.q.claim("owner")
        with self.assertRaises(ValueError):
            self.q.complete("owner",job,token,VIDEO,{**META,"sha256":"wrong"})
        self.q.complete("owner",job,token,VIDEO,META)
        with self.assertRaises(ValueError):
            self.q.approve("owner",job,DIGEST)
        with self.assertRaises(PermissionError):
            self.q.review("engineer",job,DIGEST,True,"OK")
        self.q.review("auditor",job,DIGEST,True,"Reviewed")
        self.q.approve("owner",job,DIGEST)
        self.assertEqual(self.q.status("owner",job)["state"],"completed")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/"video.mp4"
            self.q.export("owner",job,path)
            self.assertEqual(path.read_bytes(),VIDEO)
            with self.assertRaises(FileExistsError):
                self.q.export("owner",job,path)
        self.c.db.execute("UPDATE native_render_jobs SET video=? WHERE id=?",(b"tampered",job))
        with self.assertRaises(ValueError):
            self.q.export("owner",job,"unused.mp4")

    def test_worker_failure(self):
        job = self.enqueue()
        with patch("ai_office.render_queue.render",side_effect=FileNotFoundError):
            with self.assertRaises(FileNotFoundError):
                execute_one(self.q)
        self.assertEqual(self.q.status("owner",job)["state"],"failed")

    def test_quota(self):
        job = self.enqueue()
        _, token, _ = self.q.claim("owner")
        with patch("ai_office.render_queue.MAX_STORAGE",0):
            with self.assertRaises(ValueError):
                self.q.complete("owner",job,token,VIDEO,META)
        self.assertEqual(self.q.status("owner",job)["state"],"running")
