"""Run with python -m unittest analysis.test_dispatch."""
import unittest
from copy import copy
from datetime import timedelta

from app.dispatch import Dispatcher, SLOTS, DEPOT, slot_window
from app.dispatch_demo import DAYS, NOW, emergency
from app.opportunities import fill_gaps, pending


class DispatchTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.office = Dispatcher()

    def test_move_only_if_needed(self):
        for site in ("PARIS", "LYON"):
            req, opt = emergency(self.office, site)
            self.assertTrue(opt["on_time"])
            self.assertGreater(opt["move"]["day"], opt["day"])
            self.assertFalse(self.office.busy(opt["tech"], opt["move"]["day"], opt["move"]["slot"]))
            self.assertNotIn("move", self.office.proposals(req, DAYS)[0])
            self.assertEqual(len(self.office.stops_all()), 190)

    def test_protected_and_double_booked(self):
        req, option = emergency(self.office, "LYON")
        t, on, slot = option["tech"], option["day"], option["slot"]
        engine = copy(self.office)
        engine.techs = {t: engine.techs[t]}
        job = engine.booked[t, on][slot][0]
        for change in (dict(status="en_cours"), dict(priority="P2"), dict(locked=True),
                       dict(deadline=slot_window(on, slot)[1])):
            engine.booked = {(t, on): {slot: [dict(job, **change)]}}
            self.assertFalse(any(x.get("move") for x in engine.proposals(req, DAYS)))
        engine.booked = {(t, on): {slot: [job, job]}}
        self.assertFalse(engine.proposals(req, [on]))

    def test_van_rendezvous_and_route(self):
        d = Dispatcher(schedule=False)
        on = DAYS[0]
        tech, peer = [t for t in d.techs if d.techs[t]["site"] == "PARIS"
                      and d.roster[t, on.isoformat()] == "travail"][:2]
        d.techs = {t: d.techs[t] for t in (tech, peer)}
        d.van[peer]["TEST"] = 1
        d.geo.update(A=(48.84, 2.35), B=(48.90, 2.40))
        d.book(peer, on, SLOTS[0], dict(id="1", client="A"))
        req = dict(id="2", requested=NOW, site="PARIS", slots=SLOTS[:1], client="B", parts=[("TEST", .8)])
        o = d.candidates(req, [on])[0]
        self.assertEqual(o["pickup"]["peer"], peer)
        self.assertGreater(o["pickup"]["extra_km"], 0)
        self.assertEqual(o["score"], sum(p for p, _ in o["reasons"]))
        d.book(tech, on, SLOTS[0], dict(req, pickup=o["pickup"]))
        route = d.day_plan(tech, on)
        self.assertEqual(route["km"], round(o["km"], 1))
        self.assertEqual(len(route["stops"]), 2)
        d.unbook(tech, on, SLOTS[0], "2")
        d.van[tech]["TEST"] = 1
        self.assertIsNone(d.candidates(req, [on])[0]["pickup"])
        d.van[tech]["TEST"] = 0
        d.stock["PARIS"]["TEST"] = 1
        self.assertEqual(d.candidates(req, [on])[0]["pickup"]["at"], DEPOT["PARIS"])

    def test_gap_sources(self):
        self.assertEqual(sum(r["type"] == "controle_etancheite" for rows in pending().values() for r in rows), 3110)
        for site in ("PARIS", "LYON"):
            t, day = next((t, day) for t, day in self.office.booked if self.office.techs[t]["site"] == site
                          and fill_gaps(self.office, t, day, NOW))
            gaps = fill_gaps(self.office, t, day, NOW)
            self.assertEqual(len(gaps), len({g["slot"] for g in gaps}))
            self.assertTrue(all(not self.office.busy(t, day, g["slot"]) and g["near"] <= 5 for g in gaps))
            self.assertFalse(fill_gaps(self.office, t, day, NOW + timedelta(days=6)))
