import json
import unittest
from unittest.mock import Mock

from ai_office.core import CompanyOS
from ai_office.budget import BudgetLedger
from ai_office.jobs import JobQueue
from ai_office.gateway import Gateway, Reply
from ai_office.model_router import ModelRouter
from ai_office.worker import execute_one


class RouterTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","Pilot")
        self.q=JobQueue(self.c)
        self.b=BudgetLedger(self.c)
        self.b.configure("owner",self.p,1000000,10000)
        self.r=ModelRouter(self.c)
        self.r.configure("owner",self.p,"engineer","markdown",min_samples=3,min_pass_bp=6000)
        self.r.model("owner",self.p,"engineer","markdown","openrouter","a",resolved_model="a",bootstrap=True)
        self.r.model("owner",self.p,"engineer","markdown","openrouter","b",resolved_model="b")

    def job(self,project=None,actor="engineer"):
        task=self.c.create_task("owner","Draft",actor,project_id=project or self.p,require_artifact=True)
        return task,self.q.enqueue(task)

    def sample(self,model,accepted,cost=.001,project=None):
        task,job=self.job(project)
        mock=Mock()
        mock.complete.return_value=Reply(model,"# Draft",10,5,cost)
        result=execute_one(self.q,Gateway(mock,provider_name="openrouter"),"engineer",model,
                           budget=self.b,job_id=job)
        self.c.review("auditor",task,accepted,"Fixture review",submission=result["submission"])
        if accepted:
            self.c.approve("owner",task)
        return result

    def test_bootstrap_and_no_permission(self):
        _,job=self.job()
        p=self.r.plan("auditor",job)
        self.assertEqual(p["selected"]["model"],"a")
        self.assertEqual(p["selected"]["state"],"unproven")
        with self.assertRaises(PermissionError):
            self.r.execute("owner",job)
        with self.assertRaises(PermissionError):
            self.r.plan("engineer",job)
        self.assertEqual(self.c.db.execute("SELECT status FROM work_jobs WHERE id=?",(job,)).fetchone()[0],"queued")

    def test_quality_then_cost_and_known_bad_bootstrap(self):
        for _ in range(3):
            self.sample("a",True,.002)
            self.sample("b",True,.001)
        _,job=self.job()
        self.assertEqual(self.r.plan("owner",job)["selected"]["model"],"b")
        for _ in range(3):
            self.sample("b",False)
        self.assertEqual(self.r.plan("owner",job)["selected"]["model"],"a")
        for _ in range(3):
            self.sample("a",False)
        self.assertEqual(self.r.plan("owner",job)["reason"],"no_qualified_or_bootstrap_route")

    def test_isolation_and_corruption(self):
        samples=[self.sample("b",True) for _ in range(3)]
        self.c.db.execute("UPDATE submissions SET content=? WHERE id=?",(b"changed",samples[0]["submission"]))
        _,job=self.job()
        p=self.r.plan("owner",job)
        self.assertEqual(p["selected"]["model"],"a")
        self.assertEqual(next(r for r in p["routes"] if r["model"]=="b")["samples"],2)
        other=self.c.create_project("owner","Other")
        _,job2=self.job(other)
        self.assertEqual(self.r.plan("owner",job2)["reason"],"policy_missing")
        _,job3=self.job(actor="designer")
        self.assertEqual(self.r.plan("owner",job3)["reason"],"policy_missing")

    def test_exact_job_and_frozen_decision(self):
        other=self.c.create_project("owner","Other")
        _,earlier=self.job(other)
        task,job=self.job()
        mock=Mock()
        mock.complete.return_value=Reply("a","# Draft",1,1,.001)
        result=self.r.execute("owner",job,allow_provider_calls=True,
            gateway_factory=lambda name:Gateway(mock,provider_name=name))
        self.assertEqual(result["task"],task)
        self.assertEqual(self.c.db.execute("SELECT status FROM work_jobs WHERE id=?",(earlier,)).fetchone()[0],"queued")
        payload=json.loads(self.c.db.execute("SELECT payload FROM events WHERE task_id=? AND kind='work.routed'",(task,)).fetchone()[0])
        self.assertEqual(payload["decision"]["selected"]["model"],"a")
        mock.complete.assert_called_once()

    def test_budget_and_route_recheck(self):
        _,job=self.job()
        mock=Mock()
        def factory(name):
            self.r.model("owner",self.p,"engineer","markdown","openrouter","a",resolved_model="a",enabled=False)
            return Gateway(mock,provider_name=name)
        with self.assertRaises(ValueError):
            self.r.execute("owner",job,allow_provider_calls=True,gateway_factory=factory)
        mock.complete.assert_not_called()
        self.r.model("owner",self.p,"engineer","markdown","openrouter","a",resolved_model="a",bootstrap=True)
        self.b.configure("owner",self.p,1,1)
        # A reservation can fit initially; simulate exhausted budget with another settled call.
        self.sample("a",True,.001)
        self.assertEqual(self.r.plan("owner",job)["reason"],"budget_blocked")

    def test_resolved_model_mismatch_is_charged_not_submitted(self):
        task,job=self.job()
        mock=Mock()
        mock.complete.return_value=Reply("unexpected","# Draft",1,1,.001)
        with self.assertRaises(ValueError):
            self.r.execute("owner",job,allow_provider_calls=True,
                           gateway_factory=lambda name:Gateway(mock,provider_name=name))
        self.assertEqual(self.c.task(task)["state"],"queued")
        self.assertEqual(self.b.status("owner",self.p)["spent"],1000)
        mock.complete.assert_called_once()
