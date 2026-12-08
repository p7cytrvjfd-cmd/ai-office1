import json
import unittest
import time
from unittest.mock import Mock,patch
from ai_office.core import CompanyOS
from ai_office.budget import BudgetLedger,BudgetError
from ai_office.gateway import Gateway,Reply
from ai_office.social_intelligence import SocialIntelligence
from ai_office.video_understanding import VideoUnderstanding
from ai_office.semantic_video import SemanticVideo,positions,parse_report
from ai_office.skills import digest


class SemanticTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","Media")
        self.other=self.c.create_project("owner","Other")
        self.task=self.c.create_task("owner","Analyze clip","designer",project_id=self.p)
        self.social=SocialIntelligence(self.c)
        self.source=self.social.register("owner",self.p,platform="instagram",name="Fixture",niche="Demo",
            rights="owned_export",authorization_note="Owner export",view_definition="views",retention_days=1)
        now=int(time.time())
        self.social.ingest("owner",self.source,[{"item_key":"clip","published":now-60,"observed":now,
            "views":100,"likes":None,"comments":None,"shares":None}])
        report={"protocol":"ordo.video.measurement.v1","metadata":{"duration_ms":4000}}
        with patch("ai_office.video_understanding.analyze",return_value={"media_sha256":"a"*64,"media_bytes":100,
            "report":report,"report_sha256":digest(report)}):
            VideoUnderstanding(self.c).measure("owner",self.p,self.source,"clip","unused.mp4",
                rights="owned_media",authorization_note="Owned",allow_local_analysis=True)
        self.times=positions(4000)
        self.frames=tuple(b"\xff\xd8fixture\xff\xd9" for _ in self.times)
        p=patch("ai_office.semantic_video.samples",return_value=(self.times,self.frames))
        self.sampler=p.start()
        self.addCleanup(p.stop)
        self.report={"observations":[{"frame":i,"description":"Visible object","visible_text":None}
            for i in range(len(self.times))],"opening_hypothesis":{"explanation":"Contrast","frames":[0]},
            "structure_hypothesis":{"explanation":"Change","frames":[0,1]},"limitations":"Only sampled frames"}
        self.provider=Mock()
        self.provider.complete.return_value=Reply("fixture",json.dumps(self.report),10,10,.001)
        self.gateway=Gateway(self.provider,provider_name="openrouter")
        self.engine=SemanticVideo(self.c)
        self.ledger=BudgetLedger(self.c)
        self.ledger.configure("owner",self.p,10000,1000)

    def run_video(self,**kw):
        args={"authorization_note":"External inference permission","allow_provider_calls":True,"allow_media_disclosure":True}
        return self.engine.run("owner",self.p,self.task,self.source,"clip","unused.mp4",self.gateway,"fixture",**(args|kw))

    def test_scoped_permissions_and_billed_run(self):
        with self.assertRaises(PermissionError):
            self.run_video(allow_media_disclosure=False)
        self.sampler.assert_not_called()
        self.provider.complete.assert_not_called()
        result=self.run_video()
        self.assertEqual(result["state"],"answered")
        self.assertEqual(self.provider.complete.call_args.args[0].images,self.frames)
        self.assertEqual(self.ledger.status("owner",self.p)["spent"],1000)
        self.assertEqual(self.c.task(self.task)["state"],"queued")
        self.assertEqual(self.engine.overview("owner",self.other)["runs"],[])
        self.assertEqual(self.engine.overview("owner",self.p)["runs"][0]["report"],self.report)
        with self.assertRaises(ValueError):
            self.run_video()
        self.provider.complete.assert_called_once()

    def test_schema_and_reference_reject(self):
        self.report["opening_hypothesis"]["frames"]=[99]
        self.provider.complete.return_value=Reply("fixture",json.dumps(self.report),10,10,.001)
        with self.assertRaises(ValueError):
            self.run_video()
        self.assertEqual(self.ledger.status("owner",self.p)["spent"],1000)
        self.assertIsNone(self.engine.overview("owner",self.p)["runs"][0]["report"])

    def test_unknown_cost(self):
        self.provider.complete.return_value=Reply("fixture",json.dumps(self.report),10,10)
        with self.assertRaises(BudgetError):
            self.run_video()
        self.assertTrue(self.ledger.status("owner",self.p)["blocked"])

    def test_revoked_during_call_billing_preserved(self):
        def response(request,timeout):
            self.social.revoke("owner",self.source)
            return Reply("fixture",json.dumps(self.report),10,10,.001)
        self.provider.complete.side_effect=response
        with self.assertRaises(ValueError):
            self.run_video()
        self.assertEqual(self.engine.overview("owner",self.p)["runs"],[])
        self.assertEqual(self.ledger.status("owner",self.p)["spent"],1000)

    def test_tamper_and_remove(self):
        self.run_video()
        self.c.db.execute("UPDATE semantic_video_runs SET report='{}'")
        self.assertEqual(self.engine.overview("owner",self.p)["runs"][0]["state"],"invalid_evidence")
        VideoUnderstanding(self.c).remove("owner",self.p,self.source,"clip")
        self.assertEqual(self.engine.overview("owner",self.p)["runs"],[])

    def test_positions_and_schema(self):
        for duration in (500,1000,4000,60000):
            times=positions(duration)
            self.assertEqual(times,sorted(set(times)))
            self.assertTrue(1<=len(times)<=8)
            self.assertLess(times[-1],duration)
        self.assertEqual(parse_report(json.dumps(self.report),len(self.times)),self.report)
