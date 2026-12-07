import json
import unittest
from unittest.mock import Mock

from ai_office import CompanyOS
from ai_office.council import Council, Position
from ai_office.decision import Brief
from ai_office.evaluate import case_brief, run, score
from ai_office.gateway import Gateway, GatewayError, Reply
from ai_office.office_graph import task_graph


def fixture(choice="server_receipt"):
    return {"proposal": "Test fixture", "objection": "", "accepts_pair": False,
            "decision": {"choice": choice, "alternative": "device_queue" if choice == "server_receipt" else "server_receipt",
                         "fact_id": "deployment", "tradeoff": "fixture", "experiment": "fixture",
                         "failure_condition": "fixture"}}


class DecisionTests(unittest.TestCase):
    def setUp(self):
        self.company = CompanyOS()
        self.addCleanup(self.company.close)

    def test_invalid_citations_and_alternatives(self):
        brief = Brief.parse(case_brief("remote_site"))
        for key, value in (("fact_id", "invented"), ("choice", "absent"), ("alternative", "server_receipt"),
                           ("experiment", ""), ("failure_condition", None)):
            result = fixture()
            result["decision"][key] = value
            with self.assertRaises(GatewayError):
                Position.parse(json.dumps(result), brief)

    def test_constant_answer_fails_pair_and_oracle_is_private(self):
        provider = Mock()
        provider.complete.return_value = Reply("fixture", json.dumps(fixture()), 8, 4)
        gateway = Gateway(provider)
        run(self.company, gateway, "one", "two")
        report = score(self.company.db)
        self.assertEqual(report["paired_feasibility"], {"dev-ceo": False, "design-ceo": False})
        self.assertEqual(sum(p["feasible_choice"] for p in report["initial_positions"]), 2)
        for call in provider.complete.call_args_list:
            self.assertNotIn("expected", call.args[0].prompt)
        self.assertEqual(provider.complete.call_count, 8)
        task = self.company.db.execute("SELECT task_id FROM evaluation_cases WHERE name='remote_site'").fetchone()[0]
        graph = task_graph(self.company, task)
        self.assertEqual(len([e for e in graph["edges"] if e["target"] == "fact/deployment" and
                              e["label"] == "обоснование"]), 4)
        council = Council(self.company, gateway)
        self.assertEqual(council.run(task, "one", "two"), "escalated")
        with self.assertRaises(ValueError):
            council.run(task, "one", "two", brief=case_brief("shared_terminal"))
        self.assertEqual(provider.complete.call_count, 8)

    def test_invalid_position_stops_before_deliberation(self):
        provider = Mock()
        result = fixture()
        del result["decision"]
        provider.complete.return_value = Reply("fixture", json.dumps(result), 8, 4)
        with self.assertRaises(GatewayError):
            run(self.company, Gateway(provider), "one", "two")
        self.assertEqual(provider.complete.call_count, 1)
        self.assertEqual(score(self.company.db)["paired_feasibility"], {"dev-ceo": None, "design-ceo": None})
