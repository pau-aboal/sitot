"""Van kit (app/kit.py): the proposal, and the variants we tried and dropped. Same unseen visits for all.

    python analysis/kit_check.py
"""
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import brevane as B  # noqa: E402
from app import kit  # noqa: E402

COLD = {"Armoire réfrigérée", "Vitrine réfrigérée", "Chambre froide positive", "Chambre froide négative"}

p = kit.proposal()
now_kit, vans = kit.current_kit()
cases = kit._cases()
past = [c for c in cases if c["day"] < kit.CUT]
recent = [c for c in cases if c["day"] >= kit.CUT]
print(f"2019 kit: {p['current_refs']} refs, {p['current_units']} units, €{p['budget']:,.0f} a van, {vans} vans. "
      f"Chosen before {kit.CUT}, scored on {len(recent):,} unseen breakdowns ({p['window']}), refilled every {kit.RESTOCK_DAYS} days.")


def row(label, kit_of, every=kit.RESTOCK_DAYS):
    st = n = 0
    for site in ("PARIS", "LYON"):
        r = kit._cover([c for c in recent if c["site"] == site], kit_of(site), every)
        st, n = st + r["stalled_hit"], n + r["stalled_n"]
    print(f"  {label:58} stalled breakdowns with the part in the van: {st:>5}/{n} = {st / n:.1%}")


room = sum(now_kit.values())
one = lambda budget, weight=kit.STALL_WEIGHT, units=room: {s: Counter(dict.fromkeys(kit.choose([c for c in past if c["site"] == s], budget, weight, units)[0], 1))
                                               for s in ("PARIS", "LYON")}
row("2019 kit", lambda s: now_kit)
first = one(kit.cost(Counter(dict.fromkeys(now_kit, 1))), units=None)
row("one unit each, budget of one unit of the 2019 kit (first version)", lambda s: first[s])
best = one(p["budget"])
row("PROPOSAL: one unit each, the 2019 kit's money", lambda s: best[s])
row("  same, refilled every 14 days", lambda s: best[s], 14)
row("  2019 kit refilled every 14 days", lambda s: now_kit, 14)
free = one(p["budget"], units=None)
row("  without the room limit (more units than today in Paris)", lambda s: free[s])
for w in (1, 5):
    alt = one(p["budget"], w)
    row(f"  stall weight {w} instead of {kit.STALL_WEIGHT}", lambda s: alt[s])


def two_each(site):
    chosen, _ = kit.choose([c for c in past if c["site"] == site], p["budget"] / 2, max_units=room // 2)
    return Counter(dict.fromkeys(chosen, 2))


row("dropped: two units each, same money", two_each)

# one kit per specialty: the van of the technician who went gets the kit of his specialty
staff = {s["matricule"]: "frigoriste" in s["poste"] for s in B.table("rh/salaries.csv")}
kind = {}
for r in B.table("interventions/interventions_idf.csv"):
    kind[r["intervention_id"]] = B.machines.get(r["equipement_id"], {}).get("type")
for r in B.table("interventions/interventions_lyon.csv"):
    kind[r["N° bon"]] = B.machines.get(r["Matériel"], {}).get("type")
known = [c for c in recent if c["tech"] in staff]
match = Counter((staff[c["tech"]], kind[c["visit"]] in COLD) for c in known)
print(f"  refrigeration technicians on cold machines {match[True, True]:,}, on kitchen machines {match[True, False]:,}; "
      f"kitchen technicians on kitchen {match[False, False]:,}, on cold {match[False, True]:,}")
spec = {(s, f): Counter(dict.fromkeys(kit.choose([c for c in past if c["site"] == s and staff.get(c["tech"]) == f], p["budget"], max_units=room)[0], 1))
        for s in ("PARIS", "LYON") for f in (True, False)}
st = n = 0
for (site, f), k in spec.items():
    r = kit._cover([c for c in known if c["site"] == site and staff[c["tech"]] == f], k)
    st, n = st + r["stalled_hit"], n + r["stalled_n"]
base = sum(kit._cover([c for c in known if c["site"] == s], best[s])["stalled_hit"] for s in ("PARIS", "LYON"))
print(f"  dropped: one kit per specialty: {st}/{n} = {st / n:.1%}, against {base / n:.1%} for one kit per site on the same visits")
for s in p["sites"]:
    print(f"{s['name']}: {s['refs']} refs, {s['units']} units, €{s['cost']:,.0f}; {s['now']['stalled']:.1%} -> {s['new']['stalled']:.1%} "
          f"(every 14 days {s['fortnight']['now']:.1%} -> {s['fortnight']['new']:.1%}); about {s['avoided_year']:,} return visits, "
          f"{s['hours_year']:,} h a year; bulky parts left out: {', '.join(p['bulky'])}")
