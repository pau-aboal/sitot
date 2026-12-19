"""Which parts a breakdown will probably need, learned from past visits.

It counts how often each part was used for a (symptom, machine type, brand). When that exact
combination has little history it leans on (symptom, brand) and then on the brand alone.
There is no AI model here, only counts, so every suggestion traces back to past visits.
"""
from collections import Counter, defaultdict
from threading import RLock


class PartsModel:
    def __init__(self, strength=8):
        self._lock = RLock()
        self._confirmed = {}
        self.strength = strength  # visits a narrow level needs before it outweighs the broader one
        self.used = [defaultdict(Counter) for _ in range(3)]
        self.seen = [Counter() for _ in range(3)]
        self.needed = [Counter() for _ in range(3)]  # breakdowns that needed some part: one each, even if they used several

    def __deepcopy__(self, memo):
        from copy import deepcopy
        clone = type(self)(self.strength)
        with self._lock:
            for field in ("seen", "needed", "used", "_confirmed"):
                setattr(clone, field, deepcopy(getattr(self, field), memo))
        return clone

    @staticmethod
    def _levels(symptom, kind, brand):
        return (symptom, kind, brand), (symptom, brand), (brand,)

    def learn(self, symptom, kind, brand, *parts):
        """Add one finished breakdown with every part it needed. None, or nothing, when it needed no part."""
        self._record(symptom, kind, brand, {p for p in parts if p})

    def forget(self, symptom, kind, brand, *parts):
        """Take back one breakdown added with learn(), as if it had never been there."""
        self._record(symptom, kind, brand, {p for p in parts if p}, -1)

    def _record(self, symptom, kind, brand, parts, n=1):
        with self._lock:
            for level, key in enumerate(self._levels(symptom, kind, brand)):
                self._count(self.seen[level], key, n)
                if parts:
                    self._count(self.needed[level], key, n)
                for part in parts:
                    self._count(self.used[level][key], part, n)

    @staticmethod
    def _count(counts, item, n):
        counts[item] += n
        if counts[item] <= 0:
            del counts[item]

    def confirm(self, visit_id, symptom, kind, brand, parts):
        """One confirmed breakdown, counting each reference once. Retries are local to this instance."""
        if not visit_id or isinstance(parts, str):
            raise ValueError("Provide a visit ID and a list of part references")
        refs = tuple(sorted(set(parts)))
        if any(not isinstance(ref, str) or not ref.strip() for ref in refs):
            raise ValueError("Invalid part reference")
        case = (symptom, kind, brand, refs)
        with self._lock:
            if visit_id in self._confirmed:
                if self._confirmed[visit_id] != case:
                    raise ValueError("Visit already confirmed with different details")
                return dict(applied=False, before=None, after=self.suggest(symptom, kind, brand))
            before = self.suggest(symptom, kind, brand)
            self._record(*case)
            self._confirmed[visit_id] = case
            return dict(applied=True, before=before, after=self.suggest(symptom, kind, brand))

    def suggest(self, symptom, kind, brand, top=3):
        """Most likely parts as (reference, share of similar past breakdowns that needed it)."""
        with self._lock:
            return self._rank(symptom, kind, brand, top)

    def _rank(self, symptom, kind, brand, top):
        keys = self._levels(symptom, kind, brand)
        candidates = set().union(*(self.used[level][key] for level, key in enumerate(keys)))
        scored = []
        for part in candidates:
            p = 0.0
            for level in (2, 1, 0):  # from broad to narrow
                p = (self.used[level][keys[level]][part] + self.strength * p) / (self.seen[level][keys[level]] + self.strength)
            scored.append((part, p))
        return sorted(scored, key=lambda x: (-x[1], x[0]))[:top]

    def no_part(self, symptom, kind, brand):
        """Share of similar past breakdowns that needed no part. Not one minus the odds: a breakdown with two parts is in both."""
        p = 0.0
        with self._lock:
            for level, key in reversed(list(enumerate(self._levels(symptom, kind, brand)))):  # from broad to narrow, as in suggest()
                p = (self.needed[level][key] + self.strength * p) / (self.seen[level][key] + self.strength)
        return 1 - p

    def trust(self, symptom, kind, brand):
        """How far to trust the three suggestions: (level, similar past breakdowns that needed a part).

        The share of the odds that the top 3 hold, lowered when few similar cases are known. On its own this number is
        too optimistic, so it only sorts breakdowns into levels; what each level is worth is measured in app/learning.py.
        The two cuts are the quarters of the exams of June 2025 to May 2026.
        """
        odds = [p for _, p in self.suggest(symptom, kind, brand, 999)]
        cases = self.needed[0][(symptom, kind, brand)]
        score = sum(odds[:3]) / sum(odds) * cases / (cases + 5) if odds else 0
        return "high" if score >= 0.67 else "medium" if score >= 0.46 else "low", cases
