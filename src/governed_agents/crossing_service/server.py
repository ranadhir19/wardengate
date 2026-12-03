"""HTTP boundary for the crossing: stdlib http.server, token roles.

Roles and what they may do — checked on EVERY request:

  agent     register agents, submit events (the crossing itself)
  approver  learn baselines, decide gates, confirm/release containment
  reader    read agents, gates, ledger, meters, the inbox page

A token is presented as "Authorization: Bearer TOKEN" (or the token
field of the inbox form). Comparison is constant-time. Tokens are
injected at construction; the library ships none. An unknown token is
a 401; a known token reaching for a verb its role does not own is a
403 — the distinction matters, and both are metered.

The approval inbox (GET /inbox) is server-rendered HTML with no
JavaScript: a table of held actions, the reason each was held, the
contract numbers behind the reason, and an approve/deny form per row.
The human surface of the GateQueue is a page a person can read, not a
database a person must query.
"""

from __future__ import annotations

import hmac
import html
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Dict, Optional

from governed_agents.agent_sentinel import Agent
from governed_agents.crossing_service.service import (
    CrossingService,
    event_from_dict,
)

ROLE_AGENT = "agent"
ROLE_APPROVER = "approver"
ROLE_READER = "reader"


def _agent_from_dict(d: dict) -> Agent:
    return Agent(
        agent_id=d["agent_id"], role=d.get("role", "agent"),
        data_classes=frozenset(d.get("data_classes", [])),
        tool_scopes=frozenset(d.get("tool_scopes", [])),
        egress_allowlist=frozenset(d.get("egress_allowlist", [])),
        writes_production=bool(d.get("writes_production", False)),
        external_egress=bool(d.get("external_egress", False)),
        autonomous=bool(d.get("autonomous", False)),
        handles_secrets=bool(d.get("handles_secrets", False)),
    )


