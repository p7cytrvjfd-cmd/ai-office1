import unittest

from ai_office.arena_probes import verify


def motion_trace():
    return [dict(i=i,shot=i//144,id="fold",x=10+i,y=540) for i in range(720)]


def map_trace():
    return [dict(stage=stage,nodes=3000,edges=11985 if i<2 else 12000,
                 selected=2307 if i in (1,2) else None,
                 camera=[30,40,2] if i in (1,2) else [0,0,1],
                 neighbors=list(range(1,181)) if i in (1,2) else [])
            for i,stage in enumerate(("overview","selected","refresh","back"))]


class TraceTests(unittest.TestCase):
    def test_lost_frame_or_identity(self):
        t=motion_trace()
        self.assertTrue(verify("motion",t)["passed"])
        t[144].update(i=143,id="replacement",x=220)
        self.assertEqual({"identity","timeline","velocity_step"},
                         {k for _,k in verify("motion",t)["failures"]})

    def test_reversal_after_matching_boundary(self):
        t=motion_trace()
        t[289]["x"]-=10
        self.assertIn([289,"velocity_step"],verify("motion",t)["failures"])

    def test_static_or_missing_data(self):
        t=motion_trace()
        for r in t:
            r["x"]=10
        self.assertFalse(verify("motion",t)["passed"])
        with self.assertRaises(ValueError):
            verify("motion",t[:-1])
        t[1]["y"]=float("nan")
        with self.assertRaises(ValueError):
            verify("motion",t)

    def test_restore_and_full_neighborhood(self):
        t=map_trace()
        self.assertTrue(verify("atlas",t)["passed"])
        t[2]["neighbors"]=t[2]["neighbors"][:100]
        t[2]["selected"]=None
        t[3]["camera"][0]=12
        self.assertEqual([[2,"selection"],[2,"neighbors"],[3,"camera_drift"]],
                         verify("atlas",t)["failures"])

    def test_invalid_coordinate(self):
        t=map_trace()
        t[1]["camera"][1]=True
        with self.assertRaises(ValueError):
            verify("atlas",t)
