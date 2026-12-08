import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from ai_office.core import CompanyOS
from ai_office.budget import BudgetLedger
from ai_office.gateway import Gateway, Reply
from ai_office.learning import LearningRuntime
from ai_office.research_scheduler import ResearchScheduler
from ai_office.skills import SkillRegistry


class LearningTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=str(Path(temp.name)/"office.db")
        self.c=CompanyOS(self.path)
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","Scene QA")
        self.registry=SkillRegistry(self.c)
        self.skill=self.registry.register("owner",self.p,"engineer","Scene QA",["scene"],"Check schema")
        task=self.c.create_task("owner","Scene motion","engineer",project_id=self.p,require_artifact=True)
        self.c.start("engineer",task)
        version=self.c.submit_artifact("engineer",task,b"Missing motion")
        self.c.review("auditor",task,False,"Missing motion",submission=version)
        self.c.start("engineer",task)
        version=self.c.submit_artifact("engineer",task,b"Corrected motion")
        self.c.review("auditor",task,True,"Checked",submission=version)
        self.c.approve("owner",task)
        scheduler=ResearchScheduler(self.c)
        scheduler.configure("owner",self.p,interval_seconds=60,daily_ticks=2)
        scheduler.enable("owner",self.p,True)
        self.inbox=scheduler.tick("owner",self.p)["inbox"][0]
        BudgetLedger(self.c).configure("owner",self.p,20000,1000)
        self.runtime=LearningRuntime(self.c)
        self.cases=[{"seconds":i,"counts":{"cube":1,"sphere":0,"cylinder":0},
                     "monochrome":True,"min_moving":1} for i in (1,2,3)]
        self.cycle=self.runtime.enroll("owner",self.inbox,self.skill,self.cases,training=[],
            provider="openrouter",hypothesis_model="hypothesis-fixture",experiment_model="experiment-fixture",
            min_wins=1,max_total_micros=6000)
        self.provider=Mock()
        self.provider.complete.side_effect=self.reply

    def reply(self,request,timeout):
        if request.model=="hypothesis-fixture":
            result={"practice":"Check motion","rationale":"Motion omission","prediction":"More moving objects",
                    "test_plan":"Independent comparison"}
        else:
            data=json.loads(request.prompt)
            result={"seconds":data["case"]["seconds"],"objects":[{"shape":"cube","position":[0,0,0],
                "scale":[1,1,1],"color":[.5,.5,.5],"spin":int(data["practice"]=="Check motion")}]}
        return Reply(request.model,json.dumps(result),10,10,.001)

    def tick(self,paid=False):
        return self.runtime.tick("owner",self.cycle,allow_provider_calls=paid,
                                 gateway_factory=lambda name:Gateway(self.provider,provider_name=name))

    def convert(self):
        self.assertEqual(self.tick(True)["state"],"awaiting_hypothesis_decision")
        self.assertEqual(self.runtime.decide("owner",self.cycle,"convert")["state"],"ready_trial")
        self.assertEqual(self.tick()["state"],"ready_experiment")

    def report(self):
        self.convert()
        state=self.tick(True)
        self.assertEqual(state["state"],"awaiting_report_review")
        task=state["report_task"]
        version=self.c.task(task)["evidence"]
        return task,version

    def test_complete_cycle_with_explicit_gates(self):
        self.assertEqual(self.tick()["blocked"],"provider_permission_required")
        self.provider.complete.assert_not_called()
        initial=self.tick(True)
        self.assertEqual(initial["state"],"awaiting_hypothesis_decision")
        self.assertEqual(self.tick(True),initial)
        self.provider.complete.assert_called_once()
        self.runtime.decide("owner",self.cycle,"convert")
        self.assertEqual(self.tick()["state"],"ready_experiment")
        self.assertEqual(self.tick()["blocked"],"provider_permission_required")
        state=self.tick(True)
        task=state["report_task"]
        version=self.c.task(task)["evidence"]
        self.assertEqual(self.provider.complete.call_count,7)
        self.assertEqual(self.tick()["state"],"awaiting_report_review")
        self.c.review("auditor",task,True,"Fixture evidence",submission=version)
        self.assertEqual(self.tick()["state"],"awaiting_report_review")
        self.c.approve("owner",task)
        self.assertEqual(self.tick()["state"],"awaiting_promotion")
        self.assertEqual(self.tick(True)["state"],"awaiting_promotion")
        self.assertEqual(self.runtime.decide("owner",self.cycle,"promote")["state"],"promoted")
        self.assertEqual(self.tick(True)["state"],"promoted")
        self.registry.rollback("owner",self.skill,"Regression fixture")
        self.assertEqual(self.tick(True)["state"],"superseded")
        self.assertEqual(self.provider.complete.call_count,7)
        self.assertEqual(BudgetLedger(self.c).status("owner",self.p)["spent"],7000)

    def test_pause_permission_and_restart(self):
        self.runtime.pause("owner",self.cycle,True)
        self.assertEqual(self.tick(True)["blocked"],"paused_or_research_disabled")
        self.provider.complete.assert_not_called()
        with self.assertRaises(PermissionError):
            self.runtime.tick("engineer",self.cycle)
        with self.assertRaises(PermissionError):
            self.runtime.status("engineer",self.cycle)
        reopened=CompanyOS(self.path)
        self.addCleanup(reopened.close)
        other=LearningRuntime(reopened)
        self.assertTrue(other.status("auditor",self.cycle)["paused"])
        other.pause("owner",self.cycle,False)
        self.assertEqual(self.tick(True)["state"],"awaiting_hypothesis_decision")

    def test_client_priority_and_no_unapproved_promotion(self):
        self.c.create_task("owner","Client work","designer")
        self.assertEqual(self.tick(True)["blocked"],"production_or_research_busy")
        with self.assertRaises(ValueError):
            self.runtime.decide("owner",self.cycle,"promote")
        self.provider.complete.assert_not_called()

    def test_rejected_report_never_promotes(self):
        task,version=self.report()
        self.c.review("auditor",task,False,"Rejected report",submission=version)
        self.assertEqual(self.tick(True)["state"],"report_rejected_or_replaced")
        with self.assertRaises(ValueError):
            self.runtime.decide("owner",self.cycle,"promote")
        self.assertEqual(self.provider.complete.call_count,7)

    def test_unknown_cost_stops_cycle(self):
        self.provider.complete.side_effect=None
        self.provider.complete.return_value=Reply("hypothesis-fixture",json.dumps(
            {"practice":"Check motion","rationale":"Hypothesis","prediction":"Motion","test_plan":"Compare"}),1,1)
        self.assertEqual(self.tick(True)["state"],"billing_review_required")
        self.assertEqual(self.tick(True)["state"],"billing_review_required")
        with self.assertRaises(ValueError):
            self.runtime.decide("owner",self.cycle,"convert")
        self.provider.complete.assert_called_once()

    def test_config_integrity_and_scope(self):
        other=self.c.create_project("owner","Other")
        self.assertEqual(self.runtime.overview("auditor",other)["cycles"],[])
        self.c.db.execute("UPDATE learning_cycles SET config='{}' WHERE id=?",(self.cycle,))
        with self.assertRaises(ValueError):
            self.tick(True)
        self.assertEqual(self.runtime.overview("owner",self.p)["cycles"][0]["state"],"invalid_evidence")
        self.provider.complete.assert_not_called()
