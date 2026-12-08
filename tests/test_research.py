import unittest
from unittest.mock import patch

from ai_office.core import CompanyOS
from ai_office.memory import Memory
from ai_office.research import ResearchRegistry, discover, pin, validate_snapshot
from ai_office.skills import SkillRegistry

SNAPSHOT = {"repository":"example/tool","revision":"a"*40,"license":"MIT",
            "description":"Tool","archived":False,"observed_at":"2026-12-09T00:00:00+00:00"}


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.c = CompanyOS()
        self.addCleanup(self.c.close)
        self.project = self.c.create_project("owner","Research")
        self.r = ResearchRegistry(self.c)
        self.s = SkillRegistry(self.c)
        self.skill = self.s.register("owner",self.project,"engineer","Scene QA",["scene"],"Check schema")
        task = self.c.create_task("owner","Scene","engineer",project_id=self.project,require_artifact=True)
        self.c.start("engineer",task)
        sub = self.c.submit_artifact("engineer",task,b"Motion absent")
        self.c.review("auditor",task,False,"No motion",submission=sub)
        self.event = Memory(self.c).observations("owner",self.project)[0]["event_seq"]

    def source(self):
        return self.r.record("owner",self.project,SNAPSHOT)

    def screen(self,source):
        self.r.screen("auditor",source,True,license_note="Review fixture",security_note="No installation",
                      relevance_note="Potential QA method")

    def test_discovery_and_pin_contract(self):
        data = {"items":[{"full_name":"example/tool","description":"Tool","private":False}]}
        self.assertEqual(discover("scene QA",fetch=lambda _:data)[0]["repository"],"example/tool")
        replies = iter([{"full_name":"example/tool","private":False,"default_branch":"main",
                         "license":{"spdx_id":"MIT"},"archived":False},{"sha":"a"*40}])
        self.assertEqual(pin("example/tool",fetch=lambda _:next(replies))["revision"],"a"*40)
        with self.assertRaises(ValueError):
            pin("../x")
        with self.assertRaises(ValueError):
            validate_snapshot({**SNAPSHOT,"revision":"main"})

    def test_source_review_and_candidate(self):
        source=self.source()
        self.assertEqual(self.source(),source)
        with self.assertRaises(ValueError):
            self.r.hypothesize("owner",source,self.skill,self.event,"Check motion","Observed failure")
        with self.assertRaises(PermissionError):
            self.r.screen("owner",source,True,license_note="L",security_note="S",relevance_note="R")
        self.screen(source)
        result=self.r.hypothesize("owner",source,self.skill,self.event,"Check motion","Observed failure")
        self.assertNotEqual(result["candidate"],self.s.status("owner",self.skill)["skill"]["active_version"])
        self.assertEqual(self.r.status("owner",self.project)["sources"][0]["hypotheses"][0]["candidate"],result["candidate"])

    def test_scope_and_unknown_license(self):
        source=self.r.record("owner",self.project,{**SNAPSHOT,"license":"UNKNOWN"})
        with self.assertRaises(ValueError):
            self.screen(source)
        source=self.source()
        self.screen(source)
        other=self.c.create_project("owner","Other")
        skill=self.s.register("owner",other,"engineer","QA",["scene"],"Check schema")
        with self.assertRaises(ValueError):
            self.r.hypothesize("owner",source,skill,self.event,"Check motion","Wrong project")

    def test_atomic_handoff(self):
        source=self.source()
        self.screen(source)
        before=len(self.s.status("owner",self.skill)["versions"])
        with patch.object(self.r,"_event",side_effect=RuntimeError("Injected failure")):
            with self.assertRaises(RuntimeError):
                self.r.hypothesize("owner",source,self.skill,self.event,"Check motion","Observed failure")
        self.assertEqual(len(self.s.status("owner",self.skill)["versions"]),before)

    def test_metadata_integrity(self):
        source=self.source()
        self.c.db.execute("UPDATE research_sources SET snapshot='{}' WHERE id=?",(source,))
        with self.assertRaises(ValueError):
            self.screen(source)
