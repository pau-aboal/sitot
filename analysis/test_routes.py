"""Integration checks for the route export, parts feedback and stock lookup."""
import json
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

from analysis.replay import replan, rows
from app.dispatch import Dispatcher, SLOTS
from app.dispatch_demo import DAYS, NOW
from app.parts import PartsModel
from app.route_map import route


class RouteTest(unittest.TestCase):
    def test_schedule_export(self):
        proposed, _, missed = replan()
        self.assertFalse(missed)
        for engine in (Dispatcher(), proposed):
            plans = [route(engine, tech, on) for tech, on in engine.booked]
            json.dumps(plans, allow_nan=False)
            visits = Counter((stop["ref"], plan["day"], stop["slot"])
                             for plan in plans for stop in plan["stops"] if stop["kind"] == "visit")
            self.assertEqual(visits, Counter((r["planif_id"], r["date_prevue"], r["creneau_prevu"]) for r in rows))
            for plan in plans:
                self.assertEqual(plan["stops"][0]["point"], plan["stops"][-1]["point"])
                self.assertAlmostEqual(plan["km"], sum(s["km"] for s in plan["stops"]), delta=.35)

    def test_stock_callback(self):
        stock = []
        engine = Dispatcher(schedule=False, locate=lambda ref, site, tech: stock)
        request = dict(site="PARIS", client="CLI-10000", requested=NOW, slots=SLOTS[:1], parts=[("TEST", .8)])
        def best():
            return engine.candidates(request, DAYS[:1])[0]
        self.assertIsNone(best()["pickup"])
        stock.append(dict(where="site's warehouse", quantity=1))
        self.assertEqual(best()["pickup"]["at"], "SITE-PARIS")
        stock.append(dict(where="own van", quantity=1))
        self.assertIsNone(best()["pickup"])
        self.assertTrue(any("in the van" in text for _, text in best()["reasons"]))

    def test_confirm_once(self):
        model = PartsModel()
        key = ("symptom", "type", "brand")
        model.learn(*key, None)
        with ThreadPoolExecutor(max_workers=4) as pool:
            changes = list(pool.map(lambda _: model.confirm("job", *key, ["A", "A", "B"]), range(10)))
        self.assertEqual(sum(r["applied"] for r in changes), 1)
        self.assertEqual(model.seen[0][key], 2)
        self.assertEqual(model.used[0][key], {"A": 1, "B": 1})
        before = model.suggest(*key)
        self.assertEqual(before[0][1], before[1][1])
        with self.assertRaises(ValueError):
            model.confirm("job", *key, [])
        self.assertLess(model.confirm("other", *key, [])["after"][0][1], before[0][1])
