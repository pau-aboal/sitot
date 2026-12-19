"""One live decision at a time, under the server's existing request lock."""
from collections import Counter
from copy import copy
from datetime import date, datetime, timedelta

from app.dispatch import COLD, slot_window

PENDING = ("received", "waiting_part")
ACTIVE = ("on_site", "on_the_way")


class Live:
    def __init__(self, core):
        self.c = core
        self.auto = False
        self.cap = None
        self.spent = Counter()
        self.absent = set()
        self.deliveries = Counter()

    def blocked(self):
        blocks = {(t, day): [(datetime.combine(day, datetime.min.time()), datetime.combine(day, datetime.max.time()))]
                  for t, day in self.absent}
        for r in self.c.requests.values():
            if r["status"] in ACTIVE and r.get("delay"):
                start, end = slot_window(r["day"], r["slot"])
                blocks.setdefault((r["tech"], r["day"]), []).append((end, end + timedelta(minutes=r["delay"])))
        return blocks

    def conflicts(self):
        blocks = self.blocked()
        return [r for r in self.c.requests.values() if r["status"] == "assigned" and
                self.overlaps(blocks, r["tech"], r["day"], r["slot"])]

    @staticmethod
    def overlaps(blocks, tech, day, slot):
        if (tech, day) not in blocks:
            return False
        start, end = slot_window(day, slot)
        return any(start < b and end > a for a, b in blocks[tech, day])

    def delay(self, req, minutes):
        if req["status"] != "on_site" or minutes not in (0, 15, 30, 45, 60):
            raise ValueError("Invalid delay")
        req["delay"] = minutes
        self.c._note("technician", "delay", req, minutes=minutes)

    def availability(self, tech, on, absent):
        day = date.fromisoformat(on)
        if day not in self.c.DAYS or tech not in self.c.dispatcher.techs:
            raise ValueError("Invalid technician or day")
        if absent:
            self.absent.add((tech, day))
        else:
            self.absent.discard((tech, day))

    def cancel(self, r):
        if r["source"] != "app" or r["status"] not in (*PENDING, "assigned") or r["visits"] or r["loaded"]:
            raise ValueError("Cannot cancel this visit")
        if r["tech"]:
            self.c.dispatcher.unbook(r["tech"], r["day"], r["slot"], r["id"])
        r.update(tech=None, day=None, slot=None, hold=None, pickup=None, status="cancelled")
        self.c._note("customer", "cancelled", r)

    def receive(self, r, ref):
        if not ref or ref not in self.c.B.catalogue or ref != r["need"] or r["status"] != "waiting_part" or r.get("received_ref") == ref:
            raise ValueError("No matching delivery expected")
        self.deliveries[r["site"], ref] += 1
        r["received_ref"] = ref
        self.c._note("office", "received_part", r, part=ref)

    def stock(self, request=None, seeded=True):
        """One unit per known need. Protect seeded jobs first, never promise a remote transfer."""
        d = self.c.dispatcher
        taken = self.spent.copy()
        for r in self.c.requests.values():
            if r is not request and r.get("hold"):
                taken[r["hold"]["owner"], r["hold"]["ref"]] += 1
            # A unit the office reserved from a warehouse (core.reserve) left core.warehouse, not dispatcher.stock:
            # count it here. One reserved from a van already left dispatcher.van.
            owner = (r.get("reserved") or (None, None))[1]
            if r is not request and owner in self.c.DEPOTS:
                taken[owner, r["reserved"][0]] += 1
        taken.subtract(self.deliveries)
        if not seeded:
            return taken
        for r in self.c.requests.values():
            if (r is request or r.get("hold") or r.get("reserved") or not r["need"] or not r["tech"]
                    or r["status"] not in ("assigned", *ACTIVE)):
                continue
            ref, tech = r["need"], r["tech"]
            owner = tech if d.van[tech].get(ref, 0) > taken[tech, ref] else r["site"]
            taken[owner, ref] += 1
        return taken

    def limit(self, pool, engine, site):
        """Apply the office margin to a site's day, compared with the cheapest insertion that day."""
        if self.cap is None:
            return pool
        allowed = {}
        for day in {o["day"] for o in pool}:
            extra = [o["km"] for o in pool if o["day"] == day and o["km"] is not None]
            if not extra:
                continue
            distance = sum(engine.day_plan(t, day)["km"] for t, info in engine.techs.items()
                           if info["site"] == site)
            allowed[day] = min(extra) + (distance + min(extra)) * self.cap / 100
        return [o for o in pool if o["km"] is not None and o["km"] <= allowed[o["day"]] + 1e-6]

    def choices(self, req, replace=False):
        c = self.c
        q = c._for_dispatch(req)
        days = [d for d in c.DAYS if not req["days"] or d in req["days"]]
        if replace:
            days, q["slots"] = [req["day"]], [req["slot"]]
        blocks = self.blocked()
        taken = self.stock(req)
        engine = copy(c.dispatcher)
        # Reuse the same constraints inside the emergency fallback and its replacement search.
        engine.busy = lambda t, day, slot: (c.dispatcher.busy(t, day, slot)
                                           or self.overlaps(blocks, t, day, slot))
        # Work with net inventory without changing the source counts or live bookings.
        engine.van = {t: {p: n - taken[t, p] for p, n in engine.van[t].items()} for t in engine.techs}
        engine.stock = {s: {p: n - taken[s, p] for p, n in items.items()} for s, items in engine.stock.items()}
        # Only a confirmed part creates a mandatory stop. Predictions are advisory.
        q["local_only"] = True
        q["part_ready"] = not req["need"]
        options = engine.candidates(q, days, top=None, now=c.NOW, all_slots=True)
        kind = c.B.machines.get(req["machine"], {}).get("type")
        ref = req["need"]
        valid = []
        for o in options:
            t = o["tech"]
            pickup = o["pickup"]
            owner = None
            if ref:
                if engine.van[t].get(ref, 0) > 0:
                    owner = t
                elif pickup and not pickup["peer"]:
                    owner = req["site"]
                else:
                    continue
            o.update(hold=dict(owner=owner, ref=ref) if owner else None,
                     match=bool(kind and (kind in COLD) == engine.techs[t]["cold"]),
                     same=t == q["origin_tech"], level=engine.techs[t]["level"])
            valid.append(o)
        punctual = [o for o in valid if o["on_time"]]
        pool = self.limit(punctual or valid, engine, req["site"]) if not replace else (punctual or valid)
        # A P1 may displace only a still-unstarted, unprepared P3. No move without consent.
        if not replace and not punctual and req["priority"] == "P1" and not ref:
            moves = []
            for option in engine.proposals(q, c.DAYS, top=len(engine.techs), now=c.NOW):
                move = option.get("move")
                if not move or option["day"] not in days:
                    continue
                other = c.requests[move["id"]]
                tech = option["tech"]
                if (other["status"] != "assigned" or other["priority"] != "P3" or other["loaded"]
                        or other.get("hold") or other["need"] or other["tech"] != tech
                        or (other["days"] and move["day"] not in other["days"])
                        or self.overlaps(blocks, tech, option["day"], option["slot"])
                        or self.overlaps(blocks, tech, move["day"], move["slot"])):
                    continue
                if other["source"] == "app" or other["plan"]:
                    deadline, _ = c.promised(other["requested"], other["plan"], "P3")
                    if slot_window(move["day"], move["slot"])[1] > deadline:
                        continue
                move.update(day=move["day"].isoformat(), name=c.customers[other["client"]]["name"])
                option.update(day=option["day"].isoformat(), hold=None, level=engine.techs[tech]["level"],
                              match=bool(kind and (kind in COLD) == engine.techs[tech]["cold"]),
                              same=False, strategies=["move"])
                moves.append(option)
            if moves:
                return moves[:3]
        if not pool:
            return []
        best = pool[0]
        short = min(pool, key=lambda o: (o["km"] is None, o["km"] or 0, -o["score"]))
        first = next((o for o in pool if o["same"]), None)
        ranked = [("balanced", best), ("short", short)]
        if first:
            ranked.append(("same", first))
        ranked.extend(("other", o) for o in pool)
        results = []
        for strategy, o in ranked:
            duplicate = next((p for p in results if p["tech"] == o["tech"] and
                              p["day"] == o["day"].isoformat() and p["slot"] == o["slot"]), None)
            if duplicate:
                if strategy != "other":
                    duplicate["strategies"].append(strategy)
                continue
            if strategy == "other" and any(p["tech"] == o["tech"] for p in results):
                continue
            results.append(dict(o, day=o["day"].isoformat(), strategies=[strategy]))
            if len(results) == 3:
                break
        return results

    def assign(self, req, tech, day, slot, replace=False, expected=None, automatic=False, consent=None):
        c = self.c
        if replace:
            if req not in self.conflicts() or req["loaded"]:
                raise ValueError("Visit is no longer movable")
        elif req["status"] not in PENDING:
            raise ValueError("Visit already assigned")
        chosen = next((o for o in self.choices(req, replace) if
                       (o["tech"], o["day"], o["slot"]) == (tech, day, slot)), None)
        if not chosen or (expected is not None and (chosen["hold"] or {}).get("owner", "") != expected):
            raise ValueError("Schedule or stock changed")
        move = chosen.get("move")
        if move:
            if consent != [move["id"], move["day"], move["slot"]]:
                raise ValueError("Confirm the exact replacement visit with the customer")
            other = c.requests[move["id"]]
            c.dispatcher.unbook(tech, other["day"], other["slot"], other["id"])
            other.update(day=date.fromisoformat(move["day"]), slot=move["slot"])
            self.book(other)
            c._note("office", "rescheduled", other, day=move["day"], slot=move["slot"])
        elif consent:
            raise ValueError("Schedule changed")
        if replace:
            c.dispatcher.unbook(req["tech"], req["day"], req["slot"], req["id"])
        on = date.fromisoformat(day)
        req.update(tech=tech, day=on, slot=slot, status="assigned", eta=None, hold=chosen["hold"],
                   pickup=chosen["pickup"], delay=0, automatic=automatic)
        self.book(req)
        c._note("office", "reassigned" if replace else "assigned", req, tech_id=tech, tech=chosen["name"], automatic=automatic)

    def book(self, r):
        self.c.dispatcher.book(r["tech"], r["day"], r["slot"], dict(
            id=r["id"], client=r["client"], label=self.c.customers[r["client"]]["name"], source=r["source"],
            priority=r["priority"], machine=r["machine"], pickup=r.get("pickup"), type=r["kind"],
            status="planifiee" if r["status"] == "assigned" else "en_cours"))

    def try_auto(self, req):
        if (not self.auto or req["priority"] == "P1" or req["code"] not in self.c.classifier.count
                or req["status"] not in PENDING):
            return
        top = self.c.likely_parts(req)
        for o in self.choices(req):
            if not (o["on_time"] and o["match"] and o["km"] is not None and not o["pickup"]):
                continue
            if top:
                ref = top[0][0]
                if self.c.dispatcher.van[o["tech"]].get(ref, 0) <= self.stock(req)[o["tech"], ref]:
                    continue
            self.assign(req, o["tech"], o["day"], o["slot"], automatic=True)
            return

    def office(self):
        return dict(auto=self.auto, cap=self.cap, absent=[[t, day.isoformat()] for t, day in sorted(self.absent)],
                    workers={t: x["name"] for t, x in self.c.dispatcher.techs.items()}, conflicts=[
            dict(id=r["id"], absent=(r["tech"], r["day"]) in self.absent, name=self.c.customers[r["client"]]["name"], tech=self.c.dispatcher.techs[r["tech"]]["name"],
                 day=r["day"].isoformat(), slot=r["slot"], options=[] if r["loaded"] else self.choices(r, True))
            for r in self.conflicts()])

    def finish(self, req, used, fixed):
        hold = req.pop("hold", None)
        if hold and fixed and any(ref == hold["ref"] and qty > 0 for ref, qty in used):
            self.spent[hold["owner"], hold["ref"]] += 1
        req.update(pickup=None, delay=0, loaded=[], received_ref=None)
