"""Measures the parts model from every side we could think of and writes docs/model.md.

    python3 analysis/model_card.py

The exam: visits of June to November 2026 where the technician left because a part was missing and the report names it.
The model learned only from visits before June 2026 and gets only the customer's words, the machine type and the brand.
The comparison with other models comes from analysis/compare_models.py.
"""
import json
import math
import random
import time
from collections import Counter, defaultdict

from compare_models import RESULT, frozen, load
from compare_variants import variants
import brevane as B
import learning

ENGLISH = {"Armoire réfrigérée": "Upright fridge", "Vitrine réfrigérée": "Refrigerated display case", "Chambre froide positive": "Walk-in cooler",
           "Saladette / table réfrigérée": "Refrigerated prep table", "Lave-vaisselle à capot": "Hood dishwasher", "Machine à glaçons": "Ice machine",
           "Four mixte": "Combi oven", "Groupe de condensation": "Condensing unit", "Chambre froide négative": "Walk-in freezer",
           "Hotte d'extraction": "Extraction hood", "Fourneau / plaque": "Range or hob", "Cellule de refroidissement": "Blast chiller"}


def pct(x):
    return f"{100 * x:.1f}%"


def interval(hits, n, z=1.96):
    """95% Wilson interval."""
    p, d = hits / n, 1 + z * z / n
    mid, half = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return f"{100 * (mid - half):.1f} to {100 * (mid + half):.1f}%"


cases = load()
past, exam = [c for c in cases if c.month < "2026-06"], [c for c in cases if c.stalled and c.month >= "2026-06"]
recent = [c for c in cases if c.month >= "2026-06"]
model, n = frozen(cases, "2026-06"), len(exam)


def ranked(c):
    key = (model.code(c.text, c.kind), c.kind, c.brand)
    if key not in ranked.memo:
        ranked.memo[key] = [ref for ref, _ in model.parts.suggest(*key, 999)]
    return ranked.memo[key]


ranked.memo = {}
position = [ranked(c).index(c.part) + 1 if c.part in ranked(c) else None for c in exam]
top = {k: sum(p is not None and p <= k for p in position) for k in (1, 3, 5)}

# Simpler ways to choose three parts
by_brand, by_type = defaultdict(Counter), defaultdict(Counter)
for c in past:
    if c.part:
        by_brand[c.brand][c.part] += 1
        by_type[c.kind, c.brand][c.part] += 1
first3 = lambda counter: [ref for ref, _ in counter.most_common(3)]
kit = {r["ref"] for r in B.table("stock/stock_vehicules.csv") if int(r["quantite_cible_kit"]) > 0}
chance = sum(min(1, 3 / len(by_brand[c.brand])) for c in exam) / n
brand3 = sum(c.part in first3(by_brand[c.brand]) for c in exam) / n
type3 = sum(c.part in first3(by_type[c.kind, c.brand]) for c in exam) / n
in_kit = sum(c.part in kit for c in exam) / n

# The right type of part (compressor, regulator, pump...), even when the exact reference is another one
family = lambda ref: B.catalogue[ref]["famille"]
same_type = lambda refs, c: family(c.part) in map(family, refs)
kind_right = sum(same_type([ref for ref, _ in model.answer(c)], c) for c in exam)
kind_brand3 = sum(same_type(first3(by_brand[c.brand]), c) for c in exam) / n
kind_type3 = sum(same_type(first3(by_type[c.kind, c.brand]), c) for c in exam) / n
few_types = sum(len({family(ref) for ref in model.parts.used[0][model.code(c.text, c.kind), c.kind, c.brand]}) <= 3 for c in exam) / n

# How far this data goes: told the real fault and every part used in the 24 months, future included, except the visit's own
everything, fault = defaultdict(Counter), lambda c: (c.code or model.code(c.text, c.kind), c.kind, c.brand)
for c in cases:
    if c.part:
        everything[fault(c)][c.part] += 1
limit = sum(c.part in first3(everything[fault(c)] - Counter([c.part])) for c in exam) / n
tried = variants(cases)

# Control: the same model taught with the parts shuffled between breakdowns of the same brand. It must lose its advantage.
shuffled, dice = [], random.Random(1)
for brand in sorted({c.brand for c in past}):
    group = [c for c in past if c.brand == brand]
    parts = [c.part for c in group]
    dice.shuffle(parts)
    shuffled += [c._replace(part=p) for c, p in zip(group, parts)]
wrong = frozen(shuffled, "2026-06")
control = sum(map(wrong.right, exam)) / n

