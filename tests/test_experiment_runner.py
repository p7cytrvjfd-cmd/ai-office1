import json
import unittest
from unittest.mock import Mock

from ai_office.budget import BudgetLedger, BudgetError
from ai_office.core import CompanyOS
from ai_office.experiment import submit
from ai_office.experiment_runner import run, status
from ai_office.gateway import Gateway, Reply
from ai_office.memory import Memory
from ai_office.research_scheduler import ResearchScheduler
from ai_office.skills import SkillRegistry, digest


class AcquisitionTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","Scene QA")
        self.s=SkillRegistry(self.c)
        self.skill=self.s.register("owner",self.p,"engineer","Scene QA",["scene"],"Check schema")
        task=self.c.create_task("owner","Scene","engineer",project_id=self.p,require_artifact=True)
        self.c.start("engineer",task)
        sub=self.c.submit_artifact("engineer",task,b"source")
        self.c.review("auditor",task,True,"Checked",submission=sub)
        self.c.approve("owner",task)
        source=Memory(self.c).observations("owner",self.p)[0]["event_seq"]
        candidate=self.s.propose("engineer",self.skill,source,"Check motion")
        self.cases=[{"seconds":n,"counts":{"cube":1,"sphere":0,"cylinder":0},
                     "monochrome":True,"min_moving":1} for n in (1,2,3)]
        self.trial,self.plan=self.s.plan("owner",self.skill,candidate,training=[],
            holdout=[digest(c) for c in self.cases],min_wins=1,max_total_micros=6000,
            protocol="ordo.scene-contract.v1")
        scheduler=ResearchScheduler(self.c)
        scheduler.configure("owner",self.p,interval_seconds=60,daily_ticks=2)
        scheduler.enable("owner",self.p,True)
        self.ledger=BudgetLedger(self.c)
        self.ledger.configure("owner",self.p,10000,1000)
        self.provider=Mock()
        self.provider.complete.side_effect=self.reply
        self.g=Gateway(self.provider,provider_name="fixture")

    def reply(self,request,timeout):
        data=json.loads(request.prompt)
        scene={"seconds":data["case"]["seconds"],"objects":[{"shape":"cube","position":[0,0,0],
            "scale":[1,1,1],"color":[.5,.5,.5],"spin":int(data["practice"]=="Check motion")}]}
        return Reply("fixture",json.dumps(scene),10,10,.001)

    def run_trial(self):
        return run(self.c,"owner",self.trial,self.cases,self.g,"fixture",allow_provider_calls=True)

    def test_full_paired_acquisition_and_review(self):
        result=self.run_trial()
        self.assertEqual(self.provider.complete.call_count,6)
        self.assertEqual(result["wins"],3)
        self.assertEqual(self.ledger.status("owner",self.p)["spent"],6000)
        self.assertEqual(self.c.task(result["task"])["state"],"review")
        self.assertEqual(status(self.c,"owner",self.trial)["run"]["state"],"completed")
        with self.assertRaises(ValueError):
            self.s.record_report("owner",self.trial,result["task"],result["submission"])
        self.c.review("auditor",result["task"],True,"Fixture",submission=result["submission"])
        self.c.approve("owner",result["task"])
        self.s.record_report("owner",self.trial,result["task"],result["submission"])
        self.s.promote("owner",self.trial)
        with self.assertRaises(ValueError):
            self.run_trial()
        self.assertEqual(self.provider.complete.call_count,6)

    def test_initial_budget_gate(self):
        self.ledger.configure("owner",self.p,5000,1000)
        with self.assertRaises(BudgetError):
            self.run_trial()
        self.provider.complete.assert_not_called()

    def test_unknown_charge_stops_and_cannot_replace(self):
        self.provider.complete.side_effect=None
        self.provider.complete.return_value=Reply("fixture","{}",1,1)
        with self.assertRaises(BudgetError):
            self.run_trial()
        self.assertEqual(self.provider.complete.call_count,1)
        self.assertTrue(self.ledger.status("owner",self.p)["blocked"])
        with self.assertRaises(ValueError):
            submit(self.c,"owner",self.trial,self.cases,{})
        with self.assertRaises(ValueError):
            self.run_trial()

    def test_overrun_stops_before_next_reservation(self):
        self.provider.complete.side_effect=None
        self.provider.complete.return_value=Reply("fixture","{}",1,1,.006)
        with self.assertRaises(BudgetError):
            self.run_trial()
        self.assertEqual(self.provider.complete.call_count,1)
        self.assertEqual(self.ledger.status("owner",self.p)["spent"],6000)

    def test_production_priority_between_calls(self):
        def reply(request,timeout):
            self.c.create_task("owner","Client work","designer")
            return self.reply(request,timeout)
        self.provider.complete.side_effect=reply
        with self.assertRaises(BudgetError):
            self.run_trial()
        self.assertEqual(self.provider.complete.call_count,1)

    def test_tampered_acquisition_cannot_promote(self):
        result=self.run_trial()
        self.c.review("auditor",result["task"],True,"Fixture",submission=result["submission"])
        self.c.approve("owner",result["task"])
        self.s.record_report("owner",self.trial,result["task"],result["submission"])
        self.c.db.execute("UPDATE acquisition_calls SET response='{}' WHERE ordinal=0")
        with self.assertRaises(ValueError):
            self.s.promote("owner",self.trial)
