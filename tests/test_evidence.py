import hashlib
import sqlite3
import tempfile
import unittest
from pathlib import Path

from ai_office import CompanyOS


class EvidenceTests(unittest.TestCase):
    def setUp(self):
        self.company = CompanyOS()
        self.addCleanup(self.company.close)
        self.task = self.company.create_task("dev-ceo", "Check test results", "engineer", require_artifact=True)
        self.company.start("engineer", self.task)

    def test_policy_and_permissions(self):
        with self.assertRaises(ValueError):
            self.company.submit("engineer", self.task, "unverified reference")
        with self.assertRaises(PermissionError):
            self.company.submit_artifact("design-ceo", self.task, b"report")
        for invalid in (b"", b"x" * 1048577, "report"):
            with self.assertRaises(ValueError):
                self.company.submit_artifact("engineer", self.task, invalid)
        self.assertEqual(self.company.task(self.task)["state"], "running")
        self.assertEqual(len(self.company.events(self.task)), 2)

    def test_scoped_read_and_stale_verdict(self):
        submit = self.company.submit_artifact
        first = submit("engineer", self.task, b"v1")
        with self.assertRaises(PermissionError):
            self.company.read_artifact("designer", self.task, first)
        other = self.company.create_task("owner", "Other task", "designer")
        with self.assertRaises(ValueError):
            self.company.read_artifact("designer", other, first)
        self.company.review("auditor", self.task, False, "missing coverage", submission=first)
        self.company.start("engineer", self.task)
        second = submit("engineer", self.task, b"v2")
        for stale in (None, first):
            with self.assertRaises(ValueError):
                self.company.review("auditor", self.task, True, "reviewed", submission=stale)
        self.assertEqual(self.company.read_artifact("auditor", self.task, first), b"v1")
        self.assertEqual(self.company.read_artifact("auditor", self.task, second), b"v2")
        self.company.review("auditor", self.task, True, "reviewed v2", submission=second)
        self.company.approve("owner", self.task)
        self.assertEqual(self.company.events(self.task)[-1]["payload"], {
            "submission": second, "sha256": hashlib.sha256(b"v2").hexdigest(),
        })

    def test_corruption_before_review_and_after_acceptance(self):
        submission = self.company.submit_artifact("engineer", self.task, b"original")
        def replace(content):
            self.company.db.execute("UPDATE submissions SET content=? WHERE id=?", (content, submission))
        replace(b"changed")
        with self.assertRaises(ValueError):
            self.company.review("auditor", self.task, True, "ok", submission=submission)
        replace(b"original")
        self.company.review("auditor", self.task, True, "ok", submission=submission)
        replace(b"changed")
        self.company.db.execute("UPDATE submissions SET digest=?", (hashlib.sha256(b"changed").hexdigest(),))
        with self.assertRaises(ValueError):
            self.company.approve("owner", self.task)
        self.assertEqual(self.company.task(self.task)["state"], "awaiting_owner")

    def test_atomic_submission(self):
        self.company.db.execute("""CREATE TRIGGER fail_event BEFORE INSERT ON events
            BEGIN SELECT RAISE(ABORT, 'injected transaction failure'); END""")
        with self.assertRaises(sqlite3.IntegrityError):
            self.company.submit_artifact("engineer", self.task, b"data")
        self.assertEqual(self.company.db.execute("SELECT count(*) FROM submissions").fetchone()[0], 0)
        self.assertEqual(self.company.task(self.task)["state"], "running")

    def test_reopen_pre_artifact_database(self):
        with tempfile.TemporaryDirectory() as root:
            path = str(Path(root) / "old.db")
            old = sqlite3.connect(path)
            old.execute("""CREATE TABLE tasks(id TEXT PRIMARY KEY, goal TEXT NOT NULL,
                assignee TEXT NOT NULL, state TEXT NOT NULL, evidence TEXT, review TEXT)""")
            old.execute("INSERT INTO tasks VALUES('old','Goal','engineer','review','ref',NULL)")
            old.commit()
            old.close()
            company = CompanyOS(path)
            try:
                company.review("auditor", "old", False, "Attach bytes")
                company.start("engineer", "old")
                submission = company.submit_artifact("engineer", "old", b"report")
            finally:
                company.close()
            company = CompanyOS(path)
            try:
                self.assertEqual(company.read_artifact("auditor", "old", submission), b"report")
                company.review("auditor", "old", False, "Missing details", submission=submission)
                company.start("engineer", "old")
                with self.assertRaises(ValueError):
                    company.submit("engineer", "old", "ref")
            finally:
                company.close()
