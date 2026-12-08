import unittest
from unittest.mock import patch

from ai_office.batch import BatchProduction
from ai_office.core import CompanyOS


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.company = CompanyOS()
        self.addCleanup(self.company.close)
        self.project = self.company.create_project("owner", "Media")
        self.batch = BatchProduction(self.company)

    def create(self, count=2, key="order-1"):
        return self.batch.create("owner", self.project, key, "Two product spots", count)

    def test_compile_and_idempotency(self):
        b = self.create()
        self.assertEqual(self.create(), b)
        state = self.batch.status("owner", b)
        self.assertEqual(state["stage_counts"], {"queued": 6})
        self.assertEqual(sum(s["blocked"] for s in state["stages"]), 4)
        self.assertEqual(state["completed_storyboards"], 0)
        self.assertEqual(self.company.db.execute("SELECT count(*) FROM work_jobs").fetchone()[0], 6)
        with self.assertRaises(ValueError):
            self.create(3)

    def test_one_chain_moves_independently(self):
        b = self.create()
        first = self.batch.status("owner", b)["stages"][0]
        queue = self.batch.queue
        job, task, _ = queue.claim("designer", "fixture", "fixture")
        self.assertEqual(task["id"], first["task_id"])
        v = queue.complete(job["id"], b"Concept", {})
        self.company.review("auditor", task["id"], True, "Checked", submission=v)
        self.assertTrue(self.batch.status("owner", b)["stages"][1]["blocked"])
        self.company.approve("owner", task["id"])
        state = self.batch.status("owner", b)["stages"]
        self.assertFalse(state[1]["blocked"])
        self.assertTrue(state[2]["blocked"])
        self.assertFalse(state[3]["blocked"])
        self.assertTrue(state[4]["blocked"])
        job2, task2, _ = queue.claim("designer", "fixture", "fixture")
        self.assertEqual(task2["id"], state[1]["task_id"])
        self.assertEqual(self.company.dependency_inputs("designer", task2["id"])[0]["submission"], v)

    def test_atomic_rollback(self):
        with patch.object(self.batch.queue, "_enqueue", side_effect=RuntimeError("queue failure")):
            with self.assertRaises(RuntimeError):
                self.create()
        for table in ("production_batches", "production_stages", "tasks", "task_dependencies", "work_jobs", "events"):
            self.assertEqual(self.company.db.execute("SELECT count(*) FROM " + table).fetchone()[0], 0)
        self.create()

    def test_invalid_requests_and_permissions(self):
        for count in (0, 101, True):
            with self.assertRaises(ValueError):
                self.create(count)
        with self.assertRaises(PermissionError):
            self.batch.create("designer", self.project, "bad", "brief", 1)
        b = self.create()
        with self.assertRaises(PermissionError):
            self.batch.status("engineer", b)
        with self.assertRaises(ValueError):
            self.batch.create("owner", "missing", "bad", "brief", 1)

    def test_hundred_item_limit(self):
        b = self.create(100)
        state = self.batch.status("owner", b)
        self.assertEqual(len(state["stages"]), 300)
        self.assertEqual(sum(s["blocked"] for s in state["stages"]), 200)
