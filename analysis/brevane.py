"""Loads the Paris and Lyon exports into one format and works out what each visit should have been billed.

Standard library only. The price rules come from data/documents/conditions_contrats_2026.md
and data/documents/grille_tarifaire_2026.md. Values coming from the exports stay in French.
"""
import collections
import csv
import json
import math
import re
import sys
import threading
from datetime import date, datetime, timedelta
from pathlib import Path

DATA = Path(__file__).resolve().parent.parent / "data"
TODAY = date(2026, 11, 30)                 # last day of history
SINCE = date(2025, 12, 1)                  # last 12 months
BILLING_LIMIT = TODAY - timedelta(days=42)  # visits older than six weeks are never billed
PART_REF = re.compile(r"[A-Z]{4,5}-[A-Z]{3}-\d{3}")
RATES = {"PARIS": (79, 92, 145), "LYON": (69, 86, 135)}  # call-out, hourly labour, leak check
LYON_TYPES = {"DEP": "depannage", "RETOUR": "revisite", "CTRL FLUIDE": "controle_etancheite",
              "PREV": "preventive", "INSTAL": "installation", "VISITE": "visite_devis"}
LYON_STATUS = {"TERMINEE": "terminee", "CLIENT ABSENT": "client_absent", "ANNULEE": "annulee"}


def read(path):
    """Row by row, for the big tables: the free server has 512 MB. Equal values share one string in memory.
    Lyon files use semicolons and a BOM; Paris files use commas."""
    with open(DATA / path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter=";" if "_lyon" in path else ","):
            yield {k: sys.intern(v) if v else v for k, v in r.items()}


def table(path):
    return list(read(path))


def messages(path):
    with open(DATA / path, encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def number(v):
    v = re.sub(r"\s", "", str(v or "")).replace(",", ".")
    try:
        return float(v)
    except ValueError:
        return None


def day(v):
    v = re.split(r"[ T]", (v or "").strip())[0]
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d/%m/%y"):
        try:
            return datetime.strptime(v, fmt).date()
        except ValueError:
            pass
    return None


def minutes(v):
    v = (v or "").strip().lower()
    m = re.match(r"^(\d+)\s*h\s*(\d{0,2})$", v)
    if m:
        return int(m[1]) * 60 + int(m[2] or 0)
    n = number(v)
    return int(n) if n is not None else None


catalogue = {r["ref"]: r for r in table("stock/catalogue_pieces.csv")}
contracts = table("contrats/contrats_maintenance.csv")
machines = {r["equipement_id"]: r for r in table("parc/parc_equipements.csv")}
paris_invoices = table("finance/factures_idf_sage.csv")
lyon_invoices = table("finance/factures_lyon_ebp.csv")

_contract = {k["contrat_id"]: k for k in contracts}
_by_client = collections.defaultdict(list)
for _k in contracts:
    _by_client[_k["client_ref"]].append(_k["contrat_id"])
_parts = collections.defaultdict(list)
for _p in read("interventions/pieces_utilisees.csv"):
    _parts[_p["intervention_id"]].append((_p["ref_piece"], number(_p["quantite"]) or 1))


def active_plan(contract_id, on):
    k = _contract.get(contract_id)
    if not k or day(k["date_debut"]) > on:
        return ""
    end = day(k["date_fin"])
    return k["formule"] if end is None or on <= end else ""


def coverage(client, machine, on):
    """The machine's contract. When Lyon describes it in free text, any active contract of the client counts."""
    if machine in machines:
        return active_plan(machines[machine]["contrat_id"], on)
    return next((p for c in _by_client[client] if (p := active_plan(c, on))), "")


def amount_due(v):
    """What a visit should be billed, excluding VAT, under its contract and the price list."""
    callout, hourly, leak_check = RATES[v["site"]]
    kind, plan = v["type"], v["plan"]
    if v["status"] == "annulee":
        return 0
    if v["status"] == "client_absent":
        return callout if kind == "depannage" and not plan else 0
    if kind == "controle_etancheite":
        return 0 if plan else leak_check
    if kind not in ("depannage", "revisite"):
        return 0
    labour = max(1, math.ceil((v["minutes"] or 0) / 30) / 2) * hourly  # per started half hour, one hour minimum
    total = 0
    if kind == "depannage":
        total += 0 if plan else callout
        total += labour if plan in ("", "Essentiel") else 0
    elif not plan:
        total += labour
    if plan != "Premium":
        total += sum(number(catalogue[p]["prix_vente_ht"]) * q for p, q in v["parts"] if p in catalogue)
    return round(total, 2)


_visits = []
_visits_lock = threading.Lock()


def load_visits():
    """Every visit, worked out once and shared by all the screens: read them, do not change them."""
    with _visits_lock:
        if not _visits:
            _visits.extend(_load_visits())
    return _visits


def _load_visits():
    visits = []
    for r in read("interventions/interventions_idf.csv"):
        visits.append(dict(
            id=r["intervention_id"], site="PARIS", client=r["client_ref"], machine=r["equipement_id"], type=r["type"],
            priority=r["priorite"], requested=r["date_demande"], started=r["debut_intervention"],
            day=day(r["debut_intervention"]) or day(r["date_demande"]), minutes=minutes(r["duree_sur_site_min"]),
            travel=minutes(r["trajet_min"]), status=r["statut"], outcome=r["resultat"], report=r["compte_rendu"], typed_on=None))
    for r in read("interventions/interventions_lyon.csv"):
        visits.append(dict(
            id=r["N° bon"], site="LYON", client=r["Code client"], machine=r["Matériel"], type=LYON_TYPES[r["Type"]],
            priority=r["Prio"], requested=r["Date demande"], started="",
            day=day(r["Date interv"]) or day(r["Date demande"]), minutes=minutes(r["Durée"]), travel=None,
            status=LYON_STATUS[r["Etat"]], outcome=r["Résultat"].replace(" ", "_"), report=r["Observations"], typed_on=day(r["Saisi le"])))
    invoice = {r["intervention_id"]: (number(r["montant_ht"]), day(r["date_facture"])) for r in paris_invoices if r["intervention_id"]}
    invoice |= {r["Réf. bon"]: (number(r["Total HT"]), day(r["Date"])) for r in lyon_invoices if r["Réf. bon"]}
    for v in visits:
        v["plan"] = coverage(v["client"], v["machine"], v["day"])
        v["parts"] = _parts.get(v["id"], [])
        v["due"] = amount_due(v)
        v["billed"], v["billed_on"] = invoice.get(v["id"], (None, None))
        v["inferred"] = False
    _infer_lyon_invoices(visits)
    return visits


def _infer_lyon_invoices(visits):
    """One Lyon visit invoice in five has no job sheet number: match it on client, date and amount."""
    unbilled = collections.defaultdict(list)
    for v in visits:
        if v["site"] == "LYON" and v["billed"] is None and v["status"] != "annulee" and v["type"] in ("depannage", "revisite", "controle_etancheite"):
            unbilled[v["client"]].append(v)
    no_ref = [r for r in lyon_invoices if r["Nature"] == "INTERVENTION" and not r["Réf. bon"]]
    for r in sorted(no_ref, key=lambda r: day(r["Date"])):
        on, amount = day(r["Date"]), number(r["Total HT"])
        options = [v for v in unbilled[r["Code client"]] if v["billed"] is None and 0 <= (on - v["day"]).days <= 75]
        if options:
            v = min(options, key=lambda v: (abs(v["due"] - amount), (on - v["day"]).days))
            v["billed"], v["billed_on"], v["inferred"] = amount, on, True
