import hashlib
import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_office.core import CompanyOS
from ai_office.social_intelligence import SocialIntelligence
from ai_office.video_understanding import VideoUnderstanding, analyze, visual_timeline, audio_timeline, PIXELS
from ai_office.skills import digest


class SignalTests(unittest.TestCase):
    def test_visual_transition_and_static(self):
        rows=visual_timeline(bytes(PIXELS)*2+bytes([255])*PIXELS*2)
        self.assertEqual([x["ms"] for x in rows if x["transition_candidate"]],[500])
        self.assertEqual(rows[0]["mean_luma"],0)
        self.assertEqual(rows[-1]["mean_luma"],1)
        with self.assertRaises(ValueError):
            visual_timeline(b"bad")

    def test_silence_and_pcm(self):
        data=bytes(8000)+b"\x00\x40"*4000
        rows=audio_timeline(data)
        self.assertEqual(rows[0]["rms_dbfs"],None)
        self.assertAlmostEqual(rows[1]["rms_dbfs"],-6.02,places=2)
        with self.assertRaises(ValueError):
            audio_timeline(b"bad")


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","Video")
        self.other=self.c.create_project("owner","Other")
        self.social=SocialIntelligence(self.c)
        self.source=self.social.register("owner",self.p,platform="instagram",name="Fixture",niche="Demo",
            rights="owned_export",authorization_note="Owned metrics",view_definition="views",retention_days=1)
        now=int(time.time())
        self.social.ingest("owner",self.source,[{"item_key":"clip","published":now-60,"observed":now,
            "views":100,"likes":None,"comments":None,"shares":None}])
        self.engine=VideoUnderstanding(self.c)
        report={"protocol":"ordo.video.measurement.v1","metadata":{"duration_ms":1000}}
        self.result={"media_sha256":"a"*64,"media_bytes":100,"report":report,"report_sha256":digest(report)}

    def measure(self,**kw):
        args={"rights":"owned_media","authorization_note":"Owned local file","allow_local_analysis":True}
        return self.engine.measure("owner",self.p,self.source,"clip","unused.mp4",**(args|kw))

    def test_scope_rights_and_no_duplicate(self):
        with patch("ai_office.video_understanding.analyze",return_value=self.result) as runner:
            with self.assertRaises(PermissionError):
                self.measure(allow_local_analysis=False)
            with self.assertRaises(ValueError):
                self.measure(rights="public")
            with self.assertRaises(KeyError):
                self.engine.measure("owner",self.other,self.source,"clip","unused.mp4",
                    rights="owned_media",authorization_note="Owned",allow_local_analysis=True)
            runner.assert_not_called()
            self.measure()
            with self.assertRaises(ValueError):
                self.measure()
            runner.assert_called_once()
        self.assertEqual(self.engine.overview("owner",self.other)["measurements"],[])
        self.assertEqual(self.engine.overview("owner",self.p)["measurements"][0]["state"],"measured")

    def test_integrity_revocation_and_cascade(self):
        with patch("ai_office.video_understanding.analyze",return_value=self.result):
            self.measure()
        self.c.db.execute("UPDATE video_measurements SET report='{}'")
        self.assertEqual(self.engine.overview("owner",self.p)["measurements"][0]["state"],"invalid_evidence")
        self.social.revoke("owner",self.source)
        self.assertEqual(self.engine.overview("owner",self.p)["measurements"],[])
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM video_measurements").fetchone()[0],0)

    def test_revoked_during_analysis(self):
        def revoke(*args,**kwargs):
            self.social.revoke("owner",self.source)
            return self.result
        with patch("ai_office.video_understanding.analyze",side_effect=revoke):
            with self.assertRaises(ValueError):
                self.measure()
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM video_measurements").fetchone()[0],0)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
class RealVideoTests(unittest.TestCase):
    def test_real_two_color_clip_with_audio(self):
        with tempfile.TemporaryDirectory() as tmp:
            clip=Path(tmp)/"fixture.mp4"
            subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i","color=c=black:s=160x90:r=24:d=2",
                "-f","lavfi","-i","color=c=white:s=160x90:r=24:d=2","-f","lavfi","-i","sine=frequency=440:sample_rate=8000:duration=4",
                "-filter_complex","[0:v][1:v]concat=n=2:v=1:a=0[v]","-map","[v]","-map","2:a","-c:v","libx264",
                "-threads","1","-pix_fmt","yuv420p","-c:a","aac",str(clip)],check=True,timeout=30,capture_output=True)
            result=analyze(clip)
            report=result["report"]
            self.assertEqual(result["media_sha256"],hashlib.sha256(clip.read_bytes()).hexdigest())
            self.assertEqual(report["metadata"]["duration_ms"],4000)
            self.assertEqual(len(report["visual_samples"]),16)
            self.assertEqual(len(report["transition_candidates_ms"]),1)
            self.assertLessEqual(abs(report["transition_candidates_ms"][0]-2000),250)
            self.assertTrue(report["audio_windows"])
            self.assertTrue(all(x["rms_dbfs"] is not None for x in report["audio_windows"]))
            self.assertEqual(report["opening"]["transition_candidates"],1)
            self.assertIsNone(report["transcript"])
