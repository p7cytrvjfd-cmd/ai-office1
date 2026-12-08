import copy
import json
import unittest

from ai_office.scene_benchmark import PROTOCOL, run_pairs, score
from ai_office.skills import digest


def fixture():
    cases = [{"seconds": n, "counts": {"cube": 1, "sphere": 0, "cylinder": 0},
              "monochrome": True, "min_moving": 1} for n in (1, 2, 3)]
    plan = {"protocol": PROTOCOL, "holdout": [digest(c) for c in cases],
            "baseline": "base", "challenger": "candidate", "min_wins": 1, "max_total_micros": 0}
    responses = {}
    for i, case in enumerate(cases):
        scene = {"seconds": case["seconds"], "objects": [{"shape": "cube", "position": [0,0,0],
                 "scale": [1,1,1], "color": [.5,.5,.5], "spin": 1}]}
        baseline = copy.deepcopy(scene)
        if i == 0:
            baseline["objects"][0]["spin"] = 0
        responses[digest(case)] = {"baseline": {"version": "base", "response": json.dumps(baseline), "cost_micros": 0},
                                   "challenger": {"version": "candidate", "response": json.dumps(scene), "cost_micros": 0}}
    return plan, cases, responses


class SceneBenchmarkTests(unittest.TestCase):
    def test_actual_contract_checks(self):
        plan, cases, responses = fixture()
        result = run_pairs(plan, cases, responses)
        self.assertEqual(result["outcome"]["wins"], 1)
        self.assertTrue(result["outcome"]["eligible"])
        self.assertEqual(result["evidence"][0]["origin"] if "origin" in result["evidence"][0] else result["origin"],
                         "offline_checks_of_operator_supplied_outputs")

    def test_critical_invalid_scene(self):
        plan, cases, responses = fixture()
        responses[digest(cases[1])]["challenger"]["response"] = '{"script":"bad"}'
        result = run_pairs(plan, cases, responses)
        self.assertEqual(result["outcome"]["critical"], 1)
        self.assertFalse(result["outcome"]["eligible"])

    def test_holdout_tamper_and_version_mismatch(self):
        plan, cases, responses = fixture()
        wrong = copy.deepcopy(cases)
        wrong[0]["seconds"] = 4
        with self.assertRaises(ValueError):
            run_pairs(plan, wrong, responses)
        responses[digest(cases[0])]["baseline"]["version"] = "wrong"
        with self.assertRaises(ValueError):
            run_pairs(plan, cases, responses)

    def test_declared_cost_and_monochrome(self):
        plan, cases, responses = fixture()
        response = responses[digest(cases[0])]["challenger"]
        response["cost_micros"] = 1
        self.assertFalse(run_pairs(plan, cases, responses)["outcome"]["eligible"])
        scene = json.loads(response["response"])
        scene["objects"][0]["color"] = [1,0,0]
        self.assertIn("monochrome", score(cases[0], json.dumps(scene))["failures"])
