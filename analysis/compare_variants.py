"""Can more detail push our parts model further? 48 variants of it, chosen on earlier months.

    python3 analysis/compare_variants.py

They add the machine's model and its own past repairs, give more weight to breakdowns that stopped for a missing part,
and change how much a narrow level leans on a broader one. The winner is the best one on March to May 2026; only then
do we look at its score on the exam, June to November. analysis/model_card.py puts both in docs/model.md.
"""
from collections import Counter, defaultdict
from itertools import product

from compare_models import frozen, load
import brevane as B
import learning

WEIGHTS, STRENGTHS = (1, 3, 10, 100), (3, 8, 25)  # weight of a breakdown that stopped for a part; visits a level needs
LEVELS = {"as in the app": (0, 1, 2), "+ machine model": (0, 1, 2, 3), "+ that machine's past": (0, 1, 2, 4), "+ both": (0, 1, 2, 3, 4)}


def variants(cases):
    """[(share right on March to May, share right on the exam, description)], the best on March to May first."""
    machine = {r["intervention_id"]: r["equipement_id"] for r in learning._rows(learning.PARIS)} | {r["N° bon"]: r["Matériel"] for r in learning._rows(learning.LYON)}
    scores = defaultdict(list)
    for start, end in (("2026-03", "2026-06"), ("2026-06", "2027-01")):
        base = frozen(cases, start)

        def keys(c):
            fault, m = base.code(c.text, c.kind), machine[c.id]
            return (c.brand,), (fault, c.brand), (fault, c.kind, c.brand), (fault, c.kind, c.brand, B.machines[m]["modele"]), (fault, m)

        past = [(c, keys(c)) for c in cases if c.part and c.month < start]
        exam = [(c, keys(c)) for c in cases if c.stalled and start <= c.month < end]
        for weight in WEIGHTS:
            used, seen = [defaultdict(Counter) for _ in range(5)], [Counter() for _ in range(5)]
            for c, ks in past:
                for level, key in enumerate(ks):
                    used[level][key][c.part] += weight if c.stalled else 1
                    seen[level][key] += weight if c.stalled else 1
            for (name, levels), strength in product(LEVELS.items(), STRENGTHS):
                lean, right = strength * weight ** .5, 0
                for c, ks in exam:
                    odds = {}
                    for part in set().union(*(used[i][ks[i]] for i in levels if ks[i] in used[i])):
                        p = 0.0
                        for i in levels:
                            p = (used[i][ks[i]][part] + lean * p) / (seen[i][ks[i]] + lean)
                        odds[part] = p
                    right += c.part in sorted(odds, key=lambda part: (-odds[part], part))[:3]
                scores[f"{name}, weight {weight}, strength {strength}"].append(right / len(exam))
    return sorted(((*s, name) for name, s in scores.items()), reverse=True)


if __name__ == "__main__":
    for earlier, exam, name in variants(load()):
        print(f"{100 * earlier:.1f}% March to May   {100 * exam:.1f}% exam   {name}")
