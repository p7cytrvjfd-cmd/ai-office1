import shutil
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_office.core import CompanyOS
from ai_office.social_intelligence import SocialIntelligence
from ai_office.video_understanding import VideoUnderstanding,analyze
from ai_office.audio_intelligence import AudioIntelligence,energy,transcript,measure_file,RATE
from ai_office.skills import digest


class EnergyTests(unittest.TestCase):
    def test_quiet_and_energy_rise(self):
        report=energy(bytes(RATE)+b"\x00\x40"*RATE)
        self.assertEqual(report["quiet_intervals_ms"],[[0,500]])
        self.assertEqual(report["energy_rise_candidates_ms"],[500])
        self.assertEqual(report["audio_duration_ms"],1500)
        self.assertAlmostEqual(report["windows"][5]["rms_dbfs"],-6.02)
        self.assertIsNone(report["bpm"])
        self.assertIsNone(report["speech_detected"])
        for bad in (b"",b"x"):
            with self.assertRaises(ValueError):
                energy(bad)

    def test_transcript_bounds_and_binding(self):
        data={"media_sha256":"a"*64,"language":"ru","origin":"local_asr_export",
              "segments":[{"start_ms":0,"end_ms":500,"text":"Привет"}]}
        self.assertEqual(transcript(data,"a"*64,1000),data)
        with self.assertRaises(ValueError):
            transcript(data,"b"*64,1000)
        with self.assertRaises(ValueError):
            transcript(data,"a"*64,400)
        data["segments"].append({"start_ms":400,"end_ms":800,"text":"Overlap"})
        with self.assertRaises(ValueError):
            transcript(data,"a"*64,1000)


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","Audio")
        self.other=self.c.create_project("owner","Other")
        self.social=SocialIntelligence(self.c)
        self.source=self.social.register("owner",self.p,platform="youtube",name="Fixture",niche="Demo",
            rights="owned_export",authorization_note="Owned",view_definition="Views",retention_days=1)
        now=int(time.time())
        self.social.ingest("owner",self.source,[{"item_key":"clip","published":now-60,"observed":now,
             "views":1,"likes":None,"comments":None,"shares":None}])
        report={"protocol":"ordo.video.measurement.v1","metadata":{"duration_ms":1500,"audio_present":True}}
        with patch("ai_office.video_understanding.analyze",return_value={"media_sha256":"a"*64,"media_bytes":100,
             "report":report,"report_sha256":digest(report)}):
            VideoUnderstanding(self.c).measure("owner",self.p,self.source,"clip","unused.mp4",rights="owned_media",
                    authorization_note="Owned",allow_local_analysis=True)
        self.engine=AudioIntelligence(self.c)
        self.report=energy(bytes(RATE))
        self.data={"media_sha256":"a"*64,"language":"ru","origin":"operator_transcript",
                   "segments":[{"start_ms":0,"end_ms":500,"text":"Привет"}]}

    def measure(self,**kw):
        return self.engine.measure("owner",self.p,self.source,"clip","unused.mp4",**({"allow_local_analysis":True}|kw))

    def import_text(self,**kw):
        return self.engine.import_transcript("owner",self.p,self.source,"clip",self.data,
                     **({"authorization_note":"Permitted transcript","allow_transcript_storage":True}|kw))

    def test_permissions_scope_and_duplicate(self):
        with patch("ai_office.audio_intelligence.measure_file",return_value=self.report) as worker:
            with self.assertRaises(PermissionError):
                self.measure(allow_local_analysis=False)
            with self.assertRaises(KeyError):
                self.engine.measure("owner",self.other,self.source,"clip","unused.mp4",allow_local_analysis=True)
            worker.assert_not_called()
            self.measure()
            with self.assertRaises(ValueError):
                self.measure()
            worker.assert_called_once()
        with self.assertRaises(PermissionError):
            self.import_text(allow_transcript_storage=False)
        self.import_text()
        self.assertEqual(self.engine.overview("owner",self.other)["transcripts"],[])
        self.assertEqual(self.engine.overview("owner",self.p)["transcripts"][0]["state"],"imported_unverified")
        with self.assertRaises(ValueError):
            self.import_text()

    def test_revoked_during_analysis(self):
        def revoke(*args,**kwargs):
            self.social.revoke("owner",self.source)
            return self.report
        with patch("ai_office.audio_intelligence.measure_file",side_effect=revoke):
            with self.assertRaises(ValueError):
                self.measure()
        self.assertEqual(self.engine.overview("owner",self.p)["audio"],[])

    def test_tampering_and_cascade(self):
        self.import_text()
        with patch("ai_office.audio_intelligence.measure_file",return_value=self.report):
            self.measure()
        self.c.db.execute("UPDATE speech_transcripts SET report='{}'")
        self.assertEqual(self.engine.overview("owner",self.p)["transcripts"][0]["state"],"invalid_evidence")
        self.social.revoke("owner",self.source)
        for table in ("speech_transcripts","audio_measurements"):
            self.assertEqual(self.c.db.execute("SELECT count(*) FROM "+table).fetchone()[0],0)


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"FFmpeg required")
class RealAudioTests(unittest.TestCase):
    def test_real_audio_decode(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"tone.mp4"
            subprocess.run(["ffmpeg","-v","error","-nostdin","-f","lavfi","-i","color=c=black:s=160x90:r=24:d=2",
                "-f","lavfi","-i","sine=frequency=440:sample_rate=16000:duration=2","-c:v","libx264","-threads","1",
                "-pix_fmt","yuv420p","-c:a","aac","-shortest",str(path)],check=True,capture_output=True,timeout=30)
            m=analyze(path)
            r=measure_file(path,m["media_sha256"],m["report"]["metadata"]["duration_ms"])
            self.assertTrue(1900<=r["audio_duration_ms"]<=2200)
            self.assertTrue(any(w["rms_dbfs"] is not None for w in r["windows"]))
            with self.assertRaises(ValueError):
                measure_file(path,"b"*64,2000)
