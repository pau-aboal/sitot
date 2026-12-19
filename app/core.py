"""What the app knows and what each person can do in it.

Loads the organisers' exports once, trains the two models on the past visits, and keeps the live requests
in memory. The 190 visits of the real schedule of 1-5 December are the starting state. The clock is frozen
at the moment that schedule was exported, and the screens say so.

Standard library only. Prices and contract rules come from analysis/brevane.py.
"""
import math
import sys
import threading
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "app"))  # app/learning.py imports its neighbours by name, also when tests load app.core

from analysis import brevane as B  # noqa: E402
import learning  # noqa: E402
from app import revenue, rules  # noqa: E402
from app.dispatch import SLOTS, Dispatcher, deadline, slot_window  # noqa: E402
from app.live import Live  # noqa: E402
from app.parts import PartsModel  # noqa: E402
from app.symptoms import SymptomClassifier, words  # noqa: E402

NOW = datetime(2026, 12, 1, 9, 30)  # when interventions_planifiees.csv was exported
DAYS = [date(2026, 12, d) for d in range(1, 6)]
USUAL_TRIP_MIN = 43  # median trip recorded in Paris over 12 months (docs/evidence.md)
SITE = {"Gennevilliers": "PARIS", "Vénissieux": "LYON"}
DEPOTS = tuple(SITE.values())
SCHEDULE_STATUS = {"planifiee": "assigned", "en_cours": "on_site", "en_attente_piece": "assigned"}
lock = threading.Lock()

# --- Reference data
customers = {}
for r in B.table("crm/clients_idf_sellsy.csv"):
    customers[r["id_client"]] = dict(ref=r["id_client"], name=r["raison_sociale"], address=r["adresse"], postcode=r["code_postal"], city=r["ville"], site="PARIS")
for r in B.table("crm/clients_lyon_ebp.csv"):
    customers[r["Code"]] = dict(ref=r["Code"], name=r["Nom"], address=r["Adresse 1"], postcode=r["CP"], city=r["Ville"], site="LYON")
machines_of = defaultdict(list)
for m in B.machines.values():
    machines_of[m["client_ref"]].append(m["equipement_id"])
warehouse = {r["ref"]: {"PARIS": int(r["stock_gennevilliers"]), "LYON": int(r["stock_venissieux"])} for r in B.table("stock/stock_magasins.csv")}
dispatcher = Dispatcher(schedule=True)

# --- The two models, trained on every finished breakdown on a known machine
classifier, parts_model = SymptomClassifier(), PartsModel()
codes_of = defaultdict(Counter)  # machine type -> fault codes seen on it
phrases_of = defaultdict(Counter)  # (machine type, fault code) -> what customers wrote


def _train():
    paris = [(r["equipement_id"], r["symptome_client"], r["code_panne"], r["compte_rendu"]) for r in B.read("interventions/interventions_idf.csv")
             if r["type"] == "depannage" and r["statut"] == "terminee"]
    lyon = [(r["Matériel"], r["Panne signalée"], "", r["Observations"]) for r in B.read("interventions/interventions_lyon.csv")
            if r["Type"] == "DEP" and r["Etat"] == "TERMINEE"]
    cases = [(B.machines[m], text, code if code not in ("", "AUTRE") else None, report) for m, text, code, report in paris + lyon if m in B.machines]
    for m, text, code, _ in cases:
        if code:
            classifier.learn(text, m["type"], code)
            codes_of[m["type"]][code] += 1
            phrases_of[m["type"], code][text.strip()] += 1
    for m, text, code, report in cases:
        parts = [p for p in B.PART_REF.findall(report.upper()) if p in B.catalogue]
        parts_model.learn(code or classifier.classify(text, m["type"]), m["type"], m["marque"], *parts)
    return len(cases)


TRAINED_ON = _train()

# --- Live state
requests = {}
log = []
_counter = [0]


def _note(who, action, req, **more):
    log.append(dict(at=NOW.isoformat(), who=who, action=action, request=req["id"], customer=customers.get(req["client"], {}).get("name", ""), **more))


def _seed():
    """The real schedule becomes the starting requests. The dispatcher has already booked them."""
    for r in B.table("interventions/interventions_planifiees.csv"):
        on = date.fromisoformat(r["date_prevue"])
        requests[r["planif_id"]] = dict(
            id=r["planif_id"], site=SITE[r["agence"]], client=r["client_ref"], machine=r["equipement_id"], kind=r["type"],
            priority=r["priorite"] or "P2", code=None, text="", requested=NOW, plan=B.coverage(r["client_ref"], r["equipement_id"], on),
            status=SCHEDULE_STATUS[r["statut"]], tech=r["technicien"], day=on, slot=r["creneau_prevu"], need=r["piece_attendue"] or None,
            waiting=r["statut"] == "en_attente_piece", note=r["notes_dispatch"], origin=r["intervention_origine"] or None,
            source="interventions/interventions_planifiees.csv", days=[], slots=[], visits=[], eta=None, works=None, loaded=[], reserved=None)


_seed()
live = Live(sys.modules[__name__])


