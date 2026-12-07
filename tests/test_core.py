import tempfile
import unittest
from pathlib import Path

from ai_office import CompanyOS


class CoreTests(unittest.TestCase):
    def setUp(self):
        self.os = CompanyOS()

    def tearDown(self):
        self.os.close()

    def create(self):
        return self.os.create_task("dev-ceo", "Build feature", "engineer")

    def test_acceptance_requires_audit_and_owner(self):
        task = self.create()
        self.os.start("engineer", task)
        self.os.submit("engineer", task, "artifact:test-report")
        with self.assertRaises(PermissionError):
            self.os.review("dev-ceo", task, True, "looks good")
        with self.assertRaises(ValueError):
            self.os.approve("owner", task)
        self.os.review("auditor", task, True, "evidence reviewed")
        with self.assertRaises(PermissionError):
            self.os.approve("dev-ceo", task)
        self.os.approve("owner", task)
        self.assertEqual(self.os.task(task)["state"], "completed")
        self.assertEqual(len(self.os.events(task)), 5)

    def test_rejection_and_resubmission(self):
        task = self.create()
        self.os.start("engineer", task)
        self.os.submit("engineer", task, "artifact:first")
        self.os.review("auditor", task, False, "missing tests")
        self.assertEqual(self.os.task(task)["state"], "revision")
        self.os.start("engineer", task)
        self.os.submit("engineer", task, "artifact:second")
        self.assertIsNone(self.os.task(task)["review"])

    def test_cross_office_assignment_denied(self):
        with self.assertRaises(PermissionError):
            self.os.create_task("design-ceo", "Implement API", "engineer")

    def test_wrong_actor_and_empty_evidence(self):
        task = self.create()
        with self.assertRaises(PermissionError):
            self.os.start("designer", task)
        self.os.start("engineer", task)
        with self.assertRaises(ValueError):
            self.os.submit("engineer", task, " ")
        self.assertEqual(self.os.task(task)["state"], "running")
        self.assertEqual(len(self.os.events(task)), 2)

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as root:
            path = str(Path(root) / "company.db")
            first = CompanyOS(path)
            task = first.create_task("owner", "Persist state", "designer")
            first.close()
            second = CompanyOS(path)
            try:
                self.assertEqual(second.task(task)["state"], "queued")
                self.assertEqual(len(second.events(task)), 1)
            finally:
                second.close()


if __name__ == "__main__":
    unittest.main()
