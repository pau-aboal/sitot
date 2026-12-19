"""Brévane's own rules, in code: the machine's contract, the invoice line by line, when a person must look,
where a part is, the next payment step, and the export in each site's accounting columns.

No AI model here. Prices and contract rules come from analysis/brevane.py, which matches 98% of the Paris
and 90% of the Lyon visit invoices (docs/figures.md). Every line says why it is charged and where the rule
comes from, so the customer and the office can check it.
"""
import csv
import io
import math
import re
from collections import defaultdict
from functools import lru_cache
from datetime import date, timedelta

from analysis import brevane as B

VAT = 0.20           # every invoice in both exports
PAYMENT_DAYS = 30    # 92% of visit invoices; the rest have 45
REVIEW_ABOVE_HT = 1000   # our own threshold: above it a person approves the invoice; change it here
MAX_MINUTES = 8 * 60
# A part was fitted: past participles, or "remplacement" followed by a reference. "Devis remplacement" or
# "proposer remplacement" (a quote to do) do not count.
_REPLACED = re.compile(r"\b(chang[ée]e?s?|remplac[ée]e?s?|remplace\s+r[ée]f|pos[ée]e?s?|mont[ée]e?s?)\b|remplacement\s+[A-Z]{4,5}-", re.I)

SITE_NAME = {"PARIS": "Gennevilliers", "LYON": "Vénissieux"}
PRICES = "grille_tarifaire_2026.md"
CONTRACTS = "conditions_contrats_2026.md"

_vans = B.table("stock/stock_vehicules.csv")
_shelves = B.table("stock/stock_magasins.csv")
_staff = {r["matricule"]: r for r in B.table("rh/salaries.csv")}
_chain = {r["id_client"]: r["enseigne_groupe"] for r in B.table("crm/clients_idf_sellsy.csv") if r["enseigne_groupe"]}


NOT_DONE = re.compile(r"(devis|non|pas|propos|pr[ée]voir|[àa] faire|[àa] commander)\W+(\w+\W+){0,2}$", re.I)


def replaced(text):
    """True when the report says a part was fitted; "devis remplacement", "non remplacée" do not count."""
    return any(not NOT_DONE.search(text[max(0, m.start() - 40):m.start()]) for m in _REPLACED.finditer(text))


def money(x):
    """Each line is rounded to the cent, as on a real invoice; amount_due rounds the total, so a few visits
    with fractional quantities differ by one cent (analysis/rules_check.py counts them)."""
    return round(x + 1e-9, 2)


# --- contract
def contract(client, machine, on):
    """The contract that covers this machine on that day. The machine's contract counts, not the customer's."""
    m = B.machines.get(machine)
    plan = B.coverage(client, machine, on)
    if m:
        source = f"parc_equipements.csv, {machine}, contract {m['contrat_id'] or 'none'}"
    else:
        source = "machine not identified: any active contract of the customer is used"
    return dict(plan=plan, contract_id=m["contrat_id"] if m else None, identified=bool(m), source=source)


