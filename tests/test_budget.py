from contextlib import ExitStack
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock

from ai_office.budget import BudgetLedger, BudgetError, micros
from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, GatewayError, IncompleteReply, Reply
from ai_office.jobs import JobQueue
from ai_office.worker import execute_one


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.c = CompanyOS()
        self.addCleanup(self.c.close)
        self.project = self.c.create_project("owner","Pilot")
        self.q = JobQueue(self.c)
        self.b = BudgetLedger(self.c)
        self.provider = Mock()
        self.provider.complete.return_value = Reply("model","# Draft",10,8,.004)
        self.gateway = Gateway(self.provider)

    def task(self):
        task = self.c.create_task("owner","Draft","engineer",project_id=self.project)
        return task,self.q.enqueue(task)

    def run_job(self):
        return execute_one(self.q,self.gateway,"engineer","model",budget=self.b)

    def configure(self, limit=10000, reserve=6000):
        self.b.configure("owner",self.project,limit,reserve)

    def test_default_deny_and_owner_permission(self):
        task,job = self.task()
        with self.assertRaises(PermissionError):
            self.b.configure("engineer",self.project,10000,6000)
        with self.assertRaises(BudgetError):
            self.run_job()
        self.provider.complete.assert_not_called()
        self.assertEqual(self.c.task(task)["state"],"queued")

    def test_settle_and_exhaust(self):
        self.configure()
        self.task()
        self.run_job()
        self.task()
        self.run_job()
        self.assertEqual(self.b.status("owner",self.project)["spent"],8000)
        self.task()
        with self.assertRaises(BudgetError):
            self.run_job()
        self.assertEqual(self.provider.complete.call_count,2)

    def test_unknown_cost_blocks_and_requires_manual_reconciliation(self):
        self.configure()
        _,job = self.task()
        self.provider.complete.return_value = Reply("model","# Draft",10,8)
        self.run_job()
        status = self.b.status("owner",self.project)
        self.assertEqual(status["held"],6000)
        self.assertTrue(status["blocked"])
        task,_ = self.task()
        with self.assertRaises(BudgetError):
            self.run_job()
        self.provider.complete.assert_called_once()
        with self.assertRaises(ValueError):
            self.b.reconcile("owner",job,2000,"Invoice",request_stopped=False)
        self.b.reconcile("owner",job,2000,"Confirmed provider invoice",request_stopped=True)
        self.q.enqueue(task)
        self.provider.complete.return_value = Reply("model","# Draft",10,8,.004)
        self.run_job()
        self.assertEqual(self.b.status("owner",self.project)["spent"],6000)

    def test_provider_failure_retains_reservation(self):
        self.configure()
        task,job = self.task()
        self.provider.complete.side_effect = GatewayError("Timeout")
        with self.assertRaises(GatewayError):
            self.run_job()
        self.assertEqual(self.c.task(task)["state"],"queued")
        self.q.enqueue(task)
        with self.assertRaises(BudgetError):
            self.run_job()
        self.provider.complete.assert_called_once()
        self.assertEqual(self.b.status("owner",self.project)["attempts"][0]["state"],"uncertain")

    def test_truncated_reply_settles_known_charge_without_submitting_artifact(self):
        self.configure()
        task, job = self.task()
        self.provider.complete.side_effect = IncompleteReply("length", .003)
        with self.assertRaisesRegex(IncompleteReply, "length"):
            self.run_job()
        status = self.b.status("owner", self.project)
        self.assertEqual(status["spent"], 3000)
        self.assertEqual(status["held"], 0)
        self.assertIsNone(self.c.task(task)["evidence"])
        self.assertEqual(self.c.db.execute("SELECT status FROM work_jobs WHERE id=?", (job,)).fetchone()[0], "failed")

    def test_overrun_recorded_not_clamped(self):
        self.configure()
        self.task()
        self.provider.complete.return_value = Reply("model","# Draft",10,8,.02)
        self.run_job()
        status = self.b.status("owner",self.project)
        self.assertEqual(status["spent"],20000)
        self.assertEqual(status["available_micros"],-10000)
        self.assertTrue(status["blocked"])

    def test_durable_reservation_and_duplicate_attempt(self):
        with tempfile.TemporaryDirectory() as temp, ExitStack() as connections:
            path = str(Path(temp)/"ledger.db")
            first = CompanyOS(path)
            connections.callback(first.close)
            project = first.create_project("owner","Durable")
            queue = JobQueue(first)
            ledger = BudgetLedger(first)
            ledger.configure("owner",project,10000,5000)
            task = first.create_task("owner","Draft","engineer",project_id=project)
            job = queue.enqueue(task)
            queue.claim("engineer","fixture","model")
            ledger.reserve(task,job,"fixture","model")
            second = CompanyOS(path)
            connections.callback(second.close)
            other = BudgetLedger(second)
            self.assertTrue(other.status("owner",project)["blocked"])
            with self.assertRaises(BudgetError):
                other.reserve(task,job,"fixture","model")

    def test_amount_validation(self):
        self.assertEqual(micros("0.0000001"),1)
        for invalid in (True,None,"NaN","Infinity",-1,"bad"):
            with self.assertRaises(ValueError):
                micros(invalid)

    def test_automatic_retries_rejected(self):
        self.configure()
        self.task()
        gateway = Gateway(self.provider,retries=1)
        with self.assertRaises(BudgetError):
            execute_one(self.q,gateway,"engineer","model",budget=self.b)
        self.provider.complete.assert_not_called()
