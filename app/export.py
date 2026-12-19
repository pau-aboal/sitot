"""Invoices as a file for each site's accounting software: Sage in Paris, EBP in Lyon.

Same columns, separators and number formats as the exports Brévane gave us (finance/factures_idf_sage.csv and
finance/factures_lyon_ebp.csv). We have no access to Sage or EBP, so importing the file there is not tested.
The invoice number stays empty: French invoices need one unbroken series, so the accounting software assigns it.
"""
import csv
import io
from datetime import date

VAT = 0.20  # every visit invoice of both sites carries 20%
SAGE = ["numero", "date_facture", "client_ref", "client_libelle", "nature", "intervention_id", "contrat_id", "montant_ht", "tva", "montant_ttc",
        "date_echeance", "date_reglement", "nb_relances"]
EBP = ["N° pièce", "Date", "Code client", "Nature", "Réf. bon", "Total HT", "Total TTC", "Echéance", "Réglée le", "Relances"]


def ready(requests, site):
    """Requests whose invoice can go to the books: confirmed by the customer, nothing left to review, and something to pay."""
    return [r for r in requests.values() if r["site"] == site and r["status"] in ("invoiced", "paid") and r["visits"]
            and all(v["invoice"]["status"] == "ready" for v in r["visits"]) and _net(r) > 0]


def _net(r):
    return round(sum(v["invoice"]["total"] for v in r["visits"]), 2)  # one invoice per request, the same total the customer sees


def _french(x):
    return f"{x:,.2f}".replace(",", " ").replace(".", ",")  # 1 269,10


def invoices(requests, site, today, machines):
    """(file name, bytes) with one line per invoice."""
    out = io.StringIO()
    paris = site == "PARIS"
    write = csv.writer(out, delimiter="," if paris else ";", lineterminator="\r\n").writerow
    write(SAGE if paris else EBP)
    for r in ready(requests, site):
        net = _net(r)
        vat = round(net * VAT, 2)
        due = date.fromisoformat(r["visits"][-1]["invoice"]["due"])
        settled = today if r["status"] == "paid" else None
        if paris:
            contract = machines.get(r["machine"], {}).get("contrat_id", "") if r["plan"] else ""
            write(["", today.isoformat(), r["client"], "", "intervention", r["id"], contract, f"{net:.2f}", f"{vat:.2f}", f"{net + vat:.2f}",
                   due.isoformat(), settled.isoformat() if settled else "", 0])
        else:
            write(["", f"{today:%d/%m/%Y}", r["client"], "INTERVENTION", r["id"], _french(net), _french(net + vat),
                   f"{due:%d/%m/%Y}", f"{settled:%d/%m/%Y}" if settled else "", ""])
    name = f"factures_{'sage_paris' if paris else 'ebp_lyon'}_{today.isoformat()}.csv"
    return name, out.getvalue().encode("utf-8" if paris else "utf-8-sig")
