import json
import unittest
from unittest.mock import Mock

from ai_office.academy import activate, prepare, rollback
from ai_office.core import CompanyOS
from ai_office.council import Council
from ai_office.evaluate import case_brief
from ai_office.gateway import Gateway
from ai_office.library import council_practices


class AcademyGateTests(unittest.TestCase):
    def setUp(self):
        self.c = CompanyOS()
        self.addCleanup(self.c.close)
        self.db = self.c.db
        prepare(self.db)
        self.base = council_practices(self.db)["dev-ceo"]
        self.task = self.c.create_task("owner", "Test practice", "engineer", require_artifact=True)
        self.c.start("engineer", self.task)
        self.version = self.c.submit_artifact("engineer", self.task, b'{"candidate":"fixture"}')
        self.db.execute("INSERT INTO academy_runs VALUES(?,?,?,?,?,?)",
                        (self.task, "dev-ceo", json.dumps(self.base), self.version, "fixture", 1))

    def test_activation_requires_current_approved_evidence(self):
        self.assertIn("obra/superpowers@", self.base["verification"]["source"])
        self.assertIn("anthropics/skills@", council_practices()["design-ceo"]["browser_review"]["source"])
        with self.assertRaises(PermissionError):
            activate(self.c, "dev-ceo", self.task)
        with self.assertRaises(ValueError):
            activate(self.c, "owner", self.task)
        self.c.review("auditor", self.task, True, "Fixture reviewed", submission=self.version)
        self.c.approve("owner", self.task)
        self.db.execute("UPDATE academy_runs SET eligible=0")
        with self.assertRaises(ValueError):
            activate(self.c, "owner", self.task)
        self.db.execute("UPDATE academy_runs SET eligible=1")
        activate(self.c, "owner", self.task)
        self.assertEqual(council_practices(self.db)["dev-ceo"]["practice"], "fixture")
        with self.assertRaises(ValueError):
            activate(self.c, "owner", self.task)
        provider = Mock()
        provider.complete.side_effect = KeyboardInterrupt
        council = Council(self.c, Gateway(provider))
        with self.assertRaises(KeyboardInterrupt):
            council.run(self.task, "a", "b", brief=case_brief("remote_site"))
        ctx = json.loads(provider.complete.call_args.args[0].prompt)
        self.assertEqual(ctx["office_practice"]["id"], self.task)
        with self.assertRaises(PermissionError):
            rollback(self.c, "engineer", "dev-ceo")
        rollback(self.c, "owner", "dev-ceo")
        self.assertEqual(council_practices(self.db)["dev-ceo"], self.base)
        saved = self.db.execute("SELECT snapshot FROM council_practices WHERE task_id=?", (self.task,)).fetchone()
        self.assertEqual(json.loads(saved[0])["dev-ceo"]["practice"], "fixture")
