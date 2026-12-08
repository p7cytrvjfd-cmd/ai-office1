import json
import unittest

from ai_office.gateway import Request
from ai_office.reel import parse_plan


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