# The data is synthetic and repeats sentences: does the model depend on having read them before?
read = {(c.text, c.kind) for c in past}
new = [c for c in exam if (c.text, c.kind) not in read]
new_right = sum(map(model.right, new))

# Do the odds shown on screen come true? Every breakdown counts here, with or without a part.
bands, total = ((0, .05), (.05, .1), (.1, .2), (.2, 1)), defaultdict(lambda: [0.0, 0, 0])
for c in recent:
    for ref, p in model.answer(c):
        b = next(i for i, (lo, hi) in enumerate(bands) if lo <= p < hi or hi == 1)
        total[b][0] += p
        total[b][1] += ref == c.part
        total[b][2] += 1

groups = lambda name, key: [(g, len(x), sum(map(model.right, x))) for g in sorted({key(c) for c in exam}) for x in [[c for c in exam if key(c) == g]]]
sites = groups("site", lambda c: "Lyon" if "lyon" in c.source else "Paris")
kinds = sorted(groups("type", lambda c: ENGLISH[c.kind]), key=lambda g: -g[2] / g[1])

learning.replay()
trust = {level: learning.record(level, learning.months[-6:]) for level in learning.LEVELS}

# One full prediction, words to parts, with nothing remembered from the previous one
sample = exam[:300]
start = time.perf_counter()
for c in sample:
    model.parts.suggest(model.words.classify(c.text, c.kind), c.kind, c.brand, 3)
ms = 1000 * (time.perf_counter() - start) / len(sample)

