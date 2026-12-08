from contextlib import closing
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock

from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, GatewayError, Reply
from ai_office.jobs import JobQueue
from ai_office.office_graph import task_graph
from ai_office.worker import execute_one


class JobTests(unittest.TestCase):
    def setUp(self):
        self.c = CompanyOS()
        self.addCleanup(self.c.close)
        self.queue = JobQueue(self.c)
        project = self.c.create_project("owner", "Local portal", "Keyboard-first interaction")
        self.c.create_project("owner", "Other tenant", "Do not include this unrelated brief")
        self.task = self.c.create_task("owner", "Draft interface error states", "designer", project_id=project)
        self.job = self.queue.enqueue(self.task)
        self.provider = Mock()
        self.provider.complete.return_value = Reply("model", "# Draft\nShow recovery steps.", 10, 8)
        self.gateway = Gateway(self.provider)

    def test_specialist_roles_and_existing_review_gate(self):
        self.assertEqual(self.queue.enqueue(self.task), self.job)
        self.assertIsNone(execute_one(self.queue, self.gateway, "engineer", "model"))
        self.provider.complete.assert_not_called()
        with self.assertRaisesRegex(ValueError, "active specialist"):
            self.c.start("designer", self.task)
        result = execute_one(self.queue, self.gateway, "designer", "model")
        version = result["submission"]
        self.assertEqual(self.c.read_artifact("auditor", self.task, version), b"# Draft\nShow recovery steps.")
        self.assertEqual(self.c.task(self.task)["state"], "review")
        with self.assertRaises(ValueError):
            self.c.approve("owner", self.task)
        self.c.review("auditor", self.task, False, "Include retry controls", submission=version)
        self.queue.enqueue(self.task)
        revised = execute_one(self.queue, self.gateway, "designer", "model")
        self.assertNotEqual(revised["submission"], version)
        prompt = json.loads(self.provider.complete.call_args.args[0].prompt)
        self.assertEqual(prompt["review"], "Include retry controls")
        self.assertIn("Show recovery steps", prompt["previous_draft_excerpt"])
        self.assertEqual(prompt["project"]["brief"], "Keyboard-first interaction")
        self.assertNotIn("unrelated brief", self.provider.complete.call_args.args[0].prompt)
        graph = task_graph(self.c, self.task)
        self.assertEqual(sum(n["kind"] == "job" for n in graph["nodes"]), 2)

    def test_failed_claim_restores_task(self):
        self.provider.complete.side_effect = GatewayError("Failure")
        with self.assertRaises(GatewayError):
            execute_one(self.queue, self.gateway, "designer", "model")
        self.assertEqual(self.c.task(self.task)["state"], "queued")
        self.assertNotEqual(self.queue.enqueue(self.task), self.job)

    def test_restart_and_abandon_fence(self):
        with tempfile.TemporaryDirectory() as temp:
            path = str(Path(temp) / "work.db")
            with closing(CompanyOS(path)) as first:
                task = first.create_task("owner", "Draft a spec", "engineer")
                q1 = JobQueue(first)
                job = q1.enqueue(task)
                self.assertEqual(q1.claim("engineer", "openai", "model")[0]["id"], job)
                with closing(CompanyOS(path)) as second:
                    q2 = JobQueue(second)
                    self.assertIsNone(q2.claim("engineer", "openai", "model"))
                    q2.abandon(job)
                    self.assertEqual(second.task(task)["state"], "queued")
                    replacement = q2.enqueue(task)
                    q2.claim("engineer", "openai", "model")
                    with self.assertRaises(ValueError):
                        q1.complete(job, b"late result", {})
                    self.assertEqual(second.task(task)["state"], "running")
                    q2.complete(replacement, b"current result", {})
                    self.assertEqual(first.task(task)["state"], "review")
