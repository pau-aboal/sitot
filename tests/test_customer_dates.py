"""The date a customer is promised, and the days and times they can choose. The clock is Tuesday 1 December 2026, 09:30."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
from server import core


class CustomerDatesTests(unittest.TestCase):
    def setUp(self):
        state = patch.multiple(core, requests={}, log=[], _counter=[0])
        state.start()
        self.addCleanup(state.stop)
        self.machine = next(k for k, m in core.B.machines.items() if m["client_ref"] in core.customers and m["type"] == "Vitrine réfrigérée"
                            and not core.B.coverage(m["client_ref"], k, core.NOW.date()))

    def ask(self, priority, days, slots):
        return core.create(core.B.machines[self.machine]["client_ref"], self.machine, "FROID-01", "", priority, days, slots)

    def test_a_contract_is_never_slower_than_no_contract(self):
        for priority in ("P1", "P2", "P3"):
            free = core.promised(core.NOW, "", priority)[0]
            for plan in ("Essentiel", "Confort", "Premium"):
                self.assertLessEqual(core.promised(core.NOW, plan, priority)[0], free, (plan, priority))

    def test_a_slot_that_has_started_is_refused(self):
        with self.assertRaises(ValueError):
            self.ask("P1", ["2026-12-01"], ["08:00-10:00"])
        self.assertEqual(core.requests, {})

    def test_a_later_day_chosen_by_the_customer_replaces_the_promise(self):
        req = self.ask("P1", ["2026-12-04"], [])
        seen = core.view(req, full=True)
        self.assertEqual((seen["deadline"], seen["promise"]), ("2026-12-04T17:30:00", "customer's choice"))
        self.assertTrue(seen["proposals"] and all(p["day"] == "2026-12-04" or str(p["day"]) == "2026-12-04" for p in seen["proposals"]))

    def test_a_choice_within_the_promise_keeps_it(self):
        self.assertEqual(core.view(self.ask("P1", ["2026-12-01", "2026-12-04"], []))["deadline"], "2026-12-01T18:00:00")


if __name__ == "__main__":
    unittest.main()
