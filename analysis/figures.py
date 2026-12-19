"""Calculates the figures used in docs/understanding-brevane.md and writes them to docs/figures.md.

    python3 analysis/figures.py
"""
from collections import Counter, defaultdict
from statistics import mean, median

from brevane import *

V = load_visits()
Y = [v for v in V if v["day"] >= SINCE]
SITES = {"PARIS": "Paris", "LYON": "Lyon"}
rows = []


def add(group, figure, value, how):
    rows.append((group, figure, value, how))


def n(x):
    return f"{x:,.0f}"


def eur(x):
    return f"€{x:,.0f}"


def pct(x):
    return f"{100 * x:.1f}%"


# --- Does our price calculation hold?
for s, name in SITES.items():
    x = [v for v in V if v["site"] == s and v["billed"] is not None and not v["inferred"]]
    add("Reliability", f"Visit invoices our calculation matches, {name}", f"{pct(mean(abs(v['billed'] - v['due']) <= 1 for v in x))} of {n(len(x))}", "within €1, 24 months")
add("Reliability", "Lyon invoices with no job sheet number", n(sum(v["inferred"] for v in V)), "matched on client, date and amount")
add("Reliability", "Paris visits lasting zero minutes or less", n(sum(v["minutes"] is not None and v["minutes"] <= 0 for v in V)), "data error")

# --- Revenue
revenue = Counter()
for r in paris_invoices:
    if day(r["date_facture"]) >= SINCE:
        revenue[r["nature"]] += number(r["montant_ht"])
for r in lyon_invoices:
    if day(r["Date"]) >= SINCE:
        revenue[r["Nature"].lower()] += number(r["Total HT"])
for kind, total in revenue.most_common():
    add("Revenue", f"Invoices of type `{kind}`", eur(total), f"{pct(total / sum(revenue.values()))} of {eur(sum(revenue.values()))}")

# --- Repairs
for s, name in SITES.items():
    b = [v for v in Y if v["site"] == s and v["type"] == "depannage" and v["status"] == "terminee"]
    r = [v for v in Y if v["site"] == s and v["type"] == "revisite"]
    add("Repairs", f"Breakdowns attended, {name}", n(len(b)), "completed visits")
    add("Repairs", f"Fixed on the first visit, {name}", pct(mean(v["outcome"] == "resolu" for v in b)), "outcome `resolu`")
    add("Repairs", f"Return visits per breakdown, {name}", pct(len(r) / len(b)), f"{n(len(r))} return visits, cancelled ones included")
    add("Repairs", f"Breakdowns stopped by a missing part, {name}", n(sum(v["outcome"] == "piece_a_commander" for v in b)), "outcome `piece_a_commander`")
r = [v for v in Y if v["type"] == "revisite" and v["status"] != "annulee"]
hours = sum(max(0, v["minutes"] or 0) + (v["travel"] or 0) for v in r) / 60
add("Repairs", "Hours spent on return visits", n(hours), f"{n(len(r))} visits not cancelled; Lyon does not record travel, so this is a minimum")
p1 = defaultdict(list)
for v in Y:
    if v["site"] == "PARIS" and v["type"] == "depannage" and v["priority"] == "P1" and v["status"] == "terminee":
        p1[v["plan"] or "no contract"].append((datetime.fromisoformat(v["started"]) - datetime.fromisoformat(v["requested"])).total_seconds() / 3600)
for plan in ("Premium", "no contract"):
    add("Repairs", f"P1 emergencies attended within 4 h, {plan}, Paris", pct(mean(h <= 4 for h in p1[plan])), f"{n(len(p1[plan]))} emergencies; Premium promises 4 h")

