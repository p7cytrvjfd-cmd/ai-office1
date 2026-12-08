import unittest

from ai_office.core import CompanyOS
from ai_office.knowledge_graph import graph, neighborhood
from ai_office.memory import Memory
from ai_office.research import ResearchRegistry
from ai_office.skills import SkillRegistry


class KnowledgeGraphTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","Scene QA")
        self.task=self.c.create_task("owner","Motion check","engineer",project_id=self.p,require_artifact=True)
        self.c.start("engineer",self.task)
        self.sub=self.c.submit_artifact("engineer",self.task,b"Missing motion")
        self.c.review("auditor",self.task,False,"No motion",submission=self.sub)
        m=Memory(self.c)
        self.event=m.observations("owner",self.p)[0]["event_seq"]
        self.record=m.propose("engineer",self.event,"failure","Motion error","Check movement",["motion"])
        m.decide("owner",self.record,True,"Scoped lesson")
        registry=SkillRegistry(self.c)
        self.skill=registry.register("owner",self.p,"engineer","Motion QA",["motion"],"Check schema")
        research=ResearchRegistry(self.c)
        self.source=research.record("owner",self.p,{"repository":"example/tool","revision":"a"*40,
            "license":"MIT","description":"Fixture","archived":False,"observed_at":"2026-12-09T00:00:00+00:00"})
        research.screen("auditor",self.source,True,license_note="Fixture license",
                        security_note="No install",relevance_note="Motion checks")
        result=research.hypothesize("owner",self.source,self.skill,self.event,"Check motion","Observed failure")
        self.candidate=result["candidate"]
        self.hypothesis=result["hypothesis"]
        self.other=self.c.create_project("owner","Private other project")
        self.other_task=self.c.create_task("owner","Unrelated confidential task","engineer",project_id=self.other)

    def test_real_links_and_scope(self):
        result=graph(self.c,"owner",self.p)
        nodes={n["id"]:n for n in result["nodes"]}
        self.assertNotIn("task/"+self.other_task,nodes)
        self.assertNotIn("project/"+self.other,nodes)
        self.assertTrue(nodes["memory/"+self.record]["data"]["usable"])
        self.assertFalse(nodes["version/"+self.candidate]["data"]["active"])
        edges={(e["source"],e["target"],e["relation"]) for e in result["edges"]}
        self.assertIn(("hypothesis/"+self.hypothesis,"version/"+self.candidate,"proposes"),edges)
        self.assertIn(("memory/"+self.record,"observation/"+str(self.event),"derived_from"),edges)
        self.assertTrue(all(e["source"] in nodes and e["target"] in nodes and e["provenance"]["table"]
                            for e in result["edges"]))

    def test_neighborhood_and_permission(self):
        with self.assertRaises(PermissionError):
            graph(self.c,"engineer",self.p)
        with self.assertRaises(KeyError):
            neighborhood(self.c,"owner",self.p,"task/"+self.other_task)
        result=neighborhood(self.c,"auditor",self.p,"hypothesis/"+self.hypothesis,1)
        keys={n["id"] for n in result["nodes"]}
        self.assertIn("research/"+self.source,keys)
        self.assertIn("version/"+self.candidate,keys)
        self.assertNotIn("project/"+self.p,keys)
        self.assertEqual(neighborhood(self.c,"owner",self.p,"hypothesis/"+self.hypothesis,0)["node_count"],1)

    def test_corruption_and_retirement_are_visible(self):
        self.c.db.execute("UPDATE submissions SET content=? WHERE id=?",(b"modified",self.sub))
        nodes={n["id"]:n for n in graph(self.c,"owner",self.p)["nodes"]}
        self.assertFalse(nodes["artifact/"+self.sub]["data"]["intact"])
        self.assertFalse(nodes["memory/"+self.record]["data"]["usable"])
        self.assertFalse(nodes["version/"+self.candidate]["data"]["intact"])

    def test_existing_read_transaction(self):
        self.c.db.execute("BEGIN")
        try:
            self.assertGreater(graph(self.c,"owner",self.p)["node_count"],0)
            self.assertTrue(self.c.db.in_transaction)
        finally:
            self.c.db.rollback()
