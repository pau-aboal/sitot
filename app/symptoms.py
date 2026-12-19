"""Turns what the customer writes into one of Brévane's 13 fault codes.

A small word-count classifier (naive Bayes) trained on past requests that already carry a code.
The machine type counts as one more word. No AI model is called.
"""
import math
import re
import unicodedata
from collections import Counter, defaultdict


def words(text):
    text = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if not unicodedata.combining(c))
    return set(re.findall(r"[a-z0-9]{3,}", text))


class SymptomClassifier:
    def __init__(self):
        self.count = Counter()
        self.word = defaultdict(Counter)

    def learn(self, text, kind, code):
        self.count[code] += 1
        for w in words(text) | {"type:" + kind}:
            self.word[code][w] += 1

    def _scores(self, text, kind):
        total = sum(self.count.values())
        seen = words(text) | {"type:" + kind}
        return {code: math.log(self.count[code] / total) + sum(
            math.log((self.word[code][w] + 0.3) / (self.count[code] + 1)) for w in seen) for code in self.count}

    def classify(self, text, kind):
        scores = self._scores(text, kind)
        return max(scores, key=scores.get)

    def guess(self, text, kind):
        """(code, its probability, whether every word was seen in past requests)."""
        scores = self._scores(text, kind)
        best = max(scores, key=scores.get)
        known = all(any(seen[w] for seen in self.word.values()) for w in words(text))
        return best, 1 / sum(math.exp(s - scores[best]) for s in scores.values()), known