# --- Parts
def part_name(ref):
    """The catalogue name of a part. Brandless parts share one name across references: theirs gets the number of the reference, as branded names have."""
    name = B.catalogue.get(ref, {}).get("libelle", ref).strip()
    return name if name[-1:].isdigit() or ref not in B.catalogue else f"{name} {ref.rsplit('-', 1)[-1]}"


def _locations(ref, site, tech, taken):
    """Yield the display group and the physical source of its next unit, nearest first."""
    other = "LYON" if site == "PARIS" else "PARIS"
    vans = {site: {}, other: {}}
    for owner, stock in dispatcher.van.items():
        remaining = stock.get(ref, 0) - taken[ref, owner]
        if remaining > 0 and owner in dispatcher.techs:
            vans[dispatcher.techs[owner]["site"]][owner] = remaining

    own = vans[site].pop(tech, 0)
    if own:
        yield dict(place="van", qty=own), (ref, tech)

    for depot in (site, other):
        stock = warehouse.get(ref, {}).get(depot, 0) - taken[ref, depot]
        if stock > 0:
            place = "warehouse" if depot == site else "other_site"
            yield dict(place=place, qty=stock), (ref, depot)

        available = vans[depot]
        if available:
            group = dict(place="other_site_van", qty=sum(available.values()))
            if depot == site:
                names = [dispatcher.techs[t]["name"] for t in list(available)[:3]]
                group.update(place="colleague", vans=len(available), who=names)
            yield group, (ref, next(iter(available)))


def _live_taken(request=None):
    """Units the live dispatch already holds for assigned visits (app/live.py), keyed like _locations: (ref, owner)."""
    return Counter({(ref, owner): n for (owner, ref), n in live.stock(request, seeded=False).items()})


def where(ref, site, tech=None, request=None):
    """Every place inside the company that holds this part, nearest first, net of the units the live dispatch holds."""
    return [group for group, _ in _locations(ref, site, tech, _live_taken(request))]


def _restock(source, units):
    """Add or remove units of a part in one depot or van. A reserved unit leaves the stock, so nobody else is offered it."""
    ref, owner = source
    stock, key = (warehouse[ref], owner) if owner in DEPOTS else (dispatcher.van[owner], ref)
    stock[key] = stock.get(key, 0) + units


def held(req):
    """Where the unit reserved for this visit is, seen by its technician. None without a reservation."""
    if not req["reserved"]:
        return None
    owner = req["reserved"][1]
    if owner in DEPOTS:
        return dict(place="warehouse" if owner == req["site"] else "other_site", reserved=True)
    if owner == req["tech"]:
        return dict(place="van", reserved=True)
    tech = dispatcher.techs[owner]
    return dict(place="colleague" if tech["site"] == req["site"] else "other_site_van", who=[tech["name"]], reserved=True)


def likely_parts(req):
    """(reference, probability). A return visit already knows its part."""
    if req["need"]:
        return [(req["need"], 1.0)]
    m = B.machines.get(req["machine"])
    if not m:
        return []
    return parts_model.suggest(req["code"], m["type"], m["marque"], 3)


def no_part_share(req):
    """Share of similar past breakdowns that needed no part at all. None when it does not apply."""
    m = B.machines.get(req["machine"])
    if req["need"] or not m or req["kind"] != "depannage":
        return None
    return round(parts_model.no_part(req["code"], m["type"], m["marque"]), 3)


def reliability(req):
    """How often suggestions like these were right in the exams of app/learning.py. None when it does not apply."""
    m = B.machines.get(req["machine"])
    if req["need"] or not m or req["kind"] != "depannage":
        return None
    return learning.reliability(parts_model, req["code"], m["type"], m["marque"])


# --- Invoice
def invoice(site, kind, plan, minutes, used):
    """Lines of one visit under the contract and the price list, each with the price it would have without a contract."""
    callout, hourly, _ = B.RATES[site]
    hours = max(1, math.ceil(max(minutes, 0) / 30) / 2)  # per started half hour, one hour minimum
    lines = []
    if kind == "depannage":
        lines.append(dict(what="callout", list=callout, amount=0 if plan else callout))
        lines.append(dict(what="labour", hours=hours, rate=hourly, list=hours * hourly, amount=hours * hourly if plan in ("", "Essentiel") else 0))
    else:  # a return visit never bills the call-out again; labour only without a contract
        lines.append(dict(what="callout", list=callout, amount=0, again=True))
        lines.append(dict(what="labour", hours=hours, rate=hourly, list=hours * hourly, amount=0 if plan else hours * hourly, again=bool(plan)))
    for ref, qty in used:
        price = (B.number(B.catalogue[ref]["prix_vente_ht"]) if ref in B.catalogue else 0) * qty
        lines.append(dict(what="part", ref=ref, name=part_name(ref), qty=qty, list=price, amount=0 if plan == "Premium" else price))
    total = round(sum(x["amount"] for x in lines), 2)
    check = B.amount_due(dict(site=site, type=kind, plan=plan, status="terminee", minutes=minutes, parts=used))
    doubts = []
    if abs(total - check) > 0.01:
        doubts.append("total")
    if minutes <= 0 or minutes > 480:
        doubts.append("duration")
    if any(ref not in B.catalogue for ref, _ in used):
        doubts.append("unknown_part")
    return dict(lines=lines, total=total, plan=plan, due=(NOW.date() + timedelta(days=30)).isoformat(), doubts=doubts,
                status="to_review" if doubts else "ready", source="documents/conditions_contrats_2026.md, documents/grille_tarifaire_2026.md")


