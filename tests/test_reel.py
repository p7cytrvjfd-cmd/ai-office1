import json
import unittest

from ai_office.core import CompanyOS
from ai_office.gateway import Request
from ai_office.reel import parse_plan, registered_take
from ai_office.shoot import plan_shoot, register_take
from pathlib import Path
from unittest.mock import Mock, patch
from ai_office.gateway import Gateway, Reply


class ReelTests(unittest.TestCase):
    def test_plan_enforces_timing(self):
        plan = {"verdict": "edit", "reason": "Visible action", "cuts": [[1000, 4000]]}
        self.assertEqual(parse_plan(json.dumps(plan), 5), plan)
        for cuts in ([[1000, 6000]], [[True, 4000]], [[0, 499]], [[900, 100]],
                     [["1; video filter", 4000]], [[0, 4000]] * 5):
            with self.subTest(cuts=cuts), self.assertRaises(ValueError):
                parse_plan(json.dumps(dict(plan, cuts=cuts)), 5)

    def test_reshoot_has_no_cuts(self):
        plan = {"verdict": "reshoot", "reason": "Missing action", "cuts": []}
        self.assertEqual(parse_plan(json.dumps(plan), 5), plan)
        with self.assertRaises(ValueError):
            parse_plan(json.dumps(dict(plan, cuts=[[0, 3000]])), 5)

    def test_visual_input_is_bounded(self):
        valid = b"\xff\xd8image"
        Request("route", "system", "prompt", images=(valid,) * 8).validate()
        for images in ((valid,) * 9, (b"text",), (valid * 100000,)):
            with self.assertRaises(ValueError):
                Request("route", "system", "prompt", images=images).validate()

    def test_handoff_requires_version_verdict_and_exact_bytes(self):
        company = CompanyOS()
        self.addCleanup(company.close)
        task = company.create_task("owner", "Show the door stopping", "designer")
        company.start("designer", task)
        evidence = b'{"plan":{"verdict":"reshoot","reason":"Missing shot"},"audit":"Missing shot"}'
        version = company.submit_artifact("designer", task, evidence)
        shot = dict(seconds=4, framing="Wide", camera="Fixed", action="Open door",
                    sound="Record contact", proof="Door meets cabinet")
        provider = Mock()
        provider.complete.return_value = Reply("fixture", json.dumps(
            {"setup": "Use an intact door", "acceptance": "Visible contact", "shots": [shot, shot]}), 4, 5)
        plan_shoot(company, task, version, Gateway(provider))
        with (patch("ai_office.shoot.probe", return_value=(5, "Video: h264, 1080x1920")),
              patch("ai_office.shoot.digest", return_value="registered")):
            register_take(company, task, version, "ffmpeg", Path("take.mp4"))
        with self.assertRaisesRegex(ValueError, "reviewer"):
            registered_take(company, company.task(task), version, "registered")
        company.review("auditor", task, False, "Please reshoot", submission=version)
        with self.assertRaisesRegex(ValueError, "match"):
            registered_take(company, company.task(task), version, "tampered")
        with self.assertRaises(ValueError):
            company.start("designer", task, revision_of="old")
        handoff = registered_take(company, company.task(task), version, "registered")
        self.assertEqual(handoff["shot_plan"]["shots"][0], shot)
        company.start("designer", task, revision_of=version)
        self.assertEqual(company.events(task)[-1]["payload"]["revision_of"], version)
