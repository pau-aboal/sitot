"""Checks app/rules.py against the real exports.

    python3 analysis/rules_check.py

1. The line-by-line invoice gives the same total as analysis/brevane.amount_due on every past visit.
2. How often that total matches the invoice Brévane really sent, per site.
3. How many past visits a person would have had to review, and why.
4. The pending payment list on the app's day, and the export parses back in each site's format.
"""
import csv
import io
import sys
from collections import Counter
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from analysis import brevane as B
from app import rules

visits = [v for v in B.load_visits() if v["day"]]
cents = lambda x: round(x * 100)
gap = Counter(abs(cents(rules.invoice(v)["total_ht"]) - cents(v["due"])) for v in visits)
print(f"1. Same total as amount_due: {gap[0]:,} of {len(visits):,} visits; "
      + ", ".join(f"{n} differ by {c} cent(s)" for c, n in sorted(gap.items()) if c) + " (rounding per line)")

for site in ("PARIS", "LYON"):
    billed = [v for v in visits if v["site"] == site and v["billed"] is not None and not v["inferred"]
              and v["type"] in ("depannage", "revisite", "controle_etancheite")]
    ok = sum(abs(rules.invoice(v)["total_ht"] - v["billed"]) <= 1 for v in billed)
    print(f"2. {site}: our invoice equals the real one (within €1), invoices linked by visit number, on {ok / len(billed):.1%} of {len(billed):,}")

year = [v for v in visits if B.SINCE <= v["day"] <= B.TODAY and v["status"] == "terminee" and v["type"] in ("depannage", "revisite")]
reasons = Counter()
flagged = 0
for v in year:
    why = rules.doubts(v, report=v["report"])
    flagged += bool(why)
    for w in why:
        reasons[w.split(":")[0].split(" but")[0][:60]] += 1
print(f"3. Last 12 months: {flagged:,} of {len(year):,} breakdown and return visits ({flagged / len(year):.0%}) would go to a person")
known = [v for v in year if v["machine"] in B.machines]
flagged_known = sum(bool(rules.doubts(v, report=v["report"])) for v in known)
print(f"   With the machine identified, as in the app where the customer picks it: {flagged_known:,} of {len(known):,} ({flagged_known / len(known):.0%})")
for w, n in reasons.most_common(6):
    print(f"     {n:>6,}  {w}")

today = date(2026, 12, 1)
pending = rules.overdue_visit_invoices(today)
steps = Counter(p["payment"]["step"]["step"] if p["payment"]["step"] else "Nothing today: the last reminder is recent" for p in pending)
print(f"4. Overdue visit invoices on {today}: {len(pending):,}, €{sum(p['ttc'] for p in pending):,.0f} incl. VAT, "
      f"{sum(p['reminders'] == 0 for p in pending) / len(pending):.0%} never chased")
for s, n in steps.most_common():
    print(f"     {n:>6,}  {s}")
print(f"     {sum((p['payment']['step'] or {}).get('who') == 'person' for p in pending):,} need a person")

sample = {s: [rules.invoice(v) for v in visits if v["site"] == s and v["due"] > 0][:3] for s in ("PARIS", "LYON")}
for site, invs in sample.items():
    text = rules.export(site, invs)
    rows = list(csv.DictReader(io.StringIO(text), delimiter=";" if site == "LYON" else ","))
    header = rules.SAGE if site == "PARIS" else rules.EBP
    assert list(rows[0]) == header and len(rows) == 3
    total = rows[0]["montant_ht"] if site == "PARIS" else rows[0]["Total HT"]
    assert abs(B.number(total) - invs[0]["total_ht"]) < 0.01
print("   Export: Sage and EBP files parse back with their own columns and amounts")

prospects = rules.contract_prospects()
win = [p for p in prospects if p["best"]]
print(f"5. Customers with 3+ breakdowns in 12 months and no contract: {len(prospects):,}; "
      f"{len(win):,} would have paid less with one ({Counter(p['best']['tier'] for p in win).most_common()})")
print("   Priced with the 2026 list; preventive visits a contract includes are not valued")
due = rules.renewals(today)
active = [r for r in due if r["days_left"] >= 0]
print(f"6. Express-renewal contracts ending within 90 days: {len(active)}, €{sum(r['price_ht'] for r in active):,.0f} a year; "
      f"ended in the last 90 days without signature: {len(due) - len(active)}")
for s, n in Counter(r["step"].split(":")[0] for r in active).most_common():
    print(f"     {n:>4}  {s}")
