"""Run with python -m unittest analysis.test_scenarios."""
import gzip
import json
import unittest
from collections import Counter

from app.dispatch import Dispatcher
from app.scenarios import snapshot


class ScenarioTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = json.loads(snapshot())
        cls.engine = Dispatcher()

    def test_compressed_replay(self):
        self.assertEqual(gzip.decompress(snapshot(True)), snapshot())
        self.assertEqual(len(self.data["jobs"]), 190)
        self.assertEqual(sum(bool(j["origin"]) for j in self.data["jobs"].values()), 88)

    def test_per_site_limits(self):
        data = self.data
        baseline = Counter()
        for route in data["plans"]["eco"]:
            baseline[route["site"]] += round(route["km"] * 10)
        previous = 0
        for cap, schedule in sorted(data["budgets"].items(), key=lambda item: int(item[0])):
            distance, holds, visits = Counter(), Counter(), Counter()
            booked = set()
            same = 0
            for key, routes in data["plans"].items():
                for route in routes:
                    site, day, tech = route["site"], route["day"], route["tech"]
                    if schedule[site][day] != key:
                        continue
                    distance[site] += round(route["km"] * 10)
                    self.assertEqual(self.engine.roster[tech, day], "travail")
                    for stop in route["stops"]:
                        if stop["kind"] != "visit":
                            continue
                        job = data["jobs"][stop["id"]]
                        self.assertEqual((job["site"], job["day"]), (site, day))
                        slot = tech, day, job["slot"]
                        self.assertNotIn(slot, booked)
                        booked.add(slot)
                        same += job["origin"] == tech
                        visits[stop["id"]] += 1
                        supply = stop["supply"]
                        if supply and supply["owner"]:
                            holds[supply["owner"], supply["ref"]] += 1
            self.assertEqual(visits, Counter(data["jobs"].keys()))
            self.assertGreaterEqual(same, previous)
            previous = same
            for site, km in baseline.items():
                self.assertLessEqual(distance[site] * 100, km * (100 + int(cap)))
            for (owner, ref), units in holds.items():
                source = self.engine.stock[owner] if owner in self.engine.stock else self.engine.van[owner]
                self.assertLessEqual(units, source[ref])