# --- What each screen reads
def promised(requested, plan, priority):
    """When we promise the visit. The targets of procedure_depannage (P1 the same day, P2 in 24 h) are for everyone,
    so a contract never promises a visit later than no contract does."""
    return min(deadline(requested, plan, priority), deadline(requested, "", priority), key=lambda x: x[0])


def windows(days, slots):
    """The visits the customer accepts that have not started yet. No choice means any."""
    every = [slot_window(d, s) for d in days or DAYS for s in slots or SLOTS]
    return [w for w in every if w[0] > NOW]


def visit_by(req):
    """The promise, or the first day the customer asked for when they chose to wait longer than it."""
    by, label = promised(req["requested"], req["plan"], req["priority"])
    if req["days"] or req["slots"]:
        ends = [end for _, end in windows(req["days"], req["slots"])]
        if ends and min(ends) > by:
            return max(e for e in ends if e.date() == min(ends).date()), "customer's choice"
    return by, label


def _for_dispatch(req):
    by, label = visit_by(req)
    return dict(deadline=by, promise_h=label, id=req["id"], site=req["site"], client=req["client"], label=customers.get(req["client"], {}).get("name", ""), machine=req["machine"],
                priority=req["priority"], requested=req["requested"], plan=req["plan"], parts=likely_parts(req),
                origin_tech=req["visits"][-1]["tech"] if req["visits"] else None, slots=req["slots"] or None, source="app")


def proposals(req):
    return live.choices(req)


def view(req, full=False):
    m = B.machines.get(req["machine"], {})
    limit, promise = visit_by(req)
    tech = dispatcher.techs.get(req["tech"]) if req["tech"] else None
    out = dict(
        received_ref=req.get("received_ref"), hold=req.get("hold"), delay=req.get("delay", 0), automatic=req.get("automatic", False),
        id=req["id"], site=req["site"], kind=req["kind"], priority=req["priority"], status=req["status"], plan=req["plan"], code=req["code"],
        text=req["text"], customer=customers.get(req["client"], dict(ref=req["client"], name=req["client"])),
        machine=dict(id=req["machine"], type=m.get("type", ""), brand=m.get("marque", ""), model=m.get("modele", ""), where=m.get("localisation", "")),
        tech=tech and dict(id=tech["id"], name=tech["name"], level=tech["level"]), day=req["day"] and req["day"].isoformat(), slot=req["slot"],
        eta=req["eta"] and req["eta"].isoformat(), need=req["need"], waiting=req["waiting"], note=req["note"], source=req["source"],
        deadline=limit.isoformat(), promise=promise, no_part=no_part_share(req), reliability=reliability(req), extras=extras(req), works=req["works"], visits=req["visits"], loaded=req["loaded"], reserved=held(req),
        parts=[dict(ref=ref, name=part_name(ref), p=round(p, 3), where=where(ref, req["site"], req["tech"], req)) for ref, p in likely_parts(req)])
    if full and req["status"] in ("received", "waiting_part"):
        out["proposals"] = proposals(req)
    return out


def terms(site, plan):
    """What a first visit costs under this contract, read from the same rules as the invoice. Prices exclude VAT."""
    lines = {x["what"]: x for x in invoice(site, "depannage", plan, 60, [])["lines"]}
    return dict(plan=plan, callout=lines["callout"]["amount"], hour=lines["labour"]["amount"], parts_billed=plan != "Premium")


def understand(machine, text):
    """(fault code or None, whether our classifier is sure). It is sure only of words it has seen: for the rest, the AI model reads."""
    kind = B.machines[machine]["type"]
    if not words(text):
        return None, False
    code, p, known = classifier.guess(text, kind)
    if p < 0.9 or code not in codes_of[kind]:
        return None, False
    return code, known


def faults(machine):
    """The faults this type of machine has had, each with two things customers wrote about it."""
    kind = B.machines[machine]["type"]
    return {code: [text for text, _ in phrases_of[kind, code].most_common(2)] for code, _ in codes_of[kind].most_common()}


def customer_view(ref):
    c = customers[ref]
    mine = []
    busy = {r["machine"]: r["id"] for r in requests.values() if r["client"] == ref and r["status"] not in ("to_review", "invoiced", "paid", "cancelled")}
    for mid in machines_of[ref]:
        m = B.machines[mid]
        plan = B.coverage(ref, mid, NOW.date())
        promise = {}
        for priority in ("P1", "P2", "P3"):
            by, label = promised(NOW, plan, priority)
            promise[priority] = dict(by=by.isoformat(), label=label)
        mine.append(dict(id=mid, type=m["type"], brand=m["marque"], model=m["modele"], where=m["localisation"], plan=plan, open=busy.get(mid),
                         terms=terms(c["site"], plan), promise=promise, codes=[k for k, _ in codes_of[m["type"]].most_common()]))
    return dict(customer=c, machines=mine, requests=[view(r) for r in requests.values() if r["client"] == ref and r["status"] != "cancelled"])


