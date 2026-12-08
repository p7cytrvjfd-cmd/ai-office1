import hashlib
import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from ai_office.core import CompanyOS
from ai_office.budget import BudgetLedger
from ai_office.gateway import Gateway, Reply
from ai_office.jobs import JobQueue
from ai_office.model_router import ModelRouter
from ai_office.orchestrator import Orchestrator
from ai_office.render_queue import RenderQueue
from ai_office.research_scheduler import ResearchScheduler

SCENE={"seconds":1,"objects":[{"shape":"cube","position":[0,0,0],"scale":[1,1,1],
                             "color":[.5,.5,.5],"spin":1}]}


class DispatchTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","Pilot")
        self.other=self.c.create_project("owner","Other")
        self.q=JobQueue(self.c)
        self.r=ModelRouter(self.c)
        self.r.configure("owner",self.p,"engineer","markdown",min_samples=3,min_pass_bp=6000)
        self.r.model("owner",self.p,"engineer","markdown","openrouter","fixture",resolved_model="fixture",bootstrap=True)
        BudgetLedger(self.c).configure("owner",self.p,10000,1000)
        self.d=Orchestrator(self.c)
        self.provider=Mock()
        self.provider.complete.return_value=Reply("fixture","# Draft",1,1,.001)

    def job(self,project=None):
        task=self.c.create_task("owner","Draft","engineer",project_id=project or self.p,require_artifact=True)
        return task,self.q.enqueue(task)

    def scene(self,project):
        task=self.c.create_task("owner","Scene","engineer",project_id=project,require_artifact=True)
        self.c.start("engineer",task)
        version=self.c.submit_artifact("engineer",task,json.dumps(SCENE).encode())
        self.c.review("auditor",task,True,"Fixture",submission=version)
        self.c.approve("owner",task)
        return RenderQueue(self.c).enqueue("owner",task,version)

    def step(self,**kwargs):
        return self.d.step("owner",self.p,gateway_factory=lambda name:Gateway(self.provider,provider_name=name),**kwargs)

    def test_plan_is_read_only_and_permission_gate(self):
        task,job=self.job()
        before=self.c.db.total_changes
        self.assertEqual(self.d.plan("auditor",self.p)["identity"],job)
        self.assertEqual(self.c.db.total_changes,before)
        self.assertEqual(self.step()["reason"],"provider_permission_required")
        self.assertEqual(self.d.history("owner",self.p)["steps"],[])
        self.provider.complete.assert_not_called()
        with self.assertRaises(PermissionError):
            self.d.step("engineer",self.p,allow_provider_calls=True)

    def test_exact_project_and_review_gate(self):
        _,other=self.job(self.other)
        task,job=self.job()
        result=self.step(allow_provider_calls=True)
        self.assertEqual(result["identity"],job)
        self.assertEqual(result["state"],"completed")
        self.assertEqual(self.c.task(task)["state"],"review")
        self.assertEqual(self.c.db.execute("SELECT status FROM work_jobs WHERE id=?",(other,)).fetchone()[0],"queued")
        self.assertEqual(self.d.history("owner",self.other)["steps"],[])
        self.assertTrue(self.d.history("owner",self.p)["steps"][0]["plan_intact"])
        self.assertEqual(self.d.plan("owner",self.p)["reviews"][0]["id"],task)
        self.provider.complete.assert_called_once()

    def test_render_scope_priority_and_explicit_permission(self):
        other=self.scene(self.other)
        job=self.scene(self.p)
        task,work=self.job()
        self.assertEqual(self.d.plan("owner",self.p)["identity"],work)
        self.step(allow_provider_calls=True)
        self.assertEqual(self.step()["reason"],"render_permission_required")
        def fake_render(scene,path,**kwargs):
            video=b"fixture"
            Path(path).write_bytes(video)
            return {"sha256":hashlib.sha256(video).hexdigest(),"bytes":len(video),
                    "scene_sha256":hashlib.sha256(json.dumps(scene,sort_keys=True).encode()).hexdigest(),
                    "codec":"h264","fps":24,"width":960,"height":540,"duration":1}
        with patch("ai_office.render_queue.render",side_effect=fake_render):
            result=self.step(allow_render=True)
        self.assertEqual(result["identity"],job)
        queue=RenderQueue(self.c)
        self.assertEqual(queue.status("owner",job)["state"],"review")
        self.assertEqual(queue.status("owner",other)["state"],"queued")

    def test_research_global_production_priority(self):
        scheduler=ResearchScheduler(self.c)
        scheduler.configure("owner",self.p,interval_seconds=60,daily_ticks=2)
        scheduler.enable("owner",self.p,True)
        self.job(self.other)
        self.assertEqual(self.step()["reason"],"production_tasks")
        self.provider.complete.assert_not_called()

    def test_bounded_run_and_offline_scheduler(self):
        scheduler=ResearchScheduler(self.c)
        scheduler.configure("owner",self.p,interval_seconds=60,daily_ticks=2,public_query="evaluation")
        scheduler.enable("owner",self.p,True)
        run=self.d.run("owner",self.p,max_steps=20)
        self.assertEqual(len(run["steps"]),1)
        self.assertEqual(run["steps"][0]["result"]["state"],"idle")
        with self.assertRaises(ValueError):
            self.d.run("owner",self.p,max_steps=21)

    def test_failure_stops_run_and_no_automatic_retry(self):
        task,job=self.job()
        self.provider.complete.side_effect=RuntimeError("fixture error")
        result=self.d.run("owner",self.p,max_steps=5,allow_provider_calls=True,
                          gateway_factory=lambda name:Gateway(self.provider,provider_name=name))
        self.assertEqual(len(result["steps"]),1)
        self.assertEqual(result["steps"][0]["state"],"failed")
        self.assertEqual(self.step(allow_provider_calls=True)["reason"],"billing_review_required")
        self.provider.complete.assert_called_once()

    def test_recovery_does_not_release_downstream_claim(self):
        task,job=self.job()
        self.q.claim("engineer","openrouter","fixture",job_id=job)
        self.c.db.execute("""
            INSERT INTO dispatch_steps(id,project_id,action,plan,plan_digest,state)
            VALUES('stuck',?,'specialist','{}','fixture','running')
        """,(self.p,))
        self.assertEqual(self.d.plan("owner",self.p)["reason"],"dispatcher_in_progress")
        with self.assertRaises(PermissionError):
            self.d.recover("owner","stuck",process_stopped=False)
        self.d.recover("owner","stuck",process_stopped=True)
        self.assertEqual(self.d.plan("owner",self.p)["reason"],"active_work_jobs")
        self.provider.complete.assert_not_called()
