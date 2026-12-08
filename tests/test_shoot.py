import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, Reply
from ai_office.shoot import parse_shots, plan_shoot, register_take


def fixture():
    shot = {"seconds": 5, "framing": "Wide", "camera": "Fixed", "action": "Door touches cabinet",
            "proof": "Both edges visible", "sound": "Record natural sound"}
    return {"setup": "Use a real door and cabinet", "acceptance": "Contact visible without sound",
            "shots": [shot, {**shot, "framing": "Top down"}]}


class ShootTests(unittest.TestCase):
    def test_plan_bound_to_submission_and_cached(self):
        company = CompanyOS()
        self.addCleanup(company.close)
        task = company.create_task("owner", "Show the door stopping", "designer")
        company.start("designer", task)
        report = {"plan": {"verdict": "reshoot", "reason": "No contact"}, "video": None, "audit": "Missing contact"}
        submission = company.submit_artifact("designer", task, json.dumps(report).encode())
        provider = Mock()
        provider.complete.return_value = Reply("example", json.dumps(fixture()), 10, 12)
        gateway = Gateway(provider)
        with self.assertRaises(ValueError):
            plan_shoot(company, task, "obsolete", gateway)
        first = plan_shoot(company, task, submission, gateway)
        self.assertEqual(first, plan_shoot(company, task, submission, gateway))
        self.assertEqual(first["plan"], fixture())
        provider.complete.assert_called_once()
        self.assertEqual(company.task(task)["state"], "review")
        self.assertEqual(company.events(task)[-1]["payload"]["submission"], submission)
        with (patch("ai_office.shoot.probe", return_value=(5, "Video: h264, yuv420p, 1920x1080\nrotation of -90.00 degrees")),
              patch("ai_office.shoot.digest", return_value="test hash")):
            take = register_take(company, task, submission, "ffmpeg", Path("take.mp4"))
            self.assertEqual((take["width"], take["height"]), (1080, 1920))
            self.assertEqual(take, register_take(company, task, submission, "ffmpeg", Path("take.mp4")))
        self.assertEqual(sum(e["kind"] == "reel.take_registered" for e in company.events(task)), 1)

    def test_reject_duration_and_incomplete_shots(self):
        for changes in ({"seconds": True}, {"seconds": 18}, {"camera": ""}, {"proof": None}):
            data = fixture()
            data["shots"][0].update(changes)
            with self.assertRaises(ValueError):
                parse_shots(json.dumps(data))
