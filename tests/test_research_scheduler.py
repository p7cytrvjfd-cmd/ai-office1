from datetime import datetime, timezone
import unittest
from unittest.mock import Mock, patch

from ai_office.core import CompanyOS
from ai_office.research_scheduler import ResearchScheduler
from ai_office.research import ResearchRegistry


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.project=self.c.create_project("owner","Research")
        self.s=ResearchScheduler(self.c)
        self.s.configure("owner",self.project,interval_seconds=60,daily_ticks=2,public_query="agent evaluation")
        self.search=Mock(return_value=[{"repository":"example/tool","description":"Fixture"}])

    def tick(self,now=100000,network=True):
        with patch("ai_office.research_scheduler.time.time",return_value=now):
            return self.s.tick("owner",self.project,allow_network=network,search=self.search)

    def test_disabled_and_network_opt_in(self):
        self.assertEqual(self.tick()["state"],"disabled")
        self.s.enable("owner",self.project,True)
        self.assertEqual(self.tick(network=False)["state"],"idle")
        self.search.assert_not_called()
        self.assertEqual(self.tick()["state"],"completed")
        self.search.assert_called_once_with("agent evaluation",limit=5)

    def test_global_production_priority(self):
        self.s.enable("owner",self.project,True)
        other=self.c.create_project("owner","Client")
        self.c.create_task("owner","Client work","engineer",project_id=other)
        self.assertEqual(self.tick()["reason"],"production_tasks")
        self.search.assert_not_called()

    def test_daily_limit_interval_and_dedup(self):
        self.s.enable("owner",self.project,True)
        self.assertEqual(len(self.tick()["inbox"]),1)
        self.assertEqual(self.tick(100020)["reason"],"interval")
        self.assertEqual(self.tick(100061)["inbox"],[])
        self.assertEqual(self.tick(100122)["reason"],"daily_limit")
        self.assertEqual(self.search.call_count,2)
        self.assertEqual(len(self.s.status("owner",self.project)["inbox"]),1)

    def test_offline_observation_after_client_completion(self):
        task=self.c.create_task("owner","Scene","engineer",project_id=self.project,require_artifact=True)
        self.c.start("engineer",task)
        version=self.c.submit_artifact("engineer",task,b"missing movement")
        self.c.review("auditor",task,False,"Missing motion",submission=version)
        self.c.start("engineer",task)
        version=self.c.submit_artifact("engineer",task,b"corrected movement")
        self.c.review("auditor",task,True,"Checked",submission=version)
        self.c.approve("owner",task)
        self.s.enable("owner",self.project,True)
        result=self.tick(network=False)
        self.assertEqual(result["kind"],"offline")
        self.assertEqual(self.s.status("owner",self.project)["inbox"][0]["kind"],"investigate_failure")
        self.search.assert_not_called()
        self.assertEqual(self.tick(100061,network=False)["state"],"idle")

    def test_policy_change_discards_inflight_result(self):
        self.s.enable("owner",self.project,True)
        def disable(query,limit):
            self.s.enable("owner",self.project,False)
            return [{"repository":"example/tool","description":"Fixture"}]
        self.search.side_effect=disable
        self.assertEqual(self.tick()["state"],"discarded")
        self.assertEqual(self.s.status("owner",self.project)["inbox"],[])

    def test_failure_consumes_tick_no_retry(self):
        self.s.enable("owner",self.project,True)
        self.search.side_effect=RuntimeError("Failure")
        self.assertEqual(self.tick()["state"],"failed")
        self.assertEqual(self.tick(100001)["reason"],"interval")
        self.search.assert_called_once()

    def test_recovery_and_permissions(self):
        self.s.enable("owner",self.project,True)
        with self.assertRaises(PermissionError):
            self.s.tick("engineer",self.project)
        with self.assertRaises(PermissionError):
            self.s.enable("auditor",self.project,False)
        self.c.db.execute("INSERT INTO research_ticks VALUES(?,?,?,?,'github_discovery','running',?,NULL)",
                          ("stuck",self.project,100000,"1970-01-02","agent evaluation"))
        self.assertEqual(self.tick(100061)["reason"],"research_in_progress")
        with self.assertRaises(ValueError):
            self.s.recover("owner","stuck",process_stopped=False)
        self.s.recover("owner","stuck",process_stopped=True)
        self.assertEqual(self.tick(100061)["state"],"completed")
