"""Run with python3 -m unittest discover -s tests. No network or AI calls."""
import sys
import unittest
from collections import defaultdict
from copy import deepcopy
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import core


class CollectionTests(unittest.TestCase):
    def step(self, late, reminders, **more):
        due = date(2026, 12, 1) - timedelta(days=late)
        return core.rules.payment_step(due, date(2026, 12, 1), reminders=reminders, **more)

    def test_no_step_is_skipped_or_repeated(self):
        self.assertTrue(self.step(400, 0)["step"]["step"].startswith("Reminder with"))
        self.assertTrue(self.step(400, 1, profile="at risk")["step"]["step"].startswith("Second reminder"))
        self.assertIsNone(self.step(20, 2)["step"])  # the formal notice waits for day 30
        self.assertEqual(self.step(20, 2)["next"]["on"], date(2026, 12, 11))
        self.assertIsNone(self.step(45, 2, profile="slow but pays")["step"])  # and for day 60 if they always end up paying
        self.assertEqual(self.step(45, 2)["step"]["who"], "person")
        self.assertTrue(self.step(400, 4)["step"]["step"].startswith("Lawyer"))

    def test_summary_matches_the_list(self):
        late, total = core.LATE, core.LATE_SUMMARY
        self.assertEqual(sum(total["steps"].values()), len(late))
        self.assertEqual([x["at_risk"] for x in late], sorted((x["at_risk"] for x in late), reverse=True))
        self.assertFalse([x for x in late if x["step"] in ("formal", "lawyer") and (x["reminders"] < 2 or not x["person"])])
        self.assertFalse([x for x in late if x["step"] == "wait" and not x["on"]])


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        isolated = patch.multiple(core, requests={}, log=[], _counter=[0],
                                  parts_model=deepcopy(core.parts_model))
        bookings = patch.object(core.dispatcher, "booked", deepcopy(core.dispatcher.booked))
        isolated.start()
        self.addCleanup(isolated.stop)
        bookings.start()
        self.addCleanup(bookings.stop)

    def request(self, site="PARIS", days=()):
        customer = next(c for c in core.examples() if c["site"] == site and not c["plan"])
        machine = core.customer_view(customer["ref"])["machines"][0]
        return core.create(customer["ref"], machine["id"], machine["codes"][0],
                           "", "P2", days, [])

    def choice(self, req):
        p = core.proposals(req)[0]
        return p["tech"], p["day"], p["slot"]

    def visit(self, req):
        core.assign(req, *self.choice(req))
        core.travel(req, "leave", 25)
        core.travel(req, "arrive")

    def test_assignment_retry_and_conflicting_booking(self):
        first, second = self.request(), self.request()
        choice = self.choice(first)
        core.assign(first, *choice)
        core.assign(first, *choice)
        booked = [r for r in core.dispatcher.stops_all() if r["id"] == first["id"]]
        self.assertEqual(len(booked), 1)
        with self.assertRaises(ValueError):
            core.assign(second, *choice)
        self.assertEqual(second["status"], "received")

    def test_customer_confirmation_waits_for_office(self):
        req = self.request()
        self.visit(req)
        core.close(req, "resolu", [], 540)
        core.confirm(req, True)
        self.assertEqual(req["status"], "to_review")
        self.assertTrue(req["works"])
        self.assertEqual(core.office()["counts"]["owed"], 0)
        with self.assertRaises(ValueError):
            core.paid(req)
        core.approve(req)
        self.assertEqual(req["status"], "invoiced")
        core.paid(req)
        self.assertEqual(req["status"], "paid")

    def test_office_first_still_requires_customer(self):
        req = self.request()
        self.visit(req)
        core.close(req, "resolu", [], 540)
        core.approve(req)
        self.assertEqual(req["status"], "done")
        core.confirm(req, True)
        self.assertEqual(req["status"], "invoiced")

    def test_future_visit_and_prices(self):
        for site, total in (("PARIS", 217), ("LYON", 198)):
            with self.subTest(site=site):
                req = self.request(site, [core.DAYS[1].isoformat()])
                core.assign(req, *self.choice(req))
                self.assertIn(req["id"], [r["id"] for r in core.day_of(req["tech"])])
                core.travel(req, "leave")
                core.travel(req, "arrive")
                core.close(req, "resolu", [], 61)
                self.assertEqual(req["visits"][0]["invoice"]["total"], total)
                core.confirm(req, True)
                self.assertEqual(req["status"], "invoiced")

    def test_missing_part_then_return_and_dispute(self):
        req = self.request()
        self.visit(req)
        ref = next(iter(core.B.catalogue))
        core.close(req, "piece_a_commander", [(ref, 1)], 60)
        self.assertEqual(req["status"], "waiting_part")
        self.assertEqual(req["need"], ref)
        self.visit(req)
        core.close(req, "resolu", [(ref, 1)], 60)
        core.confirm(req, False)
        self.assertEqual(req["status"], "received")
        self.assertEqual(req["kind"], "revisite")
        self.visit(req)
        core.close(req, "resolu", [], 60)
        core.confirm(req, True)
        self.assertEqual(req["status"], "invoiced")
        self.assertEqual(len(req["visits"]), 3)

    def test_invalid_or_repeated_close_has_no_side_effects(self):
        req = self.request()
        self.visit(req)
        seen = deepcopy(core.parts_model.seen)
        with self.assertRaises(ValueError):
            core.close(req, "resolu", [], "oops")
        self.assertEqual(core.parts_model.seen, seen)
        core.close(req, "resolu", [], 60)
        with self.assertRaises(ValueError):
            core.close(req, "resolu", [], 60)
        self.assertEqual(len(req["visits"]), 1)

    def test_invalid_assignment_leaves_calendar_unchanged(self):
        req = self.request()
        tech, day, slot = self.choice(req)
        before = deepcopy(core.dispatcher.booked)
        for choice in (("unknown", day, slot), (tech, day, "bad-slot"),
                       (tech, core.NOW.date().isoformat(), core.SLOTS[0])):
            with self.subTest(choice=choice), self.assertRaises(ValueError):
                core.assign(req, *choice)
        self.assertEqual(core.dispatcher.booked, before)
        self.assertEqual(req["status"], "received")

    def test_stale_actions_cannot_reopen_paid_visit(self):
        req = self.request()
        self.visit(req)
        core.close(req, "resolu", [], 60)
        core.confirm(req, True)
        core.paid(req)
        for action, arg in ((core.confirm, False), (core.travel, "arrive")):
            with self.assertRaises(ValueError):
                action(req, arg)
        self.assertEqual(req["status"], "paid")

    def test_review_on_first_visit_blocks_entire_invoice(self):
        req = self.request()
        self.visit(req)
        core.close(req, "non_resolu", [], 540)
        self.visit(req)
        core.close(req, "resolu", [], 60)
        core.confirm(req, True)
        self.assertEqual(req["status"], "to_review")
        core.approve(req)
        self.assertEqual(req["status"], "invoiced")

    def test_return_without_date_does_not_break_office(self):
        core._seed()
        req = next(r for r in core.requests.values() if r["waiting"])
        ref = req["need"]
        core.travel(req, "arrive")
        core.close(req, "piece_a_commander", [(ref, 1)], 60)
        office = core.office()
        self.assertIn(req["id"], [r["id"] for r in office["stuck"]])
        self.assertIn(req["id"], [r["id"] for r in office["queue"]])

    def test_new_missing_part_is_visible_until_loaded(self):
        req = self.request()
        self.visit(req)
        ref = next(iter(core.B.catalogue))
        core.close(req, "piece_a_commander", [(ref, 1)], 45)
        self.assertEqual([r["id"] for r in core.awaited()], [req["id"]])
        core.assign(req, *self.choice(req))
        core.load(req, ref)
        self.assertEqual(core.awaited(), [])
        self.assertEqual(req["need"], ref)

    def test_bad_request_does_not_poison_office_queue(self):
        paris, lyon = self.request(), self.request("LYON")
        for client, priority, slots in ((lyon["client"], "P2", []),
                                        (paris["client"], "P4", []),
                                        (paris["client"], "P2", ["invalid"])):
            with self.subTest(client=client, priority=priority, slots=slots):
                with self.assertRaises(ValueError):
                    core.create(client, paris["machine"], paris["code"], "", priority, [], slots)
        self.assertEqual(len(core.office()["queue"]), 2)

    def test_invalid_parts_do_not_change_invoice_or_history(self):
        req = self.request()
        self.visit(req)
        ref = next(iter(core.B.catalogue))
        for qty in (-1, 0, float("nan"), float("inf")):
            with self.subTest(qty=qty), self.assertRaises(ValueError):
                core.close(req, "resolu", [(ref, qty)], 60)
        self.assertEqual(req["visits"], [])
        core.close(req, "resolu", [], 540)
        before = deepcopy(req["visits"])
        with self.assertRaises(ValueError):
            core.correct(req, 0, 60, [(ref, -1)])
        self.assertEqual(req["visits"], before)

    def test_one_warehouse_unit_cannot_cover_both_sites(self):
        paris, lyon = self.request(), self.request("LYON")
        ref = next(iter(core.B.catalogue))
        paris.update(waiting=True, need=ref, priority="P2")
        lyon.update(waiting=True, need=ref, priority="P1")
        with patch.object(core, "warehouse", {ref: {"PARIS": 1, "LYON": 0}}), \
                patch.object(core.dispatcher, "van", {}):
            first, second = core.awaited()
            self.assertEqual(first["found"]["place"], "other_site")
            self.assertIsNone(second["found"])
            self.assertEqual(core.warehouse[ref]["PARIS"], 1)

    def test_van_stock_is_shared_across_all_views(self):
        first, second, third = self.request(), self.request(), self.request("LYON")
        ref = next(iter(core.B.catalogue))
        tech = self.choice(second)[0]
        first.update(waiting=True, need=ref, priority="P1")
        second.update(waiting=True, need=ref, priority="P2", tech=tech)
        third.update(waiting=True, need=ref, priority="P3")
        with patch.object(core, "warehouse", {}), \
                patch.object(core.dispatcher, "van", {tech: {ref: 1}}):
            rows = core.awaited()
            self.assertEqual(rows[0]["found"]["place"], "colleague")
            self.assertIsNone(rows[1]["found"])
            self.assertIsNone(rows[2]["found"])
            self.assertEqual(core.dispatcher.van[tech][ref], 1)

    def test_reserved_unit_leaves_the_stock_until_released(self):
        first, second = self.request(), self.request()
        ref = next(iter(core.B.catalogue))
        # One unit in the company, for the office (core.warehouse) and for the live dispatch (dispatcher.stock) alike.
        with patch.object(core, "warehouse", {ref: {"PARIS": 1, "LYON": 0}}), patch.object(core.dispatcher, "van", defaultdict(dict)), \
                patch.dict(core.dispatcher.stock, {"PARIS": {ref: 1}, "LYON": {}}):
            for req in (first, second):
                req.update(waiting=True, need=ref)
            with self.assertRaises(ValueError):
                core.reserve(first)  # nobody is going yet
            core.assign(first, *self.choice(first))  # the live dispatch sets the only unit aside for it
            self.assertEqual(core.proposals(second), [])  # so it promises no visit to the second customer
            core.reserve(first)  # the office makes that unit firm
            core.reserve(first)  # a double click takes one unit
            self.assertEqual(core.warehouse[ref]["PARIS"], 0)
            self.assertIsNone(first["hold"])
            found = {r["id"]: r["found"] for r in core.awaited()}
            self.assertIsNone(found[second["id"]])
            self.assertTrue(found[first["id"]]["reserved"])
            with self.assertRaises(ValueError):
                core.reserve(second)  # not scheduled, and no unit left
            core.reserve(first, False)
            self.assertEqual(core.warehouse[ref]["PARIS"], 1)

    def test_reserved_part_returns_to_stock_only_if_not_used(self):
        ref, other = list(core.B.catalogue)[:2]
        for outcome, used, left in (("resolu", ref, 0), ("resolu", other, 1), ("piece_a_commander", other, 1)):
            req = self.request()
            with self.subTest(outcome=outcome), patch.object(core, "warehouse", {ref: {"PARIS": 1, "LYON": 0}}), patch.object(core.dispatcher, "van", defaultdict(dict)):
                req.update(waiting=True, need=ref)
                core.assign(req, *self.choice(req))
                core.reserve(req)
                core.load(req, ref)
                core.travel(req, "leave")
                core.travel(req, "arrive")
                core.close(req, outcome, [(used, 1)], 60)
                self.assertIsNone(req["reserved"])
                self.assertEqual(core.warehouse[ref]["PARIS"], left)

    def test_every_part_has_its_own_name(self):
        names = [core.part_name(ref) for ref in core.B.catalogue]
        self.assertEqual(len(set(names)), len(names))
        self.assertEqual(core.part_name("CONTA-UNI-163"), "Contacteur / relais 163")
        self.assertEqual({p["name"] for p in core.meta()["catalogue"]}, set(names))

    def test_references_to_choose_start_with_the_van(self):
        import report
        refs = {ref: core.B.catalogue[ref]["libelle"] for ref in core.B.catalogue if ref.startswith("CONTA-UNI-")}
        answer = dict(outcome="resolu", minutes=50, parts=[dict(ref="CONTA-UNI-100", qty=1)], unsure=[])
        result = report._check(answer, "contacteur changé", refs, core.B.catalogue, [])
        self.assertEqual(result["choose"][0]["words"], "Contacteur / relais")
        req = self.request()
        core.assign(req, *self.choice(req))
        with patch.object(core.dispatcher, "van", defaultdict(dict, {req["tech"]: {"CONTA-UNI-149": 1}})):
            core.heard(req, result)
        chosen = result["choose"][0]
        self.assertEqual(chosen["van"], ["CONTA-UNI-149"])
        self.assertEqual(chosen["refs"][0], "CONTA-UNI-149")
        self.assertEqual(sorted(chosen["refs"]), sorted(refs))

    def test_reliability_is_the_measured_record(self):
        if not core.learning.months:
            core.learning.replay()
        rates = []
        for level in core.learning.LEVELS:
            right, exams = core.learning.record(level)
            self.assertGreater(exams, 100)
            rates.append(right / exams)
        self.assertEqual(rates, sorted(rates, reverse=True))  # more trust, more right answers
        req = self.request()
        shown = core.view(req)["reliability"]
        self.assertEqual((shown["right"], shown["exams"]), core.learning.record(shown["level"]))
        req["need"] = "COMP-POL-100"  # a return visit already knows its part
        self.assertIsNone(core.view(req)["reliability"])

    def test_fixed_visit_releases_unused_reservation_after_review(self):
        ref, other = list(core.B.catalogue)[:2]
        with patch.object(core, "warehouse", {ref: {"PARIS": 1, "LYON": 0}}), \
                patch.object(core.dispatcher, "van", defaultdict(dict)):
            req = self.request()
            req.update(waiting=True, need=ref)
            core.assign(req, *self.choice(req))
            core.reserve(req)
            core.travel(req, "arrive")
            core.close(req, "resolu", [(ref, 1)], 540)
            core.correct(req, 0, 60, [(other, 1)])
            core.approve(req)
            core.approve(req)
            self.assertEqual(core.warehouse[ref]["PARIS"], 1)

    def test_only_approved_part_is_learned_once(self):
        req = self.request()
        self.visit(req)
        original, corrected = list(core.B.catalogue)[:2]
        with patch.object(core.parts_model, "learn", wraps=core.parts_model.learn) as learn:
            core.close(req, "resolu", [(original, 1)], 540)
            learn.assert_not_called()
            core.correct(req, 0, 60, [(corrected, 1)])
            core.approve(req)
            core.approve(req)
            learn.assert_called_once()
            self.assertEqual(learn.call_args.args[-1], corrected)
            self.assertEqual(sum(event["action"] == "approved" for event in core.log), 1)

    def test_unknown_reference_never_becomes_a_suggestion(self):
        req = self.request()
        self.visit(req)
        with patch.object(core.parts_model, "learn", wraps=core.parts_model.learn) as learn:
            core.close(req, "resolu", [("UNKNOWN", 1)], 60)
            core.approve(req)
            learn.assert_not_called()

    def test_late_load_cannot_hide_a_new_return_visit(self):
        req = self.request()
        self.visit(req)
        ref = next(iter(core.B.catalogue))
        core.close(req, "piece_a_commander", [(ref, 1)], 60)
        with self.assertRaises(ValueError):
            core.load(req, ref)
        self.assertTrue(req["waiting"])

    def odds(self, req):
        m = core.B.machines[req["machine"]]
        return core.parts_model.suggest(req["code"], m["type"], m["marque"], 999)

    def test_still_broken_forgets_the_failed_repair(self):
        req = self.request()
        before, seen = self.odds(req), deepcopy(core.parts_model.seen)
        self.visit(req)
        core.close(req, "resolu", [(before[0][0], 1)], 60)
        self.assertNotEqual(self.odds(req), before)
        core.confirm(req, False)
        self.assertEqual(self.odds(req), before)
        self.assertEqual(core.parts_model.seen, seen)
        self.assertTrue(core.learning.view(core.requests)["live"][0]["forgotten"])

    def test_still_broken_forgets_the_part_named_on_the_first_visit(self):
        req = self.request()
        before = self.odds(req)
        self.visit(req)
        core.close(req, "piece_a_commander", [(before[0][0], 1)], 60)
        self.visit(req)
        core.close(req, "resolu", [(before[0][0], 1)], 60)
        core.confirm(req, False)
        self.assertEqual(self.odds(req), before)
        self.visit(req)
        core.close(req, "resolu", [], 60)
        core.confirm(req, False)  # a second failure must not forget twice
        self.assertEqual(self.odds(req), before)

    def test_failed_repair_is_not_learned_when_its_invoice_is_approved(self):
        req = self.request()
        before = self.odds(req)
        self.visit(req)
        core.close(req, "resolu", [(before[0][0], 1)], 540)  # over eight hours: the office checks it
        core.confirm(req, False)
        core.approve(req)
        self.assertEqual(self.odds(req), before)

    def test_a_part_never_seen_is_forgotten_completely(self):
        req = self.request()
        before = self.odds(req)
        new = next(ref for ref in core.B.catalogue if ref not in dict(before))
        self.visit(req)
        core.close(req, "resolu", [(new, 1)], 60)
        self.assertIn(new, dict(self.odds(req)))
        core.confirm(req, False)
        self.assertEqual(self.odds(req), before)

    def repair(self, req, outcome, *parts, minutes=60):
        self.visit(req)
        core.close(req, outcome, [(part, 1) for part in parts], minutes)

    def once(self, req, *parts):
        """The odds if the model had learned this breakdown once, with these parts."""
        m, model = core.B.machines[req["machine"]], deepcopy(core.parts_model)
        model.learn(req["code"], m["type"], m["marque"], *parts)
        return model.suggest(req["code"], m["type"], m["marque"], 999)

    def test_return_visit_teaches_the_part_that_worked(self):
        req = self.request()
        (wrong, _), (right, _) = self.odds(req)[:2]
        expected = self.once(req, right)
        self.repair(req, "resolu", wrong)
        core.confirm(req, False)
        self.repair(req, "resolu", right)
        core.confirm(req, True)
        self.assertEqual(self.odds(req), expected)
        live = core.learning.view(core.requests)["live"]
        self.assertEqual([(x["parts"], x["forgotten"], x["back"]) for x in live], [([wrong], True, False), ([right], False, True)])

    def test_unresolved_visit_then_return_visit_is_one_case(self):
        req = self.request()
        part = self.odds(req)[0][0]
        expected = self.once(req, part)
        self.repair(req, "non_resolu")
        self.repair(req, "resolu", part)
        self.assertEqual(self.odds(req), expected)

    def test_part_ordered_then_fitted_is_one_case(self):
        req = self.request()
        part = self.odds(req)[0][0]
        expected = self.once(req, part)
        self.repair(req, "piece_a_commander", part)
        self.repair(req, "resolu", part)
        self.assertEqual(self.odds(req), expected)

    def test_another_part_on_the_return_visit_replaces_the_one_ordered(self):
        req = self.request()
        (ordered, _), (right, _) = self.odds(req)[:2]
        expected = self.once(req, right)
        self.repair(req, "piece_a_commander", ordered)
        self.repair(req, "resolu", right)
        self.assertEqual(self.odds(req), expected)
        self.assertFalse(core.learning.view(core.requests)["live"][0]["failed"])

    def test_first_visit_approved_late_does_not_replace_the_repair(self):
        req = self.request()
        (ordered, _), (right, _) = self.odds(req)[:2]
        expected = self.once(req, right)
        self.repair(req, "piece_a_commander", ordered, minutes=540)  # over eight hours: the office checks it
        self.repair(req, "resolu", right)
        core.approve(req)
        self.assertEqual(self.odds(req), expected)

    def test_every_part_of_a_repair_is_learned_and_forgotten(self):
        req = self.request()
        before, model = self.odds(req), core.parts_model
        counts = deepcopy((model.seen, model.needed))
        first, last = before[0][0], before[-1][0]
        expected = self.once(req, first, last)
        self.repair(req, "resolu", first, last, first)  # the same part on two lines counts once
        self.assertEqual(self.odds(req), expected)
        shown = {x["ref"]: x for x in req["visits"][0]["learned"]}
        for ref in (first, last):
            self.assertGreater(dict(self.odds(req))[ref], dict(before)[ref])
            self.assertGreater(shown[ref]["after"], shown[ref]["before"])  # shown even outside the top three
        core.confirm(req, False)
        self.assertEqual(self.odds(req), before)
        self.assertEqual((model.seen, model.needed), counts)

    def test_return_visit_adds_the_part_nobody_had_ordered(self):
        req = self.request()
        (ordered, _), (extra, _) = self.odds(req)[:2]
        expected = self.once(req, ordered, extra)
        self.repair(req, "piece_a_commander", ordered)
        self.repair(req, "resolu", ordered, extra)
        self.assertEqual(self.odds(req), expected)

    def test_two_parts_in_one_breakdown_count_as_one_that_needed_parts(self):
        one, two = self.request(), self.request()
        (a, _), (b, _) = self.odds(one)[:2]
        m, model = core.B.machines[one["machine"]], core.parts_model
        key = one["code"], m["type"], m["marque"]
        self.assertAlmostEqual(model.no_part(*key), 1 - sum(p for _, p in self.odds(one)))  # the history has one part at most
        with_one, with_two = deepcopy(model), deepcopy(model)
        with_one.learn(*key, a)
        with_two.learn(*key, a, b)
        self.assertEqual(with_one.no_part(*key), with_two.no_part(*key))
        self.assertEqual(with_one.trust(*key)[1], with_two.trust(*key)[1])

    def test_every_part_survives_a_restart(self):
        import tempfile
        from app.live_state import State
        fresh, req = deepcopy(core.parts_model), self.request()
        (a, _), (b, _) = self.odds(req)[:2]
        self.repair(req, "resolu", a, b)
        learned = self.odds(req)
        with tempfile.TemporaryDirectory() as folder, patch.multiple(core.live, spent=None, absent=None, deliveries=None, auto=None, cap=None):
            core.live.spent, core.live.absent, core.live.deliveries = core.Counter(), set(), core.Counter()
            state = State(core, Path(folder) / "live.json")
            state.save()
            core.parts_model = fresh
            state.restore()
            self.assertEqual(self.odds(core.requests[req["id"]]), learned)
