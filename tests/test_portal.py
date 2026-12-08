import json
import tempfile
import threading
import unittest
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path

from ai_office import CompanyOS
from ai_office.council import Council
from ai_office.gateway import Gateway, Reply
from ai_office.office_graph import task_graph
from ai_office.portal import Portal


class PortalTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.db = str(Path(root.name) / "office.db")
        self.server = Portal(self.db)
        thread = threading.Thread(target=self.server.serve_forever)
        thread.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, **headers):
        defaults = {"Authorization": "Bearer " + self.server.token, "Origin": self.server.url,
                    "Content-Type": "application/json"}
        with closing(HTTPConnection(*self.server.server_address)) as conn:
            conn.request(method, path, json.dumps(body) if body is not None else None, defaults | headers)
            res = conn.getresponse()
            return res.status, res.read()

    def test_session_and_origin(self):
        self.assertEqual(self.request("GET", "/api/office", Authorization="wrong")[0], 401)
        self.assertEqual(self.request("GET", "/api/office", Host="example.com")[0], 403)
        self.assertEqual(self.request("POST", "/api/tasks", {}, Origin="https://example.com")[0], 403)
        self.assertEqual(self.request("POST", "/api/tasks", {"actor": "auditor"})[0], 409)

    def test_command_controls_http(self):
        status,raw=self.request("POST","/api/projects",{"name":"Pilot","brief":""})
        project=json.loads(raw)["id"]
        path="/api/command/"+project
        snapshot=json.loads(self.request("GET",path)[1])
        body={"action":"budget","revision":snapshot["controls"]["budget"]["revision"],
              "args":{"limit_micros":10000,"reserve_micros":1000}}
        self.assertEqual(self.request("POST",path+"/control",body,Authorization="wrong")[0],401)
        self.assertEqual(self.request("POST",path+"/control",body,Origin="https://example.com")[0],403)
        self.assertEqual(self.request("POST",path+"/control",body)[0],200)
        self.assertEqual(self.request("POST",path+"/control",body)[0],409)
        self.assertEqual(json.loads(self.request("GET",path)[1])["budget"]["limit_micros"],10000)

    def test_graph_and_owner_gate(self):
        goal = "Verify a report"
        status, raw = self.request("POST", "/api/tasks", {"goal": goal, "assignee": "engineer"})
        self.assertEqual(status, 201)
        task = json.loads(raw)["id"]
        route = "/api/task/" + task
        self.assertEqual(self.request("POST", route + "/approve", {})[0], 409)
        with closing(CompanyOS(self.db)) as company:
            company.start("engineer", task)
            version = company.submit_artifact("engineer", task, b"report")
            company.review("auditor", task, True, "checked", submission=version)
        self.assertEqual(self.request("GET", "/api/artifact/" + task + "/" + version), (200, b"report"))
        self.assertEqual(self.request("POST", route + "/approve", {})[0], 200)
        graph = json.loads(self.request("GET", route)[1])
        self.assertEqual(graph["task"]["state"], "completed")
        self.assert_graph(graph)
        self.assertEqual(len([n for n in graph["nodes"] if n["kind"] == "event"]), 5)
        summary = json.loads(self.request("GET", "/api/office")[1])
        self.assert_graph(summary)
        self.assert_graph(summary["architecture"])

    def assert_graph(self, graph):
        ids = [n["id"] for n in graph["nodes"]]
        self.assertEqual(len(set(ids)), len(ids))
        for e in graph["edges"]:
            self.assertIn(e["source"], ids)
            self.assertIn(e["target"], ids)

    def test_persisted_council_turns(self):
        class TestProvider:
            def complete(self, request, timeout):
                return Reply(request.model, json.dumps({"proposal": "Test", "objection": "",
                                                        "accepts_pair": False}), 8, 4)
        with closing(CompanyOS(self.db)) as c:
            task = c.create_task("owner", "Test", "engineer")
            Council(c, Gateway(TestProvider())).run(task, "dev", "design")
            graph = task_graph(c, task)
            self.assert_graph(graph)
            turns = [n for n in graph["nodes"] if n["kind"] == "position"]
            self.assertEqual(len(turns), 4)
            self.assertEqual(sum(n["data"]["output_tokens"] for n in turns), 16)
            self.assertEqual(len([e for e in graph["edges"] if e["label"] == "рассмотрено"]), 4)
