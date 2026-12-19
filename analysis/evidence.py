"""Measures whether the plan in docs/plan.md can work, and writes the result to docs/evidence.md.

    python3 analysis/evidence.py

The models are tested on visits they have not seen: they learn from everything before 1 June 2026
and are scored on the six months after.
"""
import sys
from collections import Counter, defaultdict
from statistics import mean

from brevane import *

sys.path.insert(0, str(DATA.parent / "app"))
from parts import PartsModel
from symptoms import SymptomClassifier

CUT = date(2026, 6, 1)
rows = []


def add(group, figure, value, how):
    rows.append((group, figure, value, how))


def n(x):
    return f"{x:,.0f}"


def pct(x):
    return f"{100 * x:.1f}%"


# --- Finished breakdowns on a known machine, both sites, 24 months
paris = [r for r in table("interventions/interventions_idf.csv") if r["type"] == "depannage" and r["statut"] == "terminee"]
lyon = [r for r in table("interventions/interventions_lyon.csv") if r["Type"] == "DEP" and r["Etat"] == "TERMINEE"]
raw = [("PARIS", day(r["debut_intervention"]), r["equipement_id"], r["symptome_client"], r["code_panne"], r["resultat"], r["compte_rendu"]) for r in paris]
raw += [("LYON", day(r["Date interv"]) or day(r["Date demande"]), r["Matériel"], r["Panne signalée"], "", r["Résultat"].replace(" ", "_"), r["Observations"]) for r in lyon]
cases = []
for site, on, machine, text, code, outcome, report in raw:
    if machine in machines:
        m = machines[machine]
        part = next((p for p in PART_REF.findall(report.upper()) if p in catalogue), None)
        cases.append(dict(site=site, day=on, kind=m["type"], brand=m["marque"], text=text, part=part,
                          code=code if code not in ("", "AUTRE") else None, stalled=outcome == "piece_a_commander"))
cases.sort(key=lambda c: c["day"])
past = [c for c in cases if c["day"] < CUT]
recent = [c for c in cases if c["day"] >= CUT]

# --- Free text to fault code
classifier = SymptomClassifier()
for c in past:
    if c["code"]:
        classifier.learn(c["text"], c["kind"], c["code"])
coded = [c for c in recent if c["code"]]
add("Customer request", "Free text put in the right fault code, without an AI model", f"{pct(mean(classifier.classify(c['text'], c['kind']) == c['code'] for c in coded))} of {n(len(coded))}",
    "Paris requests since 1 June 2026 that carry one of the 13 codes. The texts are synthetic and repetitive: real customers will score lower")
for c in cases:
    c["symptom"] = c["code"] or classifier.classify(c["text"], c["kind"])


# --- Parts
def trained(history):
    model = PartsModel()
    for c in history:
        model.learn(c["symptom"], c["kind"], c["brand"], c["part"])
    return model


_asked = {}


def hit(model, c, top=3):
    """Many breakdowns share symptom, type and brand, so each question is asked once per model."""
    key = (model, c["symptom"], c["kind"], c["brand"])
    if key not in _asked:
        _asked[key] = [p for p, _ in model.suggest(*key[1:], 5)]
    return c["part"] in _asked[key][:top]


model = trained(past)
stalled = [c for c in recent if c["stalled"] and c["part"]]
add("Parts", "Breakdowns since 1 June 2026 that needed any part", pct(mean(bool(c["part"]) for c in recent)), f"of {n(len(recent))} on a known machine; the rest were fixed with none")
add("Parts", "Stalled breakdowns used as the test", n(len(stalled)), "the technician left without fixing because a part was missing, and the report names it")
for top in (1, 3, 5):
    add("Parts", f"Missing part was among our top {top}", pct(mean(hit(model, c, top) for c in stalled)), "model saw only visits before 1 June 2026")