def examples():
    """A few real customers of each site with different contracts, to enter without typing."""
    out, seen = [], set()
    for ref, c in customers.items():
        plans = {B.active_plan(B.machines[m]["contrat_id"], NOW.date()) for m in machines_of[ref]}
        key = (c["site"], "Premium" if "Premium" in plans else "Confort" if "Confort" in plans else "Essentiel" if "Essentiel" in plans else "")
        if key not in seen and 2 <= len(machines_of[ref]) <= 8 and ref in dispatcher.geo:
            seen.add(key)
            out.append(dict(c, plan=key[1], machines=len(machines_of[ref])))
    return sorted(out, key=lambda c: (c["site"] != "PARIS", c["plan"]))


def search(text):
    text = text.lower().strip()
    return [dict(c, machines=len(machines_of[ref])) for ref, c in customers.items() if text in c["name"].lower() and machines_of[ref]][:8] if len(text) >= 2 else []


def technicians():
    """Everyone in the field. Whoever was sent last through the app comes first, so their screen opens by default."""
    today = Counter(r["tech"] for r in requests.values() if r["tech"] and r["day"] == NOW.date())
    sent = {x["tech_id"]: i for i, x in enumerate(log) if x["action"] in ("assigned", "reassigned") and x.get("tech_id")}
    return sorted((dict(id=t["id"], name=t["name"], site=t["site"], level=t["level"], visits=today[t["id"]]) for t in dispatcher.techs.values()),
                  key=lambda t: (-sent.get(t["id"], -1), -t["visits"], t["name"]))


def day_of(tech):
    """The technician's open visits, today first and then the days ahead."""
    order = {s: i for i, s in enumerate(SLOTS)}
    mine = [r for r in requests.values() if r["tech"] == tech and r["day"] >= NOW.date() and r["status"] in ("assigned", "on_the_way", "on_site")]
    return [view(r) for r in sorted(mine, key=lambda r: (r["day"], order.get(r["slot"], 9)))]


def office():
    waiting = [r for r in requests.values() if r["status"] in ("received", "waiting_part")]
    for r in waiting:
        r["deadline_"], _ = visit_by(r)
    queue = sorted(waiting, key=lambda r: (r["priority"], r["deadline_"], r["requested"]))
    active = [r for r in requests.values() if r["source"] == "app" and r["status"] not in ("received", "waiting_part", "cancelled")]
    today = [r for r in requests.values() if r["day"] == NOW.date() and r["status"] in ("assigned", "on_the_way", "on_site")]
    closed = [r for r in requests.values() if r["source"] != "app" and r["status"] in ("done", "to_review", "invoiced", "paid")]  # planned visits finished in the app
    owed = [r for r in requests.values() if r["status"] == "invoiced"]
    counts = dict(today=len(today), out=sum(r["status"] != "assigned" for r in today), owed=len(owed),
                  owed_total=round(sum(v["invoice"]["total"] for r in owed for v in r["visits"]), 2))
    counts["review"] = sum(in_review(r) for r in requests.values())
    order = dict(on_the_way=0, on_site=1, assigned=2)
    today.sort(key=lambda r: (order[r["status"]], SLOTS.index(r["slot"]) if r["slot"] in SLOTS else 9))
    return dict(dispatch=live.office(), queue=[view(r, full=True) for r in queue], live=[view(r) for r in active], counts=counts, today=[brief(r) for r in today + closed],
                billed=[view(r) for r in requests.values() if r["visits"]], late=LATE_SUMMARY, earn=EARN, follow=follow(),
                stuck=awaited(), scheduled=sum(r["source"] != "app" for r in requests.values()), log=log[-30:][::-1])


def brief(r):
    """One line of the office's list of visits: enough to answer "when is the technician coming?"."""
    m, c = B.machines.get(r["machine"], {}), customers.get(r["client"], {})
    tech = dispatcher.techs.get(r["tech"]) if r["tech"] else None
    return dict(id=r["id"], site=r["site"], kind=r["kind"], priority=r["priority"], status=r["status"], slot=r["slot"], code=r["code"], need=r["need"],
                waiting=r["waiting"], customer=c.get("name", r["client"]), city=c.get("city", ""), tech=tech and tech["name"], eta=r["eta"] and r["eta"].isoformat(),
                machine=dict(type=m.get("type", ""), brand=m.get("marque", ""), where=m.get("localisation", "")))


STEP_KEY = dict(zip((step for _, step, _ in rules.LADDER), ("notice", "first", "second", "formal", "lawyer")))  # the screens translate the key


def _late_invoices():
    """Overdue visit invoices in both sites' books, the most money at risk first, each with its next step (app/revenue.py, app/rules.py)."""
    out = []
    for x in revenue.collection_queue(NOW.date()):
        step, after = x["payment"]["step"], x["payment"]["next"]
        out.append(dict(number=x["number"], site=x["site"], customer=customers.get(x["client"], {}).get("name", x["client"]), amount=x["ttc"],
                        late=x["payment"]["late_days"], reminders=x["reminders"], profile=x["profile"], chance=x["chance_unpaid"], at_risk=x["at_risk_ttc"],
                        step=STEP_KEY[step["step"]] if step else "wait", person=bool(step) and step["who"] == "person",
                        chain="why" in (step or after or {}), on=after["on"].isoformat() if after and not step else None))
    return out


