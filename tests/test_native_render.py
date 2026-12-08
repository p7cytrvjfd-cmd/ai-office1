import copy
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from ai_office.native_render import inspect_video, render, validate

SCENE = {"seconds": 1, "objects": [{"shape": "cube", "position": [0,0,0], "scale": [1,1,1], "color": [.5,.5,.5], "spin": 1}]}


class RenderTests(unittest.TestCase):
    def test_schema(self):
        self.assertEqual(validate(SCENE), SCENE)
        for key, value in [("shape", "script"), ("position", [0,0,float('nan')]), ("scale", [0,1,1]), ("spin", True)]:
            bad = copy.deepcopy(SCENE)
            bad["objects"][0][key] = value
            with self.assertRaises(ValueError):
                validate(bad)
        for bad in ({**SCENE, "seconds": 16}, {**SCENE, "script": "x"}):
            with self.assertRaises(ValueError):
                validate(bad)

    def test_existing_output_protected(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.mp4"
            path.write_bytes(b"existing")
            with patch("ai_office.native_render.subprocess.run") as call:
                with self.assertRaises(ValueError):
                    render(SCENE, path)
                call.assert_not_called()
            self.assertEqual(path.read_bytes(), b"existing")

    def test_timeout_no_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "out.mp4"
            with patch("ai_office.native_render.subprocess.run", side_effect=subprocess.TimeoutExpired("blender", 1)):
                with self.assertRaises(subprocess.TimeoutExpired):
                    render(SCENE, path)
            self.assertFalse(path.exists())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg required")
    def test_real_mp4_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "fixture.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "color=c=gray:s=960x540:r=24:d=1", "-c:v", "libx264", str(path)], check=True, timeout=20)
            self.assertEqual(inspect_video(path, 1)["fps"], 24)
            with self.assertRaises(ValueError):
                inspect_video(path, 2)
