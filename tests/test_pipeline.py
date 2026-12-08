import json
import unittest
from unittest.mock import Mock

from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, Reply
from ai_office.jobs import JobQueue
from ai_office.worker import execute_one


class PipelineTests(unittest.TestCase):
    def setUp(self):
        self.c = CompanyOS()
        self.addCleanup(self.c.close)
        self.project = self.c.create_project("owner", "Media pilot")
        self.q = JobQueue(self.c)
        self.idea = self.make("Concept", "designer")
        self.script = self.make("Script", "engineer")

    def make(self, goal, actor):
        return self.c.create_task("owner", goal, actor, require_artifact=True,
                                  project_id=self.project)

    def test_handoff_requires_approval_and_preserves_version(self):
        self.c.add_dependency("owner", self.script, self.idea)
        with self.assertRaises(ValueError):
            self.c.start("engineer", self.script)
        self.q.enqueue(self.script)
        self.assertIsNone(self.q.claim("engineer", "openai", "model"))
        self.c.start("designer", self.idea)
        v = self.c.submit_artifact("designer", self.idea, b"Approved concept")
        self.c.review("auditor", self.idea, True, "Reviewed", submission=v)
        self.assertIsNone(self.q.claim("engineer", "openai", "model"))
        self.c.approve("owner", self.idea)
        provider = Mock()
        provider.complete.return_value = Reply("model", "# Script", 10, 8)
        execute_one(self.q, Gateway(provider), "engineer", "model")
        upstream = json.loads(provider.complete.call_args.args[0].prompt)["approved_upstream"]
        self.assertEqual(upstream[0]["submission"], v)
        self.assertEqual(upstream[0]["text"], "Approved concept")
        self.assertEqual(self.c.task(self.script)["state"], "review")

    def test_cycle_scope_and_permissions(self):
        with self.assertRaises(PermissionError):
            self.c.add_dependency("engineer", self.script, self.idea)
        self.c.add_dependency("owner", self.script, self.idea)
        with self.assertRaises(ValueError):
            self.c.add_dependency("owner", self.idea, self.script)
        with self.assertRaises(ValueError):
            self.c.add_dependency("owner", self.idea, self.idea)
        other = self.c.create_project("owner", "Other")
        foreign = self.c.create_task("owner", "Foreign", "designer",
                                     require_artifact=True, project_id=other)
        with self.assertRaises(ValueError):
            self.c.add_dependency("owner", self.script, foreign)
        with self.assertRaises(PermissionError):
            self.c.dependency_inputs("designer", self.script)

    def test_blocked_job_does_not_block_independent_job(self):
        self.c.add_dependency("owner", self.script, self.idea)
        self.q.enqueue(self.script)
        independent = self.make("Independent", "engineer")
        job = self.q.enqueue(independent)
        self.assertEqual(self.q.claim("engineer", "openai", "model")[0]["id"], job)

    def test_corruption_blocks_handoff(self):
        self.c.add_dependency("owner", self.script, self.idea)
        self.c.start("designer", self.idea)
        v = self.c.submit_artifact("designer", self.idea, b"Original")
        self.c.review("auditor", self.idea, True, "Reviewed", submission=v)
        self.c.approve("owner", self.idea)
        self.c.db.execute("UPDATE submissions SET content=? WHERE id=?", (b"Changed", v))
        with self.assertRaises(ValueError):
            self.c.start("engineer", self.script)
        self.assertEqual(self.c.task(self.script)["state"], "queued")
