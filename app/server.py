"""Serves the three screens and the JSON API. Standard library only.

    python3 app/server.py        then open port 8000 in the browser
"""
import json
import os
import re
import threading
from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import core
import export
import learning
import report
from app.scenarios import snapshot
from app import kit as van_kit
from app.live_state import State

state = None

STATIC = Path(__file__).resolve().parent / "static"
TYPES = {".html": "text/html; charset=utf-8", ".css": "text/css; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".svg": "image/svg+xml"}


def get(path, query):
    if path == "/api/meta":
        return dict(core.meta(), ai=report.status()["available"])
    if path == "/api/customers":
        return core.search(query["q"][0]) if "q" in query else core.examples()
    if m := re.fullmatch(r"/api/customers/([^/]+)", path):
        return core.customer_view(m[1])
    if path == "/api/office":
        return dict(core.office(), export={site: len(export.ready(core.requests, site)) for site in ("PARIS", "LYON")})
    if path == "/api/learning":
        return learning.view(core.requests)
    if path == "/api/technicians":
        return core.technicians()
    if m := re.fullmatch(r"/api/technicians/([^/]+)/day", path):
        return core.day_of(m[1])
    if m := re.fullmatch(r"/api/requests/([^/]+)", path):
        return core.view(core.requests[m[1]], full=True)
    raise KeyError(path)


def post(path, body):
    result = _change(path, body)
    if state is not None and path not in ("/api/understand", "/api/dispatch"):
        state.save()
    return result


def _change(path, body):
    if path == "/api/availability":
        core.live.availability(body["tech"], body["day"], body["absent"] is True)
        return dict(ok=True)
    if path == "/api/dispatch":
        if "cap" in body:
            if body["cap"] not in (0, 2, 5, 8, None):
                raise ValueError("Invalid margin")
            core.live.cap = body["cap"]
        if "auto" in body:
            core.live.auto = body["auto"] is True
        return dict(auto=core.live.auto)
    if path == "/api/follow":
        return core.follow_up(body["kind"], body["id"])
    if path == "/api/requests":
        req = core.create(body["customer"], body["machine"], body.get("code"), body.get("text", ""), body.get("priority", "P2"),
                          body.get("days", []), body.get("slots", []), body.get("by", "customer"))
        if body.get("read_by") == "ai" and req["code"]:
            core._note("ai", "read_symptom", req, code=req["code"])
        return core.view(req, full=True)
    m = re.fullmatch(r"/api/requests/([^/]+)/(\w+)", path)
    if not m:
        raise KeyError(path)
    req, action = core.requests[m[1]], m[2]
    if action == "assign":
        core.assign(req, body["tech"], body["day"], body["slot"], body.get("replace") is True, body.get("owner"), body.get("consent"))
    elif action == "cancel":
        core.live.cancel(req)
    elif action == "receive":
        core.live.receive(req, body["ref"])
    elif action == "delay":
        if body.get("tech") != req["tech"]:
            raise ValueError("Technician changed")
        core.live.delay(req, body["minutes"])
    elif action == "parts":
        core.load(req, body["ref"])
    elif action == "reserve":
        core.reserve(req, body["on"])
    elif action == "travel":
        core.travel(req, body["action"], body.get("minutes", core.USUAL_TRIP_MIN), body.get("tech"))
    elif action == "close":
        core.close(req, body["outcome"], [(p["ref"], p.get("qty", 1)) for p in body.get("parts", [])], body["minutes"], body.get("text", ""), body.get("checks", []))
    elif action == "confirm":
        core.confirm(req, body["works"])
    elif action == "invoice":  # with parts and minutes it corrects one visit; empty, it approves
        if "parts" in body:
            core.correct(req, body["visit"], body["minutes"], [(p["ref"], p.get("qty", 1)) for p in body["parts"]])
        else:
            core.approve(req)
    elif action == "paid":
        core.paid(req)
    else:
        raise KeyError(path)
    return core.view(req, full=True)


def understand(machine, text):
    """The fault behind the customer's words: our classifier when it knows them all, otherwise the AI model. The customer sees it before sending."""
    with core.lock:
        code, sure = core.understand(machine, text)
        kind, faults = core.B.machines[machine]["type"], core.faults(machine)
    if not sure:
        result = report.symptom(text, kind, faults)  # waits for the network
        if result["ok"]:
            return dict(code=result["code"], by="ai")
    return dict(code=code, by="code")


def read_report(rid, text):
    """Keep only the latest proposal for the same on-site visit."""
    with core.lock:
        req = core.requests[rid]
        if req["status"] != "on_site":
            return dict(ok=False, reason="stale_report")
        visit = len(req["visits"])
        revision = req.get("report_revision", 0) + 1
        req["report_revision"] = revision
        machine = dict(core.B.machines.get(req["machine"]) or {})
        likely = [ref for ref, _ in core.likely_parts(req)] + req["loaded"]
    result = report.read(text, machine, core.B.catalogue, likely)  # waits for the network, so the other screens must not wait for it
    if result["ok"]:
        with core.lock:
            if (req["status"] != "on_site" or len(req["visits"]) != visit
                    or req["report_revision"] != revision):
                return dict(ok=False, reason="stale_report")
            core.heard(req, result)
            core._note("ai", "read_report", req)
    return result


class Handler(BaseHTTPRequestHandler):
    def _send(self, status, body, kind="application/json; charset=utf-8", download=None, compressed=False):
        self.send_response(status)
        self.send_header("Content-Type", kind)
        if compressed:
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if download:
            self.send_header("Content-Disposition", f'attachment; filename="{download}"')
        self.end_headers()
        self.wfile.write(body)

    def _api(self, work, lock=True):
        try:
            with core.lock if lock else nullcontext():
                result = work()
            self._send(200, json.dumps(result, ensure_ascii=False).encode())
        except KeyError as e:
            self._send(404, json.dumps(dict(error=f"not found: {e}")).encode())
        except (ValueError, TypeError) as e:
            self._send(400, json.dumps(dict(error=str(e))).encode())

    def do_GET(self):
        url = urlparse(self.path)
        if url.path == "/api/scenarios":
            # The replay uses only the historical export. Never hold the live request lock here.
            compress = "gzip" in [s.strip() for s in self.headers.get("Accept-Encoding", "").split(",")]
            try:
                payload = snapshot(compress)
            except ValueError as exc:
                return self._send(422, json.dumps(dict(error=str(exc))).encode())
            return self._send(200, payload, compressed=compress)
        if url.path == "/api/kit":
            # Historical data only, computed once: no need for the live request lock.
            return self._api(van_kit.proposal, lock=False)
        if m := re.fullmatch(r"/api/export/(paris|lyon)", url.path):
            with core.lock:
                name, body = export.invoices(core.requests, m[1].upper(), core.NOW.date(), core.B.machines)
            return self._send(200, body, "text/csv; charset=utf-8", download=name)
        if url.path.startswith("/api/"):
            return self._api(lambda: get(url.path, parse_qs(url.query)))
        name = "index.html" if url.path == "/" else url.path.lstrip("/")
        file = (STATIC / name).resolve()
        if STATIC in file.parents and file.is_file():
            return self._send(200, file.read_bytes(), TYPES.get(file.suffix, "application/octet-stream"))
        self._send(404, b"Not found", "text/plain")

    def do_POST(self):
        size = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(size) or b"{}")
        path = urlparse(self.path).path
        if m := re.fullmatch(r"/api/requests/([^/]+)/report", path):
            return self._api(lambda: read_report(m[1], body.get("text", "")), lock=False)
        if path == "/api/understand":
            return self._api(lambda: understand(body["machine"], body.get("text", "")), lock=False)
        self._api(lambda: post(path, body))

    def log_message(self, *args):
        pass


if __name__ == "__main__":
    learning.start()
    van_kit.proposal()  # 1-2 s once, so the office's van kit card opens at once
    threading.Thread(target=snapshot, args=(True,), daemon=True).start()  # about 25 s once on Render, so Compare opens at once
    state = State(core, os.environ.get("SITOT_STATE", core.ROOT / ".sitot" / "live.json"))
    state.restore()
    port = int(os.environ.get("PORT", 8000))
    print(f"Ready on port {port}: {len(core.requests)} scheduled visits, models trained on {core.TRAINED_ON:,} breakdowns", flush=True)
    ThreadingHTTPServer.request_queue_size = 128  # Python allows 5 waiting connections: a few people opening the app at once got a blank page
    ThreadingHTTPServer((os.environ.get("SITOT_HOST", "0.0.0.0"), port), Handler).serve_forever()
