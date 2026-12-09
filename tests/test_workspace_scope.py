import json
from pathlib import Path
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import Mock

from ai_office.budget import BudgetError, BudgetLedger
from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, GatewayError, OpenRouterChat, Reply
from ai_office.jobs import JobQueue
from ai_office.workspace import WorkspaceScope, execute_workspace, preview, run_authorized


class WorkspaceScopeTests(unittest.TestCase):
    def setUp(self):
        self.company = CompanyOS()
        self.addCleanup(self.company.close)
        self.queue = JobQueue(self.company)
        self.ledger = BudgetLedger(self.company)
        self.project = self.company.create_project("owner", "Portal")
        self.other = self.company.create_project("owner", "Separate")
        other_task = self.company.create_task("owner", "Other work", "engineer", project_id=self.other)
        self.other_job = self.queue.enqueue(other_task, snapshot='{"other.css":"a{}"}')
        self.task = self.company.create_task("owner", "Implement approved focus", "engineer", project_id=self.project)
        self.provider = Mock()
        self.gateway = Gateway(self.provider, provider_name="openrouter")
        edit = {"path": "site.css", "before": "none", "after": "solid"}
        self.provider.complete.return_value = Reply("actual", json.dumps({"summary": "Focus",
            "edits": [edit]}), 5, 10, .002)

    def enqueue(self):
        job = self.queue.enqueue(self.task, snapshot='{"site.css":"a {outline: none}"}')
        return WorkspaceScope(self.project, job, "engineer", "requested", "actual")

    def run_scope(self, scope, approval):
        return run_authorized(self.queue, self.gateway, scope, approval, allow_provider_calls=True)

    def test_exact_project_and_approved_handoff(self):
        design = self.company.create_task("owner", "Specify focus", "designer", project_id=self.project,
                                          require_artifact=True)
        self.company.add_dependency("owner", self.task, design)
        scope = self.enqueue()
        self.company.start("designer", design)
        version = self.company.submit_artifact("designer", design, b"Solid ring")
        self.company.review("auditor", design, True, "Checked", submission=version)
        with self.assertRaises(ValueError):
            preview(self.queue, scope)
        self.company.approve("owner", design)
        self.ledger.configure("owner", self.project, 10000, 5000)
        plan = preview(self.queue, scope)
        self.assertEqual(plan["upstream"][0]["submission"], version)
        self.assertNotIn("Solid ring", json.dumps(plan))
        result = self.run_scope(scope, plan["sha256"])
        self.assertEqual(result["job"], scope.job)
        self.assertEqual(self.ledger.status("owner", self.project)["spent"], 2000)
        prompt = json.loads(self.provider.complete.call_args.args[0].prompt)
        self.assertEqual(prompt["approved_upstream"][0]["text"], "Solid ring")
        self.assertEqual(self.company.db.execute("SELECT status FROM work_jobs WHERE id=?",
                                                (self.other_job,)).fetchone()[0], "queued")
        with self.assertRaises(ValueError):
            self.run_scope(scope, plan["sha256"])
        self.provider.complete.assert_called_once()

    def test_wrong_scope_mutated_snapshot_and_missing_permission(self):
        scope = self.enqueue()
        approval = preview(self.queue, scope)["sha256"]
        with self.assertRaises(PermissionError):
            run_authorized(self.queue, self.gateway, scope, approval)
        with self.assertRaises(PermissionError):
            self.run_scope(replace(scope, project=self.other), approval)
        with self.assertRaises(ValueError):
            self.run_scope(replace(scope, model="another"), approval)
        self.company.db.execute("UPDATE workspace_jobs SET snapshot=? WHERE job_id=?",
                                ('{"site.css":"b {outline: none}"}', scope.job))
        with self.assertRaises(ValueError):
            self.run_scope(scope, approval)
        self.assertEqual(self.company.task(self.task)["state"], "queued")
        self.provider.complete.assert_not_called()

    def test_missing_budget_and_uncertain_attempt(self):
        scope = self.enqueue()
        with self.assertRaises(BudgetError):
            self.run_scope(scope, preview(self.queue, scope)["sha256"])
        self.provider.complete.assert_not_called()
        self.ledger.configure("owner", self.project, 10000, 5000)
        self.provider.complete.side_effect = GatewayError("Timeout")
        scope = self.enqueue()
        with self.assertRaises(GatewayError):
            self.run_scope(scope, preview(self.queue, scope)["sha256"])
        self.assertEqual(self.ledger.status("owner", self.project)["held"], 5000)
        scope = self.enqueue()
        with self.assertRaises(BudgetError):
            self.run_scope(scope, preview(self.queue, scope)["sha256"])
        self.provider.complete.assert_called_once()

    def test_changed_resolved_model_still_accounts_for_charge(self):
        self.ledger.configure("owner", self.project, 10000, 5000)
        scope = replace(self.enqueue(), resolved_model="different")
        with self.assertRaisesRegex(ValueError, "Resolved model"):
            self.run_scope(scope, preview(self.queue, scope)["sha256"])
        self.assertEqual(self.ledger.status("owner", self.project)["spent"], 2000)
        self.assertIsNone(self.company.task(self.task)["evidence"])

    def test_restart_and_duplicate_claim_across_connections(self):
        scope = self.enqueue()
        self.ledger.configure("owner", self.project, 10000, 5000)
        plan = preview(self.queue, scope)
        with tempfile.TemporaryDirectory() as folder:
            path = str(Path(folder) / "office.db")
            first = CompanyOS(path)
            try:
                self.company.db.backup(first.db)
                run_authorized(JobQueue(first), self.gateway, scope, plan["sha256"], allow_provider_calls=True)
            finally:
                first.close()
            second = CompanyOS(path)
            try:
                with self.assertRaises(ValueError):
                    run_authorized(JobQueue(second), self.gateway, scope, plan["sha256"], allow_provider_calls=True)
                self.assertEqual(second.task(self.task)["state"], "review")
                self.assertEqual(BudgetLedger(second).status("owner", self.project)["spent"], 2000)
            finally:
                second.close()
        self.provider.complete.assert_called_once()

    def test_builtin_adapter_cannot_take_unscoped_job(self):
        self.enqueue()
        provider = Mock(spec=OpenRouterChat)
        with self.assertRaises(PermissionError):
            execute_workspace(self.queue, Gateway(provider, provider_name="openrouter"), "engineer", "requested")
        provider.complete.assert_not_called()