for site, name in (("PARIS", "Paris"), ("LYON", "Lyon")):
    x = [c for c in stalled if c["site"] == site]
    add("Parts", f"Missing part was among our top 3, {name}", f"{pct(mean(hit(model, c) for c in x))} of {n(len(x))}", "Lyon only counts job sheets that identify the machine")
by_brand = defaultdict(Counter)
for c in past:
    if c["part"]:
        by_brand[c["brand"]][c["part"]] += 1
add("Parts", "Comparison: the brand's 3 most used parts", pct(mean(c["part"] in [p for p, _ in by_brand[c["brand"]].most_common(3)] for c in stalled)), "what a fixed kit per brand would achieve")
curve = []
for months in (1, 3, 6, 12, 18):
    start = CUT - timedelta(days=round(30.4 * months))
    curve.append(f"{months} month{'s' if months > 1 else ''}: {pct(mean(hit(trained([c for c in past if c['day'] >= start]), c) for c in stalled))}")
add("Parts", "Top 3 hit rate by amount of history", "; ".join(curve), "same test, model trained on the last N months before it")
monthly = []
for month in range(6, 12):
    fresh = trained([c for c in cases if c["day"] < date(2026, month, 1)])
    monthly += [hit(fresh, c) for c in stalled if c["day"].month == month]
add("Parts", "Top 3 hit rate when retrained every month", pct(mean(monthly)), "against the frozen model above: the gain is small because 18 months are already learned")
warehouse = {r["ref"]: {"PARIS": int(r["stock_gennevilliers"]), "LYON": int(r["stock_venissieux"])} for r in table("stock/stock_magasins.csv")}
hits = [c for c in stalled if hit(model, c)]
add("Parts", "Correctly predicted parts in stock at the site's own warehouse", pct(mean(warehouse[c["part"]][c["site"]] > 0 for c in hits)), "November 2026 stock count: predicting is not enough, the part must be there")
add("Parts", "Stalled breakdowns with the part predicted and in stock", pct(sum(warehouse[c["part"]][c["site"]] > 0 for c in hits) / len(stalled)), "upper bound for return visits avoided, if all 3 suggested parts were always loaded")

# --- The standard van kit of 2019
kit = {r["ref"] for r in table("stock/stock_vehicules.csv") if int(r["quantite_cible_kit"]) > 0}
lines = [r for r in table("stock/stock_vehicules.csv") if int(r["quantite_cible_kit"]) > 0]
needed = [c["part"] for c in recent if c["part"]]
best = [p for p, _ in Counter(c["part"] for c in past if c["part"]).most_common(len(kit))]
cost = lambda refs: f"€{n(sum(number(catalogue[p]['prix_achat_ht']) for p in refs))}"
add("Van kit", "References in the kit", n(len(kit)), f"the same list in all {len({r['technicien'] for r in lines})} vans; {pct(mean(int(r['quantite']) == 0 for r in lines))} of its lines are at zero in the November count")
add("Van kit", "Needed parts that are on the kit list", pct(mean(p in kit for p in needed)), f"of {n(len(needed))} since 1 June 2026")
add("Van kit", "Stalled breakdowns whose part is on the kit list", pct(mean(c["part"] in kit for c in stalled)), "the kit almost never helps with the breakdowns that stall")
add("Van kit", f"Comparison: the {len(kit)} most used parts instead", pct(mean(p in best for p in needed)), f"chosen on visits before 1 June 2026. One unit of each costs {cost(best)} a van against {cost(kit)} for today's list")

# --- Parts that visits are waiting for this week
staff = {r["matricule"]: r for r in table("rh/salaries.csv")}
site_of = lambda t: "PARIS" if staff[t]["site"] == "Gennevilliers" else "LYON"
vans = Counter()
for r in table("stock/stock_vehicules.csv"):
    vans[(site_of(r["technicien"]), r["ref"])] += int(r["quantite"])
