"""python -m unittest tests.test_follow. No network or AI calls."""
import sys
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import core  # noqa: E402
from app.live_state import State  # noqa: E402


class FollowUps(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.start = State(core, Path(self.dir.name) / "start.json")
        self.start.save()
        self.auto, self.cap = core.live.auto, core.live.cap

    def tearDown(self):
        self.start.restore()
        core.live.auto, core.live.cap = self.auto, self.cap
        self.dir.cleanup()

    def add(self):
        """Adds the first leak check to its planned visit: (the row, the visit)."""
        x = next(x for x in core.follow()["fgas"]["top"] if x["visit"])
        core.follow_up("fgas", x["machine"])
        return x, core.requests[x["visit"]["id"]]

    def test_leak_checks_on_a_planned_route_come_first(self):
        f = core.follow()["fgas"]
        self.assertGreater(f["nearby"], 0)
        flags = [bool(x["visit"]) for x in f["top"]]
        self.assertEqual(flags, sorted(flags, reverse=True))  # all planned visits before the others

    def test_an_added_leak_check_reaches_the_technician_and_leaves_the_list(self):
        before = core.follow()["fgas"]
        x, req = self.add()
        self.assertEqual([e["machine"] for e in core.view(req)["extras"]], [x["machine"]])
        self.assertEqual(core.log[-1]["action"], "leak_check_added")
        after = core.follow()["fgas"]
        self.assertEqual((after["nearby"], after["added"]), (before["nearby"] - 1, 1))
        self.assertNotIn(x["machine"], [y["machine"] for y in after["top"]])
        self.assertEqual(len(after["top"]), len(before["top"]))  # the next one takes its place

    def test_only_the_checks_done_are_billed(self):
        x, req = self.add()
        req["status"] = "on_site"
        core.close(req, "resolu", [], 60, checks=[x["machine"]])
        bill = req["visits"][-1]["invoice"]
        self.assertEqual([(l["machine"], l["amount"]) for l in bill["lines"] if l["what"] == "leak_check"], [(x["machine"], x["price"])])
        self.assertEqual(bill["total"], round(sum(l["amount"] for l in bill["lines"]), 2))
        self.assertEqual(bill["status"], "ready")
        f = core.follow()["fgas"]
        self.assertEqual((f["done"], f["added"]), (1, 0))

    def test_a_check_not_done_is_not_billed_and_stays_overdue(self):
        before = core.follow()["fgas"]["count"]
        x, req = self.add()
        req["status"] = "on_site"
        core.close(req, "resolu", [], 60)
        self.assertNotIn("leak_check", [l["what"] for l in req["visits"][-1]["invoice"]["lines"]])
        f = core.follow()["fgas"]
        self.assertEqual((f["count"], f["added"], f["done"]), (before, 0, 0))

    def test_a_check_nobody_added_cannot_be_billed(self):
        x, req = self.add()
        req["status"] = "on_site"
        saved = deepcopy(req)
        with self.assertRaises(ValueError):
            core.close(req, "resolu", [], 60, checks=["EQ-0"])
        self.assertEqual(req, saved)

    def test_a_second_click_changes_nothing(self):
        x, req = self.add()
        contract = core.follow()["renewals"]["top"][0]["contract"]
        core.follow_up("renewal", contract)
        n = len(core.log)
        core.follow_up("fgas", x["machine"])
        core.follow_up("renewal", contract)
        self.assertEqual((len(core.log), req["extras"]), (n, [x["machine"]]))

    def test_a_sent_renewal_leaves_the_list_and_the_next_one_comes_in(self):
        before = core.follow()["renewals"]
        core.follow_up("renewal", before["top"][0]["contract"])
        after = core.follow()["renewals"]
        self.assertEqual((after["todo"], after["count"]), (before["todo"] - 1, before["count"]))
        self.assertEqual(after["top"][0]["contract"], before["top"][1]["contract"])
        self.assertEqual(len(after["top"]), len(before["top"]))

    def test_a_restart_keeps_what_was_done(self):
        x, req = self.add()
        core.follow_up("renewal", core.follow()["renewals"]["top"][0]["contract"])
        expected = core.follow()
        state = State(core, Path(self.dir.name) / "later.json")
        state.save()
        self.start.restore()
        self.assertEqual(core.follow()["fgas"]["added"], 0)
        state.restore()
        self.assertEqual(core.follow(), expected)
        self.assertEqual([e["machine"] for e in core.view(core.requests[req["id"]])["extras"]], [x["machine"]])

    def test_an_unknown_follow_up_is_refused(self):
        with self.assertRaises(KeyError):
            core.follow_up("fgas", "EQ-0")
        with self.assertRaises(ValueError):
            core.follow_up("gift", "EQ-0")


if __name__ == "__main__":
    unittest.main()
