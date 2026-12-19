"""Reproduce out-of-order report responses without a network call."""
import sys
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server
from server import core


class ReportLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.req = deepcopy(next(r for r in core.requests.values() if r["status"] == "on_site"))
        self.rid = self.req["id"]
        state = patch.multiple(core, requests={self.rid: self.req}, log=[])
        state.start()
        self.addCleanup(state.stop)

    def test_completed_visit_does_not_call_model(self):
        self.req["status"] = "done"
        with patch.object(server.report, "read") as read:
            result = server.read_report(self.rid, "finished")
            read.assert_not_called()
        self.assertFalse(result["ok"])

    def test_response_does_not_follow_request_into_return_visit(self):
        def during_read(*args):
            self.req["visits"].append({"outcome": "non_resolu"})
            self.req["kind"] = "revisite"
            return dict(ok=True, parts=[], choose=[])

        with patch.object(server.report, "read", side_effect=during_read):
            result = server.read_report(self.rid, "first visit")
        self.assertFalse(result["ok"])
        self.assertNotIn("named", self.req)
        self.assertEqual(core.log, [])

    def test_newest_read_wins_even_when_it_finishes_first(self):
        def during_read(text, *args):
            if text == "older":
                self.assertTrue(server.read_report(self.rid, "newer")["ok"])
            return dict(ok=True, parts=[], choose=[dict(words=text, refs=[])])

        with patch.object(server.report, "read", side_effect=during_read):
            result = server.read_report(self.rid, "older")
        self.assertFalse(result["ok"])
        self.assertEqual(self.req["named"][0]["words"], "newer")
        self.assertEqual(len(core.log), 1)
