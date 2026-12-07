import json
import unittest
from unittest.mock import Mock

from ai_office import CompanyOS
from ai_office.audit import inspect_submission
from ai_office.gateway import Gateway, GatewayError, Reply


class AdvisoryAuditTests(unittest.TestCase):
    def setUp(self):
        self.company = CompanyOS()
        self.addCleanup(self.company.close)
        self.task = self.company.create_task("owner", "Check navigation", "designer", require_artifact=True)
        self.company.start("designer", self.task)
        self.provider = Mock()
        self.gateway = Gateway(self.provider)

    def inspect(self, submission, actor="auditor"):
        return inspect_submission(self.company, self.gateway, actor, self.task, submission, "audit-model")

    def respond(self, quote):
        self.provider.complete.return_value = Reply("resolved", json.dumps({
            "recommendation": "supported", "finding": "Tab order checked", "quote": quote,
        }), 20, 15)

    def test_scoped_request_replay_and_no_state_transition(self):
        submission = self.company.submit_artifact("designer", self.task, b"Tab order: OK")
        self.respond("order: OK")
        first = self.inspect(submission)
        self.assertEqual(first, self.inspect(submission))
        self.provider.complete.assert_called_once()
        request = self.provider.complete.call_args.args[0]
        self.assertEqual(json.loads(request.prompt), {"goal": "Check navigation", "artifact": "Tab order: OK"})
        self.assertEqual(self.company.task(self.task)["state"], "review")
        with self.assertRaises(ValueError):
            self.company.approve("owner", self.task)

    def test_fabricated_quote_and_failed_replay(self):
        submission = self.company.submit_artifact("designer", self.task, b"Tab order: unknown")
        self.respond("PASS")
        for _ in range(2):
            with self.assertRaises(GatewayError):
                self.inspect(submission)
        self.provider.complete.assert_called_once()
        self.assertEqual(self.company.events(self.task)[-1]["payload"]["usage"], [20, 15])

    def test_unauthorized_or_unsendable_input(self):
        submission = self.company.submit_artifact("designer", self.task, bytes([255]))
        with self.assertRaises(PermissionError):
            self.inspect(submission, "design-ceo")
        with self.assertRaises(ValueError):
            self.inspect(submission)
        with self.assertRaises(ValueError):
            self.inspect("different")
        self.provider.complete.assert_not_called()
        self.assertEqual(self.company.events(self.task)[-1]["kind"], "task.submitted")