# --- Billing
for s, name in SITES.items():
    unbilled = [v for v in V if v["site"] == s and v["billed"] is None and v["due"] > 0]
    lost = [v["due"] for v in unbilled if BILLING_LIMIT - timedelta(days=365) <= v["day"] < BILLING_LIMIT]
    open_ = [v["due"] for v in unbilled if v["day"] >= BILLING_LIMIT]
    add("Billing", f"Never billed, 12 months, {name}", eur(sum(lost)), f"{len(lost)} visits more than six weeks old")
    add("Billing", f"Not billed yet, still in time, {name}", eur(sum(open_)), f"{len(open_)} visits; part of this is the normal delay")
forgotten = []
for v in Y:
    if v["site"] == "LYON" and v["status"] == "terminee" and v["outcome"] == "resolu" and v["plan"] != "Premium" and re.search(r"rempla|chang", v["report"], re.I):
        missing = (set(PART_REF.findall(v["report"].upper())) & set(catalogue)) - {p for p, _ in v["parts"]}
        if missing and v["billed"] is not None and abs(v["billed"] - v["due"]) <= 1.5:
            forgotten.append(sum(number(catalogue[p]["prix_vente_ht"]) for p in missing))
add("Billing", "Parts fitted in Lyon and not charged", eur(sum(forgotten)), f"{len(forgotten)} job sheets: the part is in the text, but not in the parts log or the invoice")
over = [v["billed"] - v["due"] for v in Y if v["site"] == "LYON" and v["plan"] and v["billed"] is not None and not v["inferred"] and v["billed"] - v["due"] > 1]
add("Billing", "Overcharged to contract customers, Lyon", eur(sum(over)), f"{len(over)} invoices")
for name, x in (("Paris on paper", [v for v in V if v["site"] == "PARIS" and v["day"] < date(2025, 6, 2)]), ("Paris with the app", [v for v in V if v["site"] == "PARIS" and v["day"] >= date(2025, 6, 2)]), ("Lyon", [v for v in V if v["site"] == "LYON" and not v["inferred"]])):
    add("Billing", f"Days from visit to invoice, {name}", f"{mean((v['billed_on'] - v['day']).days for v in x if v['billed_on']):.1f}", "average")
typing = [(v["typed_on"] - v["day"]).days for v in Y if v["typed_on"]]
add("Billing", "Days until a Lyon job sheet is typed into Excel", f"{mean(typing):.0f}", f"median {median(typing):.0f}, maximum {max(typing)}")

# --- Collections
unpaid = [(number(r["montant_ttc"]), day(r["date_echeance"])) for r in paris_invoices if not r["date_reglement"]] + [(number(r["Total TTC"]), day(r["Echéance"])) for r in lyon_invoices if not r["Réglée le"]]
sales = sum(number(r["montant_ttc"]) for r in paris_invoices if day(r["date_facture"]) >= SINCE) + sum(number(r["Total TTC"]) for r in lyon_invoices if day(r["Date"]) >= SINCE)
add("Collections", "Unpaid invoices", eur(sum(a for a, _ in unpaid)), "including VAT; the accounts say €3,470k")
add("Collections", "Already overdue", eur(sum(a for a, d in unpaid if d < TODAY)), f"{n(sum(d < TODAY for _, d in unpaid))} invoices")
add("Collections", "More than 90 days overdue", eur(sum(a for a, d in unpaid if (TODAY - d).days > 90)), "including VAT")
add("Collections", "Days sales outstanding (DSO)", n(sum(a for a, _ in unpaid) / sales * 365), "unpaid / 12-month sales including VAT × 365")