# --- invoice
def invoice(visit):
    """The invoice of one visit, line by line. Returns the same total as analysis/brevane.amount_due.

    visit: site ('PARIS'/'LYON'), client, machine, type ('depannage', 'revisite', 'controle_etancheite', ...),
    status ('terminee', 'client_absent', 'annulee'), minutes on site, parts [(ref, quantity)], day (date), id.
    """
    on = visit["day"]
    c = contract(visit["client"], visit.get("machine"), on)
    plan = c["plan"]
    callout, hourly, leak = B.RATES[visit["site"]]
    kind, status = visit["type"], visit.get("status", "terminee")
    lines = []

    def line(label, qty, unit, total, why):
        lines.append(dict(label=label, quantity=qty, unit_ht=money(unit), total_ht=money(total), why=why))

    covered = f"included in the {plan} contract ({CONTRACTS})"
    if status == "annulee":
        pass
    elif status == "client_absent":
        if kind == "depannage" and not plan:
            line("Déplacement (client absent)", 1, callout, callout, f"customer absent, no contract: call-out charged ({PRICES})")
        else:
            line("Déplacement (client absent)", 1, 0, 0, covered if plan else "not charged for this visit type")
    elif kind == "controle_etancheite":
        line("Contrôle d'étanchéité", 1, 0 if plan else leak, 0 if plan else leak, covered if plan else f"leak check without contract ({PRICES})")
    elif kind in ("depannage", "revisite"):
        hours = max(1, math.ceil((visit.get("minutes") or 0) / 30) / 2)
        if kind == "depannage":
            line("Déplacement", 1, 0 if plan else callout, 0 if plan else callout, covered if plan else f"call-out without contract ({PRICES})")
            charged = plan in ("", "Essentiel")
            why = (f"{visit.get('minutes') or 0} min, per started half hour, one hour minimum ({PRICES})"
                   + (", labour not covered by Essentiel" if plan == "Essentiel" else ""))
        else:
            line("Déplacement", 1, 0, 0, f"return visit: the call-out is never charged twice ({PRICES})")
            charged = not plan
            why = f"return visit without contract: labour charged ({PRICES})" if charged else f"return visit: labour {covered}"
        line("Main d'œuvre", hours, hourly if charged else 0, hours * hourly if charged else 0, why if charged else covered)
    billable = kind in ("depannage", "revisite") and status not in ("annulee", "client_absent")
    for ref, qty in visit.get("parts", []) if billable else []:
        part = B.catalogue.get(ref)
        if not part:
            line(f"Pièce {ref}", qty, 0, 0, "not in the catalogue: a person must price it")
            continue
        price = B.number(part["prix_vente_ht"])
        included = plan == "Premium"
        line(f"{part['libelle']} ({ref})", qty, 0 if included else price, 0 if included else price * qty,
             covered if included else "catalogue selling price (catalogue_pieces.csv)")
    ht = money(sum(l["total_ht"] for l in lines))
    return dict(visit=visit.get("id"), site=visit["site"], client=visit["client"], day=on, contract=c, lines=lines,
                total_ht=ht, vat=money(ht * VAT), total_ttc=money(ht * (1 + VAT)),
                due=on + timedelta(days=PAYMENT_DAYS))


# --- when a person must look
def doubts(visit, inv=None, report=""):
    """Reasons for a person to review the invoice before it goes out. Empty list: it can go out."""
    inv = inv or invoice(visit)
    why = []
    if not inv["contract"]["identified"]:
        why.append("machine not identified, so the contract is not certain")
    unknown = [ref for ref, _ in visit.get("parts", []) if ref not in B.catalogue]
    if unknown:
        why.append("part not in the catalogue: " + ", ".join(unknown))
    minutes = visit.get("minutes")
    if visit["type"] in ("depannage", "revisite") and visit.get("status", "terminee") == "terminee" and (minutes is None or minutes <= 0 or minutes > MAX_MINUTES):
        why.append(f"duration of {minutes} min is not plausible")
    named = set(B.PART_REF.findall((report or "").upper()))
    confirmed = {ref for ref, _ in visit.get("parts", [])}
    stalled = visit.get("outcome") == "piece_a_commander"  # then the report names the part to order, not one fitted
    if named - confirmed and not stalled:
        why.append("the report names " + ", ".join(sorted(named - confirmed)) + " but it is not in the confirmed parts")
    if report and replaced(report) and not confirmed:
        why.append("the report says a part was replaced, but no part is confirmed")
    if inv["total_ht"] > REVIEW_ABOVE_HT:
        why.append(f"total above €{REVIEW_ABOVE_HT} excl. VAT")
    return why


