import json
import os
import unittest
from unittest.mock import Mock, patch

from ai_office import browser_checks as browser
from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, Reply
from ai_office.jobs import JobQueue
from ai_office.workspace import execute_workspace, record_check
from ai_office.workspace_review import packet, review_workspace


class BrowserCheckTests(unittest.TestCase):
    def setUp(self):
        self.company = CompanyOS()
        self.addCleanup(self.company.close)
        self.queue = JobQueue(self.company)
        self.task = self.company.create_task("owner", "Keep project filter keyboard accessible", "engineer")
        self.css = (browser.ASSETS / "style.css").read_text(encoding="utf-8")
        self.snapshot = json.dumps({browser.CSS: self.css})
        self.provider = Mock()
        self.gateway = Gateway(self.provider)

    def enqueue(self, profile):
        return self.queue.enqueue(self.task, snapshot=self.snapshot, check=profile)

    def submit(self, rule):
        self.provider.complete.return_value = Reply("fixture", json.dumps({"summary": "Adjust filter",
            "edits": [{"path": browser.CSS, "before": self.css, "after": self.css + "\n" + rule}]}), 1, 1)
        return execute_workspace(self.queue, self.gateway, "engineer", "fixture")

    def test_input_scoping_and_plan_replay(self):
        self.assertEqual(self.enqueue(browser.PROFILES[0]), self.enqueue(browser.PROFILES[0]))
        with self.assertRaises(ValueError):
            self.enqueue(browser.PROFILES[1])
        for source, profile in ((None, browser.PROFILES[0]), (self.snapshot, "unknown"),
                                ('{"other.css":"a{}"}', browser.PROFILES[0])):
            with self.assertRaises(ValueError):
                self.queue.enqueue(self.task, snapshot=source, check=profile)

    def test_browser_recovery_version_gate_and_replay(self):
        profile = "portal-responsive"
        self.enqueue(profile)
        with patch.object(browser, "measure", side_effect=RuntimeError("unavailable")), self.assertRaises(RuntimeError):
            self.submit("a {color: green}")
        version = self.company.task(self.task)["evidence"]
        self.assertEqual(self.company.task(self.task)["state"], "review")
        record_check(self.company, self.task, version, profile, "passed", "Operator report")
        with self.assertRaises(ValueError):
            self.company.review("auditor", self.task, True, "operator checked", submission=version)
        audit = Mock()
        with self.assertRaises(ValueError):
            review_workspace(self.company, audit, self.task, version, "fixture")
        audit.complete.assert_not_called()
        with patch.object(browser, "measure", return_value={"failures": []}) as measure:
            first = browser.run_check(self.company, self.task, version, profile)
            self.assertEqual(first, browser.run_check(self.company, self.task, version, profile))
            measure.assert_called_once()
        self.provider.complete.assert_called_once()
        evidence = packet(self.company, self.task, version)
        self.assertEqual([x["origin"] for x in evidence["verification"]], ["operator", "browser-runner"])
        self.company.review("auditor", self.task, True, "verified", submission=version)
        self.company.approve("owner", self.task)

    def test_late_measurement_cannot_attach_after_revision(self):
        self.enqueue(None)
        version = self.submit("a {color: green}")["submission"]
        def late(inputs):
            self.company.review("auditor", self.task, False, "revise", submission=version)
            return {"failures": []}
        with patch.object(browser, "measure", side_effect=late), self.assertRaises(ValueError):
            browser.run_check(self.company, self.task, version, "portal-responsive")
        self.assertFalse(browser.recorded(self.company.db, self.task, version, "portal-responsive"))

    @unittest.skipUnless(os.getenv("AI_OFFICE_TEST_BROWSER") == "1", "opt-in local Playwright/Chromium required")
    def test_real_mobile_regression_blocks_acceptance(self):
        self.enqueue("portal-responsive")
        result = self.submit("@media (max-width: 600px) { #projectFilter { display: none } }")
        check = result["verification"]
        self.assertEqual(check["outcome"], "failed")
        data = json.loads(check["report"])
        self.assertTrue(data["failures"])
        self.assertTrue(all(f.startswith("390px:") for f in data["failures"]))
        desktop, mobile = data["measurements"]
        self.assertTrue(desktop["candidate"]["reachable"])
        self.assertTrue(mobile["baseline"]["reachable"])
        self.assertFalse(mobile["candidate"]["reachable"])
        with self.assertRaises(ValueError):
            self.company.review("auditor", self.task, True, "looks fine", submission=result["submission"])
        self.provider.complete.return_value = Reply("fixture", json.dumps({"recommendation": "insufficient",
            "finding": "Manual review", "quote": ""}), 1, 1)
        decision = review_workspace(self.company, self.gateway, self.task, result["submission"], "fixture")
        self.assertEqual(decision["outcome"], "revision")
        self.assertIn("390px:", self.company.task(self.task)["review"])