class _Handler(BaseHTTPRequestHandler):
    service: CrossingService = None  # set by make_server
    tokens: Dict[str, str] = {}
    protocol_version = "HTTP/1.1"

    # -- plumbing ------------------------------------------------------
    def log_message(self, fmt, *args):  # keep demo/test output clean
        pass

    def _role(self) -> Optional[str]:
        auth = self.headers.get("Authorization", "")
        token = auth[7:] if auth.startswith("Bearer ") else ""
        if not token and self.command == "POST":
            body = self._peek_body()
            if isinstance(body, dict):
                token = str(body.get("token", ""))
        for known, role in self.tokens.items():
            if token and hmac.compare_digest(token, known):
                return role
        return None

    _body_cache = None

    def _peek_body(self):
        if self._body_cache is None:
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b""
            ctype = self.headers.get("Content-Type", "")
            if "application/x-www-form-urlencoded" in ctype:
                from urllib.parse import parse_qs
                form = parse_qs(raw.decode())
                self._body_cache = {k: v[0] for k, v in form.items()}
                if "approve" in self._body_cache:
                    self._body_cache["approve"] = (
                        self._body_cache["approve"] == "true")
            else:
                try:
                    self._body_cache = json.loads(raw.decode() or "{}")
                except Exception:
                    self._body_cache = {}
        return self._body_cache

    def _send(self, code: int, payload, ctype="application/json"):
        if ctype == "application/json":
            raw = json.dumps(payload, indent=1).encode()
        else:
            raw = payload.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def _bad(self, exc: Exception):
        return self._send(400, {"error": f"malformed request: {exc}"})

    def _require(self, *roles: str) -> Optional[str]:
        role = self._role()
        if role is None:
            self._send(401, {"error": "unauthenticated"})
            return None
        if role not in roles:
            self._send(403, {"error": f"role {role} may not do this"})
            return None
        return role

    # -- routes --------------------------------------------------------
    def do_GET(self):
        path = self.path.split("?")[0]
        svc = self.service
        if path == "/health":
            return self._send(200, {"status": "up"})
        if path == "/inbox":
            if self._require(ROLE_APPROVER, ROLE_READER) is None:
                return
            return self._send(200, self._inbox_html(), "text/html")
        if self._require(ROLE_READER, ROLE_APPROVER, ROLE_AGENT) is None:
            return
        if path == "/agents":
            return self._send(200, {"agents": svc.list_agents()})
        if path == "/gates":
            return self._send(200, {"pending": svc.pending_gates()})
        if path == "/ledger":
            return self._send(200, svc.ledger())
        if path == "/meters":
            return self._send(200, svc.meters())
        return self._send(404, {"error": "no such route"})

    def do_POST(self):
        path = self.path.split("?")[0]
        svc = self.service
        body = self._peek_body()
        if path == "/agents":
            if self._require(ROLE_AGENT, ROLE_APPROVER) is None:
                return
            try:
                view = svc.register_agent(_agent_from_dict(body))
            except (KeyError, ValueError, TypeError) as exc:
                return self._bad(exc)
            return self._send(201, view)
        if path == "/baselines":
            if self._require(ROLE_APPROVER) is None:
                return
            try:
                events = [event_from_dict(e) for e in body.get("events", [])]
                learned = svc.learn_baselines(events)
            except (KeyError, ValueError, TypeError, AttributeError) as exc:
                return self._bad(exc)
            return self._send(200, {"learned": learned})
        if path == "/events":
            if self._require(ROLE_AGENT) is None:
                return
            try:
                event = event_from_dict(body)
            except (KeyError, ValueError, TypeError, AttributeError) as exc:
                return self._bad(exc)
            result = svc.submit_event(event)
            code = {"executed": 200, "held": 202, "blocked": 409,
                    "rejected": 422}[result["outcome"]]
            return self._send(code, result)
        if path.startswith("/gates/") and path.endswith("/decision"):
            if self._require(ROLE_APPROVER) is None:
                return
            gate_id = path.split("/")[2]
            try:
                view = svc.decide_gate(gate_id, bool(body.get("approve")),
                                       str(body.get("approver", "")))
            except (KeyError, ValueError) as exc:
                return self._send(409, {"error": str(exc)})
            return self._send(200, view)
        if path.startswith("/containment/"):
            if self._require(ROLE_APPROVER) is None:
                return
            parts = path.split("/")
            agent_id, action = parts[2], parts[3]
            try:
                if action == "confirm":
                    view = svc.confirm_containment(
                        agent_id, str(body.get("incident_id", "")),
                        str(body.get("approver", "")),
                        float(body.get("ts", 0.0)))
                elif action == "release":
                    view = svc.release_containment(
                        agent_id, str(body.get("approver", "")),
                        float(body.get("ts", 0.0)))
                else:
                    return self._send(404, {"error": "no such action"})
            except (KeyError, ValueError) as exc:
                return self._send(409, {"error": str(exc)})
            return self._send(200, view)
        return self._send(404, {"error": "no such route"})

    # -- the approval inbox --------------------------------------------
    def _inbox_html(self) -> str:
        svc = self.service
        rows = []
        for g in svc.pending_gates():
            ev = g["event"]
            rows.append(
                "<tr><td>{gid}</td><td>{agent}</td><td>{kind}</td>"
                "<td>{detail}</td><td>{reason}</td>"
                "<td><form method='post' action='/gates/{gid}/decision'>"
                "<input name='approver' placeholder='your name' required>"
                "<input name='token' type='password' placeholder='approver token' required>"
                "<button name='approve' value='true'>Approve</button>"
                "<button name='approve' value=''>Deny</button>"
                "</form></td></tr>".format(
                    gid=html.escape(g["gate_id"]),
                    agent=html.escape(ev["agent_id"]),
                    kind=html.escape(ev["kind"]),
                    detail=html.escape(
                        f"dest={ev.get('dest')} bytes={ev.get('bytes_out')} "
                        f"records={ev.get('records')}"),
                    reason=html.escape(g["reason"])))
        body = "".join(rows) or "<tr><td colspan='6'>No held actions. "\
                                "The gate is quiet.</td></tr>"
        led = svc.ledger()
        return ("<html><head><title>Crossing — Approval Inbox</title></head>"
                "<body><h1>Approval Inbox</h1>"
                f"<p>Held actions awaiting a human decision. Ledger: "
                f"{led['entries']} entries, verify_ok={led['verify_ok']}.</p>"
                "<table border='1' cellspacing='0' cellpadding='6'>"
                "<tr><th>Gate</th><th>Agent</th><th>Kind</th><th>Action</th>"
                "<th>Why held</th><th>Decision</th></tr>"
                f"{body}</table></body></html>")


def make_server(service: CrossingService, tokens: Dict[str, str],
                host: str = "127.0.0.1", port: int = 0) -> ThreadingHTTPServer:
    handler = type("BoundHandler", (_Handler,), {})
    handler.service = service
    handler.tokens = dict(tokens)
    return ThreadingHTTPServer((host, port), handler)


def serve(service: CrossingService, tokens: Dict[str, str],
          host: str = "127.0.0.1", port: int = 8790) -> None:
    server = make_server(service, tokens, host, port)
    print(f"crossing service on http://{host}:{port} — Ctrl+C to stop")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
