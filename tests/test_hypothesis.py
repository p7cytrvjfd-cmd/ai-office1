import json
import unittest
from unittest.mock import Mock

from ai_office.budget import BudgetLedger, BudgetError
from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, Reply
from ai_office.hypothesis import HypothesisEngine, parse_proposal
from ai_office.research_scheduler import ResearchScheduler
from ai_office.skills import SkillRegistry

PROPOSAL={"practice":"Verify schema and motion","rationale":"Motion omission suggests a missing check",
          "prediction":"More valid moving scenes","test_plan":"Compare on new frozen cases"}


class HypothesisTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","QA")
        self.s=SkillRegistry(self.c)
        self.skill=self.s.register("owner",self.p,"engineer","Scene QA",["scene"],"Verify schema")
        task=self.c.create_task("owner","Scene","engineer",project_id=self.p,require_artifact=True)
        self.c.start("engineer",task)
        v=self.c.submit_artifact("engineer",task,b"Private raw artifact")
        self.c.review("auditor",task,False,"Motion missing",submission=v)
        self.c.start("engineer",task)
        v=self.c.submit_artifact("engineer",task,b"Corrected")
        self.c.review("auditor",task,True,"Checked",submission=v)
        self.c.approve("owner",task)
        self.scheduler=ResearchScheduler(self.c)
        self.scheduler.configure("owner",self.p,interval_seconds=60,daily_ticks=2)
        self.scheduler.enable("owner",self.p,True)
        self.inbox=self.scheduler.tick("owner",self.p)["inbox"][0]
        self.e=HypothesisEngine(self.c)
        self.ledger=BudgetLedger(self.c)
        self.provider=Mock()
        self.provider.complete.return_value=Reply("fixture",json.dumps(PROPOSAL),30,20,.001)
        self.g=Gateway(self.provider,provider_name="fixture")

    def generate(self):
        return self.e.generate("owner",self.inbox,self.skill,self.g,"fixture",allow_provider_calls=True)

    def test_preview_no_raw_artifact_and_explicit_permission(self):
        self.assertNotIn("Private raw artifact",json.dumps(self.e.preview("owner",self.inbox,self.skill)))
        with self.assertRaises(PermissionError):
            self.e.generate("owner",self.inbox,self.skill,self.g,"fixture")
        self.provider.complete.assert_not_called()

    def test_budget_gate(self):
        with self.assertRaises(BudgetError):
            self.generate()
        self.provider.complete.assert_not_called()

    def test_generation_conversion_is_not_promotion(self):
        self.ledger.configure("owner",self.p,10000,2000)
        result=self.generate()
        before=self.s.status("owner",self.skill)["skill"]["active_version"]
        candidate=self.e.convert("owner",result["run"])
        self.assertNotEqual(candidate,before)
        self.assertEqual(self.s.status("owner",self.skill)["skill"]["active_version"],before)
        self.assertEqual(self.ledger.status("owner",self.p)["spent"],1000)
        with self.assertRaises(ValueError):
            self.e.convert("owner",result["run"])

    def test_unknown_billing_blocks_conversion(self):
        self.ledger.configure("owner",self.p,10000,2000)
        self.provider.complete.return_value=Reply("fixture",json.dumps(PROPOSAL),30,20)
        result=self.generate()
        with self.assertRaises(ValueError):
            self.e.convert("owner",result["run"])
        self.assertTrue(self.ledger.status("owner",self.p)["blocked"])

    def test_production_priority(self):
        self.ledger.configure("owner",self.p,10000,2000)
        self.c.create_task("owner","Client job","designer")
        with self.assertRaises(ValueError):
            self.generate()
        self.provider.complete.assert_not_called()

    def test_invalid_model_response_still_charged(self):
        self.ledger.configure("owner",self.p,10000,2000)
        self.provider.complete.return_value=Reply("fixture",'{"activate":true}',1,1,.001)
        with self.assertRaises(ValueError):
            self.generate()
        self.assertEqual(self.ledger.status("owner",self.p)["spent"],1000)
        self.assertEqual(self.e.status("owner",self.p)[0]["state"],"failed")

    def test_strict_schema(self):
        with self.assertRaises(ValueError):
            parse_proposal(json.dumps({**PROPOSAL,"install":"tool"}))
