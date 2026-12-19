"""Office suggestions for free slots. Based on the same reference period as analysis/figures.py."""
from collections import Counter, defaultdict
from functools import lru_cache

from analysis import brevane as B
from .dispatch import SITES, SLOTS, km, slot_window

GWP = {"R404A": 3922, "R134a": 1430, "R452A": 2140, "R449A": 1397}


@lru_cache(maxsize=1)
def pending():
    """Client-level preventive balance and equipment-level checks. No sales are assumed."""
    owed = defaultdict(list)
    for row in B.contracts:
        if B.day(row["date_debut"]) <= B.SINCE and B.active_plan(row["contrat_id"], B.TODAY):
            owed[row["client_ref"]].extend([row["contrat_id"]] * (1 if row["formule"] == "Essentiel" else 2))
    done = Counter()
    visited = defaultdict(list)
    for v in B.load_visits():
        if v["status"] != "terminee" or not B.SINCE <= v["day"] <= B.TODAY:
            continue
        if v["type"] == "preventive":
            done[v["client"]] += 1
        if v["type"] in ("depannage", "revisite"):
            visited[v["client"]].append(v["day"])

    result = defaultdict(list)
    for m in B.machines.values():
        client, site = m["client_ref"], SITES[m["agence"]]
        contract = m["contrat_id"]
        if contract and contract in owed.get(client, []) and len(owed[client]) > done[client]:
            if len(set(owed[client])) == 1:
                result[site].append(dict(client=client, type="preventive", source="contrats_maintenance.csv",
                                         ref=contract, remaining=len(owed[client]) - done[client], price=0))
                del owed[client]
            continue
        if client not in visited or B.active_plan(contract, B.TODAY):
            continue
        tonnes = (B.number(m["charge_kg"]) or 0) * GWP.get(m["fluide"], 0) / 1000
        last = B.day(m["dernier_controle_etancheite"])
        limit = 183 if tonnes >= 50 else 365
        if tonnes >= 5 and any((not last or (visit - last).days > limit) and not B.active_plan(contract, visit)
                               for visit in visited[client]):
            result[site].append(dict(client=client, type="controle_etancheite", source="parc_equipements.csv",
                                     ref=m["equipement_id"], last=last, price=B.RATES[site][2]))
    return result


def fill_gaps(engine, tech, on, now, radius=5, top=3, visit_type=None):
    """Alternative offers, at most one per free slot and customer. Never add bookings."""
    if engine.roster.get((tech, on.isoformat())) != "travail":
        return []
    worker = engine.techs[tech]
    existing = {(r["client"], r.get("type")) for r in engine.stops_all()}
    choices = []
    for slot in SLOTS:
        if engine.busy(tech, on, slot) or slot_window(on, slot)[0] < now:
            continue
        before, after = engine._where(tech, on, slot)
        neighbours = [engine.geo[x] for x in (before, after) if x in engine.geo and not x.startswith("SITE-")]
        if not neighbours:
            continue
        for item in pending()[worker["site"]]:
            client, kind = item["client"], item["type"]
            if visit_type and kind != visit_type:
                continue
            if client not in engine.geo or (client, kind) in existing:
                continue
            near = min(km(point, engine.geo[client]) for point in neighbours)
            if near > radius:
                continue
            if kind == "controle_etancheite":
                if not worker["cold"] or B.active_plan(B.machines[item["ref"]]["contrat_id"], on):
                    continue
            elif not B.active_plan(item["ref"], on):
                continue
            extra, _ = engine.detour(tech, on, slot, client)
            if extra is not None and extra <= 2 * radius:
                choices.append(dict(item, tech=tech, day=on, slot=slot, near=near, km=extra))
    selected, slots, clients = [], set(), set()
    for item in sorted(choices, key=lambda x: (x["price"] > 0, x["km"], x["near"])):
        if item["slot"] not in slots and item["client"] not in clients:
            selected.append(item)
            slots.add(item["slot"])
            clients.add(item["client"])
            if len(selected) >= top:
                break
    return selected
