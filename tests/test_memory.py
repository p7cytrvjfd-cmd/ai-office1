import json
import tempfile
from pathlib import Path
import unittest
from unittest.mock import Mock

from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, Reply
from ai_office.jobs import JobQueue
from ai_office.memory import Memory
from ai_office.worker import execute_one


class MemoryTests(unittest.TestCase):
    def setUp(self):
        self.c = CompanyOS()
        self.addCleanup(self.c.close)
        self.project = self.c.create_project("owner","Portal")
        self.m = Memory(self.c)

    def task(self, goal="Responsive layout", role="designer", project=None):
        return self.c.create_task("owner",goal,role,project_id=project or self.project,require_artifact=True)

    def outcome(self, accepted=True):
        task = self.task()
        self.c.start("designer",task)
        version = self.c.submit_artifact("designer",task,b"layout evidence")
        self.c.review("auditor",task,accepted,"Review notes",submission=version)
        if accepted:
            self.c.approve("owner",task)
        return self.m.observations("owner",self.project)[-1]

    def propose(self, event, previous=None):
        return self.m.propose("designer",event,"procedural","Responsive layout",
                              "Check mobile overflow",["responsive","layout"],previous=previous)

    def test_observation_capture_idempotency(self):
        accepted = self.outcome()
        rejected = self.outcome(False)
        self.assertEqual(accepted["kind"],"accepted")
        self.assertEqual(rejected["kind"],"rejected")
        self.assertEqual(self.m.collect("owner",self.project),0)
        self.assertEqual(len(self.m.observations("owner",self.project)),2)
        self.assertEqual(self.m.retrieve("designer",self.task()),[])

    def test_candidates_and_scope(self):
        record = self.propose(self.outcome()["event_seq"])
        target = self.task()
        self.assertEqual(self.m.retrieve("designer",target),[])
        with self.assertRaises(PermissionError):
            self.m.decide("designer",record,True,"Self approve")
        self.m.decide("owner",record,True,"Reviewed")
        self.assertEqual(self.m.retrieve("designer",target)[0]["id"],record)
        other = self.c.create_project("owner","Other")
        self.assertEqual(self.m.retrieve("designer",self.task(project=other)),[])
        self.assertEqual(self.m.retrieve("engineer",self.task(role="engineer")),[])
        with self.assertRaises(PermissionError):
            self.m.retrieve("engineer",target)
        self.assertEqual(self.m.retrieve("designer",self.task("Unrelated database migration")),[])

    def test_versioning_and_retirement(self):
        event = self.outcome()["event_seq"]
        first = self.propose(event)
        self.m.decide("owner",first,True,"Reviewed")
        second = self.propose(event,previous=first)
        target = self.task()
        self.assertEqual(self.m.retrieve("designer",target)[0]["id"],first)
        self.m.decide("owner",second,True,"Improved")
        self.assertEqual(self.m.retrieve("designer",target)[0]["id"],second)
        self.m.retire("owner",second,"Regression")
        self.assertEqual(self.m.retrieve("designer",target),[])

    def test_corruption_excludes_memory(self):
        source = self.outcome()
        record = self.propose(source["event_seq"])
        self.m.decide("owner",record,True,"Reviewed")
        self.c.db.execute("UPDATE submissions SET content=? WHERE id=?",(b"tampered",source["submission"]))
        self.assertEqual(self.m.retrieve("designer",self.task()),[])

    def test_worker_receives_frozen_context(self):
        record = self.propose(self.outcome()["event_seq"])
        self.m.decide("owner",record,True,"Reviewed")
        target = self.task()
        queue = JobQueue(self.c)
        job = queue.enqueue(target)
        provider = Mock()
        provider.complete.return_value = Reply("fixture","# Draft",10,8)
        execute_one(queue,Gateway(provider),"designer","fixture")
        req = provider.complete.call_args.args[0]
        memory = json.loads(req.prompt)["approved_memory"]
        self.assertEqual(memory[0]["id"],record)
        row = self.c.db.execute("SELECT snapshot FROM memory_contexts WHERE job_id=?",(job,)).fetchone()
        self.assertEqual(json.loads(row["snapshot"]),memory)
        self.m.retire("owner",record,"Withdraw")
        self.assertEqual(json.loads(row["snapshot"]),memory)

    def test_owner_preferences_and_failure_require_evidence(self):
        event = self.outcome()["event_seq"]
        with self.assertRaises(PermissionError):
            self.m.propose("designer",event,"owner","Preference","Hypothesis",["layout"])
        with self.assertRaises(ValueError):
            self.m.propose("owner",event,"failure","Failure","Claim",["layout"])
        with self.assertRaises(ValueError):
            self.m.propose("owner",99999,"semantic","Fact","Claim",["layout"])

    def test_persistence(self):
        with tempfile.TemporaryDirectory() as temp:
            path = str(Path(temp)/"memory.db")
            c = CompanyOS(path)
            try:
                project = c.create_project("owner","Persistent")
                task = c.create_task("owner","Layout","designer",project_id=project,require_artifact=True)
                c.start("designer",task)
                version = c.submit_artifact("designer",task,b"evidence")
                c.review("auditor",task,False,"Overflow",submission=version)
            finally:
                c.close()
            c = CompanyOS(path)
            try:
                self.assertEqual(Memory(c).observations("owner",project)[0]["kind"],"rejected")
            finally:
                c.close()
