import hashlib
import json
import unittest
from unittest.mock import Mock

from ai_office.core import CompanyOS
from ai_office.creative_learning import CreativeLearning, WEIGHTS, assess_rubric
from ai_office.batch import BatchProduction
from ai_office.render_queue import RenderQueue

SEED = {"schema_version":1,"case":{"id":"local-example","title":"PRIVATE_CASE_SENTINEL",
         "outcome":"owner_reported_positive"},"principles":[
    {"id":"local-rule","scope":"universal","status":"owner_directive","tags":["motion"],
     "rule":"PRIVATE_RULE_SENTINEL","check":"Inspect output."},
    {"id":"hypothesis","scope":"motion","status":"candidate","tags":["motion"],
     "rule":"PRIVATE_HYPOTHESIS_SENTINEL","check":"Compare outcomes."}]}
SCENE={"seconds":1,"objects":[{"shape":"cube","position":[0,0,0],"scale":[1,1,1],"color":[.5,.5,.5],"spin":1}]}
# Fake bytes test only review state and exact digest, not media quality.
VIDEO=b"synthetic fixture not actual media"
SHA=hashlib.sha256(VIDEO).hexdigest()
META={"sha256":SHA,"bytes":len(VIDEO),"scene_sha256":hashlib.sha256(json.dumps(SCENE,sort_keys=True).encode()).hexdigest(),
      "codec":"h264","fps":24,"width":960,"height":540,"duration":1}

def rubric(**overrides):
    return {"scores":{k:9 for k in WEIGHTS},"notes":{k:"Fixture observation" for k in WEIGHTS},
            "coverage":"Fixture timeline, not actual visual inspection",
            "visual_inspected":True,"critical_issues":[],**overrides}


class CreativeLearningTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","Neutral project")
        self.other=self.c.create_project("owner","Other project")
        self.s=CreativeLearning(self.c)

    def compile(self,**kw):
        return self.s.compile("owner",self.p,"Promote a sample material",["material_cinematics"],**kw)

    def test_private_case_never_in_plan_or_batch(self):
        i=self.s.import_case("owner",self.p,SEED)
        self.assertEqual(i,self.s.import_case("owner",self.p,SEED))
        plan=self.compile(local_case=i)
        self.assertIn("PRIVATE_RULE_SENTINEL",str(plan["local_only_reference"]))
        self.assertIn("PRIVATE_HYPOTHESIS_SENTINEL",str(plan["local_only_reference"]["unvalidated_hypotheses"]))
        self.assertNotIn("PRIVATE_",str(plan["plan"]))
        with self.assertRaises(KeyError):
            self.s.local_case("owner",self.other,i)
        with self.assertRaises(PermissionError):
            self.s.local_case("designer",self.p,i)
        with self.assertRaises(PermissionError):
            self.s.enqueue("owner",self.p,plan["id"],plan["sha256"])
        b=self.s.enqueue("owner",self.p,plan["id"],plan["sha256"],authorize_brief_disclosure=True)
        tasks=BatchProduction(self.c).status("owner",b)["stages"]
        self.assertEqual(len(tasks),3)
        for stage in tasks:
            goal=self.c.task(stage["task_id"])["goal"]
            self.assertNotIn("PRIVATE_",goal)
            self.assertIn("Preserve verified geometry",goal)

    def test_plan_digest_idempotency_and_permissions(self):
        plan=self.compile()
        self.assertEqual(plan["id"],self.compile()["id"])
        args=("owner",self.p,plan["id"],plan["sha256"])
        with self.assertRaises(ValueError):
            self.s.enqueue("owner",self.p,plan["id"],"wrong",authorize_brief_disclosure=True)
        with self.assertRaises(KeyError):
            self.s.enqueue("owner",self.other,plan["id"],plan["sha256"],authorize_brief_disclosure=True)
        with self.assertRaises(PermissionError):
            self.s.enqueue("designer",self.p,plan["id"],plan["sha256"],authorize_brief_disclosure=True)
        self.assertEqual(self.s.enqueue(*args,authorize_brief_disclosure=True),
                         self.s.enqueue(*args,authorize_brief_disclosure=True))
        self.c.db.execute("UPDATE creative_learning_plans SET payload='{}'")
        with self.assertRaises(ValueError):
            self.s.enqueue(*args,authorize_brief_disclosure=True)

    def test_domain_selection_and_no_false_validation(self):
        p=self.s.compile("owner",self.p,"Present an interface",["interface_choreography"])["plan"]
        ids={v["id"] for v in p["practices"]}
        self.assertIn("semantic-interface",ids)
        self.assertNotIn("material-integrity",ids)
        self.assertTrue(all(v["status"]=="production_guideline" for v in p["practices"]))
        with self.assertRaises(ValueError):
            self.s.compile("owner",self.p,"x",["unsupported"])

    def test_rubric_gates(self):
        self.assertEqual(assess_rubric(rubric())["score"],90)
        self.assertEqual(assess_rubric(rubric(visual_inspected=False))["gate"],"unverified")
        self.assertEqual(assess_rubric(rubric(critical_issues=["False product claim"]))["gate"],"blocked")
        self.assertEqual(assess_rubric(rubric(scores={k:6 for k in WEIGHTS}))["gate"],"revise")
        for bad in (float("nan"),True,float("inf")):
            with self.assertRaises(ValueError):
                assess_rubric(rubric(scores={k:bad for k in WEIGHTS}))

    def test_compiled_native_render_requires_independent_rubric(self):
        p=self.compile()
        b=self.s.enqueue("owner",self.p,p["id"],p["sha256"],authorize_brief_disclosure=True)
        batch=BatchProduction(self.c)
        batch.extend_scenes("owner",b)
        # Complete supervised text stages, using existing fixture job queue transitions.
        from ai_office.jobs import JobQueue
        from ai_office.worker import execute_one
        from ai_office.gateway import Reply, Gateway
        queue=JobQueue(self.c)
        provider=Mock()
        for stage in batch.status("owner",b)["stages"]:
            actor=stage["assignee"]
            provider.complete.return_value=Reply("fixture",json.dumps(SCENE) if stage["stage"]=="scene" else "fixture",1,1)
            result=execute_one(queue,Gateway(provider),actor,"fixture")
            task=stage["task_id"]
            self.assertEqual(result["task"],task)
            self.c.review("auditor",task,True,"Fixture",submission=result["submission"])
            self.c.approve("owner",task)
        q=RenderQueue(self.c)
        job=q.enqueue("owner",task,result["submission"])
        _,token,_=q.claim("owner")
        q.complete("owner",job,token,VIDEO,META)
        with self.assertRaises(ValueError):
            q.review("auditor",job,SHA,True,"No rubric")
        with self.assertRaises(ValueError):
            q.review("auditor",job,SHA,True,"No inspection",creative_rubric=rubric(visual_inspected=False))
        with self.assertRaises(PermissionError):
            q.review("designer",job,SHA,True,"Self approval",creative_rubric=rubric())
        q.review("auditor",job,SHA,True,"Fixture only",creative_rubric=rubric())
        self.assertEqual(q.status("owner",job)["verdict"]["creative_assessment"]["gate"],"pass")
        q.approve("owner",job,SHA)
        self.assertEqual(q.status("owner",job)["state"],"completed")