# --- Contracts
active = [k for k in contracts if active_plan(k["contrat_id"], TODAY)]
add("Contracts", "Active contracts", n(len(active)), ", ".join(f"{p}: {c}" for p, c in Counter(k["formule"] for k in active).most_common()))
add("Contracts", "Yearly value of active contracts", eur(sum(number(k["prix_annuel_ht"]) for k in active)), "annual price excluding VAT")
emailed = {c for m in messages("messagerie/courriels.jsonl") if m["boite"].startswith("contrats") for c in re.findall(r"CT-[A-Z]+-\d+", m["objet"] + " " + m["corps"])}
lapsed = [k for k in contracts if k["statut"] == "échu non renouvelé"]
silent = [k for k in lapsed if k["contrat_id"] not in emailed]
add("Contracts", "Lapsed without renewal, 24 months", n(len(lapsed)), f"{eur(sum(number(k['prix_annuel_ht']) for k in lapsed))} a year")
add("Contracts", "Of those, with no renewal email", n(len(silent)), f"{eur(sum(number(k['prix_annuel_ht']) for k in silent))} a year; another channel may have been used, as contracts that did renew also lack the email")
owed = Counter()
for k in active:
    if day(k["date_debut"]) <= SINCE:
        owed[k["client_ref"]] += 1 if k["formule"] == "Essentiel" else 2
done = Counter(v["client"] for v in Y if v["type"] == "preventive" and v["status"] == "terminee")
add("Contracts", "Preventive visits done out of those promised", f"{n(sum(min(done[c], x) for c, x in owed.items()))} of {n(sum(owed.values()))}", f"{sum(done[c] == 0 for c in owed)} of {n(len(owed))} customers got none")
under_contract = {k["client_ref"] for k in active}
breakdowns = Counter(v["client"] for v in Y if v["type"] == "depannage" and v["status"] == "terminee")
add("Contracts", "Customers with 3+ breakdowns a year and no contract", n(sum(x >= 3 and c not in under_contract for c, x in breakdowns.items())), f"of {n(len(breakdowns))} customers with a breakdown")

# --- Warranties
WARRANTY_MONTHS = {"Polarys": 24, "Glacéo": 24, "Vulcane": 24, "Frigonord": 12, "Thermaline": 12, "Inoxa": 12, "Kalda": 12}
CONSUMABLES = {"FLUID", "FILTR", "JOINT", "SONDE", "THERM", "CONTA", "CONDO"}


