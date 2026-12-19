"""Live integration checks with in-memory requests and temporary persistence."""
import json
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path

from app import core as c
from app.live import Live
from app.live_state import State


class LiveTest(unittest.TestCase):
    def setUp(self):
        for name in ("requests", "log", "_counter", "live"):
            self.addCleanup(setattr, c, name, getattr(c, name))
        self.addCleanup(setattr, c.dispatcher, "booked", c.dispatcher.booked)
        c.requests, c.log, c._counter = deepcopy(c.requests), [], [0]
        c.live = Live(c)
        c.dispatcher.booked = deepcopy(c.dispatcher.booked)

    def request(self, client="CLI-10004", priority="P2", flexible=False):
        return c.create(client, c.machines_of[client][0], "FROID-03", "", priority,
                        [] if flexible else ["2026-12-01"], [] if flexible else ["10:00-12:00"])

    @staticmethod
    def assign(r, proposal, **options):
        c.assign(r, proposal["tech"], proposal["day"], proposal["slot"], **options)

    def test_race_and_visibility(self):
        a, b = self.request(), self.request()
        p = c.proposals(a)[0]
        def attempt(r):
            with c.lock:
                try:
                    self.assign(r, p)
                    return True
                except ValueError:
                    return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(attempt, (a, b))), 1)
        assigned = next(r for r in (a, b) if r["status"] == "assigned")
        self.assertIn(assigned["id"], [r["id"] for r in c.day_of(p["tech"])])
        self.assertEqual(len(c.office()["queue"]), 1)
        self.assertTrue(c.customer_view(assigned["client"])["requests"])
        c.live.cancel(assigned)
        self.assertFalse(c.dispatcher.busy(p["tech"], assigned["day"] or c.DAYS[0], p["slot"]))

    def test_delay_and_reassign(self):
        event = c.requests["PLAN-2026-0151"]
        c.live.delay(event, 45)
        alerts = c.live.office()["conflicts"]
        self.assertEqual(len(alerts), 2)
        r = c.requests[alerts[0]["id"]]
        old = r["tech"], r["day"], r["slot"]
        p = alerts[0]["options"][0]
        self.assign(r, p, replace=True)
        self.assertEqual(old[1:], (r["day"], r["slot"]))
        self.assertNotEqual(old[0], r["tech"])
        self.assertNotIn(r["id"], [x["id"] for _, x in c.dispatcher.stops(*old[:2])])
        c.live.delay(event, 0)
        self.assertFalse(c.live.conflicts())
        with self.assertRaises(ValueError):
            self.assign(r, p, replace=True)

    def test_auto_and_absence(self):
        c.live.auto = True
        r = self.request(flexible=True)
        self.assertTrue(r["automatic"])
        self.assertEqual(self.request(priority="P1")["status"], "received")
        c.live.availability(r["tech"], r["day"].isoformat(), True)
        self.assertIn(r, c.live.conflicts())
        c.live.availability(r["tech"], r["day"].isoformat(), False)
        self.assertNotIn(r, c.live.conflicts())
        lyon = self.request("411LY0102", flexible=True)
        self.assertEqual(c.dispatcher.techs[lyon["tech"]]["site"], "LYON")

    def test_stock_and_restart(self):
        a, b = self.request(), self.request()
        for r in (a, b):
            r.update(need="COMP-POL-107", status="waiting_part")
        self.assertFalse(c.proposals(a))
        c.live.receive(a, "COMP-POL-107")
        with self.assertRaises(ValueError):
            c.live.receive(a, "COMP-POL-107")
        p = c.proposals(a)[0]
        with self.assertRaises(ValueError):
            self.assign(a, p, expected="wrong")
        self.assign(a, p, expected="PARIS")
        self.assertFalse(c.proposals(b))
        with tempfile.TemporaryDirectory() as folder:
            state = State(c, Path(folder) / "state.json")
            state.save()
            c.live.auto = True
            state.restore()
            self.assertFalse(c.live.auto)
            self.assertFalse(c.proposals(c.requests[b["id"]]))
            self.assertTrue(c.dispatcher.busy(a["tech"], a["day"], a["slot"]))
            json.dumps(c.office(), allow_nan=False)
            c.live.cancel(c.requests[a["id"]])
            self.assertTrue(c.proposals(c.requests[b["id"]]))

    def test_return_and_consume_once(self):
        r = self.request()
        self.assign(r, c.proposals(r)[0])
        c.travel(r, "leave")
        c.travel(r, "arrive")
        r["code"] = None  # isolate the shared historical classifier in this test
        c.close(r, "piece_a_commander", [("COMP-POL-107", 1)], 60)
        self.assertEqual(r["status"], "waiting_part")
        c.live.receive(r, r["need"])
        self.assign(r, c.proposals(r)[0], expected="PARIS")
        self.assertTrue(c.view(r)["parts"][0]["where"])
        c.travel(r, "leave")
        c.travel(r, "arrive")
        c.close(r, "resolu", [("COMP-POL-107", 1)], 60)
        with self.assertRaises(ValueError):
            c.close(r, "resolu", [("COMP-POL-107", 1)], 60)
        c.confirm(r, True)
        self.assertEqual(c.live.spent["PARIS", "COMP-POL-107"], 1)
        self.assertEqual(r["status"], "invoiced")

    def test_live_cap_and_stale_assignment(self):
        r = self.request()
        c.live.cap = 0
        shortest = c.proposals(r)
        self.assertTrue(shortest)
        self.assertAlmostEqual(min(o["km"] for o in shortest), max(o["km"] for o in shortest))
        c.live.cap = 5
        choices = c.proposals(r)
        base = sum(c.dispatcher.day_plan(t, c.DAYS[0])["km"] for t, info in c.dispatcher.techs.items()
                   if info["site"] == "PARIS")
        self.assertTrue(all(o["km"] <= shortest[0]["km"] + .05 * (base + shortest[0]["km"]) for o in choices))
        p = choices[0]
        c.live.availability(p["tech"], p["day"], True)
        with self.assertRaises(ValueError):
            self.assign(r, p)
        self.assertEqual(r["status"], "received")

    def test_emergency_requires_consent(self):
        r = self.request(priority="P1")
        for t, info in c.dispatcher.techs.items():
            if info["site"] == "PARIS" and t != "E071":
                c.live.availability(t, "2026-12-01", True)
        p = c.proposals(r)[0]
        move = p["move"]
        with self.assertRaises(ValueError):
            self.assign(r, p)
        self.assign(r, p, consent=[move["id"], move["day"], move["slot"]])
        self.assertEqual(c.requests[move["id"]]["day"].isoformat(), move["day"])
        self.assertEqual(r["tech"], "E071")