# --- where a part is
def locate(ref, site, tech=None):
    """Where the part is, nearest first: own van, the site's warehouse, a colleague's van, the other site.
    November 2026 stock count: a unit may already be promised to another visit."""
    other = "LYON" if site == "PARIS" else "PARIS"
    col = {"PARIS": "stock_gennevilliers", "LYON": "stock_venissieux"}
    site_of = lambda t: "PARIS" if _staff.get(t, {}).get("site") == "Gennevilliers" else "LYON"
    places = []
    for r in _vans:
        if r["ref"] == ref and r["technicien"] == tech and int(r["quantite"]) > 0:
            places.append(dict(where="own van", tech=tech, quantity=int(r["quantite"]), source="stock_vehicules.csv"))
    for s, label in ((site, "site's warehouse"), (other, "other site's warehouse")):
        for r in _shelves:
            if r["ref"] == ref and int(r[col[s]] or 0) > 0:
                places.append(dict(where=label, site=SITE_NAME[s], quantity=int(r[col[s]]), source="stock_magasins.csv"))
    for r in _vans:
        if r["ref"] == ref and r["technicien"] != tech and int(r["quantite"]) > 0 and r["technicien"] in _staff:
            same = site_of(r["technicien"]) == site
            places.append(dict(where="colleague's van" if same else "van at the other site", tech=r["technicien"],
                               quantity=int(r["quantite"]), source="stock_vehicules.csv"))
    order = ["own van", "site's warehouse", "colleague's van", "other site's warehouse", "van at the other site"]
    return sorted(places, key=lambda p: order.index(p["where"]))


# --- getting paid
LADDER = [  # (days after the due date, step, who decides). Our proposal in docs/plan.md; change it here.
    (-5, "Friendly notice on the customer's page", "automatic"),
    (1, "Reminder with the invoice", "automatic"),
    (15, "Second reminder, mentioning the legal late fees (to check with Brévane's lawyer)", "automatic"),
    (30, "Draft of a formal notice (mise en demeure)", "person"),
    (60, "Lawyer or collection agency", "person"),
]


LADDER_BY_PROFILE = {  # app/revenue.py payer profiles. Our proposal, tested in analysis/revenue_check.py; change it here.
    # 211 of 227 invoices of slow payers at the formal-notice stage on 1 June were paid anyway: no formal notice before 60 days
    "slow but pays": [(-5, LADDER[0][1], "automatic"), (1, LADDER[1][1], "automatic"), (15, LADDER[2][1], "automatic"),
                      (60, LADDER[3][1], "person"), (90, LADDER[4][1], "person")],
    # about 70% of their overdue invoices are never paid: move faster
    "at risk": [(-5, LADDER[0][1], "automatic"), (1, LADDER[1][1], "automatic"), (8, LADDER[2][1], "automatic"),
                (15, LADDER[3][1], "person"), (45, LADDER[4][1], "person")],
}


def payment_step(due, today, client=None, disputed=False, profile=None, reminders=None):
    """The step for an unpaid invoice today, and the next one. Chains and disputed invoices go to a person.
    `profile` is a payer profile from app/revenue.py; without one, the standard ladder.
    With `reminders` (how many the books say were sent) no step is skipped or repeated: nobody gets a formal
    notice, or a lawyer, before the reminders that go first. No step means that the last one is still recent."""
    late = (today - due).days
    now = next_ = None
    ladder = LADDER_BY_PROFILE.get(profile, LADDER)
    if reminders is not None:
        ladder = ladder[min(1 + reminders, len(ladder) - 1):]  # the first rung is before the due date
    for days, step, who in ladder:
        if late >= days and (now is None or reminders is None):
            now = dict(days=days, step=step, who=who)
        elif next_ is None:
            next_ = dict(days=days, step=step, who=who, on=max(due + timedelta(days=days), today))
    if disputed or client in _chain:
        why = "disputed invoice" if disputed else f"chain customer ({_chain[client]}): a person handles it"
        now = now and dict(now, who="person", why=why)
        next_ = next_ and dict(next_, who="person", why=why)
    return dict(late_days=late, step=now, next=next_)