shelves = Counter({(s, ref): q for ref, stock in warehouse.items() for s, q in stock.items()})
schedule = table("interventions/interventions_planifiees.csv")
waiting = sorted((r for r in schedule if r["statut"] == "en_attente_piece"), key=lambda r: (r["priorite"], r["date_prevue"]))
found = Counter()
for r in waiting:
    here = "PARIS" if r["agence"] == "Gennevilliers" else "LYON"
    there = "LYON" if here == "PARIS" else "PARIS"
    for place, pool, key in (("own warehouse", shelves, (here, r["piece_attendue"])), ("a van of the same site", vans, (here, r["piece_attendue"])),
                             ("the other site's warehouse", shelves, (there, r["piece_attendue"])), ("a van of the other site", vans, (there, r["piece_attendue"]))):
        if pool[key] > 0:
            pool[key] -= 1  # each unit is handed out once
            found[place] += 1
            break
add("Parts", "Visits waiting for a part, 1-5 December", n(len(waiting)), "status `en_attente_piece`")
add("Parts", "Of those, the part is already inside the company", n(sum(found.values())), "; ".join(f"{k}: {v}" for k, v in found.most_common()) + ". Stock count of November: a unit may be reserved")

# --- Assigning a technician (Paris: Lyon job sheets carry initials that two pairs of technicians share)
year = [r for r in paris if r["debut_intervention"] >= "2025-12-01" and r["technicien"] in staff]
for level in ("senior", "confirmé", "junior"):
    x = [r["resultat"] for r in year if staff[r["technicien"]]["niveau_technique"] == level]
    add("Assignment", f"Fixed on the first visit, {level} technicians", f"{pct(mean(o == 'resolu' for o in x))} of {n(len(x))}", f"cause not found: {pct(mean(o == 'non_resolu' for o in x))}. Paris, 12 months")
postcode = {r["id_client"]: r["code_postal"] for r in table("crm/clients_idf_sellsy.csv")}
around = defaultdict(set)
for r in table("interventions/interventions_idf.csv"):
    if r["statut"] == "terminee" and r["debut_intervention"] >= "2025-12-01":
        around[(r["debut_intervention"][:10], postcode.get(r["client_ref"]))].add(r["technicien"])
near = [len(around[(r["debut_intervention"][:10], postcode.get(r["client_ref"]))] - {r["technicien"]}) > 0 for r in year]
add("Assignment", "Breakdowns with another technician in the same postcode that day", f"{pct(mean(near))} of {n(len(near))}", "Paris, 12 months. We do not know whether that technician was free")
by_fault, by_place = defaultdict(list), defaultdict(list)
for r in year:
    if r["equipement_id"] in machines:
        m = machines[r["equipement_id"]]
        one = (day(r["date_demande"]), r["client_ref"], next((p for p in PART_REF.findall(r["compte_rendu"].upper()) if p in catalogue), None))
        by_place[postcode.get(r["client_ref"])].append(one)
        if r["code_panne"] not in ("", "AUTRE"):
            by_fault[(m["marque"], m["type"], r["code_panne"])].append(one)
twins = [(a, b) for g in by_fault.values() for i, a in enumerate(g) for b in g[i + 1:] if a[1] != b[1] and abs((a[0] - b[0]).days) <= 2]
add("Assignment", "Pairs with the same fault, machine type and brand that needed the same part", f"{n(sum(a[2] is not None and a[2] == b[2] for a, b in twins))} of {n(len(twins))}", "requested within 2 days of each other, Paris, 12 months. Grouping by fault does not help")
neighbours = [any(b[1] != a[1] and abs((a[0] - b[0]).days) <= 1 for b in g) for g in by_place.values() for a in g]
add("Assignment", "Breakdowns with another one in the same postcode requested within a day", pct(mean(neighbours)), "Paris, 12 months. Grouping by place does help")
travel = [int(r["trajet_min"]) for r in table("interventions/interventions_idf.csv") if r["statut"] == "terminee" and r["debut_intervention"] >= "2025-12-01" and r["trajet_min"].strip()]
add("Assignment", "Travel recorded, Paris", f"{n(sum(travel) / 60)} hours, {mean(travel):.0f} min a visit", "12 months. The minutes do not change with distance in this data, so we cannot promise a saving in minutes. Lyon records no travel")
per_day = Counter((r["technicien"], r["debut_intervention"][:10]) for r in table("interventions/interventions_idf.csv") if r["statut"] == "terminee" and r["debut_intervention"] >= "2025-12-01")
add("Assignment", "Visits per technician and day, Paris", f"{mean(per_day.values()):.1f}", "with so few stops, choosing who goes matters more than ordering the stops")

