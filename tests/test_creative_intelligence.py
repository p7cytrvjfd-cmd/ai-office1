import json
import unittest
from unittest.mock import patch
from ai_office.core import CompanyOS
from ai_office.social_intelligence import SocialIntelligence
from ai_office.video_understanding import VideoUnderstanding
from ai_office.viral_patterns import ViralPatterns
from ai_office.creative_intelligence import CreativeIntelligence
from ai_office.jobs import JobQueue
from ai_office.skills import digest
from ai_office.command_center import snapshot

NOW=1800000000
BRAND={"product":"Own coffee","audience":"Adults","message":"Freshly roasted","style":"Minimal",
       "constraints":"Own footage only","premise":"A morning ritual","cta":"Visit our shop"}


class CreativeTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        clock=patch("time.time",return_value=NOW)
        clock.start()
        self.addCleanup(clock.stop)
        self.p=self.c.create_project("owner","Creative")
        self.other=self.c.create_project("owner","Other")
        self.social=SocialIntelligence(self.c)
        self.source=self.social.register("owner",self.p,platform="instagram",name="REFERENCE_PRIVATE",
            niche="Coffee",rights="owned_export",authorization_note="Owner",view_definition="views",retention_days=1)
        for i in range(12):
            key="reference_"+str(i)
            base={"item_key":key,"published":NOW-7200,"likes":None,"comments":None,"shares":None}
            self.social.ingest("owner",self.source,[{**base,"observed":NOW-3600,"views":1000},
                {**base,"observed":NOW,"views":1200 if i<6 else 1100}])
            r={"protocol":"ordo.video.measurement.v1","metadata":{"duration_ms":10000 if i<6 else 20000},
               "transition_candidates_ms":[],"opening":{"window_ms":3000,"transition_candidates":0}}
            with patch("ai_office.video_understanding.analyze",return_value={"media_sha256":digest(i),"media_bytes":100,
                    "report":r,"report_sha256":digest(r)}):
                VideoUnderstanding(self.c).measure("owner",self.p,self.source,key,"unused.mp4",
                    rights="owned_media",authorization_note="Own",allow_local_analysis=True)
        self.cohort=ViralPatterns(self.c).overview("owner",self.p)["sources"][0]["cohorts"][0]["evidence_sha256"]
        self.engine=CreativeIntelligence(self.c)

    def draft(self):
        return self.engine.draft("owner",self.p,self.source,self.cohort,"short_duration",BRAND)

    def launch(self,d,**kw):
        return self.engine.launch("owner",self.p,d["id"],d["plan_sha256"],**({"approve_production":True}|kw))

    def test_draft_and_exact_approval(self):
        d=self.draft()
        self.assertEqual(d,self.draft())
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM tasks").fetchone()[0],0)
        with self.assertRaises(PermissionError):
            self.launch(d,approve_production=False)
        with self.assertRaises(ValueError):
            self.engine.launch("owner",self.p,d["id"],"bad",approve_production=True)
        with self.assertRaises(PermissionError):
            self.engine.launch("designer",self.p,d["id"],d["plan_sha256"],approve_production=True)
        result=self.launch(d)
        self.assertEqual(len(result["stages"]),5)
        self.assertEqual(result,self.launch(d))
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM work_jobs").fetchone()[0],5)
        for r in self.c.db.execute("SELECT goal FROM tasks"):
            self.assertNotIn("REFERENCE_PRIVATE",r["goal"])
            self.assertNotIn("reference_",r["goal"])
            self.assertNotIn(self.cohort,r["goal"])
            self.assertIn("Own coffee",r["goal"])

    def test_dependency_chain(self):
        stages={s["stage"]:s["task_id"] for s in self.launch(self.draft())["stages"]}
        q=JobQueue(self.c)
        self.assertIsNone(q.claim("engineer","openrouter","fixture"))
        job,task,_=q.claim("designer","openrouter","fixture")
        self.assertEqual(task["id"],stages["concept"])
        sub=q.complete(job["id"],b"Original morning concept",{})
        self.assertIsNone(q.claim("designer","openrouter","fixture"))
        self.c.review("auditor",task["id"],True,"Reviewed",submission=sub)
        self.c.approve("owner",task["id"])
        job,task,_=q.claim("designer","openrouter","fixture")
        self.assertEqual(task["id"],stages["A_script"])
        self.assertIn("16",task["goal"])
        self.assertFalse(self.c.dependencies_ready(stages["A_storyboard"]))
        self.assertFalse(self.c.dependencies_ready(stages["B_storyboard"]))

    def test_changed_evidence_blocks_launch(self):
        d=self.draft()
        self.c.db.execute("UPDATE video_measurements SET report='{}' WHERE item_key='reference_0'")
        with self.assertRaises(ValueError):
            self.launch(d)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM tasks").fetchone()[0],0)

    def test_bad_brand_and_scope(self):
        with self.assertRaises(ValueError):
            self.engine.draft("owner",self.p,self.source,self.cohort,"short_duration",{})
        with self.assertRaises(KeyError):
            self.engine.draft("owner",self.other,self.source,self.cohort,"short_duration",BRAND)
        with self.assertRaises(ValueError):
            self.engine.draft("owner",self.p,self.source,self.cohort,"opening_transitions",BRAND)
        self.draft()
        self.assertEqual(self.engine.overview("owner",self.other)["campaigns"],[])
        with self.assertRaises(PermissionError):
            self.engine.overview("designer",self.p)

    def test_revoke_and_retention(self):
        d=self.draft()
        self.launch(d)
        self.social.revoke("owner",self.source)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM creative_campaigns").fetchone()[0],0)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM creative_stages").fetchone()[0],0)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM tasks").fetchone()[0],5)
        self.assertEqual(self.engine.overview("owner",self.p)["campaigns"],[])
        with self.assertRaises(KeyError):
            self.launch(d)

    def test_tamper_and_snapshot_readonly(self):
        d=self.draft()
        before=self.c.db.total_changes
        self.assertEqual(snapshot(self.c,"owner",self.p)["creative_intelligence"]["campaigns"][0]["plan"],d["plan"])
        self.assertEqual(self.c.db.total_changes,before)
        self.c.db.execute("UPDATE creative_campaigns SET plan='{}'")
        self.assertEqual(self.engine.overview("owner",self.p)["campaigns"][0]["state"],"invalid_evidence")
        with self.assertRaises(ValueError):
            self.launch(d)
