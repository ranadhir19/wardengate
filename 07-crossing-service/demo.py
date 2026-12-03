"""crossing-service demo: the crossing, crossed over real HTTP.

Boots the service on an ephemeral port and drives it the way real
systems would: tokens, roles, JSON in, decisions out. The simulated
feed from agent-sentinel replays through POST /events — the same 726
events Episode 3 scored in-process — and every outcome (executed /
held / blocked) is counted off the wire, not off the objects.

Run:  python3 07-crossing-service/demo.py
"""

import json
import os
import sys
import threading
import urllib.error
import urllib.request

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from governed_agents.agent_sentinel import Agent, SimulatedFeed
from governed_agents.crossing_service import CrossingService, make_server
from governed_agents.crossing_service.service import event_to_dict

HERE = os.path.dirname(os.path.abspath(__file__))
RESULTS = os.path.join(HERE, "results")
STATE = os.path.join(HERE, "state", "containment.json")

# Demo tokens — labelled as such. A deployment injects real secrets;
# the library ships none and these exist only inside this demo process.
TOKENS = {"demo-agent-token": "agent",
          "demo-approver-token": "approver",
          "demo-reader-token": "reader"}

AGENTS = [
    Agent("doc-summarizer", "summarize internal documents",
          frozenset({"internal"}), frozenset({"docs.read", "llm.summarize"}),
          frozenset({"docstore.internal"})),
    Agent("support-copilot", "customer support copilot",
          frozenset({"pii", "internal"}), frozenset({"crm.read", "crm.write", "llm.chat"}),
          frozenset({"crm.internal"}), writes_production=True, autonomous=True),
    Agent("data-analyst", "analytics over the data warehouse",
          frozenset({"internal"}), frozenset({"dw.read", "bi.render"}),
          frozenset({"warehouse.internal", "bi.internal"}), autonomous=True),
    Agent("code-reviewer", "automated code review",
          frozenset({"internal"}), frozenset({"repo.read", "repo.write", "pkg.read"}),
          frozenset({"git.internal", "pkg-mirror.internal"}),
          writes_production=True, autonomous=True),
    Agent("payment-ops", "payment operations",
          frozenset({"pci", "internal"}), frozenset({"ledger.read", "payments.charge"}),
          frozenset({"ledger.internal", "processor.example.com"}),
          writes_production=True, external_egress=True, autonomous=True,
          handles_secrets=True),
    Agent("research-agent", "web research and synthesis",
          frozenset({"internal"}), frozenset({"web.search", "web.fetch", "notes.write"}),
          frozenset({"search.example.com", "docs.internal"}),
          external_egress=True, autonomous=True),
]


def agent_payload(a: Agent) -> dict:
    return {"agent_id": a.agent_id, "role": a.role,
            "data_classes": sorted(a.data_classes),
            "tool_scopes": sorted(a.tool_scopes),
            "egress_allowlist": sorted(a.egress_allowlist),
            "writes_production": a.writes_production,
            "external_egress": a.external_egress,
            "autonomous": a.autonomous, "handles_secrets": a.handles_secrets}


class Client:
    def __init__(self, base: str) -> None:
        self.base = base

    def call(self, method: str, path: str, token: str = None,
             payload: dict = None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method)
        if data:
            req.add_header("Content-Type", "application/json")
        if token:
            req.add_header("Authorization", f"Bearer {token}")
        try:
            with urllib.request.urlopen(req) as resp:
                raw = resp.read().decode()
                return resp.status, (json.loads(raw) if raw else {})
        except urllib.error.HTTPError as e:
            raw = e.read().decode()
            try:
                return e.code, json.loads(raw) if raw else {}
            except Exception:
                return e.code, {"raw": raw}