LATE = _late_invoices()
LATE_SUMMARY = dict(count=len(LATE), total=round(sum(x["amount"] for x in LATE), 2), at_risk=round(sum(x["at_risk"] for x in LATE)),
                    steps=dict(Counter(x["step"] for x in LATE)), person=dict(Counter(x["step"] for x in LATE if x["person"])), top=LATE[:12],
                    never=sum(not x["reminders"] for x in LATE), on=NOW.date().isoformat(), source="finance/factures_idf_sage.csv, finance/factures_lyon_ebp.csv")


def _earn():
    """Money already earned and not billed, and customers who would have paid less with a contract (app/revenue.py, app/rules.py)."""
    name = lambda ref: customers.get(ref, {}).get("name", ref)
    watch = revenue.billing_watch(NOW.date())
    unbilled = dict(count=len(watch), total=round(sum(w["amount_ht"] for w in watch)), late=sum(w["late"] for w in watch),
                    late_total=round(sum(w["amount_ht"] for w in watch if w["late"])), soon=sum(w["days_left"] <= 7 for w in watch),
                    soon_total=round(sum(w["amount_ht"] for w in watch if w["days_left"] <= 7)), limit=revenue.LIMIT_DAYS,
                    top=[dict(visit=w["visit"], site=w["site"], customer=name(w["client"]), day=w["day"].isoformat(), amount=w["amount_ht"],
                              days_left=w["days_left"], source=w["source"]) for w in watch[:12]])
    prospects = [p for p in rules.contract_prospects() if p["best"]]
    last = {}
    for v in revenue._visits():
        if v["type"] == "depannage" and v["day"] <= B.TODAY and v["day"] > last.get(v["client"], {"day": date.min})["day"]:
            last[v["client"]] = v
    top = []
    for p in prospects[:8]:
        footer = revenue.invoice_footer(last[p["client"]], on=B.TODAY) if p["client"] in last else None  # same 12 months as the row
        top.append(dict(customer=name(p["client"]), machines=p["machines"], breakdowns=p["breakdowns"], paid=p["paid_ht"], tier=p["best"]["tier"],
                        fee=p["best"]["fee"], total=p["best"]["total"], saving=p["best"]["saving"], footer=footer and footer["text"]))
    offers = dict(count=len(prospects), saving=round(sum(p["best"]["saving"] for p in prospects)), fees=round(sum(p["best"]["fee"] for p in prospects)),
                  tiers=dict(Counter(p["best"]["tier"] for p in prospects)), top=top, source=p["source"] if prospects else "")
    return dict(unbilled=unbilled, offers=offers)


EARN = _earn()


# --- Follow-ups the office sends itself: contract renewals (app/rules.py) and late legal leak checks (app/revenue.py).
RENEWALS = rules.renewals(NOW.date(), within=90)
FGAS = revenue.fgas_due(NOW.date())
FGAS_BY_MACHINE = {x["machine"]: x for x in FGAS}
OPEN = ("assigned", "on_the_way", "on_site")


def _follow_log(key, action, client, **more):
    log.append(dict(at=NOW.isoformat(), who="office", action=action, request=key, customer=customers.get(client, {}).get("name", client), **more))


def _logged(action, field):
    return {x[field] for x in log if x["action"] == action}


def _leak_checks():
    """Machines whose leak check is on an open visit, and those a technician has done. Read from the visits, so a cancelled visit or a restart loses nothing."""
    added = {m for r in requests.values() if r["status"] in OPEN for m in r.get("extras", [])}
    done = {m for r in requests.values() for v in r["visits"] for m in v.get("checks", [])}
    return added, done


def follow():
    """What is left to do. Renewals first by days left; leak checks first at customers a technician already visits this week (no extra trip)."""
    name = lambda ref: customers.get(ref, {}).get("name", ref)
    planned = {}
    for r in requests.values():
        if r["day"] and r["status"] == "assigned" and r["client"] not in planned:
            planned[r["client"]] = r
    proposed = _logged("renewal_sent", "contract")
    coming = [x for x in RENEWALS if x["days_left"] >= 0]
    todo = [x for x in coming if x["contract"] not in proposed]
    renew = [dict(contract=x["contract"], customer=name(x["client"]), tier=x["tier"], price=x["price_ht"], end=x["end"].isoformat(),
                  days_left=x["days_left"], step=x["step"], who=x["who"], source=x["source"]) for x in todo[:12]]
    added, done = _leak_checks()
    written = _logged("leak_letter_sent", "machine")
    late = [x for x in FGAS if x["machine"] not in done]
    left = [x for x in late if x["machine"] not in added]
    nearby = [x for x in left if x["client"] in planned]
    rows = []
    for x in (nearby + [x for x in left if x["client"] not in planned and x["machine"] not in written])[:12]:
        visit = planned.get(x["client"])
        rows.append(dict(machine=x["machine"], customer=name(x["client"]), site=x["site"], tonnes=x["tonnes"], every=x["every_days"],
                         last=x["last_check"] and x["last_check"].isoformat(), price=x["price_ht"], letter=x["letter"], source=x["source"],
                         visit=visit and dict(id=visit["id"], day=visit["day"].isoformat(), slot=visit["slot"])))
    euros = lambda items: round(sum(x["price_ht"] for x in items))
    return dict(renewals=dict(count=len(coming), total=euros(coming), todo=len(todo), lapsed=len(RENEWALS) - len(coming), top=renew,
                              source="contrats_maintenance.csv, conditions_contrats_2026.md"),
                fgas=dict(count=len(late), total=euros(late), nearby=len(nearby), nearby_total=euros(nearby),
                          added=len(added), added_total=euros(FGAS_BY_MACHINE[m] for m in added), done=len(done),
                          top=rows, source="parc_equipements.csv, grille_tarifaire_2026.md"))


