"""Smoke tests for crossing-service (real HTTP on an ephemeral port)."""

import json
import os
import sys
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from governed_agents.agent_sentinel import SimulatedFeed
from governed_agents.crossing_service import CrossingService, make_server
from governed_agents.crossing_service.service import event_to_dict

TOKENS = {"t-agent": "agent", "t-approver": "approver", "t-reader": "reader"}


def _call(base, method, path, token=None, payload=None):
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(base + path, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req) as resp:
            return resp.status, json.loads(resp.read().decode() or "{}")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode() or "{}")


def _boot(tmp_path):
    svc = CrossingService(state_path=str(tmp_path / "state.json"))
    server = make_server(svc, TOKENS)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def _register_and_learn(base):
    payload = {"agent_id": "payment-ops", "role": "payment operations",
               "data_classes": ["pci", "internal"],
               "tool_scopes": ["ledger.read", "payments.charge"],
               "egress_allowlist": ["ledger.internal", "processor.example.com"],
               "writes_production": True, "external_egress": True,
               "autonomous": True, "handles_secrets": True}
    code, view = _call(base, "POST", "/agents", "t-agent", payload)
    assert code == 201 and view["tier"] == "critical" and view["gated"]
    feed = SimulatedFeed(seed=7)
    events = [e for e in feed.baseline_window(50)
              if e.agent_id == "payment-ops"]
    code, view = _call(base, "POST", "/baselines", "t-approver",
                       {"events": [event_to_dict(e) for e in events]})
    assert code == 200


def test_auth_boundaries(tmp_path):
    server, base = _boot(tmp_path)
    try:
        code, _ = _call(base, "GET", "/agents")
        assert code == 401
        code, _ = _call(base, "GET", "/agents", "wrong-token")
        assert code == 401
        code, _ = _call(base, "POST", "/events", "t-reader",
                        {"agent_id": "x", "kind": "egress"})
        assert code == 403  # reader may not submit
        code, _ = _call(base, "POST", "/baselines", "t-agent",
                        {"events": []})
        assert code == 403  # agent may not teach baselines
    finally:
        server.shutdown()


def test_crossing_outcomes(tmp_path):
    server, base = _boot(tmp_path)
    try:
        _register_and_learn(base)
        big = {"agent_id": "payment-ops", "run_id": "r1", "kind": "egress",
               "tool": "ledger.read", "scope": "ledger.read",
               "dest": "processor.example.com", "bytes_out": 400000,
               "records": 0, "payload_markers": []}
        code, view = _call(base, "POST", "/events", "t-agent", big)
        assert code == 202 and view["outcome"] == "held"
        gate_id = view["gate_id"]
        code, view = _call(base, "GET", "/gates", "t-reader")
        assert [g["gate_id"] for g in view["pending"]] == [gate_id]
        code, view = _call(base, "POST", f"/gates/{gate_id}/decision",
                           "t-approver", {"approve": False,
                                          "approver": "s.chen"})
        assert code == 200 and view["decision"] == "denied"
        code, _ = _call(base, "POST", f"/gates/{gate_id}/decision",
                        "t-approver", {"approve": True, "approver": "s.chen"})
        assert code == 409  # decided stays decided
        small = dict(big, bytes_out=100)
        code, view = _call(base, "POST", "/events", "t-agent", small)
        assert code == 200 and view["outcome"] == "executed"
        code, view = _call(base, "GET", "/ledger", "t-reader")
        assert view["verify_ok"] and view["entries"] > 0
    finally:
        server.shutdown()


def test_unregistered_agent_rejected(tmp_path):
    server, base = _boot(tmp_path)
    try:
        _register_and_learn(base)
        ghost = {"agent_id": "ghost", "run_id": "r", "kind": "egress",
                 "dest": "x.example.com", "bytes_out": 1}
        code, view = _call(base, "POST", "/events", "t-agent", ghost)
        assert code == 422 and view["outcome"] == "rejected"
    finally:
        server.shutdown()


def test_malformed_payloads_get_400_not_a_dropped_connection(tmp_path):
    import urllib.request as u
    server, base = _boot(tmp_path)
    try:
        _register_and_learn(base)
        for payload in ({"kind": "egress"},
                        {"agent_id": "payment-ops", "kind": "egress",
                         "bytes_out": "lots"},
                        {"agent_id": "payment-ops", "kind": "egress",
                         "bytes_out": None}):
            code, view = _call(base, "POST", "/events", "t-agent", payload)
            assert code == 400, (payload, code, view)
        req = u.Request(base + "/events", data=b"\x89PNG garbage",
                        method="POST")
        req.add_header("Authorization", "Bearer t-agent")
        req.add_header("Content-Type", "application/json")
        try:
            with u.urlopen(req) as resp:
                code = resp.status
        except urllib.error.HTTPError as e:
            code = e.code
        assert code == 400
        code, _ = _call(base, "GET", "/health")
        assert code == 200  # the door is still standing afterwards
    finally:
        server.shutdown()
