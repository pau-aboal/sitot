"""The customer's own words to a fault code. No network or AI calls."""
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "app"))
import server
from server import core, report


class DescribeItTests(unittest.TestCase):
    def setUp(self):
        self.machine = next(k for k, m in core.B.machines.items() if m["type"] == "Vitrine réfrigérée")
        for state in (patch.multiple(report, _read={}, _recent=dict(report=[], symptom=[])), patch.dict("os.environ", ANTHROPIC_API_KEY="test"),
                      patch.multiple(core, requests={}, log=[], _counter=[0])):
            state.start()
            self.addCleanup(state.stop)

    def answer(self, fault):
        return dict(stop_reason="end_turn", usage={}, content=[dict(type="text", text='{"fault": "%s"}' % fault)])

    def test_known_words_need_no_ai(self):
        with patch.object(report, "_ask") as ask:
            self.assertEqual(server.understand(self.machine, "la vitrine ne refroidit plus"), dict(code="FROID-01", by="code"))
        ask.assert_not_called()

    def test_other_words_are_read_once_by_the_ai(self):
        with patch.object(report, "_ask", return_value=self.answer("FROID-05")) as ask:
            for _ in range(2):
                self.assertEqual(server.understand(self.machine, "there is a leak"), dict(code="FROID-05", by="ai"))
        ask.assert_called_once()
        self.assertEqual(set(ask.call_args[0][3]["properties"]["fault"]["enum"]), {*core.faults(self.machine), "none"})

    def test_no_fault_or_no_ai_passes_the_words_on(self):
        with patch.object(report, "_ask", return_value=self.answer("none")):
            self.assertIsNone(server.understand(self.machine, "rappelez moi svp c'est urgent")["code"])
        with patch.object(report, "_ask", side_effect=report._Unavailable("no_connection", "")):
            self.assertEqual(server.understand(self.machine, "the door does not close"), dict(code=None, by="code"))

    def test_customers_typing_cannot_use_up_the_report_calls(self):
        with patch.object(report, "CALLS_PER_HOUR", 1):
            self.assertIsNone(report._allow("symptom"))
            self.assertEqual(report._allow("symptom"), "hourly_limit")
            self.assertIsNone(report._allow())

    def test_the_log_says_when_the_ai_read_the_words(self):
        body = dict(customer=core.B.machines[self.machine]["client_ref"], machine=self.machine, text="there is a leak", code="FROID-05")
        server.post("/api/requests", dict(body, read_by="ai"))
        self.assertEqual([(x["who"], x["action"]) for x in core.log], [("customer", "created"), ("ai", "read_symptom")])
        server.post("/api/requests", body)
        self.assertEqual(len(core.log), 3)


if __name__ == "__main__":
    unittest.main()