def follow_up(kind, key):
    """The office records that it sent a proposal or a letter, or adds a leak check to a planned visit: the technician does it and it is billed (close()).
    Nothing is sent by itself. A second click changes nothing."""
    if kind == "renewal":
        x = next((x for x in RENEWALS if x["contract"] == key), None)
        if not x:
            raise KeyError(key)
        if key not in _logged("renewal_sent", "contract"):
            _follow_log(key, "renewal_sent", x["client"], contract=key)
    elif kind == "fgas":
        x = FGAS_BY_MACHINE[key]
        if any(key in machines for machines in _leak_checks()):
            return dict(ok=True)
        visit = next((r for r in requests.values() if r["client"] == x["client"] and r["day"] and r["status"] == "assigned"), None)
        if visit:
            visit.setdefault("extras", []).append(key)
            _follow_log(key, "leak_check_added", x["client"], machine=key, visit=visit["id"], day=visit["day"].isoformat())
        elif key not in _logged("leak_letter_sent", "machine"):
            _follow_log(key, "leak_letter_sent", x["client"], machine=key)
    else:
        raise ValueError("Unknown follow-up")
    return dict(ok=True)


def extras(req):
    """The leak checks the office added to this visit, as the technician sees them."""
    out = []
    for key in req.get("extras", []):
        m = B.machines[key]
        out.append(dict(machine=key, type=m["type"], brand=m["marque"], model=m["modele"], where=m["localisation"], price=FGAS_BY_MACHINE[key]["price_ht"]))
    return out


def _allocate():
    """(visit, where its part is, the physical unit) for each visit waiting for a part. Each unit is handed out once, most urgent first."""
    taken, out = _live_taken(), []
    stuck = sorted((r for r in requests.values() if r["waiting"] and r["need"]),
                   key=lambda r: (r["priority"], r["day"] or date.max))
    for r in stuck:
        if r.get("hold"):  # the live dispatch holds its unit (app/live.py): already counted in taken
            hold = r["hold"]
            out.append((r, dict(place="van" if hold["owner"] == r["tech"] else "warehouse", qty=1, reserved=True), None))
            continue
        if r["reserved"]:  # its unit has already left the stock
            out.append((r, held(r), r["reserved"]))
            continue
        group, source = next(_locations(r["need"], r["site"], r["tech"], taken), (None, None))
        if source:
            taken[source] += 1
        out.append((r, group, source))
    return out


def awaited():
    """Visits waiting for a part, and where one unit can be taken."""
    return [dict(view(r), found=group) for r, group, _ in _allocate()]


# --- What each person does
def create(client, machine, code, text, priority, days, slots, by="customer"):
    m = B.machines[machine]
    if m["client_ref"] != client:
        raise ValueError("this machine belongs to another customer")
    if priority not in ("P1", "P2", "P3"):
        raise ValueError("unknown priority")
    if not isinstance(text, str) or (code is not None and not isinstance(code, str)):
        raise ValueError("invalid symptom")
    dates = [date.fromisoformat(d) for d in days]
    if any(d not in DAYS for d in dates) or any(slot not in SLOTS for slot in slots):
        raise ValueError("unknown day or time slot")
    if not windows(dates, slots):
        raise ValueError("this time slot has already started")
    if code and code not in classifier.count:
        raise ValueError("Unknown fault code")
    if not code:
        code, sure = understand(machine, text)
        code = code if sure else None  # the customer was shown no fault: the office reads the text
    _counter[0] += 1
    req = dict(id=f"REQ-{_counter[0]:04d}", site=customers[client]["site"], client=client, machine=machine, kind="depannage", priority=priority,
               code=code, text=text, requested=NOW, plan=B.coverage(client, machine, NOW.date()), status="received", tech=None, day=None, slot=None,
               need=None, waiting=False, note="", origin=None, source="app", days=dates, slots=list(slots),
               visits=[], eta=None, works=None, loaded=[], reserved=None)
    requests[req["id"]] = req
    _note(by, "created", req, code=code, priority=priority)
    live.try_auto(req)
    return req


def assign(req, tech, day, slot, replace=False, expected=None, consent=None):
    if not replace and req["status"] == "assigned" and (req["tech"], req["day"], req["slot"]) == (tech, date.fromisoformat(day), slot):
        return
    live.assign(req, tech, day, slot, replace, expected, consent=consent)


