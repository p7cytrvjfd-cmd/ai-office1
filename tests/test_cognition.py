import json
import os
import unittest
from unittest.mock import Mock, patch

from ai_office import CompanyOS
from ai_office.council import Council
from ai_office.gateway import Gateway, GatewayError, IncompleteReply, OpenAIChat, RateLimited, Reply, Request, configured_gateway


class CouncilTests(unittest.TestCase):
    def setUp(self):
        self.company = CompanyOS()
        self.addCleanup(self.company.close)
        self.task = self.company.create_task("owner", "Evaluate a design", "designer")
        self.provider = Mock()
        self.council = Council(self.company, Gateway(self.provider))

    def run_meeting(self, agree):
        def complete(request, timeout):
            count = self.provider.complete.call_count
            position = {"proposal": f"position-{count}", "objection": "",
                        "accepts_pair": count >= 3 and agree}
            return Reply(request.model, json.dumps(position), 18, 8)
        self.provider.complete.side_effect = complete
        return self.council.run(self.task, "engine-model", "design-model")

    def test_independent_then_shared_and_idempotent(self):
        self.assertEqual(self.run_meeting(True), "agreed")
        calls = self.provider.complete.call_args_list
        prompts = [json.loads(call.args[0].prompt) for call in calls]
        self.assertEqual(prompts[:2], [{"goal": "Evaluate a design"}] * 2)
        self.assertEqual(prompts[2], prompts[3])
        self.assertEqual(set(prompts[2]["initial_positions"]), {"dev-ceo", "design-ceo"})
        self.assertEqual([call.args[0].model for call in calls], ["engine-model", "design-model"] * 2)
        self.assertEqual(self.run_meeting(True), "agreed")
        self.assertEqual(len(calls), 4)
        self.assertEqual(self.company.db.execute("SELECT sum(output_tokens) FROM council_turns").fetchone()[0], 32)
        self.assertEqual(self.company.task(self.task)["state"], "queued")
        with self.assertRaises(ValueError):
            self.company.approve("owner", self.task)

    def test_two_connections_resume_without_repeating_calls(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as root:
            path = str(Path(root) / "meeting.db")
            first = CompanyOS(path)
            second = CompanyOS(path)
            try:
                task = first.create_task("owner", "Review keyboard navigation", "designer")
                other = Council(second, Gateway(Mock()))
                def answer(request, timeout):
                    with self.assertRaisesRegex(GatewayError, "in_flight"):
                        other.run(task, "a", "b")
                    return Reply(request.model, json.dumps({
                        "proposal": "test", "objection": "", "accepts_pair": False
                    }), 4, 3)

                self.provider.complete.side_effect = answer
                council = Council(first, Gateway(self.provider))
                self.assertEqual(council.run(task, "a", "b"), "escalated")
                self.assertEqual(other.run(task, "a", "b"), "escalated")
                self.assertEqual(self.provider.complete.call_count, 4)
            finally:
                second.close()
                first.close()

    def test_escalation_after_one_review_each(self):
        self.assertEqual(self.run_meeting(False), "escalated")
        self.assertEqual(self.provider.complete.call_count, 4)

    def test_invalid_output_stops_and_is_audited(self):
        self.provider.complete.return_value = Reply("model", '{"command":"approve"}', 4, 3)
        for _ in range(2):
            with self.assertRaises(GatewayError):
                self.council.run(self.task, "a", "b")
        self.assertEqual(self.provider.complete.call_count, 1)
        event = self.company.events(self.task)[-1]
        self.assertEqual((event["kind"], event["payload"]["usage"]), ("council.failed", [4, 3]))

    def test_interrupted_request_is_never_reissued(self):
        self.provider.complete.side_effect = KeyboardInterrupt
        with self.assertRaises(KeyboardInterrupt):
            self.council.run(self.task, "a", "b")
        with self.assertRaisesRegex(GatewayError, "in_flight"):
            self.council.run(self.task, "a", "b")
        self.assertEqual(self.provider.complete.call_count, 1)


class GatewayTests(unittest.TestCase):
    request = Request("route", "instructions", "input", 24)

    def test_configuration_and_input(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY": ""}), self.assertRaises(GatewayError):
            OpenAIChat()
        provider = Mock()
        for req in (Request("", "s", "p"), Request("m", "s", "p", 0), Request("m", "s", "p"*33000)):
            with self.assertRaises(ValueError):
                Gateway(provider).complete(req)
        provider.complete.assert_not_called()

    @patch("ai_office.gateway.time.sleep")
    def test_bounded_retries(self, sleep):
        provider = Mock()
        provider.complete.side_effect = RateLimited()
        with self.assertRaises(RateLimited):
            Gateway(provider, retries=1).complete(self.request)
        self.assertEqual(provider.complete.call_count, 2)
        sleep.assert_called_once()

    @patch.dict(os.environ, {"OPENROUTER_API_KEY": "router-test", "OPENAI_API_KEY": "other-test"})
    @patch("ai_office.gateway.HTTPSConnection")
    def test_openrouter_route(self, connection):
        conn = connection.return_value
        conn.getresponse.return_value.status = 200
        conn.getresponse.return_value.read.return_value = json.dumps({
            "model": "vendor/model", "choices": [{"finish_reason": "stop", "message": {"content": "ok"}}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 1},
        }).encode()
        gateway = configured_gateway("openrouter")
        self.assertEqual(gateway.complete(self.request), Reply("vendor/model", "ok", 7, 1))
        connection.assert_called_once_with("openrouter.ai", timeout=30)
        method, endpoint, raw, headers = conn.request.call_args.args
        self.assertEqual((method, endpoint), ("POST", "/api/v1/chat/completions"))
        self.assertEqual(headers["Authorization"], "Bearer router-test")
        self.assertEqual(json.loads(raw)["max_tokens"], 24)
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}), self.assertRaises(GatewayError):
            configured_gateway("openrouter")

    @patch.dict(os.environ, {"OPENAI_API_KEY": "test-only"})
    @patch("ai_office.gateway.HTTPSConnection")
    def test_wire_contract_and_errors(self, connection):
        conn = connection.return_value
        response = conn.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({
            "model": "resolved", "choices": [{"finish_reason": "stop", "message": {"content": "ok"}}],
            "usage": {"prompt_tokens": 5, "completion_tokens": 1}
        }).encode()
        gateway = Gateway(OpenAIChat())
        self.assertEqual(gateway.complete(self.request), Reply("resolved", "ok", 5, 1))
        method, path, body, headers = conn.request.call_args.args
        self.assertEqual((method, path), ("POST", "/v1/chat/completions"))
        self.assertEqual(json.loads(body)["max_completion_tokens"], 24)
        self.assertEqual(headers["Authorization"], "Bearer test-only")
        for status, body in ((200, b"{}"), (200, b"x"*131073), (401, b"private detail")):
            response.status = status
            response.read.return_value = body
            with self.assertRaises(GatewayError) as caught:
                gateway.complete(self.request)
            self.assertNotIn("private detail", str(caught.exception))
        self.assertEqual(conn.close.call_count, 4)

    @patch.dict(os.environ, {"OPENROUTER_API_KEY": "test-only"})
    @patch("ai_office.gateway.HTTPSConnection")
    def test_truncated_openrouter_response_exposes_only_reason_and_cost(self, connection):
        response = connection.return_value.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps({
            "choices": [{"finish_reason": "length", "message": {"content": "private partial output"}}],
            "usage": {"cost": .003},
        }).encode()
        with self.assertRaises(IncompleteReply) as caught:
            configured_gateway("openrouter").complete(self.request)
        self.assertEqual(caught.exception.reason, "length")
        self.assertEqual(caught.exception.cost_usd, .003)
        self.assertNotIn("private partial output", str(caught.exception))

    @unittest.skipUnless(os.getenv("AI_OFFICE_LIVE_TEST") == "1", "explicit paid-test opt-in required")
    def test_live_provider(self):
        reply = Gateway(OpenAIChat()).complete(Request(os.environ["AI_OFFICE_TEST_MODEL"],
            "Answer in one short sentence.", "What is two plus two?", 128))
        self.assertTrue(reply.text.strip())
        self.assertGreater(reply.input_tokens, 0)