def warranty_end(start, months):
    return date(start.year + (start.month - 1 + months) // 12, (start.month - 1 + months) % 12 + 1, min(start.day, 28))


claimed = {g["intervention_id"] for g in table("stock/garanties_constructeur.csv")}
covered = []
for v in Y:
    m = machines.get(v["machine"])
    start = day(m["date_mise_en_service"]) if m else None
    if start and v["status"] == "terminee" and start <= v["day"] <= warranty_end(start, WARRANTY_MONTHS[m["marque"]]):
        covered += [(v["id"] in claimed, number(catalogue[p]["prix_achat_ht"]) * q + 65) for p, q in v["parts"] if p in catalogue and p.split("-")[0] not in CONSUMABLES]
missed = [x for was_claimed, x in covered if not was_claimed]
add("Warranties", "Parts under warranty never claimed", f"{len(missed)} of {len(covered)}", f"{eur(sum(missed))}: purchase price plus €65 labour")

# --- Quotes
quotes = [q for q in table("commerce/devis.csv") if day(q["date_envoi"])]
delays = [(day(q["date_envoi"]) - day(q["date_demande"])).days for q in quotes if day(q["date_demande"]) >= SINCE]
add("Quotes", "Days to send a quote", f"{mean(delays):.1f}", f"median {median(delays):.0f}; {pct(mean(x <= 2 for x in delays))} go out within 2 days")
for name, lo, hi in (("within 2 days", 0, 2), ("after 11 days or more", 11, 9999)):
    x = [q["statut"] == "accepte" for q in quotes if q["statut"] != "en_attente" and lo <= (day(q["date_envoi"]) - day(q["date_demande"])).days <= hi]
    add("Quotes", f"Accepted when sent {name}", pct(mean(x)), f"{n(len(x))} quotes in 24 months; a correlation, not proof of cause")

# --- Phone
calls = [c for c in table("telephonie/appels_aircall.csv") if c["date_heure"] >= "2025-12-01"]
mondays = [c for c in calls if datetime.fromisoformat(c["date_heure"]).weekday() == 0 and c["date_heure"][11:13] in ("08", "09")]
tagged = [c for c in calls if c["motif"]]
add("Phone", "Missed calls", pct(mean(c["decroche"] == "non" for c in calls)), f"of {n(len(calls))}")
add("Phone", "Missed on Mondays, 8 to 10 am", pct(mean(c["decroche"] == "non" for c in mondays)), f"of {n(len(mondays))}")
add("Phone", "Calls chasing an existing visit", pct(mean(c["motif"] == "suivi_intervention" for c in tagged)), f"of the {n(len(tagged))} with a reason; another {pct(mean(c['motif'] == 'autre' for c in tagged))} are tagged `autre` (other)")

# --- Leak checks
GWP = {"R404A": 3922, "R134a": 1430, "R452A": 2140, "R449A": 1397}
regulated = defaultdict(list)
for m in machines.values():
    tonnes = (number(m["charge_kg"]) or 0) * GWP.get(m["fluide"], 0) / 1000
    if tonnes >= 5 and not active_plan(m["contrat_id"], TODAY):
        regulated[m["client_ref"]].append((m, 183 if tonnes >= 50 else 365))
overdue = {}
for v in sorted(Y, key=lambda v: v["day"]):
    if v["type"] in ("depannage", "revisite") and v["status"] == "terminee":
        for m, limit in regulated.get(v["client"], []):
            last = day(m["dernier_controle_etancheite"])
            if not active_plan(m["contrat_id"], v["day"]) and (last is None or (v["day"] - last).days > limit):
                overdue[m["equipement_id"]] = (RATES[v["site"]][2], last is None)
add("Leak checks", "Machines without a contract that need a legal check", n(sum(map(len, regulated.values()))), "5 t CO2 equivalent or more")
add("Leak checks", "No up-to-date check, at sites we already visited", n(len(overdue)), f"{eur(sum(t for t, _ in overdue.values()))} if every customer accepted; {n(sum(x for _, x in overdue.values()))} have no check on record")
add("Leak checks", "Machines with refrigerant but no charge recorded, Lyon", n(sum(m["agence"] == "Vénissieux" and bool(m["fluide"]) and number(m["charge_kg"]) is None for m in machines.values())), "impossible to know if they need a check")

# --- Customers and schedule
accounts = defaultdict(set)
for r in table("crm/clients_idf_sellsy.csv"):
    accounts[r["siret"].replace(" ", "")].add(r["id_client"])
for r in table("crm/clients_lyon_ebp.csv"):
    accounts[r["Siret"].replace(" ", "")].add(r["Code"])
accounts.pop("", None)
duplicates = [a for a in accounts.values() if len(a) > 1]
add("Customers", "Companies with more than one account (same SIRET)", n(len(duplicates)), f"{sum(len({x[:3] for x in a}) > 1 for a in duplicates)} exist in both Paris and Lyon; similar names will add more")
schedule = table("interventions/interventions_planifiees.csv")
add("Schedule, 1-5 December", "Planned visits", n(len(schedule)), ", ".join(f"{k}: {c}" for k, c in Counter(r["type"] for r in schedule).most_common()))
add("Schedule, 1-5 December", "Waiting for a part", n(sum(r["statut"] == "en_attente_piece" for r in schedule)), "status `en_attente_piece`")

text = ["# Calculated figures", "", "Generated by `python3 analysis/figures.py`. Do not edit by hand.", "", "Period: 1 December 2025 to 30 November 2026 unless stated otherwise. Amounts exclude VAT, except in Collections. Never-billed work covers the 12 months before the six-week billing limit.", ""]
for group in dict.fromkeys(r[0] for r in rows):
    text += [f"## {group}", "", "| Figure | Value | How it is calculated |", "|---|---|---|"]
    text += [f"| {f} | {x} | {h} |" for g, f, x, h in rows if g == group] + [""]
(DATA.parent / "docs" / "figures.md").write_text("\n".join(text), encoding="utf-8")
print("\n".join(text))
