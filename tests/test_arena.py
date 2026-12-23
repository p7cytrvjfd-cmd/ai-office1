"""Fixture providers exercise the real queue and approved handoffs, never remote services."""
import json
import unittest
from contextlib import closing
from unittest.mock import Mock

from ai_office.arena import make_plan, packet, ballot, score, read_cases, load_plan
from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, Reply
from ai_office.jobs import JobQueue
from ai_office.worker import execute_one


def practice_run(company, topic="anchor", role="designer", cap=20, charge=0.00001):
    plan = make_plan(company, topic, role, cap)
    provider = Mock()
    provider.provider_name = "fixture"
    gateway = Gateway(provider, provider_name="fixture")
    queue = JobQueue(company)
    contexts = []
    for arm in plan["arms"].values():
        for i, task in enumerate(arm["tasks"]):
            provider.complete.return_value = Reply("fixture", f"Draft {len(contexts)} for review", 7, 2, charge)
            actor = company.task(task)["assignee"]
            job = queue.enqueue(task)
            output = execute_one(queue, gateway, actor, "fixture", job_id=job)
            contexts.append(json.loads(provider.complete.call_args.args[0].prompt))
            if i == 0 and len(arm["tasks"]) > 1:
                company.review("auditor", task, True, "fixture handoff", submission=output["submission"])
                company.approve("owner", task)
    return contexts


def votes(blind):
    for name in ("one", "two"):
        b = ballot(blind)
        b["reviewer"] = name
        for alias, row in b["grades"].items():
            row.update(critical=False, reason="Only a fixture")
            for mark in row["marks"].values():
                mark.update(points=2, quote=blind["samples"][alias])
        yield b


class ArenaTests(unittest.TestCase):
    def setUp(self):
        self.c = CompanyOS()
        self.addCleanup(self.c.close)

    def test_strict_role_selection_all_topics_and_both_directions(self):
        self.assertGreaterEqual(len(read_cases()), 12)
        for topic, lesson in read_cases().items():
            for role, peer in (("designer","engineer"),("engineer","designer")):
                with self.subTest(topic=topic,role=role), closing(CompanyOS()) as c:
                    ctx = practice_run(c, topic, role)
                    self.assertNotIn("active_practices",ctx[0])
                    for i in range(1,6):
                        self.assertIn(lesson[peer if i==4 else role]["practice"],
                                      ctx[i]["active_practices"][0]["practice"])
                    self.assertEqual([len(x["approved_upstream"]) for x in ctx],[0,0,0,1,0,1])
                    blind, records, _ = packet(c)
                    self.assertEqual(len(blind["samples"]),4)
                    self.assertNotIn("submission",json.dumps(blind))
                    self.assertEqual(records["joint"]["cost_micros"],20)

    def test_missing_arm_and_reused_db(self):
        plan = make_plan(self.c, "atlas", "engineer", 0)
        with self.assertRaises(ValueError):
            packet(self.c)
        with self.assertRaises(ValueError):
            make_plan(self.c,"trial","designer",0)
        self.assertEqual(load_plan(self.c), plan)
        self.assertFalse(self.c.dependencies_ready(plan["arms"]["joint"]["tasks"][-1]))

    def test_critical_disagreement_and_ceiling(self):
        practice_run(self.c,cap=15)
        blind=packet(self.c)[0]
        a,b=votes(blind)
        arms=load_plan(self.c)["arms"]
        a["grades"][arms["solo"]["alias"]]["critical"]=True
        a["grades"][arms["practice"]["alias"]]["marks"]["craft"]["points"]=0
        report=score(self.c,a,b)
        self.assertFalse(report["comparable"])
        self.assertEqual(report["arms"]["solo"]["blockers"],["critical"])
        self.assertEqual(report["arms"]["practice"]["blockers"],["disagreement"])
        self.assertEqual(report["arms"]["office"]["blockers"],["over_budget"])
        self.assertFalse(any(r["target_met"] for r in report["arms"].values()))

    def test_nine_needs_both_votes(self):
        practice_run(self.c)
        blind=packet(self.c)[0]
        a,b=votes(blind)
        key=load_plan(self.c)["arms"]["joint"]["alias"]
        row=b["grades"][key]
        row["marks"]["craft"]["points"]=1
        self.assertTrue(score(self.c,a,b)["arms"]["joint"]["target_met"])
        row["marks"]["failure"]["points"]=1
        self.assertFalse(score(self.c,a,b)["arms"]["joint"]["target_met"])

    def test_reject_incomplete_forged_or_invalid_vote(self):
        practice_run(self.c)
        blind=packet(self.c)[0]
        for issue in ("duplicate","missing","bad_hash","quote","bool","none"):
            a,b=votes(blind)
            mark=next(iter(a["grades"].values()))["marks"]["craft"]
            if issue=="duplicate": b["reviewer"]="ONE "
            if issue=="missing": b["grades"].popitem()
            if issue=="bad_hash": a["packet_hash"]="different"
            if issue=="quote": mark["quote"]="fabricated evidence"
            if issue=="bool": mark["points"]=True
            if issue=="none": mark["points"]=None
            with self.subTest(issue=issue), self.assertRaises(ValueError):
                score(self.c,a,b)

    def test_corruption_and_unplanned_practice(self):
        practice_run(self.c)
        self.c.db.execute("UPDATE skill_contexts SET snapshot='[]'")
        with self.assertRaises(ValueError):
            packet(self.c)
        self.c.db.execute("UPDATE arena_plan SET checksum='x'")
        with self.assertRaises(ValueError):
            load_plan(self.c)

    def test_damaged_submission(self):
        practice_run(self.c)
        self.c.db.execute("UPDATE submissions SET content=?",(b"changed",))
        with self.assertRaises(ValueError):
            packet(self.c)

    def test_missing_cost(self):
        practice_run(self.c,charge=None)
        with self.assertRaises(ValueError):
            packet(self.c)

    def test_transfer_brief_does_not_overwrite_training(self):
        lesson = read_cases()["atlas"]
        custom = dict(brief=" " + lesson["brief"].upper(), output="Map", test="Access")
        with self.assertRaises(ValueError):
            make_plan(self.c,"atlas","engineer",0,challenge=custom)
        custom["brief"]="A node disappears during a keyboard-only search"
        plan = make_plan(self.c,"atlas","engineer",0,challenge=custom)
        self.assertIn(custom["brief"], plan["question"])
        self.assertNotIn(lesson["brief"], plan["question"])
        self.assertIn("unverified",plan["scope"])
        self.assertEqual(lesson,read_cases()["atlas"])

    def test_changed_model_blocks_comparison(self):
        practice_run(self.c)
        self.c.db.execute("""UPDATE events SET payload=json_set(payload,'$.model','changed')
            WHERE seq=(SELECT min(seq) FROM events WHERE kind='work.submitted')""")
        with self.assertRaises(ValueError):
            packet(self.c)
