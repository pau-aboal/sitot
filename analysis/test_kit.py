"""python -m unittest analysis.test_kit"""
import unittest

from app import kit


class VanKit(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = kit.proposal()

    def test_same_budget(self):
        for s in self.p["sites"]:
            self.assertLessEqual(s["cost"], self.p["budget"])

    def test_better_than_2019_kit_on_unseen_visits(self):
        for s in self.p["sites"]:
            self.assertGreater(s["new"]["stalled"], s["now"]["stalled"])
            self.assertEqual(s["new"]["stalled_n"], s["now"]["stalled_n"])

    def test_chosen_only_from_the_past(self):
        past = [c for c in kit._cases() if c["day"] < kit.CUT]
        chosen, _ = kit.choose(past, self.p["budget"])
        self.assertTrue(all(c["day"] < kit.CUT for c in past))
        self.assertLessEqual(sum(kit.price(r) for r in chosen), self.p["budget"])

    def test_budget_is_the_money_in_a_van_today(self):
        now, _ = kit.current_kit()
        self.assertEqual(self.p["budget"], kit.cost(now))
        self.assertGreater(self.p["current_units"], self.p["current_refs"])  # two or three units of each today

    def test_fits_where_todays_kit_goes(self):
        for s in self.p["sites"]:
            self.assertLessEqual(s["units"], self.p["current_units"])

    def test_no_bulky_part(self):
        for s in self.p["sites"]:
            self.assertFalse(any(kit.bulky(part["ref"]) for part in s["added"]))

    def test_still_better_when_refilled_every_two_weeks(self):
        for s in self.p["sites"]:
            self.assertGreater(s["fortnight"]["new"], s["fortnight"]["now"])

    def test_a_used_unit_is_gone_until_the_refill(self):
        day = kit.CUT
        cases = [dict(site="PARIS", day=day, part="X", stalled=True, tech="E1", visit=str(i)) for i in range(2)]
        self.assertEqual(kit._cover(cases, {"X": 1})["stalled_hit"], 1)
        self.assertEqual(kit._cover(cases, {"X": 2})["stalled_hit"], 2)
        later = dict(cases[1], day=day + kit.timedelta(days=kit.RESTOCK_DAYS))
        self.assertEqual(kit._cover([cases[0], later], {"X": 1})["stalled_hit"], 2)

    def test_every_part_has_its_source_row(self):
        for s in self.p["sites"]:
            for part in s["added"] + s["removed"]:
                self.assertRegex(part["source"], r"^stock/catalogue_pieces\.csv, row \d+$")

    def test_the_pilot_fits_under_the_court_limit_and_the_whole_switch_does_not(self):
        w = self.p["switch"]
        self.assertEqual(w["net"], w["buy"] - w["back"])
        self.assertGreater(w["buy"], w["limit"])
        site = next(s for s in self.p["sites"] if s["name"] == w["pilot"]["name"])
        self.assertGreater(w["pilot"]["vans"], 0)
        self.assertLessEqual(w["pilot"]["cost"], w["limit"])
        self.assertGreater(w["pilot"]["cost"] + site["switch_buy"] / site["vans"], w["limit"])  # one more van would not fit


if __name__ == "__main__":
    unittest.main()
