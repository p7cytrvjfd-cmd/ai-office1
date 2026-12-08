import json
import unittest

from ai_office.core import CompanyOS
from ai_office.experiment import submit, verify
from ai_office.memory import Memory
from ai_office.skills import SkillRegistry, digest
from test_scene_benchmark import fixture


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        self.c = CompanyOS()
        self.addCleanup(self.c.close)
        self.project = self.c.create_project("owner", "Scene QA")
        self.registry = SkillRegistry(self.c)
        self.skill = self.registry.register("owner", self.project, "engineer", "Scene validation", ["scene"], "Check schema")
        task = self.c.create_task("owner", "Scene", "engineer", project_id=self.project, require_artifact=True)
        self.c.start("engineer", task)
        version = self.c.submit_artifact("engineer", task, b"Missing motion")
        self.c.review("auditor", task, False, "Motion missing", submission=version)
        source = Memory(self.c).observations("owner", self.project)[0]["event_seq"]
        challenger = self.registry.propose("engineer", self.skill, source, "Check schema and motion")
        _, self.cases, self.responses = fixture()
        self.trial, self.plan = self.registry.plan("owner", self.skill, challenger, training=[],
            holdout=[digest(c) for c in self.cases], min_wins=1, max_total_micros=0,
            protocol="ordo.scene-contract.v1")
        for pair in self.responses.values():
            for side in ("baseline", "challenger"):
                pair[side]["version"] = self.plan[side]

    def test_submit_review_promote(self):
        out = submit(self.c, "owner", self.trial, self.cases, self.responses)
        self.assertTrue(out["eligible"])
        task, version = out["task"], out["submission"]
        self.assertEqual(self.c.task(task)["state"], "review")
        with self.assertRaises(ValueError):
            self.registry.record_report("owner", self.trial, task, version)
        report = json.loads(self.c.read_artifact("auditor", task, version))
        self.assertEqual(verify(self.c, self.trial, task, version, report)["outcome"]["wins"], 1)
        self.c.review("auditor", task, True, "Fixture checks reproduced", submission=version)
        self.c.approve("owner", task)
        self.registry.record_report("owner", self.trial, task, version)
        self.registry.promote("owner", self.trial)

    def test_duplicate_and_modified_evidence(self):
        with self.assertRaises(PermissionError):
            submit(self.c, "engineer", self.trial, self.cases, self.responses)
        out = submit(self.c, "owner", self.trial, self.cases, self.responses)
        with self.assertRaises(ValueError):
            submit(self.c, "owner", self.trial, self.cases, self.responses)
        self.c.review("auditor", out["task"], True, "Checked", submission=out["submission"])
        self.c.approve("owner", out["task"])
        self.registry.record_report("owner", self.trial, out["task"], out["submission"])
        self.c.db.execute("UPDATE scene_experiments SET evidence='{}' WHERE trial_id=?", (self.trial,))
        with self.assertRaises(ValueError):
            self.registry.promote("owner", self.trial)
