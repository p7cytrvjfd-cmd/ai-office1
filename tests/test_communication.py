import unittest
from unittest.mock import Mock
from ai_office.core import CompanyOS
from ai_office.budget import BudgetLedger, BudgetError
from ai_office.communication import Communication
from ai_office.gateway import Gateway, Reply


class CommunicationTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.p=self.c.create_project("owner","Pilot","Project brief")
        self.other=self.c.create_project("owner","Other","PRIVATE_OTHER")
        self.t=self.c.create_task("owner","Draft","engineer",project_id=self.p)
        self.chat=Communication(self.c)
        self.provider=Mock()
        self.provider.complete.return_value=Reply("fixture","Proposed plan",1,1,.001)
        self.gateway=Gateway(self.provider,provider_name="openrouter")

    def send(self):
        return self.chat.send("owner",self.p,self.t,"dev-ceo","What next?")

    def test_scope_and_history(self):
        with self.assertRaises(ValueError):
            self.chat.send("owner",self.p,self.t,"design-ceo","Hello")
        with self.assertRaises(KeyError):
            self.chat.send("owner",self.other,self.t,"dev-ceo","Hello")
        turn=self.send()
        with self.assertRaises(ValueError):
            self.send()
        preview=self.chat.preview("owner",turn)
        self.assertNotIn("PRIVATE_OTHER",str(preview))
        self.assertEqual(self.chat.overview("owner",self.other)["turns"],[])
        self.provider.complete.assert_not_called()

    def test_paid_permission_and_budget(self):
        turn=self.send()
        with self.assertRaises(PermissionError):
            self.chat.reply("owner",turn,self.gateway,"fixture")
        with self.assertRaises(BudgetError):
            self.chat.reply("owner",turn,self.gateway,"fixture",allow_provider_calls=True)
        self.provider.complete.assert_not_called()

    def test_reply_billed_and_not_task_mutation(self):
        BudgetLedger(self.c).configure("owner",self.p,10000,1000)
        turn=self.send()
        result=self.chat.reply("owner",turn,self.gateway,"fixture",allow_provider_calls=True)
        self.assertEqual(result["answer"],"Proposed plan")
        self.assertEqual(self.c.task(self.t)["state"],"queued")
        self.assertEqual(BudgetLedger(self.c).status("owner",self.p)["spent"],1000)
        again=self.send()
        self.assertEqual(self.chat.preview("owner",again)["context"]["history"][0]["employee"],"Proposed plan")
        with self.assertRaises(ValueError):
            self.chat.reply("owner",turn,self.gateway,"fixture",allow_provider_calls=True)
        self.provider.complete.assert_called_once()

    def test_unknown_charge_no_reply(self):
        BudgetLedger(self.c).configure("owner",self.p,10000,1000)
        self.provider.complete.return_value=Reply("fixture","Plan",1,1)
        turn=self.send()
        with self.assertRaises(BudgetError):
            self.chat.reply("owner",turn,self.gateway,"fixture",allow_provider_calls=True)
        self.assertTrue(BudgetLedger(self.c).status("owner",self.p)["blocked"])
        self.assertIsNone(self.chat.overview("owner",self.p)["turns"][0]["answer"])