def load(req, ref):
    if req["status"] != "assigned":
        raise ValueError("parts can only be loaded for an assigned visit")
    if ref in B.catalogue and ref not in req["loaded"]:
        req["loaded"].append(ref)
        if ref == req["need"]:
            req["waiting"] = False
        _note("technician", "loaded", req, part=ref)


def reserve(req, on=True):
    """The office sets aside, for one scheduled visit, the unit the awaited parts list shows. It can be undone until the technician loads it."""
    if req["status"] != "assigned" or not req["waiting"]:
        raise ValueError("only a scheduled visit waiting for a part can have one reserved")
    if req.get("hold"):
        # The live dispatch (app/live.py) set a unit aside when it assigned the visit. Reserving makes it firm: the unit
        # leaves the stock and the hold goes, so it is counted once. Undo lets it go back to the dispatcher.
        hold, req["hold"] = req["hold"], None
        if on:
            source = (hold["ref"], hold["owner"])
            _restock(source, -1)
            req["reserved"] = source
        _note("office", "reserved" if on else "released", req, part=req["need"], tech=dispatcher.techs[req["tech"]]["name"])
        return
    if bool(on) == bool(req["reserved"]):
        return  # retry of the same click
    if on:
        source = next(source for r, _, source in _allocate() if r is req)
        if not source:
            raise ValueError("no unit of this part is left in the company")
        _restock(source, -1)
        req["reserved"] = source
    else:
        _restock(req["reserved"], 1)
        req["reserved"] = None
    _note("office", "reserved" if on else "released", req, part=req["need"], tech=dispatcher.techs[req["tech"]]["name"])


def travel(req, action, minutes=USUAL_TRIP_MIN, tech=None):
    allowed = {"leave": ("assigned",), "arrive": ("assigned", "on_the_way")}
    if (tech and tech != req["tech"]) or req["status"] not in allowed.get(action, ()):
        raise ValueError("Status or technician changed")
    if req["status"] == "assigned" and req in live.conflicts():
        raise ValueError("Delay under review")
    if action == "leave":
        req.update(status="on_the_way", eta=NOW + timedelta(minutes=int(minutes)))
        _note("technician", "on_the_way", req, minutes=int(minutes))
    else:
        req.update(status="on_site", eta=None)
        _note("technician", "arrived", req)


def _learn(req, visit, forget=False):
    """One more case for the parts model, or one taken back, with every part it used, and how the odds moved: the top three and
    the parts used. Without a known symptom there is nothing sound to learn."""
    m = B.machines.get(req["machine"])
    if not m or visit["kind"] not in ("depannage", "revisite") or not req["code"]:
        return None
    key, refs = (req["code"], m["type"], m["marque"]), [p["ref"] for p in visit["used"]]
    before = dict(parts_model.suggest(*key, 999))
    (parts_model.forget if forget else parts_model.learn)(*key, *refs)
    after = dict(parts_model.suggest(*key, 999))
    shown = dict.fromkeys([*list(after)[:3], *refs])
    return [dict(ref=ref, before=round(before.get(ref, 0), 4), after=round(after.get(ref, 0), 4)) for ref in shown]


def _unlearn(req, visit):
    visit["forgotten"], visit["learned"] = _learn(req, visit, forget=True), None


def heard(req, result):
    """Keep which parts the technician's words name, so that close() can tell when one of them is not billed."""
    van = dispatcher.van.get(req["tech"], {})
    for c in result["choose"]:  # the references the technician carries come first: one of them is most likely the part fitted
        c["van"] = [ref for ref in c["refs"] if van.get(ref, 0) > 0 or ref in req["loaded"]]
        c["refs"].sort(key=lambda ref: ref not in c["van"])
    req["named"] = [dict(words=p["name"], refs=[r for r in B.catalogue if r.split("-")[0] == p["ref"].split("-")[0]], pick=p["ref"]) for p in result["parts"]]
    req["named"] += [dict(c, pick=None) for c in result["choose"]]


def _bill_visit(req, v):
    """The visit's invoice. It is doubtful too when the report names a part that is on no line."""
    used = [(p["ref"], p["qty"]) for p in v["used"]] if v["outcome"] == "resolu" else []
    bill = invoice(req["site"], v["kind"], req["plan"], v["minutes"], used)
    v["missing"] = [n for n in v["named"] if not any(ref in n["refs"] for ref, _ in used)] if v["outcome"] == "resolu" else []
    if v["missing"]:
        bill["doubts"].append("part_not_billed")
        bill["status"] = "to_review"
    for key in v.get("checks", []):  # a fixed price each, on machines without a contract
        price = FGAS_BY_MACHINE[key]["price_ht"]
        bill["lines"].append(dict(what="leak_check", machine=key, list=price, amount=price))
        bill["total"] = round(bill["total"] + price, 2)
    return bill


def in_review(req):
    return any(v["invoice"]["status"] == "to_review" for v in req["visits"])


def _checked_parts(used):
    parts = []
    for ref, qty in used:
        quantity = float(qty)
        if not isinstance(ref, str) or not ref.strip() or not math.isfinite(quantity) or quantity <= 0:
            raise ValueError("a part needs a reference and a positive quantity")
        parts.append(dict(ref=ref, qty=quantity))
    return parts


