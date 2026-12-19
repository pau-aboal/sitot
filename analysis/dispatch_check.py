"""Replays the real schedule of 1-5 December with app/dispatch.py and compares it with what the office did.

    python3 analysis/dispatch_check.py

Each visit keeps its day and slot, the ones already agreed with the customer. Only the technician changes.
Visits in progress (`en_cours`) stay with their technician. Kilometres are estimated from geocoded addresses,
straight line times 1.3, starting and ending at the site: the data has no real routes.
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app.dispatch import COLD, Dispatcher
from analysis.replay import first_tech, rows, site, replan, alternatives, original as real


def total_km(d):
    return sum(d.day_plan(t, on)["km"] for (t, on), v in list(d.booked.items()) if v)


def summary(d, assigned):
    kinds = {r["planif_id"]: d.machines.get(r["equipement_id"], {}).get("type", "") for r in rows}
    spec = sum(1 for pid, t in assigned.items() if kinds[pid] and d.techs[t]["cold"] == (kinds[pid] in COLD))
    parts = sum(1 for r in rows if r["piece_attendue"] and d.van[assigned[r["planif_id"]]].get(r["piece_attendue"], 0) > 0)
    revisits = [r for r in rows if r["intervention_origine"] in first_tech]
    same = sum(1 for r in revisits if assigned[r["planif_id"]] == first_tech[r["intervention_origine"]])
    off = sum(1 for r in rows if d.roster.get((assigned[r["planif_id"]], r["date_prevue"])) != "travail")
    return dict(km=total_km(d), same=same, revisits=len(revisits), specialty=spec, part_in_van=parts, not_working=off, typed=sum(1 for k in kinds.values() if k))


# --- What the office planned
office = Dispatcher(schedule=True)
before = summary(office, real)

# --- What dispatch.py proposes, most urgent first
ours, mine, unplaced = replan()
after = summary(ours, mine)

waiting = sum(1 for r in rows if r["piece_attendue"])
print(f"Schedule 1-5 December: {len(rows)} visits, {len(unplaced)} with nobody else free in their slot\n")
print(f"{'':42}{'office':>10}{'dispatch.py':>14}")
print(f"{'Estimated km, all technicians':42}{before['km']:>10,.0f}{after['km']:>14,.0f}   ({(after['km'] - before['km']) / before['km']:+.0%})")
print(f"{'Specialty matches the machine':42}{before['specialty']:>10}{after['specialty']:>14}   of {before['typed']} with a known machine")
print(f"{'Waiting part already in the van':42}{before['part_in_van']:>10}{after['part_in_van']:>14}   of {waiting} visits with a part")
print(f"{'Return visit by the same technician':42}{before['same']:>10}{after['same']:>14}   of {before['revisits']} with a known first technician")
print(f"{'Technician not working that day':42}{before['not_working']:>10}{after['not_working']:>14}   leave, sickness or training in the roster")
def crowded(d):
    return sum(len(v) > 1 for day in d.booked.values() for v in day.values())


print(f"{'Two-hour slots with 2 or more visits':42}{crowded(office):>10}{crowded(ours):>14}")
for branch in site.values():
    ids = {r["planif_id"] for r in rows if site[r["agence"]] == branch}
    distances = []
    for engine in (office, ours):
        visits = [r for (tech, on) in engine.booked if engine.techs[tech]["site"] == branch
                  for _, r in engine.stops(tech, on)]
        assert Counter(r["id"] for r in visits) == Counter(ids)
        distances.append(sum(engine.day_plan(t, on)["km"] for t, on in engine.booked if engine.techs[t]["site"] == branch))
    print(f"{branch}: {len(ids)} visits, {distances[0]:.1f} -> {distances[1]:.1f} estimated km, "
          f"{sum(bool(r.get('pickup')) for r in visits)} provisional pickups, {len(ids.intersection(unplaced))} unplaced")
print(f"{'Visits counted':42}{len(office.stops_all()):>10}{len(ours.stops_all()):>14}")
changed = sum(1 for k in real if real[k] != mine[k])
print(f"\nTechnician changed on {changed} of {len(rows)} visits.")

print("\nHow much weight distance gets (points lost per km of detour):")
for w in (0, 1, 3, 10):
    d, m, _ = replan(dict(per_km=-w))
    x = summary(d, m)
    print(f"  {w:>2} points/km: {x['km']:>6,.0f} km ({(x['km'] - before['km']) / before['km']:+.0%}), waiting part in the van {x['part_in_van']}")

print("\nSecond pass: same appointments, different office priorities")
for name, engine in alternatives(ours).items():
    assignments = {r["id"]: t for t, day in engine.booked for _, r in engine.stops(t, day)}
    stats = summary(engine, assignments)
    supply = Counter(r["supply"]["method"] for r in engine.stops_all() if r.get("supply"))
    changes = sum(real[k] != t for k, t in assignments.items())
    print(f"{name:12} {stats['km']:,.1f} km | {stats['same']} same technician | {stats['specialty']} specialty "
          f"| {changes} changed | {crowded(engine)} overlaps | {stats['not_working']} off duty | {dict(supply)}")
