from contextlib import closing
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from ai_office import browser_checks, container_checks
from ai_office.budget import BudgetLedger
from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, Reply
from ai_office.jobs import JobQueue
from ai_office.office_graph import overview
from ai_office.orchestrator import Orchestrator
from ai_office.workspace import WorkspaceScope, preview


FIX = """import json
import sys
states = json.load(sys.stdin)
print(json.dumps({"total": len(states), "completed": states.count("completed"), "blocked": states.count("blocked")}))
"""
QUOTE = "mixed: total=4, completed=1, blocked=2 verified in Docker."


class WorkspaceDispatchTests(unittest.TestCase):
    def make(self, company, profile=container_checks.PROFILE, path=container_checks.SOURCE, source="pass\n"):
        project = company.create_project("owner", "ORDO")
        task = company.create_task("owner", "Fix project counts", "engineer", project_id=project)
        queue = JobQueue(company)
        job = queue.enqueue(task, snapshot=json.dumps({path: source}), check=profile)
        scope = WorkspaceScope(project, job, "engineer", "writer", "writer")
        return task, scope, preview(queue, scope)["sha256"]

    def provider(self, source=FIX, path=container_checks.SOURCE, before="pass", quote=QUOTE):
        provider = Mock()
        edit = {"path": path, "before": before, "after": source}
        provider.complete.side_effect = [
            Reply("writer", json.dumps({"summary": "Fix totals", "edits": [edit]}), 20, 40, .001),
            Reply("auditor", json.dumps({"recommendation": "supported", "finding": "Counts match",
                                         "quote": quote}), 20, 40, .002),
        ]
        return provider

    def run_job(self, company, scope, approval, provider, **kwargs):
        return Orchestrator(company).run_workspace(
            "owner", scope, approval, "auditor",
            gateway_factory=lambda name, **options: Gateway(provider, provider_name=name), **kwargs)

    @unittest.skipUnless(os.getenv("AI_OFFICE_TEST_DOCKER") == "1", "requires pinned local Docker image")
    def test_real_container_resume_and_owner_gate(self):
        provider = self.provider()
        with tempfile.TemporaryDirectory() as folder:
            db = str(Path(folder) / "office.db")
            with closing(CompanyOS(db)) as first:
                task, scope, approval = self.make(first)
                BudgetLedger(first).configure("owner", scope.project, 10000, 2000)
                blocked = self.run_job(first, scope, approval, provider)
                self.assertEqual(blocked["steps"][0]["reason"], "provider_permission_required")
                first_step = self.run_job(first, scope, approval, provider, allow_provider_calls=True, max_steps=1)
                self.assertEqual(first_step["steps"][0]["state"], "completed")
            with closing(CompanyOS(db)) as second:
                result = self.run_job(second, scope, approval, provider,
                                      allow_provider_calls=True, allow_container=True)
                self.assertEqual([s.get("action") for s in result["steps"]],
                                 ["workspace_check", "workspace_audit", None])
                self.assertEqual(second.task(task)["state"], "awaiting_owner", result)
                self.assertEqual(BudgetLedger(second).status("owner", scope.project)["spent"], 3000)
                self.run_job(second, scope, approval, provider, allow_provider_calls=True, allow_container=True)
            self.assertEqual(provider.complete.call_count, 2)

    def test_failed_check_returns_actionable_feedback_without_audit_charge(self):
        with closing(CompanyOS()) as company:
            task, scope, approval = self.make(company)
            BudgetLedger(company).configure("owner", scope.project, 10000, 2000)
            provider = self.provider()
            measured = {"checks": [{"name": "mixed", "passed": False, "error": "incorrect counts"}]}
            with patch.object(container_checks, "measure", return_value=measured):
                result = self.run_job(company, scope, approval, provider,
                                      allow_provider_calls=True, allow_container=True)
            self.assertEqual(result["steps"][-1]["result"]["outcome"], "revision")
            self.assertIn("mixed: incorrect counts", company.task(task)["review"])
            provider.complete.assert_called_once()

    def test_audit_budget_exhaustion_preserves_saved_stage(self):
        with closing(CompanyOS()) as company:
            task, scope, approval = self.make(company)
            ledger = BudgetLedger(company)
            ledger.configure("owner", scope.project, 2000, 2000)
            provider = self.provider()
            measured = {"checks": [{"name": "mixed", "passed": True, "summary": QUOTE}]}
            with patch.object(container_checks, "measure", return_value=measured) as measure:
                result = self.run_job(company, scope, approval, provider,
                                      allow_provider_calls=True, allow_container=True)
                self.assertEqual(result["steps"][-1]["error"], "BudgetError")
                self.assertEqual(company.task(task)["state"], "review")
                provider.complete.assert_called_once()
                ledger.configure("owner", scope.project, 6000, 2000)
                self.run_job(company, scope, approval, provider, allow_provider_calls=True)
                measure.assert_called_once()
            self.assertEqual(company.task(task)["state"], "awaiting_owner")
            self.assertEqual(provider.complete.call_count, 2)

    def test_project_task_blocker_clears_only_on_owner_approval(self):
        with closing(CompanyOS()) as company:
            project = company.create_project("owner", "ORDO")
            before = company.create_task("owner", "Design", "designer", project_id=project, require_artifact=True)
            after = company.create_task("owner", "Implementation", "engineer", project_id=project)
            company.add_dependency("owner", after, before)
            company.start("designer", before)
            version = company.submit_artifact("designer", before, b"Design")
            company.review("auditor", before, True, "Verified", submission=version)
            def row():
                return next(t for t in overview(company)["tasks"] if t["id"] == after)
            self.assertEqual(row()["Блокирующие задачи"], [{"id": before, "goal": "Design"}])
            company.approve("owner", before)
            self.assertNotIn("Блокирующие задачи", row())

    @unittest.skipUnless(os.getenv("AI_OFFICE_TEST_BROWSER") == "1", "requires local Playwright and Chromium")
    def test_real_browser_resume_and_mobile_revision(self):
        original = (browser_checks.ASSETS / "style.css").read_text(encoding="utf-8")
        valid = "#projectFilter:focus-visible { outline: 3px solid var(--mint); outline-offset: 3px; }"
        invalid = "@media (max-width: 600px) { #projectFilter { display: none; } }"
        quote = ("At 1440px and 390px the project selector is reachable by Tab and shows "
                 "a solid 3px mint outline with a 3px offset.")
        for rule, state, calls in ((valid, "awaiting_owner", 2), (invalid, "revision", 1)):
            with self.subTest(state=state), closing(CompanyOS()) as company:
                task, scope, approval = self.make(company, "portal-project-focus", browser_checks.CSS, original)
                BudgetLedger(company).configure("owner", scope.project, 10000, 2000)
                provider = self.provider(original + "\n" + rule, browser_checks.CSS, original, quote)
                result = self.run_job(company, scope, approval, provider, allow_provider_calls=True,
                                      allow_container=True)
                self.assertEqual(result["steps"][-1]["reason"], "browser_permission_required")
                version = company.task(task)["evidence"]
                self.assertIsNone(browser_checks.recorded(company.db, task, version, "portal-project-focus"))
                result = self.run_job(company, scope, approval, provider,
                                      allow_provider_calls=True, allow_browser=True)
                self.assertEqual(result["steps"][0]["action"], "workspace_check")
                self.assertEqual(company.task(task)["state"], state, result)
                self.assertEqual(provider.complete.call_count, calls)
                if state == "revision":
                    self.assertIn("390px:", company.task(task)["review"])