# --- How customers reach Brévane today
premium = [r for r in paris if r["date_demande"] >= "2025-12-01" and coverage(r["client_ref"], r["equipement_id"], day(r["date_demande"])) == "Premium"]
add("Channels", "Breakdowns of Premium contracts requested on the existing portal", f"{n(sum(r['canal'] == 'portail' for r in premium))} of {n(len(premium))}", "Paris. Only Premium customers have access to it today")
channel = Counter(r["canal"] for r in paris if r["date_demande"] >= "2025-12-01")
add("Channels", "Paris breakdowns requested on the existing portal", f"{n(channel['portail'])} of {n(sum(channel.values()))}", "; ".join(f"{k}: {v}" for k, v in channel.most_common()))
channel = Counter(r["Canal"] for r in lyon if day(r["Date demande"]) >= SINCE)
add("Channels", "Lyon breakdowns requested on the web", f"{n(channel['WEB'])} of {n(sum(channel.values()))}", "; ".join(f"{k}: {v}" for k, v in channel.most_common()))
reason = Counter(a["motif"] for a in table("telephonie/appels_aircall.csv") if a["date_heure"] >= "2025-12-01" and a["motif"])
add("Channels", "Calls that report a breakdown or chase a visit", f"{pct((reason['nouvelle_panne'] + reason['suivi_intervention']) / sum(reason.values()))} of {n(sum(reason.values()))}", "calls with a reason noted; these are the two things the customer page does")

