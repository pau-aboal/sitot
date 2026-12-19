"""Read-only comparison for Office. Never use live requests or alter the saved agenda."""
import gzip
import json
from functools import lru_cache
from threading import Lock

_build_lock = Lock()


def snapshot(compressed=False):
    with _build_lock:
        return _compressed() if compressed else _build()


@lru_cache(maxsize=1)
def _compressed():
    return gzip.compress(_build(), compresslevel=5)


@lru_cache(maxsize=1)
def _build():
    from analysis.replay import alternatives, first_tech, replan, rows
    from app.dispatch import Dispatcher, COLD
    from app.route_map import route

    office = Dispatcher()
    draft, _, missing = replan()
    if missing:
        raise ValueError("Incomplete schedule")
    jobs = {}
    for number, row in enumerate(rows, start=2):
        origin = first_tech.get(row["intervention_origine"])
        jobs[row["planif_id"]] = dict(label=row["client_nom"], row=number, day=row["date_prevue"],
                                      slot=row["creneau_prevu"], machine=row["equipement_id"],
                                      original=row["technicien"], origin=origin, part=row["piece_attendue"],
                                      site=office.techs[row["technicien"]]["site"])
    plans = {}
    for name, engine in dict(office=office, **alternatives(draft)).items():
        routes = []
        for tech, day in sorted(engine.booked):
            trip = route(engine, tech, day)
            stops = []
            for s in trip["stops"]:
                visit = s["kind"] == "visit"
                item = dict(kind=s["kind"], id=s["ref"], point=s["point"], km=s["km"])
                if visit:
                    kind = engine.machines.get(jobs[s["ref"]]["machine"], {}).get("type")
                    item.update(specialty=bool(kind and (kind in COLD) == engine.techs[tech]["cold"]),
                                supply=s["supply"])
                stops.append(item)
            routes.append(dict(tech=tech, site=trip["site"], day=trip["day"], stops=stops, km=trip["km"]))
        plans[name] = routes
    return json.dumps(dict(jobs=jobs, plans=plans, budgets=budgets(plans, jobs, office),
                           names={k: v["name"] for k, v in office.techs.items()}),
                      ensure_ascii=False, allow_nan=False, separators=(",", ":")).encode()


def budgets(plans, jobs, engine):
    """Choose whole agency-days under a per-site distance cap. Distances use integer tenths of a km."""
    from collections import Counter, defaultdict
    from itertools import product

    by_site = defaultdict(lambda: defaultdict(dict))
    for mode in ("eco", "proposal", "continuity"):
        for route in plans[mode]:
            group = by_site[route["site"]][route["day"]]
            stats = group.setdefault(mode, Counter())
            stats["distance"] += round(route["km"] * 10)
            for stop in route["stops"]:
                if stop["kind"] != "visit":
                    continue
                stats["same"] += jobs[stop["id"]]["origin"] == route["tech"]
                stats["match"] += stop["specialty"]
                supply = stop["supply"]
                if supply and supply["owner"]:
                    stats[supply["owner"], supply["ref"]] += 1

    def feasible(stats):
        for key, quantity in stats.items():
            if isinstance(key, tuple):
                owner, ref = key
                source = engine.stock[owner] if owner in engine.stock else engine.van[owner]
                if quantity > source.get(ref, 0):
                    return False
        return True

    candidates, baseline = {}, {}
    for site, days in by_site.items():
        baseline[site] = sum(v["eco"]["distance"] for v in days.values())
        candidates[site] = []
        for modes in product(*(v.keys() for v in days.values())):
            selected = dict(zip(days, modes))
            totals = Counter()
            for day, mode in selected.items():
                totals.update(days[day][mode])
            if feasible(totals):
                candidates[site].append((totals, selected))

    results = {}
    for cap in (0, 2, 5, 8):
        choices = []
        for site, options in candidates.items():
            allowed = baseline[site] * (100 + cap) // 100
            choices.append([entry for entry in options if entry[0]["distance"] <= allowed])
        best = None
        for combo in product(*choices):
            score = (sum(c["same"] for c, _ in combo), -sum(c["distance"] for c, _ in combo),
                     sum(c["match"] for c, _ in combo))
            if best is not None and score <= best:
                continue
            if feasible(sum((c for c, _ in combo), Counter())):
                best = score
                results[cap] = {site: entry[1] for site, entry in zip(candidates, combo)}
        if best is None:
            raise ValueError("No compatible weekly inventory allocation")
    return results
