import json
import unittest
from unittest.mock import Mock

from ai_office.batch import BatchProduction
from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, Reply
from ai_office.render_queue import RenderQueue
from ai_office.worker import execute_one


SCENE = {"seconds":1,"objects":[{"shape":"cube","position":[0,0,0],"scale":[1,1,1],"color":[.5,.5,.5],"spin":1}]}


class ScenePipelineTests(unittest.TestCase):
    def setUp(self):
        self.c = CompanyOS()
        self.addCleanup(self.c.close)
        project = self.c.create_project("owner","Media")
        self.batch = BatchProduction(self.c)
        self.id = self.batch.create("owner",project,"order","Product preview",1)

    def approve(self, task, version):
        self.c.review("auditor",task,True,"Reviewed",submission=version)
        self.c.approve("owner",task)

    def preproduction(self):
        for role, content in (("designer",b"Concept"),("designer",b"Script"),("engineer",b"Storyboard")):
            job,task,_ = self.batch.queue.claim(role,"fixture","fixture")
            self.approve(task["id"],self.batch.queue.complete(job["id"],content,{}))

    def test_extension_idempotent_and_blocked(self):
        with self.assertRaises(PermissionError):
            self.batch.extend_scenes("engineer",self.id)
        ids = self.batch.extend_scenes("owner",self.id)
        self.assertEqual(ids,self.batch.extend_scenes("owner",self.id))
        status = self.batch.status("owner",self.id)
        self.assertEqual(len(status["stages"]),4)
        self.assertTrue(status["stages"][-1]["blocked"])
        self.assertEqual(RenderQueue(self.c).enqueue_batch("owner",self.id),[])

    def test_structured_handoff_to_render(self):
        scene_task = self.batch.extend_scenes("owner",self.id)[0]
        self.preproduction()
        provider = Mock()
        provider.complete.return_value = Reply("model",json.dumps(SCENE),10,8)
        result = execute_one(self.batch.queue,Gateway(provider),"engineer","model")
        self.assertEqual(result["task"],scene_task)
        self.assertIn("ONLY a JSON object",provider.complete.call_args.args[0].system)
        prompt = json.loads(provider.complete.call_args.args[0].prompt)
        self.assertEqual(prompt["approved_upstream"][0]["text"],"Storyboard")
        data = self.c.read_artifact("auditor",scene_task,result["submission"])
        self.assertEqual(json.loads(data),SCENE)
        render = RenderQueue(self.c)
        self.assertEqual(render.enqueue_batch("owner",self.id),[])
        self.approve(scene_task,result["submission"])
        jobs = render.enqueue_batch("owner",self.id)
        self.assertEqual(len(jobs),1)
        self.assertEqual(render.enqueue_batch("owner",self.id),jobs)
        self.assertEqual(render.claim("owner")[2],SCENE)

    def test_invalid_model_scene_fails_closed(self):
        task = self.batch.extend_scenes("owner",self.id)[0]
        self.preproduction()
        provider = Mock()
        provider.complete.return_value = Reply("model",'{"script":"untrusted"}',10,8)
        with self.assertRaises(ValueError):
            execute_one(self.batch.queue,Gateway(provider),"engineer","model")
        self.assertEqual(self.c.task(task)["state"],"queued")
        self.assertEqual(RenderQueue(self.c).enqueue_batch("owner",self.id),[])
