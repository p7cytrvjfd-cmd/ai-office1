import json
import unittest
from unittest.mock import patch

from ai_office.core import CompanyOS
from ai_office.social_intelligence import SocialIntelligence
from ai_office.command_center import snapshot

NOW=1800000000


class SocialTests(unittest.TestCase):
    def setUp(self):
        self.c=CompanyOS()
        self.addCleanup(self.c.close)
        self.clock=patch("ai_office.social_intelligence.time.time",return_value=NOW)
        self.mock_time=self.clock.start()
        self.addCleanup(self.clock.stop)
        self.p=self.c.create_project("owner","Media")
        self.other=self.c.create_project("owner","Other")
        self.social=SocialIntelligence(self.c)
        self.source=self.register()

    def register(self,project=None,**kwargs):
        data={"platform":"instagram","name":"Owned metrics","niche":"Cooking","rights":"owned_export",
              "authorization_note":"Owner export permission reference","view_definition":"Cumulative views","retention_days":1}
        return self.social.register("owner",project or self.p,**(data|kwargs))

    def row(self,key="a",hours=2,views=100,**kwargs):
        return {"item_key":key,"published":NOW-86400,"observed":NOW-hours*3600,
                "views":views,"likes":None,"comments":None,"shares":None,**kwargs}

    def data(self):
        return self.social.overview("owner",self.p)["sources"][0]

    def test_growth_order_and_idempotency(self):
        rows=[self.row("a",2,100),self.row("a",0,300),self.row("b",2,9000),self.row("b",0,9100)]
        first=self.social.ingest("owner",self.source,rows)
        self.assertEqual(first["inserted"],4)
        self.assertEqual(self.social.ingest("owner",self.source,rows)["inserted"],0)
        ranked=self.data()["ranking"]
        self.assertEqual([r["item_key"] for r in ranked],["a","b"])
        self.assertEqual(ranked[0]["growth_per_hour"],100)
        self.assertEqual(len(ranked[0]["evidence"]),2)
        self.assertEqual(ranked[0]["metrics"]["likes"],None)

    def test_missing_decreased_short_and_stale(self):
        self.social.ingest("owner",self.source,[
            self.row("missing",2,100),self.row("missing",0,None,likes=5),
            self.row("reset",2,500),self.row("reset",0,100),
            self.row("single",0,100),
            self.row("short",0,100),self.row("short",0,90,observed=NOW-600),
            self.row("old",0,200,published=NOW-20*86400,observed=NOW-8*86400)])
        self.assertEqual(self.data()["ranking"],[])
        states={r["item_key"]:r["state"] for r in self.data()["unranked"]}
        self.assertEqual(states,{"missing":"views_unknown","reset":"counter_decreased",
                                 "single":"insufficient_observations","short":"interval_out_of_range","old":"stale"})

    def test_atomic_conflict_and_schema(self):
        self.social.ingest("owner",self.source,[self.row()])
        with self.assertRaises(ValueError):
            self.social.ingest("owner",self.source,[self.row("new"),self.row(views=999)])
        self.assertEqual(self.data()["items"],1)
        for r in (self.row(views=True),self.row(observed=NOW+1),self.row(caption="private text")):
            with self.assertRaises(ValueError):
                self.social.ingest("owner",self.source,[r])

    def test_scope_source_separation_and_read_only(self):
        other=self.register(self.other,name="OTHER_PRIVATE")
        self.social.ingest("owner",other,[self.row("private")])
        second=self.register(name="Other export",view_definition="Different counter")
        self.social.ingest("owner",self.source,[self.row("same",2,100)])
        self.social.ingest("owner",second,[self.row("same",0,900)])
        before=self.c.db.total_changes
        s=snapshot(self.c,"owner",self.p)["social"]
        self.assertNotIn("OTHER_PRIVATE",json.dumps(s))
        self.assertTrue(all(x["measured"]==0 for x in s["sources"]))
        self.assertEqual(self.c.db.total_changes,before)
        with self.assertRaises(PermissionError):
            self.social.overview("engineer",self.p)
        with self.assertRaises(PermissionError):
            self.social.ingest("auditor",self.source,[self.row()])

    def test_expiry_and_revocation(self):
        self.social.ingest("owner",self.source,[self.row()])
        self.mock_time.return_value=NOW+86400
        self.assertEqual(self.data()["state"],"expired")
        self.assertEqual(self.data()["unranked"],[])
        with self.assertRaises(ValueError):
            self.social.ingest("owner",self.source,[self.row("new")])
        self.assertEqual(self.social.purge_expired("owner",self.p),1)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM social_observations").fetchone()[0],0)
        self.assertEqual(self.data()["state"],"revoked")
        second=self.register(name="New source")
        self.social.ingest("owner",second,[self.row()])
        self.social.revoke("owner",second)
        self.assertEqual(self.c.db.execute("SELECT count(*) FROM social_observations").fetchone()[0],0)

    def test_invalid_evidence_and_rights(self):
        with self.assertRaises(ValueError):
            self.register(name="No rights",rights="public_scrape")
        self.social.ingest("owner",self.source,[self.row("a",2,100),self.row("a",0,200)])
        self.c.db.execute("UPDATE social_observations SET payload='{}' WHERE observed=?",(NOW,))
        self.assertEqual(self.data()["ranking"],[])
        self.assertEqual(self.data()["unranked"][0]["state"],"invalid_evidence")
