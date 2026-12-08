import hashlib
import json
import unittest
from unittest.mock import Mock

from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, Reply
from ai_office.jobs import JobQueue
from ai_office.memory import Memory
from ai_office.skills import SkillRegistry, digest, evaluate
from ai_office.worker import execute_one


def case(n):
    return hashlib.sha256(str(n).encode()).hexdigest()


class SkillTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","UI")
        self.r=SkillRegistry(self.c)
        self.s=self.r.register("owner",self.p,"designer","Responsive layout",["responsive","layout"],"Check desktop")
        self.base=self.r.status("owner",self.s)["skill"]["active_version"]
        task=self.task("Responsive failure")
        self.c.start("designer",task)
        v=self.c.submit_artifact("designer",task,b"Overflow evidence")
        self.c.review("auditor",task,False,"Mobile overflow",submission=v)
        self.event=Memory(self.c).observations("owner",self.p)[0]["event_seq"]
        self.candidate=self.r.propose("designer",self.s,self.event,"Check desktop and mobile overflow")

    def task(self,goal="Responsive layout",project=None,actor="designer"):
        return self.c.create_task("owner",goal,actor,project_id=project or self.p,require_artifact=True)

    def plan(self,**kwargs):
        args=dict(training=[case(1)],holdout=[case(i) for i in (2,3,4)],min_wins=1,
                  max_total_micros=100,protocol="Same fixture runner and evaluator")
        args.update(kwargs)
        return self.r.plan("owner",self.s,self.candidate,**args)

    def report(self,plan,regression=False,critical=False):
        def result(passed,critical=False):
            return {"passed":passed,"critical":critical,"cost_micros":5}
        return {"plan_sha256":digest(plan),"cases":[
            {"case":c,"baseline":result(i!=0),"challenger":result(not (i==1 and (regression or critical)),i==1 and critical)}
            for i,c in enumerate(plan["holdout"])]}

    def approve_report(self,report,project=None):
        task=self.task("Benchmark report",project)
        self.c.start("designer",task)
        v=self.c.submit_artifact("designer",task,json.dumps(report).encode())
        self.c.review("auditor",task,True,"Reviewed external measurements",submission=v)
        self.c.approve("owner",task)
        return task,v

    def test_promote_and_rollback(self):
        trial,plan=self.plan()
        with self.assertRaises(ValueError):
            self.r.promote("owner",trial)
        self.assertTrue(self.r.record_report("owner",trial,*self.approve_report(self.report(plan)))["eligible"])
        with self.assertRaises(PermissionError):
            self.r.promote("designer",trial)
        self.r.promote("owner",trial)
        self.assertEqual(self.r.status("owner",self.s)["skill"]["active_version"],self.candidate)
        self.r.rollback("owner",self.s,"Regression")
        self.assertEqual(self.r.status("owner",self.s)["skill"]["active_version"],self.base)
        with self.assertRaises(ValueError):
            self.r.promote("owner",trial)

    def test_reject_regression_and_budget(self):
        trial,plan=self.plan(max_total_micros=10)
        report=self.report(plan,regression=True)
        result=self.r.record_report("owner",trial,*self.approve_report(report))
        self.assertFalse(result["eligible"])
        with self.assertRaises(ValueError):
            self.r.promote("owner",trial)
        self.assertEqual(self.r.status("owner",self.s)["skill"]["active_version"],self.base)

    def test_strict_paired_report(self):
        _,plan=self.plan()
        report=self.report(plan)
        report["cases"][1]["case"]=report["cases"][0]["case"]
        with self.assertRaises(ValueError):
            evaluate(plan,report)
        self.assertFalse(evaluate(plan,self.report(plan,critical=True))["eligible"])
        wrong=self.report(plan)
        wrong["plan_sha256"]="wrong"
        with self.assertRaises(ValueError):
            evaluate(plan,wrong)

    def test_holdout_disjointness_and_reuse(self):
        with self.assertRaises(ValueError):
            self.plan(training=[case(2)])
        self.plan()
        other=self.r.propose("owner",self.s,self.event,"Check layout twice")
        with self.assertRaises(ValueError):
            self.r.plan("owner",self.s,other,training=[],holdout=[case(2),case(5),case(6)],
                        min_wins=1,max_total_micros=100,protocol="Frozen")

    def test_cross_project_report_and_corruption(self):
        trial,plan=self.plan()
        other=self.c.create_project("owner","Other")
        with self.assertRaises(ValueError):
            self.r.record_report("owner",trial,*self.approve_report(self.report(plan),other))
        task,v=self.approve_report(self.report(plan))
        self.r.record_report("owner",trial,task,v)
        self.c.db.execute("UPDATE submissions SET content=? WHERE id=?",(b"changed",v))
        with self.assertRaises(ValueError):
            self.r.promote("owner",trial)

    def test_worker_uses_only_active_scoped_practice(self):
        q=JobQueue(self.c)
        provider=Mock()
        provider.complete.return_value=Reply("fixture","# Draft",1,1)
        target=self.task()
        job=q.enqueue(target)
        execute_one(q,Gateway(provider),"designer","fixture")
        context=json.loads(provider.complete.call_args.args[0].prompt)["active_practices"]
        self.assertEqual(context[0]["version"],self.base)
        self.assertNotIn(self.candidate,json.dumps(context))
        frozen=self.c.db.execute("SELECT snapshot FROM skill_contexts WHERE job_id=?",(job,)).fetchone()
        self.assertEqual(json.loads(frozen["snapshot"]),context)
        other=self.c.create_project("owner","Other")
        q.enqueue(self.task(project=other))
        execute_one(q,Gateway(provider),"designer","fixture")
        self.assertNotIn("active_practices",json.loads(provider.complete.call_args.args[0].prompt))
