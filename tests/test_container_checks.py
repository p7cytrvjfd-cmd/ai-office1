import json
import os
import unittest
from unittest.mock import patch

from ai_office import container_checks as runner
from ai_office.core import CompanyOS
from ai_office.jobs import JobQueue
from ai_office.workspace import changeset
from ai_office.workspace_review import packet


GOOD = """import json
import os
import socket
import sys

assert os.getuid() == 65534
assert {name for _, name in socket.if_nameindex()} == {"lo"}
assert not any(k in os.environ for k in ("OPENROUTER_API_KEY", "OPENAI_API_KEY", "HTTP_PROXY"))
statuses = json.load(sys.stdin)
print(json.dumps({"total": len(statuses), "completed": statuses.count("completed"),
                  "blocked": statuses.count("blocked")}))
"""


class ContainerChecksTests(unittest.TestCase):
    def setUp(self):
        self.company = CompanyOS()
        self.addCleanup(self.company.close)
        self.queue = JobQueue(self.company)
        self.project = self.company.create_project("owner", "Project dashboard")

    def submit(self, candidate):
        task = self.company.create_task("owner", "Count statuses", "engineer", project_id=self.project)
        sources = {runner.SOURCE: "pass\n"}
        job = self.queue.enqueue(task, snapshot=json.dumps(sources), check=runner.PROFILE)
        self.queue.claim("engineer", "fixture", "fixture", workspace=True, job_id=job)
        reply = {"summary": "Calculate project totals",
                 "edits": [{"path": runner.SOURCE, "before": "pass", "after": candidate}]}
        artifact = changeset(sources, json.dumps(reply))
        return task, self.queue.complete(job, json.dumps(artifact).encode(), {})

    def test_required_evidence_and_duplicate_claim(self):
        task, version = self.submit(GOOD)
        with self.assertRaises(ValueError):
            self.company.review("auditor", task, True, "Accept", submission=version)

        def measure(source):
            with self.assertRaisesRegex(ValueError, "already running"):
                runner.run_check(self.company, task, version)
            return {"checks": [{"passed": True}], "source_sha256": runner.sha(source)}

        with patch.object(runner, "measure", side_effect=measure) as mocked:
            result = runner.run_check(self.company, task, version)
            self.assertEqual(runner.run_check(self.company, task, version), result)
            mocked.assert_called_once()
        self.assertEqual(packet(self.company, task, version)["verification"][0]["origin"], "container-runner")
        self.company.review("auditor", task, True, "Accept", submission=version)
        self.company.approve("owner", task)

    @unittest.skipUnless(os.getenv("AI_OFFICE_TEST_DOCKER") == "1", "requires a local pinned Docker image")
    def test_real_container_accepts_summary_and_blocks_regression(self):
        task, version = self.submit(GOOD)
        result = runner.run_check(self.company, task, version)
        self.assertEqual(result["outcome"], "passed", result)
        self.assertEqual(len(json.loads(result["report"])["checks"]), len(runner.CASES))
        self.company.review("auditor", task, True, "Checked all test cases", submission=version)
        self.company.approve("owner", task)
        task, version = self.submit(GOOD.replace('statuses.count("blocked")', '0'))
        result = runner.run_check(self.company, task, version)
        self.assertEqual(result["outcome"], "failed")
        self.assertIn("incorrect counts", result["report"])
        with self.assertRaises(ValueError):
            self.company.review("auditor", task, True, "Accept", submission=version)
