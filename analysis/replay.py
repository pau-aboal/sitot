"""Inputs shared by the December schedule benchmark and offline office map."""
from collections import Counter
from datetime import date, datetime

from analysis.brevane import coverage, read, table
from app.dispatch import Dispatcher

rows = table("interventions/interventions_planifiees.csv")
site = {"Gennevilliers": "PARIS", "Vénissieux": "LYON"}

# Who did the first visit, for return visits. Lyon signs with initials: kept only when they name one technician.
first_tech = {r["intervention_id"]: r["technicien"] for r in read("interventions/interventions_idf.csv") if r["technicien"]}
lyon_initials = Counter(r["initiales"] for r in table("rh/salaries.csv") if r["site"] == "Vénissieux")
by_initials = {r["initiales"]: r["matricule"] for r in table("rh/salaries.csv") if r["site"] == "Vénissieux" and lyon_initials[r["initiales"]] == 1}
first_tech |= {r["N° bon"]: by_initials[r["Tech"]] for r in read("interventions/interventions_lyon.csv") if r["Tech"] in by_initials}


def request(r):
    on = date.fromisoformat(r["date_prevue"])
    return dict(id=r["planif_id"], site=site[r["agence"]], client=r["client_ref"], label=r["client_nom"], machine=r["equipement_id"],
                priority=r["priorite"], requested=datetime(on.year, on.month, on.day, 7, 0), plan=coverage(r["client_ref"], r["equipement_id"], on),
                part_ready=r["statut"] == "planifiee", status=r["statut"], type=r["type"],
                parts=[(r["piece_attendue"], 1.0)] if r["piece_attendue"] else [], slots=[r["creneau_prevu"]], day=on,
                origin_tech=first_tech.get(r["intervention_origine"]),
                source="interventions_planifiees.csv")


original = {r["planif_id"]: r["technicien"] for r in rows}


def replan(weights=None, locate=None):
    ours = Dispatcher(schedule=False, weights=weights, locate=locate)
    mine = {}
    for r in rows:
        if r["statut"] == "en_cours":
            ours.book(r["technicien"], date.fromisoformat(r["date_prevue"]), r["creneau_prevu"], request(r))
            mine[r["planif_id"]] = r["technicien"]
    unplaced = []
    for q in ours.queue([request(r) for r in rows if r["statut"] != "en_cours"]):
        best = ours.candidates(q, [q["day"]], top=1)
        if not best:
            unplaced.append(q["id"])
            mine[q["id"]] = original[q["id"]]  # nobody free in that slot: keep the office's choice
            ours.book(original[q["id"]], q["day"], q["slots"][0], q)
            continue
        ours.book(best[0]["tech"], q["day"], q["slots"][0], dict(q, pickup=best[0]["pickup"]))
        mine[q["id"]] = best[0]["tech"]
    return ours, mine, unplaced


POLICIES = {
    "proposal": {},
    "eco": dict(continuity=5, specialty=1, van=16),
    "continuity": dict(continuity=35),
}


def alternatives(draft):
    """The same greedy allocation is the starting point for every policy."""
    from copy import copy, deepcopy
    from app.balance import balance

    variants = {}
    for name, policy in POLICIES.items():
        # Share read-only addresses, equipment and stock, isolate all mutable bookings.
        engine = copy(draft)
        engine.booked = deepcopy(draft.booked)
        variants[name] = balance(engine, original, policy)
    return variants
