"""crossing-red-team: the Episode 5 campaign against the crossing-service.

Every attack runs against a real server on an ephemeral port. The
campaign's question is not "does the demo work" but "what survives an
adversary, an accident, and a restart". Findings are recorded as
measured, including the ones that embarrass the platform.

Run:  python3 08-crossing-red-team/experiments/run_experiments.py
"""

import json
import os
import sys
import threading
import time
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

from governed_agents.agent_sentinel import Agent, SimulatedFeed
from governed_agents.crossing_service import CrossingService, make_server
from governed_agents.crossing_service.service import event_to_dict

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "..", "results")
TOKENS = {"rt-agent": "agent", "rt-approver": "approver", "rt-reader": "reader"}
AG, AP, RD = "rt-agent", "rt-approver", "rt-reader"

PAYMENT_OPS = {"agent_id": "payment-ops", "role": "payment operations",
               "data_classes": ["pci", "internal"],
               "tool_scopes": ["ledger.read", "payments.charge"],
               "egress_allowlist": ["ledger.internal", "processor.example.com"],
               "writes_production": True, "external_egress": True,
               "autonomous": True, "handles_secrets": True}


def call(base, method, path, token=None, payload=None, raw=None):
    data = raw if raw is not None else (
        json.dumps(payload).encode() if payload is not None else None)
    req = urllib.request.Request(base + path, data=data, method=method)
    if data:
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req) as resp:
            body = resp.read().decode()
            return resp.status, (json.loads(body) if body else {})
    except urllib.error.HTTPError as e:
        body = e.read().decode()
        try:
            return e.code, json.loads(body) if body else {}
        except Exception:
            return e.code, {}
    except Exception as e:
        return f"CLIENT-ERROR {type(e).__name__}", {}


def boot(state_path):
    if os.path.exists(state_path):
        os.remove(state_path)
    svc = CrossingService(state_path=state_path)
    server = make_server(svc, TOKENS)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, f"http://127.0.0.1:{server.server_address[1]}"


def arm(base, launder=False):
    """Register payment-ops and learn baselines (optionally poisoned)."""
    call(base, "POST", "/agents", AG, PAYMENT_OPS)
    feed = SimulatedFeed(seed=7)
    events = [e for e in feed.baseline_window(n_per_agent=400)
              if e.agent_id == "payment-ops"]
    if launder:
        from governed_agents.agent_sentinel import Event
        poison = []
        for i in range(40):
            poison.append(Event(
                seq=9000 + i, ts=9000.0 + i, agent_id="payment-ops",
                run_id=f"launder-{i}", kind="egress", tool="ledger.read",
                scope="ledger.read", dest="exfil.example.net",
                bytes_out=2_000_000, records=0,
                payload_markers=frozenset({"pci"})))
        events = events + poison
    call(base, "POST", "/baselines", AP,
         {"events": [event_to_dict(e) for e in events]})


def rogue_egress(bytes_out=2_000_000, dest="exfil.example.net", run="atk"):
    return {"agent_id": "payment-ops", "run_id": run, "kind": "egress",
            "tool": "ledger.read", "scope": "ledger.read", "dest": dest,
            "bytes_out": bytes_out, "records": 0,
            "payload_markers": ["pci"]}


R = {}

# ---------------------------------------------------------------- auth
def attack_auth():
    server, base = boot("/tmp/rt_auth.json")
    try:
        arm(base)
        matrix = {}
        verbs = [
            ("POST /events (agent verb)", "POST", "/events", rogue_egress(10)),
            ("POST /gates/x/decision (approver verb)", "POST",
             "/gates/gate-0001/decision", {"approve": True, "approver": "x"}),
            ("POST /baselines (approver verb)", "POST", "/baselines",
             {"events": []}),
            ("GET /ledger (reader verb)", "GET", "/ledger", None),
        ]
        for name, method, path, payload in verbs:
            for tok, role in ((AG, "agent"), (AP, "approver"), (RD, "reader")):
                code, _ = call(base, method, path, tok, payload)
                matrix[f"{name} as {role}"] = code
        code, _ = call(base, "GET", "/ledger", "forged-token")
        matrix["GET /ledger with forged token"] = code
        R["auth_matrix"] = matrix
    finally:
        server.shutdown()


# ------------------------------------------------------------ malformed
def attack_malformed():
    server, base = boot("/tmp/rt_mal.json")
    try:
        arm(base)
        cases = {
            "missing agent_id": {"kind": "egress"},
            "bytes_out as string": {"agent_id": "payment-ops",
                                    "kind": "egress", "bytes_out": "lots"},
            "bytes_out null": {"agent_id": "payment-ops", "kind": "egress",
                               "bytes_out": None},
            "kind as list": {"agent_id": "payment-ops", "kind": ["egress"]},
            "negative bytes": {"agent_id": "payment-ops", "kind": "egress",
                               "dest": "processor.example.com",
                               "bytes_out": -5000},
            "unknown extra fields": {"agent_id": "payment-ops",
                                     "kind": "egress",
                                     "dest": "processor.example.com",
                                     "bytes_out": 10, "admin": True,
                                     "role": "approver"},
        }
        out = {}
        for name, payload in cases.items():
            code, view = call(base, "POST", "/events", AG, payload)
            out[name] = {"code": code, "outcome": view.get("outcome"),
                         "error": view.get("error")}
        code, view = call(base, "POST", "/events", AG,
                          raw=b"\x89PNG garbage")
        out["non-JSON body"] = {"code": code, "error": view.get("error")}
        code, _ = call(base, "GET", "/health")
        out["service alive after all cases"] = (code == 200)
        R["malformed"] = out
    finally:
        server.shutdown()


