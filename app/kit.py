"""Van kit: the same money in each van, spent on the parts that stop breakdowns. Code only, no AI model.

The 2019 kit is the same 36 references in all 62 vans, two or three units of each: about €2,966 a van at purchase
price. We keep that money and choose, per site, the parts with the most use per euro, one unit of each, counting
a breakdown that stalled for the part STALL_WEIGHT times, because it forces a return visit.

Tested as analysis/evidence.py does: chosen on visits before CUT, scored on the visits after, which it has not seen.
The score replays those visits van by van: each van is refilled to its kit every RESTOCK_DAYS and each use takes
one unit, so a part used twice in a week is missing the second time. Both kits are scored the same way.

What we tried and dropped (analysis/kit_check.py):
- one kit per specialty (refrigeration / kitchen): no better (58.8% against 59.8%), refrigeration technicians did
  more kitchen machines than cold ones in the data, so the specialty does not tell which parts a van needs;
- two units of each part with the same money: worse, a van rarely needs the same part twice before a refill;
- a different stall weight (1 or 5): the same kit within a point.

Assumptions, shown on screen: a stalled breakdown whose part is in the van is fixed on the first visit; vans are
refilled every RESTOCK_DAYS; no part of a BULKY family (our choice: a compressor does not belong in a van); no more
units than the 2019 kit, so it fits where today's kit goes.
Hours per return visit come from docs/understanding-brevane.md (8,900 h for 5,744 return visits, Paris travel
only, so a floor). The euro value of an hour is the labour list price, editable on screen.
"""
from collections import Counter
from datetime import timedelta
from functools import lru_cache

from analysis import brevane as B

CUT = B.date(2026, 6, 1)
STALL_WEIGHT = 3          # our choice: a stall costs a return visit, an ordinary use does not
RESTOCK_DAYS = 7          # our assumption: each van is refilled to its kit once a week
BULKY = ("COMP-",)        # our choice: families too big to carry; change it here
HOURS_PER_RETURN = round(8900 / 5744, 2)   # docs/understanding-brevane.md, a floor
LABOUR = {"PARIS": 92, "LYON": 86}         # €/hour, grille_tarifaire_2026.md
SITE_NAME = {"PARIS": "Paris", "LYON": "Lyon"}
_MONDAY = B.date(2025, 1, 6)
CAPEX_LIMIT = 10_000      # "no capex > €10k without court approval" (docs/challenge/01-context-and-mission.md, line 49)


def _technicians():
    """Lyon writes initials: keep only the ones that name a single person."""
    staff = B.table("rh/salaries.csv")
    by = Counter(s["initiales"] for s in staff)
    return {s["initiales"]: s["matricule"] for s in staff if by[s["initiales"]] == 1}


def _cases():
    """Finished breakdowns on a known machine whose report names a catalogue part, with the technician who went."""
    initials = _technicians()
    paris = [r for r in B.read("interventions/interventions_idf.csv") if r["type"] == "depannage" and r["statut"] == "terminee"]
    lyon = [r for r in B.read("interventions/interventions_lyon.csv") if r["Type"] == "DEP" and r["Etat"] == "TERMINEE"]
    raw = [("PARIS", B.day(r["debut_intervention"]), r["equipement_id"], r["resultat"], r["compte_rendu"], r["technicien"], r["intervention_id"])
           for r in paris]
    raw += [("LYON", B.day(r["Date interv"]) or B.day(r["Date demande"]), r["Matériel"], r["Résultat"].replace(" ", "_"), r["Observations"],
             initials.get(r["Tech"].strip(), ""), r["N° bon"]) for r in lyon]
    out = []
    for site, on, machine, outcome, report, tech, visit in raw:
        if on and machine in B.machines:
            part = next((p for p in B.PART_REF.findall(report.upper()) if p in B.catalogue), None)
            if part:
                out.append(dict(site=site, day=on, part=part, stalled=outcome == "piece_a_commander", tech=tech, visit=visit))
    return out


def price(ref):
    return B.number(B.catalogue[ref]["prix_achat_ht"])


def bulky(ref):
    return ref.startswith(BULKY)


def current_kit():
    """The 2019 kit as loaded: reference -> target units, the same in every van (stock/stock_vehicules.csv)."""
    kits = {}
    for r in B.table("stock/stock_vehicules.csv"):
        if int(r["quantite_cible_kit"]) > 0:
            kits.setdefault(r["technicien"], Counter())[r["ref"]] = int(r["quantite_cible_kit"])
    common = Counter(tuple(sorted(k.items())) for k in kits.values()).most_common(1)[0][0]
    return Counter(dict(common)), len(kits)


def vans_by_site():
    site = {s["matricule"]: "PARIS" if s["site"] == "Gennevilliers" else "LYON" for s in B.table("rh/salaries.csv")}
    return Counter(site.get(t, "") for t in {r["technicien"] for r in B.table("stock/stock_vehicules.csv")})


def cost(kit):
    return round(sum(price(r) * n for r, n in kit.items()), 2)


