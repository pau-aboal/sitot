"""Run python -m app.dispatch_demo to export a standalone, read-only office demo."""
from copy import copy
from datetime import date, datetime, timedelta
from html import escape
from pathlib import Path

from .dispatch import Dispatcher, SITES, SLOTS, _table, slot_window
from .opportunities import B, fill_gaps

DAYS = [date(2026, 12, 1) + timedelta(days=n) for n in range(5)]
NOW = datetime(2026, 12, 1, 7)
WEEK = ["lun.", "mar.", "mer.", "jeu.", "ven.", "sam.", "dim."]


def when(option):
    d = option["day"]
    return f"{WEEK[d.weekday()]} {d.day} déc. · {option['slot']}"


def emergency(engine, site):
    # Stress test: only the technician of a real P3 is on duty in this scenario.
    trial = copy(engine)
    machine = next(m for m in engine.machines.values() if SITES[m["agence"]] == site
                   and B.active_plan(m["contrat_id"], DAYS[0]) == "Premium")
    for (tech, on), agenda in engine.booked.items():
        if engine.techs[tech]["site"] != site:
            continue
        for slot, jobs in agenda.items():
            if len(jobs) != 1 or jobs[0]["priority"] != "P3":
                continue
            trial.techs = {tech: engine.techs[tech]}
            start = slot_window(on, slot)[0]
            request = dict(client=machine["client_ref"], machine=machine["equipement_id"], priority="P1",
                           requested=start - timedelta(minutes=10), site=site, plan="Premium", slots=[slot])
            options = trial.proposals(request, DAYS)
            if options and options[0].get("move"):
                return request, options[0]
    raise ValueError(f"No movable P3 for {site}")


def card(tag, title, lead, detail, source):
    return f"""<article><small>{escape(tag)}</small><h2>{escape(title)}</h2><p>{escape(lead)}</p>
    <details><summary>Voir le détail</summary><p>{escape(detail)}</p><code>{escape(source)}</code></details></article>"""


def office(engine, site):
    req, urgent = emergency(engine, site)
    move = urgent["move"]
    yield card("01  /  Urgence Premium · simulation", f"P1 avant {req['deadline']:%H:%M}",
               f"{urgent['name']} · {when(urgent)}. Déplacer la visite P3 de {move['client']} au {when(move)}.",
               f"Scénario avec un seul technicien de permanence et un créneau accepté. Appel à {req['requested']:%H:%M}. "
               "Confirmer le report et le délai contractuel avec le client avant toute modification.",
               f"interventions_planifiees.csv · {move['id']} / parc_equipements.csv · {req['machine']}")
    waiting = [r for r in _table("interventions/interventions_planifiees.csv")
               if SITES[r["agence"]] == site and r["statut"] == "en_attente_piece"]
    proposals = []
    for r in waiting:
        on = date.fromisoformat(r["date_prevue"])
        q = dict(site=site, requested=slot_window(on, SLOTS[0])[0] - timedelta(hours=1),
                 client=r["client_ref"], machine=r["equipement_id"], plan=B.coverage(r["client_ref"], r["equipement_id"], on),
                 priority=r["priorite"], parts=[(r["piece_attendue"], 1)], slots=[r["creneau_prevu"]])
        for o in engine.candidates(q, [on], top=len(engine.techs)):
            if o["pickup"] and o["tech"] != r["technicien"]:
                proposals.append((r, o))
    row, opt = min(proposals, key=lambda x: (not x[1]["pickup"]["peer"], x[1]["pickup"]["extra_km"] < 0.1, x[1]["km"]))
    pick = opt["pickup"]
    place = f"avec {pick['peer']} chez {pick['at']}" if pick["peer"] else "au dépôt"
    yield card("02  /  Pièce en attente", f"Retrait {place}",
               f"{opt['name']} · {when(opt)}. Récupérer {pick['ref']} avant de rejoindre {row['client_nom']}.",
               f"Réaffectation possible. Retrait +{pick['extra_km']:.1f} km inclus dans le détour de {opt['km']:.1f} km. "
               f"Score {opt['score']} points. Confirmer le stock et le rendez-vous avant de réserver.",
               f"interventions_planifiees.csv · {row['planif_id']} / {pick['source']} · {pick['ref']}")
    offers = []
    for r in waiting:
        q = dict(site=site, requested=NOW, client=r["client_ref"], machine=r["equipement_id"], priority="P3")
        for o in engine.candidates(q, DAYS, top=len(engine.techs)):
            if not o["before"].startswith("SITE-") and o["approach_km"] is not None and o["approach_km"] > 0:
                offers.append((r, o))
    row, o = min(offers, key=lambda x: x[1]["approach_km"])
    yield card("03  /  Proposition au client", when(o),
               f"« Un technicien sera à environ {o['approach_km']:.1f} km de chez vous. Ce créneau vous convient-il ? »",
               f"Simulation d’une demande flexible pour {row['client_nom']}. {o['name']} passe chez {o['before']} avant. "
               f"Détour estimé sur la tournée : {o['km']:.1f} km. Aucune réservation.",
               f"clients.csv · {o['before']} → {row['client_ref']}")
    for kind in ("preventive", "controle_etancheite"):
        for tech, on in sorted(engine.booked, key=lambda k: k[1]):
            worker = engine.techs[tech]
            if worker["site"] != site or (kind != "preventive" and not worker["cold"]):
                continue
            gaps = fill_gaps(engine, tech, on, NOW, visit_type=kind)
            if not gaps:
                continue
            g = gaps[0]
            if kind == "preventive":
                label, title = "04  /  Maintenance", "Visite incluse au contrat"
                note = f"{g['remaining']} visite(s) à vérifier sur les 12 derniers mois. Confirmer avec le client."
            else:
                label, title = "05  /  Étanchéité", f"{g['price']} € HT potentiels"
                last = g["last"] or "aucun contrôle enregistré"
                note = f"Dernier contrôle : {last}. Vérifier le registre, l’habilitation et l’accord du client."
            yield card(label, title, f"{worker['name']} · {when(g)}. Client {g['client']} à {g['near']:.1f} km d’un arrêt prévu.",
                       f"Détour +{g['km']:.1f} km. {note}", f"{g['source']} · {g['ref']}")
            break


def export():
    from analysis.replay import replan, alternatives, first_tech, rows
    from .route_map import export_map

    engine = Dispatcher()
    panels = "".join(f'<section id="{site}">' + "".join(office(engine, site)) + "</section>" for site in SITES.values())
    template = Path(__file__).with_name("dispatch_demo.html").read_text(encoding="utf8")
    target = Path("dist/dispatch.html")
    target.parent.mkdir(exist_ok=True)
    target.write_text(template.replace("<!-- panels -->", panels), encoding="utf8")
    proposed, _, _ = replan()
    origins = {r["planif_id"]: first_tech.get(r["intervention_origine"]) for r in rows}
    export_map(dict(office=engine, greedy=proposed, **alternatives(proposed)), target.with_name("routes.html"), origins)
    print(target.resolve())


if __name__ == "__main__":
    export()
