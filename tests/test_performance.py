import unittest
from unittest.mock import Mock,patch
from ai_office.core import CompanyOS
from ai_office.social_intelligence import SocialIntelligence
from ai_office.video_understanding import VideoUnderstanding
from ai_office.viral_patterns import ViralPatterns
from ai_office.creative_intelligence import CreativeIntelligence
from ai_office.performance import PerformanceIntelligence
from ai_office.budget import BudgetLedger
from ai_office.gateway import Gateway,Reply
from ai_office.model_router import ModelRouter
from ai_office.orchestrator import Orchestrator
from ai_office.command_center import snapshot
from ai_office.skills import digest

NOW=1800000000
BRAND={"product":"Own coffee","audience":"Adults","message":"Freshly roasted","style":"Minimal",
       "constraints":"Own footage only","premise":"Morning ritual","cta":"Visit our shop"}


class PerformanceTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        clock=patch("time.time",return_value=NOW)
        self.clock=clock.start()
        self.addCleanup(clock.stop)
        self.p=self.c.create_project("owner","Pilot")
        self.social=SocialIntelligence(self.c)
        self.reference=self.source("Research")
        self.own=self.source("Own")
        for i in range(12):
            self.clip(self.reference,str(i),NOW-7200,100 if i<6 else 200,20000 if i<6 else 10000,
                      digest(i),ages=(3600,7200))
        cohort=ViralPatterns(self.c).overview("owner",self.p)["sources"]
        sha=next(s for s in cohort if s["source_id"]==self.reference)["cohorts"][0]["evidence_sha256"]
        creative=CreativeIntelligence(self.c)
        draft=creative.draft("owner",self.p,self.reference,sha,"short_duration",BRAND)
        self.campaign=draft["id"]
        self.stages=creative.launch("owner",self.p,self.campaign,draft["plan_sha256"],approve_production=True)["stages"]
        self.engine=PerformanceIntelligence(self.c)
        self.hashes={"A":"a"*64,"B":"b"*64}

    def source(self,name):
        return self.social.register("owner",self.p,platform="instagram",name=name,niche="Coffee",
            rights="owned_export",authorization_note="Fixture permission",view_definition="views",retention_days=30)

    def clip(self,source,key,published,growth,duration,sha,ages=(3600,90000)):
        base={"item_key":key,"published":published,"likes":None,"comments":None,"shares":None}
        self.social.ingest("owner",source,[{**base,"observed":published+ages[0],"views":100},
                                        {**base,"observed":published+ages[1],"views":100+growth}])
        report={"protocol":"ordo.video.measurement.v1","metadata":{"duration_ms":duration},
                "transition_candidates_ms":[],"opening":{"window_ms":3000,"transition_candidates":0}}
        with patch("ai_office.video_understanding.analyze",return_value={"media_sha256":sha,"media_bytes":100,
            "report":report,"report_sha256":digest(report)}):
            VideoUnderstanding(self.c).measure("owner",self.p,source,key,"fixture.mp4",rights="owned_media",
                authorization_note="Fixture",allow_local_analysis=True)

    def production(self):
        router=ModelRouter(self.c)
        for role in ("designer","engineer"):
            router.configure("owner",self.p,role,"markdown",min_samples=3,min_pass_bp=6000)
            router.model("owner",self.p,role,"markdown","openrouter","fixture",resolved_model="fixture",bootstrap=True)
        ledger=BudgetLedger(self.c)
        ledger.configure("owner",self.p,20000,1000)
        d=Orchestrator(self.c)
        provider=Mock()
        provider.complete.return_value=Reply("fixture","# Original fixture draft",1,1,.001)
        factory=lambda name:Gateway(provider,provider_name=name)
        for _ in range(5):
            step=d.step("owner",self.p,allow_provider_calls=True,gateway_factory=factory)
            self.assertEqual(step["state"],"completed",step)
            task=self.c.db.execute("SELECT task_id FROM work_jobs WHERE id=?",(step["identity"],)).fetchone()[0]
            self.c.review("auditor",task,True,"Fixture review",submission=self.c.task(task)["evidence"])
            self.c.approve("owner",task)
        self.assertEqual(provider.complete.call_count,5)
        self.assertEqual(ledger.status("owner",self.p)["spent"],5000)
        self.assertEqual(len(d.history("owner",self.p)["steps"]),5)

    def register(self):
        return self.engine.register("owner",self.p,self.campaign,self.own,self.hashes,
            conditions="Fixture same account; exposure unknown",approve_pilot=True)

    def prepare(self):
        self.production()
        self.register()
        self.clock.return_value=NOW+100000
        self.clip(self.own,"a",NOW+1,100,20000,self.hashes["A"])
        self.clip(self.own,"b",NOW+2,300,10000,self.hashes["B"])

    def bind(self):
        for arm in ("A","B"):
            self.engine.bind("owner",self.p,self.campaign,arm,arm.lower())

    def record(self):
        return self.engine.record("owner",self.p,self.campaign,deviations="Exposure unknown")

    def test_full_offline_workflow(self):
        self.prepare()
        self.bind()
        r=self.record()
        self.assertEqual(r["outcome"]["difference_B_minus_A"],200)
        self.assertFalse(r["outcome"]["promotion_eligible"])
        with self.assertRaises(PermissionError):
            self.engine.review("owner",self.p,self.campaign,r["outcome_sha256"],accepted=True,reason="Fixture")
        self.engine.review("auditor",self.p,self.campaign,r["outcome_sha256"],accepted=True,reason="Fixture evidence")
        p=snapshot(self.c,"owner",self.p)["performance"]["pilots"][0]
        self.assertEqual(p["state"],"reviewed_observation")
        self.assertEqual(p["outcome"],r["outcome"])

    def test_preapproval_and_preregistration(self):
        with self.assertRaises(ValueError):
            self.register()
        self.production()
        self.register()
        self.clip(self.own,"old",NOW-100000,100,20000,self.hashes["A"])
        with self.assertRaises(ValueError):
            self.engine.bind("owner",self.p,self.campaign,"A","old")
        with self.assertRaises(ValueError):
            self.record()

    def test_wrong_arm_and_missing_window(self):
        self.prepare()
        with self.assertRaises(ValueError):
            self.engine.bind("owner",self.p,self.campaign,"A","b")
        self.bind()
        self.c.db.execute("DELETE FROM social_observations WHERE source_id=? AND item_key='b' AND observed=?",
                          (self.own,NOW+2+90000))
        with self.assertRaises(ValueError):
            self.record()

    def test_outcome_tamper_and_scope(self):
        self.prepare()
        self.bind()
        r=self.record()
        other=self.c.create_project("owner","Other")
        self.assertEqual(self.engine.overview("owner",other)["pilots"],[])
        self.c.db.execute("UPDATE social_observations SET payload='{}' WHERE source_id=? AND item_key='a'",(self.own,))
        self.assertEqual(self.engine.overview("owner",self.p)["pilots"][0]["state"],"invalid_evidence")
        with self.assertRaises(ValueError):
            self.engine.review("auditor",self.p,self.campaign,r["outcome_sha256"],accepted=True,reason="Fixture")

    def test_source_revocation(self):
        self.prepare()
        self.bind()
        self.record()
        self.social.revoke("owner",self.own)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM performance_pilots").fetchone()[0],0)
        self.assertEqual(self.engine.overview("owner",self.p)["pilots"],[])