def overdue_visit_invoices(today):
    """Real unpaid visit invoices of both sites, past their due date, with the step for each one."""
    rows = []
    for r in B.paris_invoices:
        due = B.day(r["date_echeance"])
        paid = B.day(r["date_reglement"])
        if r["nature"] == "intervention" and (not paid or paid > today) and due and due < today:
            rows.append(dict(number=r["numero"], site="PARIS", client=r["client_ref"], visit=r["intervention_id"],
                             ttc=B.number(r["montant_ttc"]), due=due, reminders=int(r["nb_relances"] or 0),
                             source=f"factures_idf_sage.csv, {r['numero']}"))
    for r in B.lyon_invoices:
        due = B.day(r["Echéance"])
        paid = B.day(r["Réglée le"])
        if r["Nature"] == "INTERVENTION" and (not paid or paid > today) and due and due < today:
            rows.append(dict(number=r["N° pièce"], site="LYON", client=r["Code client"], visit=r["Réf. bon"],
                             ttc=B.number(r["Total TTC"]), due=due, reminders=int(r["Relances"] or 0),
                             source=f"factures_lyon_ebp.csv, {r['N° pièce']}"))
    for x in rows:
        x["payment"] = payment_step(x["due"], today, x["client"], reminders=x["reminders"])
    return sorted(rows, key=lambda x: (x["payment"]["late_days"] < 30, -x["ttc"]))


# --- export to each site's accounting
SAGE = ["numero", "date_facture", "client_ref", "client_libelle", "nature", "intervention_id", "contrat_id",
        "montant_ht", "tva", "montant_ttc", "date_echeance", "date_reglement", "nb_relances"]
EBP = ["N° pièce", "Date", "Code client", "Nature", "Réf. bon", "Total HT", "Total TTC", "Echéance", "Réglée le", "Relances"]


def _fr(x):
    """1140.5 -> '1 140,50', as EBP writes it."""
    sign = "-" if x < 0 else ""
    whole, cents = f"{abs(x):.2f}".split(".")
    return sign + f"{int(whole):,}".replace(",", " ") + "," + cents


def export(site, invoices):
    """Approved invoices as text in the site's own columns: Sage (commas) for Paris, EBP (semicolons,
    decimal commas, dd/mm/yyyy) for Lyon. The number is provisional: the accounting software gives the real one."""
    buf = io.StringIO()
    w = csv.writer(buf, delimiter="," if site == "PARIS" else ";", lineterminator="\n")
    if site == "PARIS":
        w.writerow(SAGE)
        for i, inv in enumerate(invoices, 1):
            row = [f"PROV-{i:04d}", inv["day"].isoformat(), inv["client"], "", "intervention", inv["visit"] or "",
                   inv["contract"]["contract_id"] or "", f"{inv['total_ht']:.2f}", f"{inv['vat']:.2f}",
                   f"{inv['total_ttc']:.2f}", inv["due"].isoformat(), "", "0"]
            w.writerow(row)
    else:
        w.writerow(EBP)
        for i, inv in enumerate(invoices, 1):
            row = [f"PROV-LY-{i:04d}", f"{inv['day']:%d/%m/%Y}", inv["client"], "INTERVENTION", inv["visit"] or "",
                   _fr(inv["total_ht"]), _fr(inv["total_ttc"]), f"{inv['due']:%d/%m/%Y}", "", ""]
            w.writerow(row)
    return buf.getvalue()


# --- contracts: offers and renewals
TIERS = {"Essentiel": (480, 60), "Confort": (890, 110), "Premium": (1450, 190)}  # 2026 price list, per year
# Only 83 of 1,675 existing contracts carry exactly this price: the others have older or negotiated prices.
# New offers use the 2026 list.


@lru_cache(maxsize=1)
def _visits_by_client():
    by = defaultdict(list)
    for v in B.load_visits():
        if v["day"] and v["day"] <= B.TODAY:
            by[v["client"]].append(v)
    return by


def _last_year(client, on):
    """The customer's visits in the 12 months up to `on`, nothing after it."""
    return [v for v in _visits_by_client()[client] if on - timedelta(days=365) < v["day"] <= on]


_by_client_machines = defaultdict(list)
for _m in B.machines.values():
    _by_client_machines[_m["client_ref"]].append(_m)


def _machines_of(client, on=None):
    """The customer's machines, only those in service on `on` when given (a blank date counts as in service)."""
    ms = _by_client_machines.get(client, [])
    if on is None:
        return ms
    return [m for m in ms if not B.day(m["date_mise_en_service"]) or B.day(m["date_mise_en_service"]) <= on]


