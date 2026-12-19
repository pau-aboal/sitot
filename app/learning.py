"""The learning loop, replayed on Brévane's own 24 months.

Every month works like a school year: first the models answer that month's breakdowns without having seen them,
and only then they learn from what the technicians found. Next to the model that keeps learning run others that
stopped early, so the screen can show what the loop is worth.

The exam is the hard case: visits where the technician left without fixing because a part was missing and the report
names it. The models only get what the app has when the request arrives: the customer's words, the machine type and
its brand. A hit means the missing part was among the three suggested.

Nothing here is stored or written by hand: it is worked out from data/ each time the server starts.

    python3 app/learning.py      prints every month
"""
import csv
import sys
import threading
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from analysis import brevane as B  # noqa: E402  (by this name, as the rest of app/: another name loads every table twice)
from parts import PartsModel  # noqa: E402
from symptoms import SymptomClassifier  # noqa: E402

WARM_UP = 6           # months before the trust levels start to count: until then every case is new
LEVELS = ("high", "medium", "low")
STOPS = (1, 3, 12)  # months of learning after which each comparison model stops
PARIS, LYON = "interventions/interventions_idf.csv", "interventions/interventions_lyon.csv"
Case = namedtuple("Case", "month id source text kind brand code part stalled")
months = []         # one result per month, filled while the replay runs
state = dict(total=0, error=None)


def _rows(path):
    """Row by row, not the whole table: the free server has 512 MB."""
    with open(B.DATA / path, encoding="utf-8-sig", newline="") as f:
        yield from csv.DictReader(f, delimiter=";" if path == LYON else ",")


def _case(source, vid, on, machine, text, code, outcome, report):
    m = B.machines.get(machine)
    if not m or not on:
        return None
    # No report in data/ names more than one part, so the exam has one answer
    part = next((sys.intern(p) for p in B.PART_REF.findall(report.upper()) if p in B.catalogue), None)
    return Case(f"{on:%Y-%m}", vid, source, sys.intern(text), m["type"], m["marque"], code if code not in ("", "AUTRE") else None, part,
                part is not None and outcome == "piece_a_commander")


def _cases():
    """Finished breakdowns on a known machine, both sites, by month."""
    for r in _rows(PARIS):
        if r["type"] == "depannage" and r["statut"] == "terminee":
            yield _case(PARIS, r["intervention_id"], B.day(r["debut_intervention"]), r["equipement_id"], r["symptome_client"], r["code_panne"], r["resultat"], r["compte_rendu"])
    for r in _rows(LYON):
        if r["Type"] == "DEP" and r["Etat"] == "TERMINEE":
            yield _case(LYON, r["N° bon"], B.day(r["Date interv"]) or B.day(r["Date demande"]), r["Matériel"], r["Panne signalée"], "", r["Résultat"].replace(" ", "_"), r["Observations"])


class Learner:
    """The app's two models together: words to fault code, then fault code to parts."""

    def __init__(self):
        self.words, self.parts = SymptomClassifier(), PartsModel()
        self._forget()

    def _forget(self):
        self._codes, self._answers, self._levels = {}, {}, {}

    def code(self, text, kind):
        if (text, kind) not in self._codes:
            self._codes[text, kind] = self.words.classify(text, kind) if self.words.count else None
        return self._codes[text, kind]

    def answer(self, c):
        key = (self.code(c.text, c.kind), c.kind, c.brand)
        if key not in self._answers:
            self._answers[key] = self.parts.suggest(*key, 3)
        return self._answers[key]

    def right(self, c):
        return any(ref == c.part for ref, _ in self.answer(c))

    def level(self, c):
        key = (self.code(c.text, c.kind), c.kind, c.brand)
        if key not in self._levels:
            self._levels[key] = self.parts.trust(*key)[0]
        return self._levels[key]

    def learn(self, batch):
        for c in batch:
            if c.code:
                self.words.learn(c.text, c.kind, c.code)
        self._forget()
        for c in batch:
            self.parts.learn(c.code or self.code(c.text, c.kind), c.kind, c.brand, c.part)
        self._answers, self._levels = {}, {}


def _example(c, learner, stopped):
    return dict(id=c.id, source=c.source, text=c.text, kind=c.kind, brand=c.brand, code=learner.code(c.text, c.kind), part=c.part, right=learner.right(c),
                guesses=[dict(ref=ref, p=round(p, 4)) for ref, p in learner.answer(c)], stopped=[ref for ref, _ in stopped.answer(c)])


