"""Single-process demo persistence. Only trusted application fields are restored."""
import json
import os
from collections import Counter
from datetime import date, datetime
from pathlib import Path
from tempfile import NamedTemporaryFile


class State:
    def __init__(self, core, path):
        self.core = core
        self.path = Path(path)

    def save(self):
        c = self.core
        records = [{k: v for k, v in r.items() if k != "deadline_"} for r in c.requests.values()]
        payload = dict(version=1, absent=sorted(c.live.absent),
                       deliveries=[[site, ref, n] for (site, ref), n in c.live.deliveries.items()], requests=records, log=c.log, counter=c._counter[0],
                       spent=[[owner, ref, n] for (owner, ref), n in c.live.spent.items()])
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile("w", dir=self.path.parent, delete=False, encoding="utf8") as f:
            json.dump(payload, f, default=lambda v: v.isoformat(), ensure_ascii=False, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(f.name, self.path)

    def restore(self):
        if not self.path.exists():
            return
        c = self.core
        data = json.loads(self.path.read_text(encoding="utf8"))
        if data.get("version") != 1:
            raise ValueError("Unknown dispatch state version")
        c.requests.clear()
        c.dispatcher.booked.clear()
        c.log[:] = data["log"]
        c._counter[0] = data["counter"]
        c.live.spent = Counter({(owner, ref): n for owner, ref, n in data["spent"]})
        c.live.absent = {(t, date.fromisoformat(day)) for t, day in data.get("absent", [])}
        c.live.deliveries = Counter({(site, ref): n for site, ref, n in data.get("deliveries", [])})
        c.live.auto = False
        c.live.cap = None
        for r in data["requests"]:
            for key in ("eta", "requested"):
                if r[key]:
                    r[key] = datetime.fromisoformat(r[key])
            if r["day"]:
                r["day"] = date.fromisoformat(r["day"])
            r["days"] = [date.fromisoformat(d) for d in r["days"]]
            c.requests[r["id"]] = r
            if r["status"] in ("assigned", "on_the_way", "on_site"):
                c.live.book(r)
            m = c.B.machines.get(r["machine"])
            for index, v in enumerate(r["visits"]):
                if v.get("learned") is not None and m:
                    # Replay the same observation as core._learn.
                    c.parts_model.confirm((r["id"], index), r["code"], m["type"], m["marque"],
                                          [p["ref"] for p in v["used"]])
