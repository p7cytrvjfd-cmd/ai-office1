import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ai_office.core import CompanyOS
from ai_office.management import Management
from ai_office.office_graph import overview, task_graph


class ManagementTests(unittest.TestCase):
    def setUp(self):
        self.c = CompanyOS()
        self.addCleanup(self.c.close)
        self.project = self.c.create_project("owner","Managed development")
        self.m = Management(self.c)
        self.m.enable("owner",self.project)

    def chain(self, limit=2):
        for actor,manager in (("owner","dev-ceo"),("dev-ceo","dev-coo"),
                              ("dev-coo","dev-head"),("dev-head","dev-lead")):
            self.m.grant(actor,self.project,manager,limit)

    def test_default_deny_and_hierarchy(self):
        with self.assertRaises(PermissionError):
            self.c.create_task("dev-ceo","Unapproved","engineer",project_id=self.project,require_artifact=True)
        with self.assertRaises(PermissionError):
            self.m.grant("owner",self.project,"dev-lead",2)
        with self.assertRaises(PermissionError):
            self.m.grant("dev-ceo",self.project,"dev-coo",2)
        self.chain()
        result = self.m.assign("dev-lead",self.project,"engineer","Implement API")
        self.assertEqual(self.c.task(result["task"])["assignee"],"engineer")
        self.assertEqual(self.c.task(result["task"])["state"],"queued")
        self.assertEqual(len(self.c.events(result["task"])),2)
        self.assertTrue(self.c._requires_artifact(result["task"]))
        self.assertTrue(any(n["id"]=="actor/dev-lead" and n["kind"]=="manager"
                            for n in task_graph(self.c,result["task"])["nodes"]))

    def test_project_and_office_scope(self):
        self.chain()
        other = self.c.create_project("owner","Other")
        self.m.enable("owner",other)
        for project,assignee in ((self.project,"designer"),(other,"engineer")):
            with self.assertRaises(PermissionError):
                self.m.assign("dev-lead",project,assignee,"Outside scope")
        with self.assertRaises(PermissionError):
            self.c.create_task("dev-lead","Unscoped","engineer")
        with self.assertRaises(PermissionError):
            self.m.grant("dev-lead",self.project,"design-coo",1)

    def test_ancestor_limits(self):
        self.chain(2)
        self.m.assign("dev-lead",self.project,"engineer","One")
        self.m.assign("dev-coo",self.project,"engineer","Two")
        with self.assertRaises(PermissionError):
            self.m.assign("dev-lead",self.project,"engineer","Three")
        with self.assertRaises(PermissionError):
            self.m.assign("dev-ceo",self.project,"engineer","Four")
        grants = {g["manager"]:g for g in self.m.status("owner",self.project)["grants"]}
        self.assertEqual(grants["dev-ceo"]["used"],2)
        self.assertEqual(grants["dev-lead"]["used"],1)
        self.assertEqual(grants["dev-lead"]["remaining"],0)
        self.assertEqual(len(overview(self.c)["management_grants"]),4)

    def test_revocation_propagates_and_preserves_existing_work(self):
        self.chain()
        task = self.m.assign("dev-lead",self.project,"engineer","One")["task"]
        self.m.revoke("owner",self.project,"dev-coo")
        with self.assertRaises(PermissionError):
            self.m.assign("dev-lead",self.project,"engineer","Two")
        with self.assertRaises(ValueError):
            self.m.grant("dev-ceo",self.project,"dev-coo",2)
        status = {g["manager"]:g for g in self.m.status("auditor",self.project)["grants"]}
        self.assertFalse(status["dev-lead"]["effective"])
        self.assertEqual(self.c.task(task)["state"],"queued")

    def test_atomic_assignment_rollback(self):
        self.chain()
        with patch("ai_office.jobs.JobQueue._enqueue",side_effect=RuntimeError("Failure")):
            with self.assertRaises(RuntimeError):
                self.m.assign("dev-lead",self.project,"engineer","One")
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM tasks").fetchone()[0],0)
        self.assertTrue(all(g["used"]==0 for g in self.m.status("owner",self.project)["grants"]))

    def test_audit_and_budget_authority_unchanged(self):
        self.chain()
        task = self.c.create_task("dev-lead","Evidence","engineer",project_id=self.project,require_artifact=True)
        self.c.start("engineer",task)
        version = self.c.submit_artifact("engineer",task,b"result")
        with self.assertRaises(PermissionError):
            self.c.review("dev-lead",task,True,"Accepted",submission=version)
        self.c.review("auditor",task,True,"Checked",submission=version)
        with self.assertRaises(PermissionError):
            self.c.approve("dev-ceo",task)
        self.c.approve("owner",task)
        with self.assertRaises(ValueError):
            self.c.create_task("dev-lead","No evidence","engineer",project_id=self.project)

    def test_legacy_compatibility_and_persistence(self):
        task = self.c.create_task("dev-ceo","Legacy","engineer")
        self.assertEqual(self.c.task(task)["state"],"queued")
        with tempfile.TemporaryDirectory() as temp:
            path = str(Path(temp)/"company.db")
            first = CompanyOS(path)
            try:
                project = first.create_project("owner","Persistent")
                management = Management(first)
                management.enable("owner",project)
                management.grant("owner",project,"dev-ceo",1)
                management.assign("dev-ceo",project,"engineer","One")
            finally:
                first.close()
            second = CompanyOS(path)
            try:
                with self.assertRaises(PermissionError):
                    Management(second).assign("dev-ceo",project,"engineer","Two")
            finally:
                second.close()