def replay():
    """Fills `months`. Each one is the exam of that month followed by its lesson."""
    by_month = {}
    for c in filter(None, _cases()):
        by_month.setdefault(c.month, []).append(c)
    state["total"] = len(by_month)
    learner, stopped, learned = Learner(), {k: Learner() for k in STOPS}, 0
    for i, month in enumerate(sorted(by_month)):
        batch = by_month.pop(month)
        exam = [c for c in batch if c.stalled]
        kept = [c for c in exam if learner.right(c) and not stopped[3].right(c)]  # right only because it kept learning
        found = kept + [c for c in exam if learner.right(c) and stopped[3].right(c)]
        missed = [c for c in exam if not learner.right(c)]
        trust = {level: [0, 0] for level in LEVELS}  # right answers and exams at each level of trust
        for c in exam if i >= WARM_UP else ():
            trust[learner.level(c)][0] += learner.right(c)
            trust[learner.level(c)][1] += 1
        result = dict(month=month, trust=trust, before=learned, exam=len(exam), right=sum(map(learner.right, exam)),
                      stopped={k: sum(map(s.right, exam)) for k, s in stopped.items()},
                      examples=[_example(c, learner, stopped[3]) for c in found[:2] + missed[:1]])
        learner.learn(batch)
        for k, s in stopped.items():
            if i < k:
                s.learn(batch)
        learned += len(batch)
        months.append(dict(result, learned=len(batch), after=learned))


def record(level, rows=None):
    """Right answers and exams at this level of trust, over the months given or all of them."""
    rows = months if rows is None else rows
    return sum(m["trust"][level][0] for m in rows), sum(m["trust"][level][1] for m in rows)


def reliability(model, symptom, kind, brand):
    """The level of trust of one suggestion and how often that level was right in the exams. None until the replay ends."""
    if not symptom or not state["total"] or len(months) < state["total"]:
        return None
    level, cases = model.trust(symptom, kind, brand)
    right, exams = record(level)
    return dict(level=level, cases=cases, right=right, exams=exams)


def start():
    """Runs the replay behind the other screens, so the server answers from the first second."""
    def run():
        try:
            replay()
        except Exception as e:  # the screen says it instead of waiting forever
            state["error"] = f"{type(e).__name__}: {e}"
    threading.Thread(target=run, daemon=True).start()


def view(requests):
    """The replay so far, and what the live models have learned from visits closed in the app, or forgotten when the repair failed or a return visit used other parts."""
    live = [dict(id=r["id"], site=r["site"], kind=B.machines[r["machine"]]["type"], brand=B.machines[r["machine"]]["marque"], code=r["code"],
                 parts=list(dict.fromkeys(p["ref"] for p in v["used"])), learned=v["forgotten"] if v["learned"] is None else v["learned"], forgotten=v["learned"] is None, failed=v.get("failed", False), back=v["kind"] == "revisite")
            for r in requests.values() for v in r["visits"] if v["learned"] or (v["learned"] is None and v.get("forgotten"))]
    done = list(months)
    trust = [dict(level=level, before=record(level, done[:-6]), last=record(level, done[-6:])) for level in LEVELS]
    return dict(months=done, live=live, trust=trust, **state)


if __name__ == "__main__":
    import resource
    import time
    t = time.time()
    replay()
    for m in months:
        rate = lambda n: f"{100 * n / m['exam']:5.1f}%"
        print(m["month"], f"{m['before']:6,} known", f"{m['exam']:4} in the exam", "keeps learning", rate(m["right"]), *[f"| stopped at {k}: {rate(n)}" for k, n in m["stopped"].items()])
    last = months[-6:]
    total = sum(m["exam"] for m in last)
    print(f"Last six months, {total:,} visits: keeps learning {100 * sum(m['right'] for m in last) / total:.1f}%", *[f"| stopped at {k}: {100 * sum(m['stopped'][k] for m in last) / total:.1f}%" for k in STOPS])
    for level in LEVELS:
        (a, b), (c, d) = record(level, months[:-6]), record(level, last)
        print(f"Trust {level:6}: {100 * a / b:.1f}% of {b:,} before | {100 * c / d:.1f}% of {d:,} in the last six months")
    print(f"{time.time() - t:.1f} s, peak memory {resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20:.0f} MB on macOS")