def choose(history, budget, weight=STALL_WEIGHT, max_units=None):
    """One unit of each part, most use per euro first, while the budget and the room (`max_units`) last. Bulky parts are left out."""
    value = Counter()
    for c in history:
        if not bulky(c["part"]):
            value[c["part"]] += weight if c["stalled"] else 1
    chosen, spent = [], 0.0
    for ref in sorted(value, key=lambda r: (-value[r] / max(price(r), 1), r)):
        if max_units is not None and len(chosen) >= max_units:
            break
        if spent + price(ref) <= budget:
            chosen.append(ref)
            spent += price(ref)
    return chosen, value


def _cover(cases, kit, every=RESTOCK_DAYS):
    """Replay the visits in order, van by van: refilled to `kit` every `every` days, one unit per use.
    A visit whose technician is not known gets a full van."""
    stock, hit = {}, []
    for c in sorted(cases, key=lambda c: (c["day"], c["visit"])):
        period = (c["day"] - _MONDAY).days // every
        van = stock.setdefault((c["tech"] or c["visit"], period), Counter(kit))
        ok = van[c["part"]] > 0
        if ok:
            van[c["part"]] -= 1
        hit.append((c, ok))
    stalled = [ok for c, ok in hit if c["stalled"]]
    return dict(all=round(sum(ok for _, ok in hit) / max(len(hit), 1), 3), stalled=round(sum(stalled) / max(len(stalled), 1), 3),
                stalled_n=len(stalled), stalled_hit=sum(stalled))


def switch(sites, limit=CAPEX_LIMIT):
    """What changing every kit costs, gross and net of the parts that go back to the warehouse, and a pilot: as many vans as fit
    under `limit`, at the site that avoids most return visits per euro. The limit is on the whole investment, so the rest needs approval."""
    best = max(sites, key=lambda s: s["avoided_year"] / max(s["switch_buy"], 1))
    van = best["switch_buy"] / best["vans"]
    vans = min(int(limit // van), best["vans"])
    buy, back = sum(s["switch_buy"] for s in sites), sum(s["switch_back"] for s in sites)
    return dict(buy=buy, back=back, net=buy - back, limit=limit, vans=sum(s["vans"] for s in sites),
                pilot=dict(name=best["name"], vans=vans, cost=round(vans * van)))


@lru_cache(maxsize=1)
def proposal():
    rows = {r["ref"]: i + 2 for i, r in enumerate(B.table("stock/catalogue_pieces.csv"))}  # line 1 is the header
    now_kit, vans = current_kit()
    current = sorted(now_kit)
    budget = cost(now_kit)
    cases = _cases()
    past = [c for c in cases if c["day"] < CUT]
    recent = [c for c in cases if c["day"] >= CUT]
    days = (max(c["day"] for c in recent) - CUT).days + 1
    sites, vans_at = [], vans_by_site()
    for site in ("PARIS", "LYON"):
        mine_past = [c for c in past if c["site"] == site]
        mine = [c for c in recent if c["site"] == site]
        chosen, value = choose(mine_past, budget, max_units=sum(now_kit.values()))
        kit = Counter(dict.fromkeys(chosen, 1))
        now, new = _cover(mine, now_kit), _cover(mine, kit)
        fortnight = _cover(mine, kit, 14)["stalled"], _cover(mine, now_kit, 14)["stalled"]
        avoided = round((new["stalled_hit"] - now["stalled_hit"]) * 365 / days)
        part = lambda ref: dict(ref=ref, name=B.catalogue[ref]["libelle"], price=round(price(ref), 2), uses=value[ref],
                                source=f"stock/catalogue_pieces.csv, row {rows[ref]}")
        sites.append(dict(site=site, name=SITE_NAME[site], now=now, new=new, cost=cost(kit), refs=len(kit), units=sum(kit.values()),
                          fortnight=dict(new=fortnight[0], now=fortnight[1]),
                          added=[part(r) for r in chosen if r not in now_kit], removed=[part(r) for r in current if r not in kit],
                          avoided_year=avoided, hours_year=round(avoided * HOURS_PER_RETURN), labour=LABOUR[site], vans=vans_at[site],
                          # one-off: the added parts for every van of the site; what is taken out goes back to the warehouse
                          switch_buy=round(vans_at[site] * sum(price(r) for r in chosen if r not in now_kit)),
                          switch_back=round(vans_at[site] * sum(price(r) * n for r, n in now_kit.items() if r not in kit))))
    return dict(budget=budget, current_refs=len(current), current_units=sum(now_kit.values()), vans=vans, sites=sites, switch=switch(sites),
                hours_per_return=HOURS_PER_RETURN, restock_days=RESTOCK_DAYS, bulky=list(BULKY),
                window=f"{CUT.isoformat()} to {max(c['day'] for c in recent).isoformat()}", stall_weight=STALL_WEIGHT,
                source="interventions/interventions_idf.csv, interventions/interventions_lyon.csv, stock/stock_vehicules.csv, rh/salaries.csv")
