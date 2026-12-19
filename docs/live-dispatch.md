# Live dispatch

Start with `python app/server.py`. For a private local demo use SITOT_HOST=127.0.0.1 and a dedicated PORT. SITOT_STATE overrides the default .sitot/live.json. State is local to one server process and its disk. The demo has no authentication and uses the case clock of 1 December at 09:30. Automatic dispatch and the live distance cap reset on restart. A host with ephemeral storage can lose the file on deployment.

## Three-screen walkthrough

1. Open Office and leave manual approval on. Send a request from Customer. Office shows the eligible time windows and technicians, shortest insertion, specialty, previous technician when available and estimated detour. Assign and verify both customer and technician screens.
2. On the original schedule choose Julien Dufour (E072) in Technician, open PLAN-2026-0151 and report +45 min. Office flags PLAN-2026-0028 and PLAN-2026-0030. Approving a replacement preserves the appointment. Clearing the delay removes any remaining alerts. Loaded or started work cannot be reassigned this way.
3. Enable automatic dispatch to try new uncomplicated requests. P1, unknown symptoms, an unavailable top predicted part, a missing specialty match, an unknown distance or a late arrival need review. The slot end is the arrival proxy. There is no live GPS.
4. An urgent request without a punctual option can trigger a P3 proposal. Confirm the affected customer's consent before accepting. A reported absence blocks that worker for the selected date. A customer can cancel a new unstarted request before loading. A delivered unit can be recorded for a waiting return visit.
5. The live cap compares each new insertion against the shortest eligible insertion for that site-day, including the distance of existing routes. It filters new offers only. Replacements keep the agreed slot. The historical comparison is independent and never writes to the live agenda.

## Integration

The server serializes mutations with core.lock. The assignment endpoint recalculates the offers under that lock. The office sends the expected stock owner and, for P3 changes, the exact approved replacement. One confirmed unit is reserved per known need from the local depot or assigned van. Predictions do not consume inventory. Other vans and remote sites require manual logistics. Source exports stay unchanged. Local stock events are planning records, not an ERP sync.

Run `python -m unittest analysis.test_live analysis.test_dispatch analysis.test_balance analysis.test_routes analysis.test_scenarios`.
