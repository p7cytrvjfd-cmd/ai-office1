import json
import unittest

from ai_office.core import CompanyOS
from ai_office.competency import CompetencyEngine
from ai_office.memory import Memory
from ai_office.research_scheduler import ResearchScheduler
from ai_office.skills import SkillRegistry, digest


class CompetencyTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","QA")
        self.registry=SkillRegistry(self.c)
        self.skill=self.registry.register("owner",self.p,"engineer","Scene QA",["scene"],"Check schema")
        task=self.c.create_task("owner","Scene","engineer",project_id=self.p,require_artifact=True)
        self.c.start("engineer",task)
        sub=self.c.submit_artifact("engineer",task,b"accepted scene")
        self.c.review("auditor",task,True,"Checked",submission=sub)
        self.c.approve("owner",task)
        event=Memory(self.c).observations("owner",self.p)[0]["event_seq"]
        self.candidate=self.registry.propose("engineer",self.skill,event,"Check schema and motion")
        self.trial,self.plan=self.registry.plan("owner",self.skill,self.candidate,
            training=[],holdout=[digest(i) for i in range(3)],min_wins=1,max_total_micros=0,
            protocol="fixture.v1")
        self.engine=CompetencyEngine(self.c)
        self.engine.target("owner",self.skill,"fixture.v1",target_bp=9000,minimum_cases=3)

    def report(self,critical=False):
        def score(passed,critical=False):
            return {"passed":passed,"critical":critical,"cost_micros":0}
        report={"plan_sha256":digest(self.plan),"cases":[
            {"case":key,"baseline":score(i!=0,critical and i==0),"challenger":score(True)}
            for i,key in enumerate(self.plan["holdout"])]}
        task=self.c.create_task("owner","Report","engineer",project_id=self.p,require_artifact=True)
        self.c.start("engineer",task)
        sub=self.c.submit_artifact("engineer",task,json.dumps(report).encode())
        self.c.review("auditor",task,True,"Fixture evaluation",submission=sub)
        self.c.approve("owner",task)
        self.registry.record_report("owner",self.trial,task,sub)
        return sub

    def assessment(self):
        return self.engine.profile("owner",self.p)["assessments"][0]

    def test_unknown_is_not_zero(self):
        result=self.assessment()
        self.assertEqual(result["state"],"insufficient_evidence")
        self.assertIsNone(result["pass_rate_bp"])
        with self.assertRaises(PermissionError):
            self.engine.profile("engineer",self.p)
        with self.assertRaises(PermissionError):
            self.engine.target("engineer",self.skill,"fixture.v1",target_bp=1,minimum_cases=3)

    def test_version_scoped_assessment_and_rollback(self):
        self.report()
        a=self.assessment()
        self.assertEqual(a["pass_rate_bp"],6666)
        self.assertEqual(a["state"],"development_gap")
        self.registry.promote("owner",self.trial)
        self.assertEqual(self.assessment()["pass_rate_bp"],10000)
        self.assertEqual(self.assessment()["state"],"target_met")
        self.registry.rollback("owner",self.skill,"Test rollback")
        self.assertEqual(self.assessment()["pass_rate_bp"],6666)

    def test_critical_failure_not_hidden_by_sample_threshold(self):
        self.engine.target("owner",self.skill,"fixture.v1",target_bp=5000,minimum_cases=10)
        self.report(critical=True)
        self.assertEqual(self.assessment()["state"],"critical_gap")

    def test_excludes_corrupt_report(self):
        sub=self.report()
        self.c.db.execute("UPDATE submissions SET content=? WHERE id=?",(b"changed",sub))
        result=self.assessment()
        self.assertEqual(result["excluded"],1)
        self.assertIsNone(result["pass_rate_bp"])

    def test_protocol_isolation_and_scheduler_handoff(self):
        self.report()
        self.engine.target("owner",self.skill,"other.v1",target_bp=9000,minimum_cases=3)
        result={a["protocol"]:a for a in self.engine.profile("owner",self.p)["assessments"]}
        self.assertIsNone(result["other.v1"]["pass_rate_bp"])
        scheduler=ResearchScheduler(self.c)
        scheduler.configure("owner",self.p,interval_seconds=60,daily_ticks=2)
        scheduler.enable("owner",self.p,True)
        self.assertEqual(scheduler.tick("owner",self.p)["state"],"completed")
        inbox=scheduler.status("owner",self.p)["inbox"]
        self.assertEqual(inbox[0]["kind"],"competency_gap")
        self.assertEqual(inbox[0]["payload"]["skill"],self.skill)
        with self.c._transaction():
            self.assertIsNone(self.engine.next_gap(self.p))
