# Dispatch review

From the repository root, run `python -m app.dispatch_demo` and open `dist/dispatch.html`. This is a read-only export of independent examples for the office. Regenerate after changing the data. The page has no server dependency.

- `Dispatcher.proposals(request, days, now=...)` prefers on-time assignments. Pass several days so it can also look for a replacement date for a P3. A move requires confirmation. Validate the original booking, contract deadline and new customer availability again before committing it. Imported bookings have no original request timestamp.
- `Dispatcher.candidates` accepts the pairs returned by `PartsModel.suggest` as `parts`. Set `part_ready=True` for a part already delivered. After confirming one proposed handoff, pass `dict(request, pickup=option["pickup"])` to `book` to include the stop in `day_plan`. A pickup leg has a `pickup` key instead of a `request`. Inventory is a snapshot. Check quantities and rendezvous times separately.
- `approach_km` measures distance from the preceding stop or depot. `km` measures added route distance including any handoff. Neither implies a travel time.
- `app.opportunities.fill_gaps(engine, tech, on, now)` returns alternatives near an existing route, default radius 5 km. Preventive balances follow the annual client-level calculation in analysis/figures.py. Ambiguous multi-contract accounts are excluded. Leak checks use the same historical filter as the figures. Validate missing records and qualifications first. Do not sum alternative offers across technicians.

Run `python -m unittest analysis.test_dispatch` and `python analysis/dispatch_check.py`. The latter preserves the original 190 time windows. With 11 provisional pickups it estimates 2,756 km versus 3,871 km (29% less). Paris covers 143 visits and Lyon 47. Same-technician returns fall from 68 to 23 out of 88. The original office routes have no recorded pickup legs. The single-technician emergency stress test and gap offers are separate from this replay.

## Route map and server integration

Running `python -m app.dispatch_demo` also builds `dist/routes.html`. Keep both exports in the same folder. Select a site, date, schedule and technician. The day total compares all technicians at the site because individual assignments change. The first date with a proposed load or pickup is selected initially. Click stops or markers, drag the map or use the zoom controls. The map runs offline. Opening a point in Maps is optional and sends its coordinates to Google.

Municipal outlines are simplified from the French [API Découpage administratif](https://geo.api.gouv.fr/decoupage-administratif/communes), downloaded 19 December 2026. Run `python scripts/map_background.py` to refresh them. Coordinates for routing come exclusively from the existing clients.csv. A depot is a town-level point.

- Construct `Dispatcher(locate=rules.locate)` once both branches are integrated. Omitting the callback uses the stock files. A suggested pickup does not reserve anything.
- `app.route_map.route(dispatcher, tech_id, day)` returns a JSON-safe route, with departure, pickups, visits and return. Points are latitude then longitude. A missing position means the total distance is unknown.
- For a newly confirmed breakdown call `model.confirm(visit_id, symptom, kind, brand, refs)` with a stable unique ID and a list of actual part references, empty if none. The response includes applied, before and after. Repeated confirmations are ignored, conflicting data raises ValueError. Do not also call learn for that visit. The server must persist and replay confirmations once on restart and coordinate multiple workers. Historical training still uses learn.
- Regression checks: `python -m unittest analysis.test_dispatch analysis.test_routes`.


## Compare the same 190 appointments

Use the five cards above the map to compare the original, first-pass and three second-pass schedules. Each uses the 1-5 December export. Changing the schedule may change which technicians are available in the selector. The weekly measures cover both sites. The daily distance covers all routes of the selected site.

The second pass in app/balance.py searches combinations of slot exchanges between pairs of on-duty technicians at the same site, including inactive routes. It tries three technician orders. Each policy trades distance against keeping the first technician, specialty, van stock, the original assignment and workload. These are judgement calls tuned on one week. There is no out-of-sample savings claim. No travel times, certification checks or live reservations are available. Two original interventions have an empty technician ID, leaving 88 identifiable first technicians.

| Plan | Estimated km | Same technician / 88 | Specialty / 190 | Reassigned |
|---|---:|---:|---:|---:|
| Office | 3871.3 | 68 | 106 | 0 |
| First pass | 2756.4 | 23 | 113 | 146 |
| Balanced | 2561.6 | 44 | 150 | 113 |
| Short routes | 2459.3 | 32 | 141 | 119 |
| Continuity | 2648.5 | 59 | 149 | 98 |

Batch planning assumes one unit per waiting job and a frozen inventory across the week. The second pass checks van stock first, then local stores and handoffs before departure. A technician already underway must travel to a pickup. Remote warehouse leads are listed separately after local needs, without implying delivery or including intercity transport. The 17 remaining cases need a manual supply check. Source the parts before confirming any waiting visit. The first-pass score only checks presence in a vehicle and can count a single unit twice.

Run python -m unittest analysis.test_balance analysis.test_dispatch analysis.test_routes and python analysis/dispatch_check.py. To regenerate both views run python -m app.dispatch_demo.

## Office integration

Start the existing app with `python app/server.py`. Open `#learn` and select Compare at the bottom (it is kept off the Office screen). The weekly replay is read-only and separate from the live queue. Each agency can use up to 0%, 2%, 5% or 8% more estimated distance than its short-route plan. For each limit, the server searches combinations of full agency-days from the three strategies. It maximizes returns by the original technician, then minimizes kilometres, then prioritizes specialty. The two agencies share one inventory constraint.

For the jury, select both sites. Switch from 0% to 5% and keep the same customer in view. On PLAN-2026-0011 (row 176), Thomas Huet can return to Café Le Terminus Nord 85 with a proposed part handoff. Across both branches 32 returns become 51 for 88.7 extra estimated km. Compare with the original 68 as well. These figures describe a single week.

GET /api/scenarios builds the comparison once per process from the December export, outside the live API lock. It has no write endpoint. In the static app, scenarios.js provides the panel and its actions, with styles in scenarios.css. Changes to live assignments require a separate office decision. Run `python -m unittest analysis.test_scenarios analysis.test_balance analysis.test_dispatch analysis.test_routes`.