def _finalize_visit(req, visit):
    """Apply stock and learning once the part list is final."""
    refs = [part["ref"] for part in visit["used"]]
    reserved = visit.pop("reserved", None)
    if reserved and reserved[0] not in refs:
        _restock(reserved, 1)
    if visit["outcome"] == "non_resolu" or visit["missing"] or visit.get("failed"):
        return
    if all(ref in B.catalogue for ref in refs):
        # One breakdown is one case, however many visits it takes. The repair that worked replaces the parts an earlier visit asked for.
        taught = next((v for v in req["visits"] if v["learned"] is not None), None)
        if taught:
            if visit["outcome"] != "resolu" or not refs or {p["ref"] for p in taught["used"]} == set(refs):
                return
            _unlearn(req, taught)
        visit["learned"] = _learn(req, visit)


def close(req, outcome, used, minutes, text="", checks=()):
    """The technician's confirmed report: learn from it, bill the visit, and close or reopen the request.
    `checks`: the added leak checks that were done. The others go back to the office's list."""
    if req["status"] != "on_site":
        raise ValueError("only an on-site visit can be closed")
    if outcome not in ("resolu", "piece_a_commander", "non_resolu"):
        raise ValueError("unknown visit outcome")
    parts = _checked_parts(used)
    if outcome == "piece_a_commander" and not parts:
        raise ValueError("specify the missing part")
    checks = list(dict.fromkeys(checks))
    if not set(checks) <= set(req.get("extras", [])):
        raise ValueError("this leak check is not part of the visit")
    first = parts[0]["ref"] if parts else None
    fixed = outcome == "resolu"
    visit = dict(tech=req["tech"], day=req["day"].isoformat(), slot=req["slot"], kind=req["kind"], outcome=outcome, minutes=int(minutes),
                 used=parts, checks=checks, text=text.strip(), named=req.pop("named", []), learned=None)
    req["extras"] = []
    bill = visit["invoice"] = _bill_visit(req, visit)
    if req["reserved"]:
        if fixed:
            visit["reserved"] = req["reserved"]
        else:
            _restock(req["reserved"], 1)
        req["reserved"] = None
    if bill["status"] == "ready":
        _finalize_visit(req, visit)
    req["visits"].append(visit)
    live.finish(req, [(p["ref"], p["qty"]) for p in parts], fixed)
    dispatcher.unbook(req["tech"], req["day"], req["slot"], req["id"])
    _note("technician", "closed", req, outcome=outcome, total=bill["total"])
    if fixed:
        req.update(status="done", waiting=False)
    else:  # comes back to the office as a return visit; if a part is missing we already know which
        missing = outcome == "piece_a_commander"
        req.update(status="waiting_part" if missing else "received", kind="revisite",
                   need=first if missing else None, waiting=missing, loaded=[],
                   tech=None, day=None, slot=None, days=[], slots=[], eta=None)
    return req


def confirm(req, works):
    if req["status"] != "done" or not isinstance(works, bool):
        raise ValueError("a completed repair needs a yes or no answer")
    req["works"] = bool(works)
    if works:  # a doubtful invoice waits for the office before the customer is asked to pay
        req["status"] = "to_review" if in_review(req) else "invoiced"
        _note("customer", "confirmed", req)
    else:
        for v in req["visits"]:  # the repair did not work: take back what it taught, and teach nothing if its invoice is approved later
            v["failed"] = True
            if v["learned"] is not None:
                _unlearn(req, v)
        req.update(status="received", kind="revisite", tech=None, day=None, slot=None, days=[], slots=[],
                   need=None, waiting=False, loaded=[])
        _note("customer", "still_broken", req)


def correct(req, index, minutes, used):
    """The office changes the parts or the minutes of a doubtful invoice. It stays doubtful until approved."""
    index = int(index)
    if not 0 <= index < len(req["visits"]):
        raise ValueError("unknown visit")
    v = req["visits"][index]
    if v["invoice"]["status"] != "to_review":
        raise ValueError("this invoice is already approved")
    v.update(minutes=max(0, int(minutes)), used=_checked_parts(used))
    v["invoice"] = dict(_bill_visit(req, v), status="to_review")


def approve(req):
    if not in_review(req):
        return  # retry after the office already approved the invoice
    for v in req["visits"]:
        if v["invoice"]["status"] == "to_review":
            v["invoice"]["status"] = "ready"
            _finalize_visit(req, v)
    if req["status"] == "to_review":
        req["status"] = "invoiced"
    _note("office", "approved", req, total=round(sum(v["invoice"]["total"] for v in req["visits"]), 2))


def paid(req):
    if req["status"] != "invoiced":
        raise ValueError("there is no approved invoice to pay")
    req["status"] = "paid"
    _note("office", "paid", req)


def meta():
    return dict(now=NOW.isoformat(), days=[d.isoformat() for d in DAYS], slots=SLOTS, usual_trip=USUAL_TRIP_MIN, trained_on=TRAINED_ON,
                scheduled=sum(r["source"] != "app" for r in requests.values()),
                catalogue=[dict(ref=ref, name=part_name(ref)) for ref in B.catalogue])
