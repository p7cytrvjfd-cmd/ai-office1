import copy
import unittest
from pathlib import Path
from ai_office.motion_pilot import load,validate,request,register
from ai_office.core import CompanyOS


class MotionPilotTests(unittest.TestCase):
    def setUp(self):
        self.plan=load(Path(__file__).resolve().parents[1]/"creative/motion_pilot.json")

    def test_boundary_chain(self):
        for film in self.plan["films"]:
            self.assertEqual(sum(s["duration"] for s in film["shots"]),30)
            for a,b in zip(film["shots"],film["shots"][1:]):
                self.assertEqual(a["last_frame"],b["first_frame"])
                self.assertEqual(a["end_pose"],b["start_pose"])

    def test_broken_boundary(self):
        p=copy.deepcopy(self.plan)
        p["films"][0]["shots"][1]["first_frame"]="wrong.png"
        with self.assertRaises(ValueError):
            validate(p)

    def test_request_preview(self):
        out=request(self.plan,"order-emerges-1","https://example.org/k0.png","https://example.org/k1.png")
        self.assertEqual(out["state"],"preview_only_not_submitted")
        self.assertEqual(out["request"]["duration"],6)
        self.assertFalse(out["request"]["generate_audio"])
        self.assertEqual([f["frame_type"] for f in out["request"]["frame_images"]],["first_frame","last_frame"])
        with self.assertRaises(ValueError):
            request(self.plan,"order-emerges-1","file:///tmp/secret","https://example.org/k1.png")

    def test_register_idempotent(self):
        c=CompanyOS()
        self.addCleanup(c.close)
        p=c.create_project("owner","Motion")
        first=register(c,p,self.plan)
        self.assertEqual(first,register(c,p,self.plan))
        self.assertEqual(c.db.execute("SELECT count(*) FROM tasks").fetchone()[0],6)
