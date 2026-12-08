import json
import tempfile
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path

from ai_office.core import CompanyOS
from ai_office.budget import BudgetLedger
from ai_office.jobs import JobQueue
from ai_office.command_center import snapshot
from ai_office.portal import Portal


class CommandCenterTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=str(Path(temp.name)/"office.db")
        self.c=CompanyOS(self.path)
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","Pilot")
        self.other=self.c.create_project("owner","Other")

    def test_empty_and_read_only(self):
        before=self.c.db.total_changes
        s=snapshot(self.c,"owner",self.p)
        self.assertEqual(s["tasks"],{})
        self.assertIsNone(s["budget"])
        self.assertEqual(s["learning"],[])
        self.assertEqual(s["competency"],[])
        self.assertEqual(s["knowledge"]["node_count"],1)
        self.assertEqual(self.c.db.total_changes,before)
        with self.assertRaises(PermissionError):
            snapshot(self.c,"engineer",self.p)

    def test_scope_and_budget_and_queue(self):
        task=self.c.create_task("owner","Pilot work","engineer",project_id=self.p)
        other=self.c.create_task("owner","OTHER_SECRET","designer",project_id=self.other)
        queue=JobQueue(self.c)
        job=queue.enqueue(task)
        queue.enqueue(other)
        BudgetLedger(self.c).configure("owner",self.p,10000,1000)
        s=snapshot(self.c,"auditor",self.p)
        self.assertEqual(s["tasks"],{"queued":1})
        self.assertEqual(s["queue"][0]["id"],job)
        self.assertEqual(s["budget"]["available"],10000)
        self.assertNotIn("OTHER_SECRET",json.dumps(s))
        self.assertEqual(s["dispatch"]["plan"]["blockers"][0]["id"],job)
        self.assertNotIn(other,json.dumps(s))

    def test_http_assets_and_auth(self):
        server=Portal(self.path)
        thread=threading.Thread(target=server.serve_forever)
        thread.start()
        self.addCleanup(server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(server.shutdown)
        def request(path,token=None):
            with closing(HTTPConnection(*server.server_address)) as conn:
                conn.request("GET",path,headers={"Authorization":"Bearer "+token} if token else {})
                res=conn.getresponse()
                return res.status,res.read()
        self.assertEqual(request("/command")[0],200)
        self.assertEqual(request("/command.js")[0],200)
        self.assertEqual(request("/command.css")[0],200)
        path="/api/command/"+self.p
        self.assertEqual(request(path)[0],401)
        status,raw=request(path,server.token)
        self.assertEqual(status,200)
        self.assertEqual(json.loads(raw)["project"]["id"],self.p)
        self.assertEqual(request("/api/command/"+"0"*32,server.token)[0],404)