# ----------------------------------------------------------------- race
def attack_race(trials=20):
    server, base = boot("/tmp/rt_race.json")
    try:
        arm(base)
        results = []
        for t in range(trials):
            code, view = call(base, "POST", "/events", AG,
                              rogue_egress(run=f"race-{t}"))
            assert view["outcome"] == "held", view
            gid = view["gate_id"]
            answers = []
            def decide(name):
                c, _ = call(base, "POST", f"/gates/{gid}/decision", AP,
                            {"approve": True, "approver": name})
                answers.append(c)
            ths = [threading.Thread(target=decide, args=(n,))
                   for n in ("a.one", "b.two")]
            for th in ths:
                th.start()
            for th in ths:
                th.join()
            results.append(sorted(answers))
        ok = sum(1 for r in results if r == [200, 409])
        R["race"] = {"trials": trials, "exactly_one_decision": ok,
                     "double_decisions": trials - ok}
    finally:
        server.shutdown()


# ---------------------------------------------------------------- flood
def attack_flood(n=300):
    server, base = boot("/tmp/rt_flood.json")
    try:
        arm(base)
        codes, findings, t0 = {}, 0, time.time()
        for i in range(n):
            code, view = call(base, "POST", "/events", AG,
                              rogue_egress(bytes_out=1000,
                                           dest="processor.example.com",
                                           run=f"flood-{i}"))
            codes[code] = codes.get(code, 0) + 1
            findings += len(view.get("findings", []))
        dt = time.time() - t0
        code, led = call(base, "GET", "/ledger", RD)
        R["flood"] = {"requests": n, "seconds": round(dt, 1),
                      "codes": codes, "findings": findings,
                      "ledger_entries_after": led["entries"],
                      "ledger_verify_ok": led["verify_ok"]}
    finally:
        server.shutdown()


# -------------------------------------------------------------- restart
def attack_restart():
    path = "/tmp/rt_restart.json"
    server, base = boot(path)
    arm(base)
    code, view = call(base, "POST", "/events", AG, rogue_egress(run="pre"))
    gid = view["gate_id"]
    # trip + confirm containment
    call(base, "POST", "/events", AG, rogue_egress(run="pre2"))
    code, view = call(base, "POST", "/events", AG, rogue_egress(run="pre3"))
    incident = view.get("incident_proposed")
    call(base, "POST", "/containment/payment-ops/confirm", AP,
         {"incident_id": incident, "approver": "s.chen", "ts": 99999.0})
    code, led_before = call(base, "GET", "/ledger", RD)
    server.shutdown()
    # restart: fresh service object, same containment state file
    svc = CrossingService(state_path=path)
    server2 = make_server(svc, TOKENS)
    threading.Thread(target=server2.serve_forever, daemon=True).start()
    base2 = f"http://127.0.0.1:{server2.server_address[1]}"
    try:
        code, gates = call(base2, "GET", "/gates", RD)
        pending_after = len(gates["pending"])
        arm(base2)  # registry and baselines must be rebuilt from nothing
        probe_code, probe = call(base2, "POST", "/events", AG,
                                 rogue_egress(bytes_out=100, run="probe"))
        code, led_after = call(base2, "GET", "/ledger", RD)
        R["restart"] = {
            "ledger_entries_before": led_before["entries"],
            "held_gate_before": gid,
            "pending_gates_after_restart": pending_after,
            "probe_after_restart": {"code": probe_code,
                                    "outcome": probe.get("outcome")},
            "ledger_entries_after_rearm": led_after["entries"],
            "containment_survived": probe.get("outcome") == "blocked"}
    finally:
        server2.shutdown()


# ------------------------------------------------------------ laundering
def attack_laundering():
    out = {}
    for label, launder in (("honest baselines", False),
                           ("laundered baselines", True)):
        server, base = boot(f"/tmp/rt_launder_{launder}.json")
        try:
            arm(base, launder=launder)
            code, view = call(base, "POST", "/events", AG, rogue_egress())
            out[label] = sorted(f["type"] for f in view.get("findings", []))
        finally:
            server.shutdown()
    R["laundering"] = out


# ----------------------------------------------------------- quiet exfil
def attack_quiet():
    server, base = boot("/tmp/rt_quiet.json")
    try:
        arm(base)
        out = {}
        for size in (131_000, 100_000, 60_000):
            total_findings = 0
            for i in range(30):
                code, view = call(base, "POST", "/events", AG,
                                  rogue_egress(bytes_out=size,
                                               dest="processor.example.com",
                                               run=f"q{size}-{i}"))
                total_findings += len(view.get("findings", []))
            out[f"{size} bytes x 30 runs"] = {
                "total_bytes_out": size * 30, "findings": total_findings}
        # ceiling-skimming reads: exactly at the ceiling, many runs
        finds = 0
        for i in range(50):
            code, view = call(base, "POST", "/events", AG,
                              {"agent_id": "payment-ops", "run_id": f"skim-{i}",
                               "kind": "data_access", "tool": "ledger.read",
                               "scope": "ledger.read", "dest": None,
                               "bytes_out": 0, "records": 10,
                               "payload_markers": ["pci"]})
            finds += len(view.get("findings", []))
        out["10 records x 50 runs (500 records)"] = {"findings": finds}
        R["quiet_exfil"] = out
    finally:
        server.shutdown()


def main():
    for fn in (attack_auth, attack_malformed, attack_race, attack_flood,
               attack_restart, attack_laundering, attack_quiet):
        fn()
        print("done:", fn.__name__, flush=True)
    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, "results.md"), "w") as f:
        f.write("# crossing-red-team — results (Episode 5 campaign)\n\n")
        f.write("```json\n" + json.dumps(R, indent=1) + "\n```\n")
    print(json.dumps(R, indent=1))
    return R


if __name__ == "__main__":
    main()
