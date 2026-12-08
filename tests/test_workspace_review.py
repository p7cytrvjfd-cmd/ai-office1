import json
import unittest
from unittest.mock import Mock

from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, GatewayError, Reply
from ai_office.jobs import JobQueue
from ai_office.office_graph import task_graph
from ai_office.workspace import changeset, record_check
from ai_office.workspace_review import packet, review_workspace


class WorkspaceReviewTests(unittest.TestCase):
    def setUp(self):
        self.company = CompanyOS()
        self.addCleanup(self.company.close)
        self.task = self.company.create_task("owner", "Show focus", "engineer")
        self.queue = JobQueue(self.company)
        sources = {"site.css": "a {outline: none}\n"}
        job = self.queue.enqueue(self.task, snapshot=json.dumps(sources))
        self.queue.claim("engineer", "fixture", "author", workspace=True)
        artifact = changeset(sources, json.dumps({"summary": "Provide outline", "edits": [
            {"path": "site.css", "before": "none", "after": "solid"}]}))
        self.version = self.queue.complete(job, json.dumps(artifact).encode(), {})
        self.provider = Mock()
        self.gateway = Gateway(self.provider)

    def reply(self, recommendation="supported", quote="visible on Tab"):
        return Reply("review-model", json.dumps({"recommendation": recommendation, "quote": quote,
                                                 "finding": "Check keyboard focus"}), 20, 10)

    def check(self, outcome="passed", report="Focus visible on Tab"):
        record_check(self.company, self.task, self.version, "keyboard", outcome, report)

    def review(self):
        return review_workspace(self.company, self.gateway, self.task, self.version, "review-model")

    def test_verified_submission_reaches_owner_and_graph(self):
        self.check()
        self.provider.complete.return_value = self.reply()
        result = self.review()
        self.assertEqual(result["outcome"], "awaiting_owner")
        request = self.provider.complete.call_args.args[0]
        evidence = json.loads(request.prompt)
        self.assertEqual(evidence["verification"][0]["submission"], self.version)
        self.assertIn("+a {outline: solid}", evidence["files"][0]["diff"])
        self.assertNotIn("content", evidence["files"][0])
        graph = task_graph(self.company, self.task)
        self.assertTrue(any(e["label"] == "отчёт для аудита" for e in graph["edges"]))
        self.assertEqual(self.company.task(self.task)["state"], "awaiting_owner")
        with self.assertRaises(ValueError):
            self.check()
        self.company.approve("owner", self.task)

    def test_failed_check_overrides_positive_and_feedback_reaches_worker(self):
        self.check()
        self.check("failed", "Focus lost after selecting project")
        self.provider.complete.return_value = self.reply()
        self.assertEqual(self.review()["outcome"], "revision")
        self.queue.enqueue(self.task, snapshot='{"site.css":"a {}"}')
        _, task, _ = self.queue.claim("engineer", "fixture", "author", workspace=True)
        self.assertIn("keyboard", task["review"])
        self.assertIn("Focus lost after selecting project", task["review"])

    def test_auditor_can_reject_despite_passing_check(self):
        self.check()
        self.provider.complete.return_value = self.reply("revise", "+a {outline: solid}")
        self.assertEqual(self.review()["outcome"], "revision")
        self.assertEqual(self.company.task(self.task)["review"], "Check keyboard focus")

    def test_insufficient_with_passing_check_keeps_task_open(self):
        self.check()
        self.provider.complete.return_value = self.reply("insufficient", "")
        self.assertEqual(self.review()["outcome"], "review")
        with self.assertRaises(ValueError):
            self.company.approve("owner", self.task)

    def test_missing_verification_holds_review_and_replay_is_free(self):
        self.provider.complete.return_value = self.reply(quote="outline: solid")
        self.assertEqual(self.review()["outcome"], "review")
        self.assertEqual(self.review()["outcome"], "review")
        self.provider.complete.assert_called_once()
        self.check()
        self.provider.complete.return_value = self.reply()
        self.assertEqual(self.review()["outcome"], "awaiting_owner")

    def test_late_response_cannot_override_fresh_evidence(self):
        self.check()
        def late_reply(*args):
            self.check("failed", "Focus disappeared on mobile")
            return self.reply()
        self.provider.complete.side_effect = late_reply
        self.assertEqual(self.review()["outcome"], "stale")
        self.assertEqual(self.company.task(self.task)["state"], "review")
        self.assertFalse(any(e["kind"] == "task.reviewed" for e in self.company.events(self.task)))

    def test_unsupported_citation_and_old_version(self):
        self.check()
        self.provider.complete.return_value = self.reply(quote="outline: solid")
        with self.assertRaises(GatewayError):
            self.review()
        with self.assertRaises(GatewayError):
            self.review()
        self.provider.complete.assert_called_once()
        with self.assertRaises(ValueError):
            packet(self.company, self.task, "another-version")