def contract_offer(client, on=B.TODAY):
    """What the last 12 months of visits cost this customer, and what each contract would have cost instead.

    Counts only breakdowns, return visits and leak checks, at the price list in code: preventive visits a
    contract includes are not valued, and the customer's real invoices may differ (98% / 90% match).
    """
    visits = [v for v in _last_year(client, on) if v["status"] != "annulee"]
    if B.coverage(client, "", on):
        return None  # already under contract
    machines = _machines_of(client, on)
    n = max(1, len(machines))
    paid = money(sum(B.amount_due(dict(v, plan="")) for v in visits))
    breakdowns = sum(v["type"] == "depannage" for v in visits)
    options = []
    for tier, (base, per) in TIERS.items():
        fee = base + per * n
        rest = 0.0
        for v in visits:  # the same visit priced as if this tier covered it
            rest += B.amount_due(dict(v, plan=tier))
        total = money(fee + rest)
        options.append(dict(tier=tier, fee=fee, still_billed=money(rest), total=total, saving=money(paid - total),
                            why=f"€{base} + €{per} × {n} machine(s) ({CONTRACTS})"))
    best = max(options, key=lambda o: o["saving"])
    return dict(client=client, machines=n, visits=len(visits), breakdowns=breakdowns, paid_ht=paid,
                options=options, best=best if best["saving"] > 0 else None,
                source="interventions_idf.csv / interventions_lyon.csv, last 12 months")


def contract_prospects(min_breakdowns=3):
    """Customers without a contract who had at least `min_breakdowns` breakdowns in 12 months, most saving first.
    The sales rep said he cannot see them; this is the list."""
    out = []
    for client in _visits_by_client():
        visits = _last_year(client, B.TODAY)
        if sum(v["type"] == "depannage" and v["status"] != "annulee" for v in visits) >= min_breakdowns:
            offer = contract_offer(client)
            if offer:
                out.append(offer)
    return sorted(out, key=lambda o: -(o["best"]["saving"] if o["best"] else -1))


def contract_end(k):
    """End of the current year of a contract: its end date, or one year after the last renewal or the start."""
    if k["date_fin"]:
        return B.day(k["date_fin"])
    start = B.day(k["dernier_renouvellement"]) or B.day(k["date_debut"])
    try:
        return start.replace(year=start.year + 1) - timedelta(days=1)
    except ValueError:  # 29 February
        return start.replace(year=start.year + 1, day=28) - timedelta(days=1)


def renewal_step(days_left, end):
    """What to do for a contract with express renewal, by days left before its end. The conditions ask for the
    proposal one month before the end at the latest (conditions_contrats_2026.md)."""
    if days_left < 0:
        return "Contract ended without signature: win-back offer", "sales"
    if days_left <= 7:
        return "Call the customer: the contract ends without their signature", "sales"
    if days_left <= 30:
        return "Send the proposal now: less than the month the conditions ask for", "contract manager"
    if days_left <= 60:
        return "Send the renewal proposal", "automatic draft, the contract manager sends it"
    return f"Prepare: send the proposal by {end - timedelta(days=60)}", "automatic draft"


def renewals(today, within=90):
    """Active contracts with express renewal that end within `within` days, or ended recently, with their step.
    Contracts signed since 2023 end unless the customer signs; older ones renew on their own and are left out."""
    out = []
    for k in B.contracts:
        if k["reconduction"] != "expresse":
            continue
        end = contract_end(k)
        left = (end - today).days
        if not (-within <= left <= within) or (left < 0 and k["statut"] == "actif"):
            continue
        step = renewal_step(left, end)
        out.append(dict(contract=k["contrat_id"], client=k["client_ref"], tier=k["formule"],
                        price_ht=B.number(k["prix_annuel_ht"]), end=end, days_left=left, status=k["statut"],
                        step=step[0], who=step[1], source=f"contrats_maintenance.csv, {k['contrat_id']}"))
    return sorted(out, key=lambda x: x["days_left"])
