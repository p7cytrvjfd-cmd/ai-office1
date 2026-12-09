import json
import unittest
from unittest.mock import Mock

from ai_office.batch import BatchProduction
from ai_office.budget import BudgetLedger
from ai_office.core import CompanyOS
from ai_office.gateway import Gateway, Reply
from ai_office.model_router import ModelRouter
from ai_office.orchestrator import Orchestrator


DRAFT = "The toggle turns on a generic glow."


class MediaDispatchTests(unittest.TestCase):
    def setUp(self):
        self.company = CompanyOS()
        self.addCleanup(self.company.close)
        self.project = self.company.create_project("owner", "Media")
        self.batch = BatchProduction(self.company)
        self.batch_id = self.batch.create("owner", self.project, "brief-1", "A distinct ident", 1)
        self.concept, self.script, _ = [s["task_id"] for s in self.batch.status("owner", self.batch_id)["stages"]]
        router = ModelRouter(self.company)
        router.configure("owner", self.project, "designer", "markdown", min_samples=3, min_pass_bp=6000)
        router.model("owner", self.project, "designer", "markdown", "openrouter", "designer",
                     resolved_model="designer", bootstrap=True)
        self.ledger = BudgetLedger(self.company)
        self.ledger.configure("owner", self.project, 20000, 2000)
        self.dispatch = Orchestrator(self.company)
        self.provider = Mock()

    def reply(self, recommendation):
        return Reply("auditor", json.dumps({"recommendation": recommendation, "finding": "Specify the final silhouette",
                                           "evidence_line": 1}), 10, 10, .002)

    def step(self, **kwargs):
        return self.dispatch.step("owner", self.project,
                                  gateway_factory=lambda name: Gateway(self.provider, provider_name=name), **kwargs)

    def test_opt_in_revision_handoff_and_bounded_retry(self):
        self.provider.complete.side_effect = [Reply("designer", DRAFT, 10, 10, .001), self.reply("revise"),
                                              Reply("designer", DRAFT, 10, 10, .001), self.reply("revise")]
        self.assertEqual(self.step(allow_provider_calls=True)["action"], "specialist")
        earlier = self.company.task(self.concept)["evidence"]
        self.assertEqual(self.step(allow_provider_calls=True)["state"], "blocked")
        self.assertEqual(self.step(media_auditor_model="auditor")["reason"], "provider_permission_required")
        self.assertEqual(self.provider.complete.call_count, 1)
        audit = self.step(media_auditor_model="auditor", allow_provider_calls=True)
        self.assertEqual(audit["result"]["outcome"], "revision_queued")
        self.assertEqual(audit["result"]["submission"], earlier)
        self.assertFalse(self.company.dependencies_ready(self.script))
        self.assertEqual(self.step(media_auditor_model="auditor", allow_provider_calls=True)["action"], "specialist")
        request = self.provider.complete.call_args.args[0]
        self.assertEqual(json.loads(request.prompt)["review"], "Specify the final silhouette")
        self.assertIn(DRAFT, json.loads(request.prompt)["previous_draft_excerpt"])
        self.assertEqual(self.step(media_auditor_model="auditor", allow_provider_calls=True)["result"]["outcome"],
                         "revision")
        self.assertEqual(self.step(media_auditor_model="auditor", allow_provider_calls=True)["state"], "blocked")
        self.assertEqual(self.provider.complete.call_count, 4)
        self.assertEqual(self.ledger.status("owner", self.project)["spent"], 6000)

    def test_positive_audit_keeps_owner_gate(self):
        self.provider.complete.side_effect = [Reply("designer", DRAFT, 10, 10, .001), self.reply("supported"),
                                              Reply("designer", "Script", 15, 10, .001)]
        self.step(allow_provider_calls=True)
        result = self.step(media_auditor_model="auditor", allow_provider_calls=True)
        self.assertEqual(result["result"]["outcome"], "awaiting_owner")
        self.assertIsNone(self.company.task(self.script)["evidence"])
        self.assertEqual(self.step(media_auditor_model="auditor", allow_provider_calls=True)["state"], "blocked")
        self.company.approve("owner", self.concept)
        self.assertEqual(self.step(allow_provider_calls=True)["action"], "specialist")
        self.assertEqual(json.loads(self.provider.complete.call_args.args[0].prompt)["approved_upstream"][0]["text"],
                         DRAFT)

    def test_audit_budget_denial_does_not_create_claim(self):
        self.provider.complete.return_value = Reply("designer", DRAFT, 10, 10, .001)
        self.step(allow_provider_calls=True)
        self.ledger.configure("owner", self.project, 2000, 2000)
        result = self.step(media_auditor_model="auditor", allow_provider_calls=True)
        self.assertEqual(result["error"], "BudgetError")
        self.assertEqual(self.company.task(self.concept)["state"], "review")
        self.assertFalse(any(e["kind"] == "audit.requested" for e in self.company.events(self.concept)))
        self.provider.complete.assert_called_once()

    def test_unknown_line_cannot_approve_or_replay(self):
        self.provider.complete.side_effect = [
            Reply("designer", DRAFT, 10, 10, .001),
            Reply("auditor", '{"recommendation":"supported","finding":"Fine","evidence_line":99}', 10, 10, .002),
        ]
        self.step(allow_provider_calls=True)
        self.assertEqual(self.step(media_auditor_model="auditor", allow_provider_calls=True)["state"], "failed")
        self.assertEqual(self.company.task(self.concept)["state"], "review")
        self.assertEqual(self.ledger.status("owner", self.project)["spent"], 3000)
        self.assertEqual(self.step(media_auditor_model="auditor", allow_provider_calls=True)["state"], "blocked")
        self.assertEqual(self.provider.complete.call_count, 2)
