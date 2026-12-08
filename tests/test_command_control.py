import json
import unittest
from unittest.mock import Mock
from ai_office.core import CompanyOS
from ai_office.budget import BudgetLedger, BudgetError
from ai_office.command_control import apply
from ai_office.command_center import snapshot
from ai_office.gateway import Gateway, Reply
from ai_office.learning import LearningRuntime
from ai_office.research_scheduler import ResearchScheduler
from ai_office.skills import SkillRegistry


class ControlsTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","Pilot")
        self.other=self.c.create_project("owner","Other")
        self.s=SkillRegistry(self.c)

    def control(self,action,args,resource,project=None):
        return apply(self.c,"owner",project or self.p,{"action":action,"args":args,"revision":resource["revision"]})

    def snapshot(self):
        return snapshot(self.c,"owner",self.p)["controls"]

    def test_budget_stale_and_validation(self):
        old=self.snapshot()["budget"]
        self.control("budget",{"limit_micros":20000,"reserve_micros":1000},old)
        self.assertEqual(self.snapshot()["budget"]["value"]["limit_micros"],20000)
        with self.assertRaises(ValueError):
            self.control("budget",{"limit_micros":30000,"reserve_micros":1000},old)
        with self.assertRaises(ValueError):
            self.control("budget",{"limit_micros":1,"reserve_micros":2},self.snapshot()["budget"])
        with self.assertRaises(PermissionError):
            apply(self.c,"auditor",self.p,{})
        self.assertIsNone(snapshot(self.c,"owner",self.other)["budget"])

    def test_research_configuration_and_enablement(self):
        self.control("research_configure",{"interval_seconds":900,"daily_ticks":4,"public_query":None},self.snapshot()["research"])
        self.assertEqual(self.snapshot()["research"]["value"]["enabled"],0)
        self.control("research_enable",{"enabled":True},self.snapshot()["research"])
        self.assertEqual(self.snapshot()["research"]["value"]["enabled"],1)
        self.control("research_configure",{"interval_seconds":60,"daily_ticks":2,"public_query":"public evaluation"},self.snapshot()["research"])
        self.assertEqual(self.snapshot()["research"]["value"]["enabled"],0)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM research_ticks").fetchone()[0],0)

    def cycle(self):
        skill=self.s.register("owner",self.p,"engineer","Scene QA",["scene"],"Check schema")
        task=self.c.create_task("owner","Scene","engineer",project_id=self.p,require_artifact=True)
        self.c.start("engineer",task)
        v=self.c.submit_artifact("engineer",task,b"Missing motion")
        self.c.review("auditor",task,False,"Missing motion",submission=v)
        self.c.start("engineer",task)
        v=self.c.submit_artifact("engineer",task,b"Corrected")
        self.c.review("auditor",task,True,"Checked",submission=v)
        self.c.approve("owner",task)
        r=ResearchScheduler(self.c)
        r.configure("owner",self.p,interval_seconds=60,daily_ticks=2)
        r.enable("owner",self.p,True)
        inbox=r.tick("owner",self.p)["inbox"][0]
        BudgetLedger(self.c).configure("owner",self.p,20000,1000)
        runtime=LearningRuntime(self.c)
        cases=[{"seconds":i,"counts":{"cube":1,"sphere":0,"cylinder":0},"monochrome":True,"min_moving":1} for i in (1,2,3)]
        cycle=runtime.enroll("owner",inbox,skill,cases,training=[],provider="openrouter",
            hypothesis_model="fixture",experiment_model="fixture",min_wins=1,max_total_micros=6000)
        return cycle,runtime

    def test_cycle_pause_scope_and_stale(self):
        cycle,runtime=self.cycle()
        old=self.snapshot()["cycles"][cycle]
        with self.assertRaises(KeyError):
            self.control("cycle_pause",{"cycle":cycle,"paused":True},old,self.other)
        self.control("cycle_pause",{"cycle":cycle,"paused":True},old)
        self.assertTrue(runtime.status("owner",cycle)["paused"])
        with self.assertRaises(ValueError):
            self.control("cycle_pause",{"cycle":cycle,"paused":False},old)

    def test_exact_proposal_and_promotion(self):
        cycle,runtime=self.cycle()
        mock=Mock()
        def reply(request,timeout):
            data=json.loads(request.prompt)
            if "case" not in data:
                output={"practice":"Check motion","rationale":"Motion omission","prediction":"More moving objects","test_plan":"Compare"}
            else:
                output={"seconds":data["case"]["seconds"],"objects":[{"shape":"cube","position":[0,0,0],
                    "scale":[1,1,1],"color":[.5,.5,.5],"spin":int(data["practice"]=="Check motion")}]}
            return Reply("fixture",json.dumps(output),1,1,.001)
        mock.complete.side_effect=reply
        factory=lambda name:Gateway(mock,provider_name=name)
        runtime.tick("owner",cycle,allow_provider_calls=True,gateway_factory=factory)
        preview=self.snapshot()["cycles"][cycle]
        self.assertEqual(preview["value"]["decision"]["proposal"]["practice"],"Check motion")
        with self.assertRaises(ValueError):
            self.control("cycle_decide",{"cycle":cycle,"decision":"promote"},preview)
        self.control("cycle_decide",{"cycle":cycle,"decision":"convert"},preview)
        runtime.tick("owner",cycle)
        state=runtime.tick("owner",cycle,allow_provider_calls=True,gateway_factory=factory)
        task=state["report_task"]
        v=self.c.task(task)["evidence"]
        self.c.review("auditor",task,True,"Checked",submission=v)
        self.c.approve("owner",task)
        runtime.tick("owner",cycle)
        preview=self.snapshot()["cycles"][cycle]
        self.assertEqual(preview["value"]["decision"]["action"],"promote")
        self.control("cycle_decide",{"cycle":cycle,"decision":"promote"},preview)
        self.assertEqual(runtime.status("owner",cycle)["state"],"promoted")
        self.assertEqual(mock.complete.call_count,7)

    def test_unknown_actions_and_shape(self):
        resource=self.snapshot()["budget"]
        for action,args in [("run_paid",{}),("budget",{"limit_micros":100,"reserve_micros":1,"actor":"auditor"})]:
            with self.assertRaises(ValueError):
                self.control(action,args,resource)
