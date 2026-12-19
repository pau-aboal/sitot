"""Regression checks for the December replay and the one-unit inventory assumption."""
import unittest
from collections import Counter

from analysis.replay import alternatives, original, replan, rows, site
from app.dispatch import COLD


class BalanceTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base, _, _ = replan()
        cls.options = alternatives(cls.base)

    def test_promises_and_roster(self):
        expected = {r["planif_id"]: (site[r["agence"]], r["date_prevue"], r["creneau_prevu"]) for r in rows}
        for name, engine in self.options.items():
            found = {}
            for tech, day in engine.booked:
                self.assertEqual(engine.roster.get((tech, day.isoformat())), "travail")
                used = set()
                for slot, r in engine.stops(tech, day):
                    self.assertNotIn(slot, used)
                    used.add(slot)
                    self.assertNotIn(r["id"], found)
                    found[r["id"]] = engine.techs[tech]["site"], day.isoformat(), slot
                    if r["status"] == "en_cours":
                        self.assertEqual(tech, original[r["id"]])
            self.assertEqual(found, expected, name)

    def test_inventory(self):
        for engine in self.options.values():
            holds = Counter()
            pending = [r for r in engine.stops_all() if r["status"] == "en_attente_piece"]
            self.assertEqual(len(pending), 43)
            for req in pending:
                s = req["supply"]
                self.assertEqual(s["ref"], req["parts"][0][0])
                if s["method"] == "transfer":
                    self.assertNotEqual(s["owner"], req["site"])
                    self.assertFalse(req["pickup"])
                if s["owner"]:
                    holds[s["owner"], s["ref"]] += 1
            for (owner, ref), count in holds.items():
                source = engine.stock[owner] if owner in engine.stock else engine.van[owner]
                self.assertLessEqual(count, source[ref])
            self.assertEqual(holds["E084", "VEVAP-KAL-100"], 1)
            self.assertEqual(engine.van["E084"]["VEVAP-KAL-100"], 1)

    def test_improvement_on_this_week(self):
        def stats(engine):
            jobs = [(t, r) for t, day in engine.booked for _, r in engine.stops(t, day)]
            return (sum(engine.day_plan(*key)["km"] for key in engine.booked),
                    sum(t == r["origin_tech"] for t, r in jobs),
                    sum(engine.techs[t]["cold"] == (engine.machines[r["machine"]]["type"] in COLD) for t, r in jobs),
                    sum(t != original[r["id"]] for t, r in jobs))
        baseline = stats(self.base)
        for engine in self.options.values():
            km, same, specialty, changes = stats(engine)
            self.assertLess(km, baseline[0])
            self.assertGreater(same, baseline[1])
            self.assertGreater(specialty, baseline[2])
            self.assertLess(changes, baseline[3])
