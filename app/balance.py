"""Second pass over a proposed schedule. Compare exchanges of any subset of a pair's slots.

Each penalty is expressed in estimated km. These are policy choices for the office, not measured
financial savings. A day has four slots, so a pair has at most 15 possible exchanges.
"""
from collections import defaultdict
from functools import lru_cache
from itertools import combinations

from .dispatch import COLD, DEPOT, SLOTS, km

DEFAULT = dict(continuity=18, specialty=4, van=25, change=1, full_day=2)


def balance(engine, original, weights=None):
    """Refine a draft in place, keeping confirmed work, peer handoffs and ambiguous slots fixed."""
    if engine.locate:
        raise ValueError("Batch planning needs a frozen inventory snapshot")
    policy = {**DEFAULT, **(weights or {})}
    groups = defaultdict(list)
    for tech, day in engine.booked:
        groups[engine.techs[tech]["site"], day].append(tech)
    for (site, day), assigned in sorted(groups.items()):
        staff = sorted(t for t, info in engine.techs.items() if info["site"] == site
                       and engine.roster.get((t, day.isoformat())) == "travail")
        if not set(assigned).issubset(staff):
            continue
        _day(engine, original, policy, site, day, staff)
    _allocate(engine)
    return engine


def _day(d, original, w, site, day, staff):
    home = DEPOT[site]
    jobs, routes, locked = {}, {}, set()
    for tech in staff:
        stops = d.stops(tech, day)
        if len({s for s, _ in stops}) != len(stops):
            return
        positions = {}
        for slot, req in stops:
            if req["client"] not in d.geo:
                return
            if (req.get("pickup") or {}).get("peer"):
                return  # do not change either side of a rendezvous
            key = req["id"]
            jobs[key] = req
            positions[slot] = key
            if req.get("status") not in ("planifiee", "en_attente_piece") or req.get("locked"):
                locked.add(key)
        routes[tech] = tuple(positions.get(s) for s in SLOTS)

    underway = {t for t in staff if any(jobs[k].get("status") == "en_cours" for k in routes[t] if k)}

    @lru_cache(None)
    def distance(a, b):
        return km(d.geo[a], d.geo[b])

    @lru_cache(None)
    def assignment(tech, key):
        r = jobs[key]
        kind = d.machines.get(r.get("machine"), {}).get("type")
        penalty = w["change"] * (tech != original.get(key, tech))
        if r.get("origin_tech") == tech:
            penalty -= w["continuity"]
        if kind and d.techs[tech]["cold"] == (kind in COLD):
            penalty -= w["specialty"]
        pickup = None
        if r.get("parts"):
            ref = r["parts"][0][0]
            if d.van.get(tech, {}).get(ref, 0) > 0:
                penalty -= w["van"]
            elif tech in underway and r.get("status") == "en_attente_piece" and d.stock[site].get(ref, 0) > 0:
                pickup = ref
        return penalty, pickup

    @lru_cache(None)
    def cost(tech, route):
        here = home
        total = w["full_day"] if all(route) else 0
        claimed = defaultdict(int)
        for key in route:
            if not key:
                continue
            penalty, pickup = assignment(tech, key)
            req = jobs[key]
            if req.get("status") == "en_attente_piece" and req.get("parts"):
                ref = req["parts"][0][0]
                claimed[ref] += 1
                if 0 < d.van.get(tech, {}).get(ref, 0) < claimed[ref]:
                    penalty += w["van"]
                    if tech in underway and d.stock[site].get(ref, 0):
                        pickup = ref
            if pickup:
                total += distance(here, home)
                here = home
            client = jobs[key]["client"]
            total += penalty + distance(here, client)
            here = client
        return total + distance(here, home)

    def improve(order, routes):
        for _ in range(10):
            improved = False
            for a, b in combinations(order, 2):
                left, right = routes[a], routes[b]
                candidates = [i for i, (x, y) in enumerate(zip(left, right))
                              if x != y and x not in locked and y not in locked]
                if not candidates:
                    continue
                best = cost(a, left) + cost(b, right)
                for mask in range(1, 1 << len(candidates)):
                    x, y = list(left), list(right)
                    for bit, i in enumerate(candidates):
                        if mask & (1 << bit):
                            x[i], y[i] = y[i], x[i]
                    value = cost(a, tuple(x)) + cost(b, tuple(y))
                    if value < best - 1e-6:
                        best = value
                        routes[a], routes[b] = tuple(x), tuple(y)
                        improved = True
            if not improved:
                break

        return routes

    def objective(candidate):
        return sum(cost(t, r) for t, r in candidate.items())

    routes = min((improve(order, routes.copy()) for order in
                  (staff, staff[::-1], sorted(staff, key=lambda t: routes[t].count(None)))), key=objective)
    for tech, route in routes.items():
        d.booked.pop((tech, day), None)
        for slot, key in zip(SLOTS, route):
            if key:
                d.book(tech, day, slot, dict(jobs[key], pickup=None))


def _allocate(d):
    """Plan a separate one-unit hold per waiting visit. Never write into source inventories."""
    stock = {**{t: dict(v) for t, v in d.van.items()}, **{s: dict(v) for s, v in d.stock.items()}}
    pending, underway = [], set()
    for tech, day in d.booked:
        for slot, req in d.stops(tech, day):
            if req.get("status") == "en_cours":
                underway.add((tech, day))
            if (req.get("status") == "en_attente_piece" and req.get("parts")
                    and not req.get("locked") and not (req.get("pickup") or {}).get("peer")):
                pending.append((day, req["priority"], slot, req["id"], tech, req))
    pending.sort(key=lambda item: item[:4])
    for day, _, slot, _, tech, req in pending:
        req["pickup"] = None
        req["supply"] = None
        ref = req["parts"][0][0]
        if stock.get(tech, {}).get(ref, 0) > 0:
            stock[tech][ref] -= 1
            req["supply"] = dict(ref=ref, owner=tech, method="van")
    for day, _, slot, _, tech, req in pending:
        if req["supply"]:
            continue
        site, ref = req["site"], req["parts"][0][0]
        if stock[site].get(ref, 0) > 0:
            owner = site
        elif (tech, day) not in underway:
            owner = next((t for t in sorted(d.techs) if d.techs[t]["site"] == site
                          and stock.get(t, {}).get(ref, 0) > 0 and (t, day) not in underway
                          and d.roster.get((t, day.isoformat())) == "travail"), None)
        else:
            owner = None
        if not owner:
            req["supply"] = dict(ref=ref, owner=None, method="missing")
            continue
        stock[owner][ref] -= 1
        method = "handoff" if owner != site else "load"
        if (tech, day) in underway:
            method = "pickup"
            home = DEPOT[site]
            before, _ = d._where(tech, day, slot)
            a, b, c = (d.geo.get(x) for x in (before, home, req["client"]))
            extra = max(0, km(a, b) + km(b, c) - km(a, c)) if a and b and c else None
            req["pickup"] = dict(at=home, ref=ref, peer=None, probability=1,
                                 source="stock_magasins.csv", extra_km=extra)
        req["supply"] = dict(ref=ref, owner=owner, method=method)

    # Remote depots are leads for purchasing, never same-day pickups. Give local jobs first refusal.
    for _, _, _, _, _, req in pending:
        supply = req["supply"]
        if supply["method"] != "missing":
            continue
        other = "PARIS" if req["site"] == "LYON" else "LYON"
        ref = supply["ref"]
        if stock[other].get(ref, 0) > 0:
            stock[other][ref] -= 1
            supply.update(method="transfer", owner=other)