other = json.loads(RESULT.read_text())
nn, alone, history = other["neural_network"], other["llm_alone"], other["llm_history"]
share = lambda r, who: pct(r[who] / r["answered"])
rows = lambda items: "\n".join(f"| {' | '.join(map(str, r))} |" for r in items)
text = f"""# The parts model: what it is and how good it is

Generated by `python3 analysis/model_card.py`. Every number here comes from running it on `data/`.

**From the customer's words, the three parts our model suggests include the right type of part {pct(kind_right / n)} of the time, and the exact reference {pct(top[3] / n)}.** Measured on {n:,} visits it had not seen, where the technician left because a part was missing.

## What it is

Two small models trained from zero on Brévane's past visits. No packages. In the live app, when the customer's words are not all known to the first one, Claude Haiku 5.5 picks the fault instead (`app/report.py`); no figure on this page uses it.

| Step | In | Out | Method | File |
|---|---|---|---|---|
| Understand | Customer's words, machine type | One of 13 fault codes | Naive Bayes classifier; Claude Haiku 5.5 when it is not sure | `app/symptoms.py` |
| Predict | Fault, machine type, brand | Three parts with their odds | Frequencies with hierarchical smoothing: few similar cases lean on broader ones | `app/parts.py` |

Trained on {len(past):,} finished breakdowns, December 2024 to May 2026, for this test. The live app learns from all {len(cases):,} and from each visit closed in it. One prediction takes under {math.ceil(ms)} ms on our laptop and costs nothing.

## The exam

Visits of June to November 2026 that stopped for lack of a part named in the report. The model sees only what the app has when the request arrives.

| Missing part found | Share | 95% interval |
|---|---|---|
| **Right type of part in the top three** | **{pct(kind_right / n)}** | {interval(kind_right, n)} |
| Exact reference, first suggestion | {pct(top[1] / n)} | {interval(top[1], n)} |
| **Exact reference in the top three, what the app shows** | **{pct(top[3] / n)}** | {interval(top[3], n)} |
| Exact reference in the top five | {pct(top[5] / n)} | {interval(top[5], n)} |

The type is the catalogue's own family: compressor, regulator, pump and so on, {len({r['famille'] for r in B.catalogue.values()})} in all. It is the easier question: for {pct(few_types)} of these visits, the history of that fault on that machine type and brand holds three types or fewer. And the right type with another reference may not fit. So we always give both figures.

## Against simpler ways

| Way of choosing three parts | Right type of part | Exact reference |
|---|---|---|
| Three at random among the parts used on that brand | | {pct(chance)} |
| The brand's three most used parts | {pct(kind_brand3)} | {pct(brand3)} |
| The three most used on that machine type and brand | {pct(kind_type3)} | {pct(type3)} |
| **Our model** | **{pct(kind_right / n)}** | **{pct(top[3] / n)}** |

The whole van kit of 2019, {len(kit)} references, holds the exact part {pct(in_kit)} of the time.

## Why not 90% on the exact reference?

Because this data does not say which one it is. The fault points to a compressor; almost nothing we have points to one compressor of that brand over another.

| Attempt | Exact reference in the top three |
|---|---|
| Our model | {pct(top[3] / n)} |
| The best of {len(tried)} variants, chosen on March to May: machine model, that machine's past repairs, other weights (`analysis/compare_variants.py`) | {pct(tried[0][1])} |
| Told the real fault and every part used in the 24 months, future included, except the visit's own | {pct(limit)} |

The last row could not exist in real life, and it is only {100 * (limit - top[3] / n):.1f} points better. This is an estimate of the limit with the fields we tried, not a proof. The next step is better data, such as the exact reference fitted in each machine, not a bigger model.

## Against other kinds of AI

Same breakdowns, same information, three parts each. Run `python3 analysis/compare_models.py`.

| Model | Visits | Missing part found | Ours on the same visits |
|---|---|---|---|
| Neural network, {nn['weights']:,} weights, average of {len(nn['rates'])} runs | {nn['exam']:,} | {pct(sum(nn['rates']) / len(nn['rates']))} | {pct(nn['ours'])} |
| Claude Haiku 5.5 with the catalogue only | {alone['answered']} | {share(alone, 'right')} | {share(alone, 'ours')} |
| Claude Haiku 5.5 with up to 120 past breakdowns of that machine type and brand | {history['answered']} | {share(history, 'right')} | {share(history, 'ours')} |

**We do not claim to beat them.** The neural network is level with ours, inside the margin of error. Claude with the past breakdowns is a little behind, but on {history['answered']} of {history['asked']} visits (we stopped at our spending limit) and by {history['only_ours'] - history['only_llm']} visits, which is not conclusive. We tried one small network ({nn['tried']} shapes, chosen on earlier months), one LLM and one prompt.

What it does show: **Brévane's own history makes the difference**, and a bigger model adds little on this data. At equal accuracy we chose the one that is free to run, needs no outside service and can show the visits behind each answer.

## Is it really learning?

| Check | Result | What it means |
|---|---|---|
| Same model, taught with the parts shuffled between breakdowns of the same brand | {pct(control)} | Its advantage disappears, so it comes from the link between fault and part |
| Visits whose sentence it had never read for that machine type | {pct(new_right / len(new)) if new else 'none'} of {len(new):,} | 95% interval {interval(new_right, len(new))}. Compare with {pct(top[3] / n)} on all visits: new sentences cost it little or nothing here, though these are still synthetic |
| Learning month by month over 24 months | {pct(sum(m['right'] for m in learning.months[-6:]) / n)} against {pct(sum(m['stopped'][3] for m in learning.months[-6:]) / n)} if it had stopped after 3 months | Each month is answered before it is learned (`app/learning.py`) |

## Do the odds on screen come true?

All {len(recent):,} breakdowns of June to November, with or without a part.

| The app says | On average | It happened | Suggestions |
|---|---|---|---|
{rows([(f"{100 * lo:.0f} to {100 * hi:.0f}%" if hi < 1 else f"{100 * lo:.0f}% or more", pct(total[i][0] / total[i][2]), pct(total[i][1] / total[i][2]), f"{total[i][2]:,}") for i, (lo, hi) in enumerate(bands) if total[i][2]])}

## Does it know when it may be wrong?

| Reliability shown | Missing part found, June to November | Visits |
|---|---|---|
{rows([(level.capitalize(), pct(a / b), f"{b:,}") for level, (a, b) in trust.items()])}

## Where it works better and worse

| Site | Visits | Found |
|---|---|---|
{rows([(g, f"{k:,}", pct(r / k)) for g, k, r in sites])}

| Machine | Visits | Found |
|---|---|---|
{rows([(g, f"{k:,}", pct(r / k)) for g, k, r in kinds])}

## What it does not do

- **It does not diagnose.** {pct(sum(c.part is None for c in recent) / len(recent))} of breakdowns need no part, and it cannot tell which ones. The technician decides.
- **The data is synthetic** and its sentences repeat. Real customers write worse, so expect less until it learns from them.
- **Finding the part is not having it.** Only half of the parts it gets right are in the site's own warehouse ([evidence.md](evidence.md)). That is why the app also looks in vans and at the other site.
- **Lyon counts only the job sheets that name the machine**, about half of them.
- **Repairs with several parts are not tested.** The app learns every part a repair used, each once. But no report in the history names more than one, so we cannot measure how well it predicts pairs.
"""
(learning.B.DATA.parent / "docs" / "model.md").write_text(text)
print(text)
print(f"One prediction: {ms:.2f} ms")