# --- "When is the technician coming?"
trips = sorted(travel)
middle = trips[len(trips) // 2]
add("Arrival", "Trip to the customer, Paris", f"half take {middle} min or less; eight in ten take {trips[len(trips) // 10]} to {trips[len(trips) * 9 // 10]}", "12 months, recorded by the app")
add("Arrival", f"Arrivals within N minutes of a fixed {middle} min guess", "; ".join(f"{m} min: {pct(mean(abs(t - middle) <= m for t in trips))}" for m in (15, 20, 30)), "what we would get without asking the technician")
visits_of = defaultdict(list)
for r in table("interventions/interventions_idf.csv"):
    if r["statut"] == "terminee" and r["debut_intervention"] >= "2025-12-01":
        visits_of[r["client_ref"]].append((datetime.fromisoformat(r["date_demande"]), datetime.fromisoformat(r["debut_intervention"])))
moment = Counter()
for a in table("telephonie/appels_aircall.csv"):
    if a["date_heure"] >= "2025-12-01" and a["motif"] == "suivi_intervention":
        at = datetime.fromisoformat(a["date_heure"])
        ahead = [start for asked, start in visits_of.get(a["client_ref"], []) if asked <= at <= start]
        if ahead:
            days = (min(ahead).date() - at.date()).days
            moment["on the day" if days == 0 else "the day before" if days == 1 else "two or more days before"] += 1
known = sum(moment.values())
add("Arrival", "When customers call to chase a visit", "; ".join(f"{k}: {pct(moment[k] / known)}" for k in ("on the day", "the day before", "two or more days before")), f"{n(known)} Paris calls that match a customer with a pending visit")

# --- Getting paid
bills = [(r["nature"], day(r["date_facture"]), day(r["date_echeance"]), day(r["date_reglement"]), number(r["montant_ttc"]), r["nb_relances"]) for r in paris_invoices]
bills += [(r["Nature"], day(r["Date"]), day(r["Echéance"]), day(r["Réglée le"]), number(r["Total TTC"]), r["Relances"]) for r in lyon_invoices]
late = [b for b in bills if b[3] is None and b[4] > 0 and b[2] < TODAY]
late_visits = [b for b in late if b[0].lower() == "intervention"]
add("Payment", "Overdue visit invoices", f"{n(len(late_visits))}, €{n(sum(b[4] for b in late_visits))}", f"{pct(len(late_visits) / len(late))} of all overdue invoices and {pct(sum(b[4] for b in late_visits) / sum(b[4] for b in late))} of the money. Both sites, including VAT")
app_day = TODAY + timedelta(days=1)  # the app's clock (app/core.py): invoices due on the last day of history are overdue by then
late_app = [b for b in bills if b[0].lower() == "intervention" and b[3] is None and b[4] > 0 and b[2] < app_day]
add("Payment", f"Overdue visit invoices on {app_day:%-d %B}, the app's date", f"{n(len(late_app))}, €{n(sum(b[4] for b in late_app))}", f"{n(len(late_app) - len(late_visits))} more, due on {TODAY:%-d %B}. This is the figure on the office screen")
add("Payment", "Overdue visit invoices never chased", pct(mean(not int(number(b[5]) or 0) for b in late_visits)), f"no reminder recorded; the typical invoice is €{n(sorted(b[4] for b in late_visits)[len(late_visits) // 2])}")
paid = [b for b in bills if b[0].lower() == "intervention" and b[3] and b[1] >= SINCE]
delay = [(b[3] - b[2]).days for b in paid if b[3] > b[2]]
add("Payment", "Visit invoices paid after the due date", pct(len(delay) / len(paid)), f"{mean(delay):.0f} days late on average; invoiced in the last 12 months and already paid")
older = [b for b in bills if b[0].lower() == "intervention" and date(2025, 6, 1) <= b[1] <= date(2026, 6, 1)]
add("Payment", "Visit invoices still unpaid after six months or more", pct(mean(b[3] is None for b in older)), "invoiced from June 2025 to May 2026: most customers pay, but late")

# --- What each site records about a breakdown
for label, p, l in (
    ("Machine identified", lambda r: r["equipement_id"] in machines, lambda r: r["Matériel"] in machines),
    ("Priority", lambda r: r["priorite"], lambda r: r["Prio"]),
    ("Fault code", lambda r: r["code_panne"] not in ("", "AUTRE"), None),
    ("Time of arrival", lambda r: len(r["debut_intervention"]) > 10, None),
    ("Travel time", lambda r: r["trajet_min"].strip(), None),
):
    a = pct(mean(bool(p(r)) for r in paris))
    b = pct(mean(bool(l(r)) for r in lyon)) if l else "no such column"
    add("Paris and Lyon", label, f"Paris {a}; Lyon {b}", "finished breakdowns, 24 months")
where = Counter(("Paris" if r["agence"] == "Gennevilliers" else "Lyon", r["equipement_id"] in machines and r["technicien"] in staff) for r in schedule)
add("Paris and Lyon", "Planned visits with machine and technician identified", "; ".join(f"{s} {where[(s, True)]} of {where[(s, True)] + where[(s, False)]}" for s in ("Paris", "Lyon")), "1-5 December schedule: from here on both sites have what the app needs")

text = ["# Evidence behind the plan", "", "Generated by `python3 analysis/evidence.py`. Do not edit by hand.", "",
        "The models learn from visits before 1 June 2026 and are scored on the six months after, which they have not seen.", ""]
for group in dict.fromkeys(r[0] for r in rows):
    text += [f"## {group}", "", "| Figure | Value | How it is measured |", "|---|---|---|"]
    text += [f"| {f} | {x} | {h} |" for g, f, x, h in rows if g == group] + [""]
(DATA.parent / "docs" / "evidence.md").write_text("\n".join(text), encoding="utf-8")
print("\n".join(text))