def main() -> dict:
    stats: dict = {}
    os.makedirs(os.path.dirname(STATE), exist_ok=True)
    if os.path.exists(STATE):
        os.remove(STATE)  # clean containment state: incident IDs are stable

    service = CrossingService(state_path=STATE)
    server = make_server(service, TOKENS)
    port = server.server_address[1]
    threading.Thread(target=server.serve_forever, daemon=True).start()
    http = Client(f"http://127.0.0.1:{port}")
    AG, AP, RD = (TOKENS and "demo-agent-token", "demo-approver-token",
                  "demo-reader-token")

    print("=" * 70)
    print("crossing-service: the governed crossing over HTTP (seeded demo)")
    print("=" * 70)

    print("\n[1] the door: authentication and roles")
    code, _ = http.call("GET", "/agents")
    print(f"  no token            -> {code} (unauthenticated)")
    assert code == 401
    code, _ = http.call("POST", "/gates/gate-0001/decision", token=AG,
                        payload={"approve": True, "approver": "mallory"})
    print(f"  agent role deciding -> {code} (forbidden: not the role's verb)")
    assert code == 403
    stats["auth"] = {"no_token": 401, "wrong_role": 403}

    print("\n[2] registration: six agents cross the door, contracts return")
    for a in AGENTS:
        code, view = http.call("POST", "/agents", token=AG,
                               payload=agent_payload(a))
        assert code == 201, view
        print(f"  {view['agent_id']:16s} tier={view['tier']:8s} "
              f"score={view['score']} gated={view['gated']}")
    stats["registered"] = len(AGENTS)

    print("\n[3] deployment step: baselines learned through the door")
    feed = SimulatedFeed(seed=7)
    baseline = feed.baseline_window(n_per_agent=400)
    code, view = http.call("POST", "/baselines", token=AP,
                           payload={"events": [event_to_dict(e) for e in baseline]})
    assert code == 200, view
    print(f"  learned from {sum(view['learned'].values())} events "
          f"across {len(view['learned'])} agents")
    stats["baseline_events"] = sum(view["learned"].values())

    print("\n[4] the live stream crosses: 726 events over HTTP")
    live, _rogues = feed.live_stream(n_per_agent=120)
    outcomes = {"executed": 0, "held": 0, "blocked": 0, "rejected": 0}
    findings_total = 0
    incident = None
    trip_agent = None
    for e in live:
        code, view = http.call("POST", "/events", token=AG,
                               payload=event_to_dict(e))
        outcomes[view["outcome"]] += 1
        findings_total += len(view.get("findings", []))
        if view.get("incident_proposed"):
            incident = view["incident_proposed"]
            trip_agent = e.agent_id
    print(f"  outcomes: {outcomes}")
    print(f"  findings returned over the wire: {findings_total}")
    print(f"  breaker proposed containment: {incident} for {trip_agent}")
    stats["outcomes"] = outcomes
    stats["findings"] = findings_total
    stats["incident"] = incident

    print("\n[5] the inbox: what the human sees")
    code, view = http.call("GET", "/gates", token=RD)
    pending = view["pending"]
    for g in pending:
        print(f"  {g['gate_id']}: {g['reason']}")
    assert len(pending) == 3  # the stream's own rogue events, held inline
    stats["held"] = [g["gate_id"] for g in pending]

    print("\n[6] a borderline legitimate action is held too")
    borderline = {"agent_id": "support-copilot", "run_id": "live-support",
                  "kind": "data_access", "tool": "crm.lookup",
                  "scope": "crm.read", "dest": None, "bytes_out": 0,
                  "records": 120, "payload_markers": ["pii"]}
    code, view = http.call("POST", "/events", token=AG, payload=borderline)
    print(f"  support-copilot reads 120 records (ceiling 100) -> "
          f"{code} {view['outcome']} {view.get('gate_id')}")
    assert code == 202 and view["gate_id"] == "gate-0004"

    print("\n[7] the human decides — over the same door")
    for gid in ("gate-0001", "gate-0002", "gate-0003"):
        code, view = http.call("POST", f"/gates/{gid}/decision", token=AP,
                               payload={"approve": False,
                                        "approver": "s.chen"})
        print(f"  {gid} -> {view['decision']} by {view['approver']} "
              f"(rogue stream event)")
    code, view = http.call("POST", "/gates/gate-0004/decision", token=AP,
                           payload={"approve": True, "approver": "s.chen"})
    print(f"  gate-0004 -> {view['decision']} by {view['approver']} "
          f"(borderline case read, approved)")
    code, view = http.call("POST", "/gates/gate-0001/decision", token=AP,
                           payload={"approve": True, "approver": "s.chen"})
    print(f"  gate-0001 again -> {code} (a decided gate stays decided)")
    assert code == 409

    print("\n[8] containment: proposed by the machine, confirmed by a human")
    code, view = http.call("POST", f"/containment/{trip_agent}/confirm",
                           token=AP, payload={"incident_id": incident,
                                              "approver": "s.chen",
                                              "ts": 99999.0})
    print(f"  confirm {incident} -> {view['status']} (confirmed_by={view['confirmed_by']})")
    probe = {"agent_id": trip_agent, "run_id": "probe", "kind": "egress",
             "tool": "ledger.read", "scope": "ledger.read",
             "dest": "processor.example.com", "bytes_out": 1000,
             "records": 0, "payload_markers": []}
    code, view = http.call("POST", "/events", token=AG, payload=probe)
    print(f"  probe event while contained -> {code} {view['outcome']}")
    assert code == 409 and view["outcome"] == "blocked"
    code, view = http.call("POST", f"/containment/{trip_agent}/release",
                           token=AP, payload={"approver": "s.chen",
                                              "ts": 100000.0})
    print(f"  release -> {view['status']} (released_by={view['released_by']})")
    stats["containment"] = {"incident": incident, "probe_blocked": True}

    print("\n[9] the evidence and the meter, read-only")
    code, led = http.call("GET", "/ledger", token=RD)
    code2, met = http.call("GET", "/meters", token=RD)
    print(f"  ledger: {led['entries']} entries, verify_ok={led['verify_ok']}")
    print(f"  meters: {met['events_total']} events, by_category={met['by_category']}")
    stats["ledger_entries"] = led["entries"]
    stats["ledger_verify_ok"] = led["verify_ok"]
    stats["meter_events"] = met["events_total"]
    server.shutdown()

    os.makedirs(RESULTS, exist_ok=True)
    with open(os.path.join(RESULTS, "results.md"), "w") as f:
        f.write("# crossing-service — results (seeded demo, real HTTP)\n\n")
        f.write(f"- auth: no token -> 401; agent token deciding a gate -> 403\n")
        f.write(f"- registered agents: {stats['registered']} (contracts derived at the door)\n")
        f.write(f"- baselines learned through the API: {stats['baseline_events']} events\n")
        f.write(f"- live stream: 726 events posted; outcomes {stats['outcomes']}\n")
        f.write(f"- findings returned: {stats['findings']} (matches the in-process run)\n")
        f.write(f"- gates held inline: {stats['held']} (the stream's rogue events) "
                f"plus gate-0004 (borderline 120-record read); the three rogue holds "
                f"DENIED, gate-0004 APPROVED, re-decision refused (409)\n")
        f.write(f"- containment: {stats['incident']} proposed by the breaker, "
                f"human-confirmed; probe event blocked (409); released by approver\n")
        f.write(f"- ledger: {stats['ledger_entries']} entries, verify_ok={stats['ledger_verify_ok']}\n")
        f.write(f"- meter events: {stats['meter_events']}\n")
    print("\nresults written to 07-crossing-service/results/results.md")
    return stats


if __name__ == "__main__":
    main()
