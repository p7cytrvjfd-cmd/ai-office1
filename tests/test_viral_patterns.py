import json
import time
import unittest
from unittest.mock import patch
from ai_office.core import CompanyOS
from ai_office.social_intelligence import SocialIntelligence
from ai_office.video_understanding import VideoUnderstanding
from ai_office.audio_intelligence import AudioIntelligence,energy,RATE
from ai_office.viral_patterns import ViralPatterns
from ai_office.skills import digest
from ai_office.command_center import snapshot

NOW=1800000000


class PatternTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.clock=patch("time.time",return_value=NOW)
        self.clock.start()
        self.addCleanup(self.clock.stop)
        self.p=self.c.create_project("owner","Media")
        self.other=self.c.create_project("owner","Other")
        self.social=SocialIntelligence(self.c)
        self.source=self.register(self.p,"Fixture")
        self.engine=ViralPatterns(self.c)

    def register(self,project,name):
        return self.social.register("owner",project,platform="instagram",name=name,niche="Cooking",
            rights="owned_export",authorization_note="Owned metrics",view_definition="views",retention_days=1)

    def clip(self,i,short=True,growth=100,*,source=None,project=None,age=7200,interval=3600,sha=None,audio=False,stale=0):
        source=source or self.source
        project=project or self.p
        key=str(i)
        sha=sha or digest({"fixture":i})
        observed=NOW-stale
        published=observed-interval-age
        base={"item_key":key,"published":published,"likes":None,"comments":None,"shares":None}
        self.social.ingest("owner",source,[{**base,"observed":observed-interval,"views":1000},
                                         {**base,"observed":observed,"views":1000+growth}])
        duration=10000 if short else 20000
        cuts=[500,1000] if short else []
        r={"protocol":"ordo.video.measurement.v1","metadata":{"duration_ms":duration,"audio_present":audio},
           "transition_candidates_ms":cuts,"opening":{"window_ms":3000,"transition_candidates":len(cuts)}}
        with patch("ai_office.video_understanding.analyze",return_value={"media_sha256":sha,"media_bytes":100,
                   "report":r,"report_sha256":digest(r)}):
            VideoUnderstanding(self.c).measure("owner",project,source,key,"fixture.mp4",
                rights="owned_media",authorization_note="Owned clip",allow_local_analysis=True)
        if audio:
            raw=bytes(RATE)+b"\x00\x40"*RATE if short else b"\x00\x40"*RATE
            with patch("ai_office.audio_intelligence.measure_file",return_value=energy(raw)):
                AudioIntelligence(self.c).measure("owner",project,source,key,"fixture.mp4",allow_local_analysis=True)

    def source_data(self):
        return next(s for s in self.engine.overview("owner",self.p)["sources"] if s["source_id"]==self.source)

    def test_all_items_not_top_twenty_and_medians(self):
        for i in range(24):
            self.clip(i,i<12,200 if i<12 else 100)
        data=self.source_data()
        self.assertEqual(data["included"],24)
        g=data["cohorts"][0]
        c=g["comparisons"][0]
        self.assertEqual((c["yes_count"],c["no_count"],c["yes_median"],c["no_median"],c["difference"]),(12,12,200,100,100))
        self.assertEqual(c["hypothesis"]["status"],"unvalidated_experiment_proposal")
        self.assertEqual(g["evidence_sha256"],digest(g["rows"]))
        self.assertEqual(g["comparisons"][2]["unknown_count"],24)

    def test_minimum_and_age_bands(self):
        for i in range(12):
            self.clip(i,i<6,age=7200 if i<6 else 90000)
        groups=self.source_data()["cohorts"]
        self.assertEqual(len(groups),2)
        self.assertTrue(all(g["comparisons"][0]["state"]=="insufficient_evidence" for g in groups))

    def test_duplicate_and_stale_and_damage(self):
        self.clip(1,sha="a"*64)
        self.clip(2,sha="a"*64)
        self.clip(3,stale=90000)
        self.clip(4)
        self.c.db.execute("UPDATE video_measurements SET report='{}' WHERE item_key='4'")
        s=self.source_data()
        self.assertEqual(s["included"],0)
        self.assertEqual(s["exclusions"],{"duplicate_media":2,"latest_older_than_24h":1,"invalid_video":1})

    def test_audio_optional_no_text_claim(self):
        for i in range(12):
            self.clip(i,i<6,200 if i<6 else 100,audio=True)
        group=self.source_data()["cohorts"][0]
        c=group["comparisons"][2]
        self.assertEqual((c["yes_count"],c["no_count"],c["unknown_count"]),(6,6,0))
        self.assertTrue(all(r["evidence"]["audio"] for r in group["rows"]))
        self.assertNotIn("semantic",group["rows"][0]["features"])
        self.c.db.execute("UPDATE audio_measurements SET report='{}' WHERE item_key='0'")
        c=self.source_data()["cohorts"][0]["comparisons"][2]
        self.assertEqual(c["unknown_count"],1)
        self.assertEqual(c["state"],"insufficient_evidence")

    def test_scope_revocation_and_read_only(self):
        other=self.register(self.other,"OTHER_SECRET")
        self.clip(1,source=other,project=self.other)
        self.clip(2)
        before=self.c.db.total_changes
        data=snapshot(self.c,"owner",self.p)["viral_patterns"]
        self.assertNotIn("OTHER_SECRET",json.dumps(data))
        self.assertEqual(self.c.db.total_changes,before)
        with self.assertRaises(PermissionError):
            self.engine.overview("designer",self.p)
        self.social.revoke("owner",self.source)
        self.assertEqual(self.engine.overview("owner",self.p)["sources"],[])

    def test_same_niche_different_sources_not_combined(self):
        second=self.register(self.p,"Second")
        for i in range(6):
            self.clip(i,True)
            self.clip(i,False,source=second)
        sources=self.engine.overview("owner",self.p)["sources"]
        self.assertEqual(len(sources),2)
        self.assertTrue(all(s["cohorts"][0]["comparisons"][0]["state"]=="insufficient_evidence" for s in sources))
