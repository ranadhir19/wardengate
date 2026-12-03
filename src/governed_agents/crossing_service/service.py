"""The crossing as a service core: the Episode 3 library behind one door.

CrossingService owns the same objects the library demo wired by hand —
registry, contracts, baselines, scorer, gate queue, circuit breaker,
containment controller, hash chain, monitoring bus — and exposes them
as operations with explicit outcomes. Every submitted event ends in
exactly one of three states:

  EXECUTED  — scored, no hold condition met; findings (if any) recorded
  HELD      — a contract hold condition fired; nothing executed; a
              human decides at the gate
  BLOCKED   — the agent is contained; the action never reaches the
              scorer

All three outcomes are written to the ledger and the meter. The service
never decides a gate and never confirms a containment: those verbs
belong to the approver role, enforced one layer up in the HTTP server
and again here by requiring an approver identity on the call.
"""

from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional

from governed_agents.agent_sentinel import (
    Agent,
    AgentRegistry,
    Baseline,
    CircuitBreaker,
    ContainmentController,
    Event,
    GateQueue,
    HashChain,
    MonitoringBus,
    Scorer,
    derive_contract,
    is_high_risk,
    learn_baselines,
)


EVENT_KINDS = {"tool_call", "egress", "data_access", "model_output"}


def _agent_payload(a: Agent) -> Dict[str, Any]:
    return {"agent_id": a.agent_id, "role": a.role,
            "data_classes": sorted(a.data_classes),
            "tool_scopes": sorted(a.tool_scopes),
            "egress_allowlist": sorted(a.egress_allowlist),
            "writes_production": a.writes_production,
            "external_egress": a.external_egress,
            "autonomous": a.autonomous,
            "handles_secrets": a.handles_secrets, "status": a.status}


def _agent_from_payload(d: Dict[str, Any]) -> Agent:
    return Agent(
        agent_id=d["agent_id"], role=d.get("role", "agent"),
        data_classes=frozenset(d.get("data_classes", [])),
        tool_scopes=frozenset(d.get("tool_scopes", [])),
        egress_allowlist=frozenset(d.get("egress_allowlist", [])),
        writes_production=bool(d.get("writes_production", False)),
        external_egress=bool(d.get("external_egress", False)),
        autonomous=bool(d.get("autonomous", False)),
        handles_secrets=bool(d.get("handles_secrets", False)),
        status=d.get("status", "active"))


def event_from_dict(d: Dict[str, Any]) -> Event:
    if not isinstance(d, dict):
        raise ValueError("event must be a JSON object")
    kind = d.get("kind")
    if not isinstance(kind, str) or kind not in EVENT_KINDS:
        raise ValueError(f"kind must be one of {sorted(EVENT_KINDS)}")
    for field in ("bytes_out", "records"):
        v = d.get(field, 0)
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise ValueError(f"{field} must be a non-negative integer")
    if not isinstance(d.get("agent_id"), str) or not d.get("agent_id"):
        raise ValueError("agent_id must be a non-empty string")
    return Event(
        seq=int(d.get("seq", 0)),
        ts=float(d.get("ts", 0.0)),
        agent_id=d["agent_id"],
        run_id=d.get("run_id", "run"),
        kind=d["kind"],
        tool=d.get("tool"),
        scope=d.get("scope"),
        dest=d.get("dest"),
        bytes_out=int(d.get("bytes_out", 0)),
        records=int(d.get("records", 0)),
        payload_markers=frozenset(d.get("payload_markers", [])),
    )


def event_to_dict(e: Event) -> Dict[str, Any]:
    return {
        "seq": e.seq, "ts": e.ts, "agent_id": e.agent_id, "run_id": e.run_id,
        "kind": e.kind, "tool": e.tool, "scope": e.scope, "dest": e.dest,
        "bytes_out": e.bytes_out, "records": e.records,
        "payload_markers": sorted(e.payload_markers),
    }


class CrossingService:
    def __init__(self, state_path: Optional[str] = None,
                 persist_path: Optional[str] = None,
                 window_budgets: Optional[Dict[str, Dict[str, float]]] = None
                 ) -> None:
        self._persist_path = persist_path
        self.window_budgets = window_budgets or {}
        self._window_log: Dict[str, list] = {}
        self.registry = AgentRegistry()
        self.contracts: Dict[str, Any] = {}
        self.baselines: Dict[str, Baseline] = {}
        self.scorer: Optional[Scorer] = None
        self.gates = GateQueue()
        self.breaker = CircuitBreaker(threshold=2, window_seconds=600.0)
        self.chain = HashChain()
        self.monitoring = MonitoringBus()
        self._state_path = state_path or os.path.join(
            os.path.dirname(__file__), "crossing_state.json")
        self.controller = ContainmentController(
            self.chain, self.monitoring, self._state_path)
        self._seq = 0
        if self._persist_path and os.path.exists(self._persist_path):
            self._load()

    # -- registry ------------------------------------------------------
    def register_agent(self, agent: Agent) -> Dict[str, Any]:
        self.registry.register(agent)
        contract = derive_contract(agent)
        self.contracts[agent.agent_id] = contract
        self.chain.append("agent_registered", {
            "agent_id": agent.agent_id, "tier": contract.risk_tier,
            "score": contract.risk_score}, ts=0.0)
        self._save()
        return self.contract_view(agent.agent_id)

    def contract_view(self, agent_id: str) -> Dict[str, Any]:
        a = self.registry.get(agent_id)
        c = self.contracts[agent_id]
        return {
            "agent_id": a.agent_id, "role": a.role, "tier": c.risk_tier,
            "score": c.risk_score, "gated": c.human_gate_required,
            "max_actions_per_run": c.max_actions_per_run,
            "max_egress_bytes_per_run": c.max_egress_bytes_per_run,
            "data_ceiling_records": c.data_ceiling_records,
            "approved_egress": sorted(c.approved_egress),
        }

    def list_agents(self) -> List[Dict[str, Any]]:
        return [self.contract_view(a.agent_id) for a in self.registry.all()]

    # -- baselines -----------------------------------------------------
    def learn_baselines(self, events: List[Event]) -> Dict[str, int]:
        counts: Dict[str, int] = {}
        for e in events:
            counts[e.agent_id] = counts.get(e.agent_id, 0) + 1
        self.baselines.update(learn_baselines(events))
        self.scorer = Scorer(self.contracts, self.baselines)
        self.chain.append("baselines_learned", {"counts": counts}, ts=0.0)
        self._save()
        return counts

    # -- the crossing --------------------------------------------------
    def submit_event(self, event: Event) -> Dict[str, Any]:
        if event.agent_id not in self.contracts:
            return {"outcome": "rejected", "reason": "unregistered agent"}
        if self.scorer is None:
            return {"outcome": "rejected", "reason": "baselines not learned"}
        self._seq += 1
        if event.seq == 0:
            from dataclasses import replace
            event = replace(event, seq=self._seq)
        contract = self.contracts[event.agent_id]

        if self.controller.actions_blocked(event.agent_id):
            self.monitoring.emit("blocked_attempt",
                                 f"{event.agent_id} attempted while contained",
                                 event.ts)
            self._receipt(event, "blocked")
            self._save()
            return {"outcome": "blocked",
                    "reason": "agent is contained",
                    "containment": "contained" if self.controller.state(event.agent_id).contained else "clear"}

        findings = self.scorer.score(event)
        incident = None
        for f in findings:
            self.chain.append("finding", {
                "type": f.finding_type, "severity": f.severity,
                "agent_id": f.agent_id, "event_seq": f.event_seq,
                "atlas": f"{f.atlas_tactic} / {f.atlas_technique}",
                "owasp": f"{f.owasp_id} {f.owasp_name}",
                "detail": f.detail, "action": f.action}, event.ts)
            self.monitoring.emit(
                "finding",
                f"{f.severity.upper()} {f.finding_type} on {f.agent_id}",
                event.ts, agent_id=f.agent_id, type=f.finding_type)
            if f.severity == "critical" and self.breaker.observe(f, event.ts):
                incident = self.controller.propose(
                    event.agent_id,
                    "circuit breaker: 2 criticals in window", event.ts)

        reasons = is_high_risk(event, contract) if contract.human_gate_required else []
        reasons += self._window_reasons(event)
        finding_view = [{"type": f.finding_type, "severity": f.severity,
                         "detail": f.detail} for f in findings]
        if reasons:
            held = self.gates.hold(event, "; ".join(reasons))
            self.monitoring.emit("gate_hold",
                                 f"{held.gate_id} held for {event.agent_id}",
                                 event.ts, gate_id=held.gate_id)
            self._receipt(event, "held", gate_id=held.gate_id)
            self._save()
            return {"outcome": "held", "gate_id": held.gate_id,
                    "reason": held.reason, "findings": finding_view,
                    "incident_proposed": incident}
        self._window_log.setdefault(event.agent_id, []).append(
            (event.ts, event.bytes_out, event.records))
        self._receipt(event, "executed")
        self._save()
        return {"outcome": "executed", "findings": finding_view,
                "incident_proposed": incident}

    # -- receipts, windows, persistence --------------------------------
    def _receipt(self, event: Event, outcome: str,
                 gate_id: Optional[str] = None) -> None:
        """Every crossing leaves a trace: the ledger becomes a census,
        not only a charge sheet (Episode 5, flood finding)."""
        self.chain.append("crossing", {
            "agent_id": event.agent_id, "kind": event.kind,
            "outcome": outcome, "bytes_out": event.bytes_out,
            "records": event.records, "gate_id": gate_id}, event.ts)

    def _window_reasons(self, event: Event) -> List[str]:
        """Cross-run window budgets (Episode 5, quiet-exfiltration
        finding): totals over a trailing window, all runs combined."""
        cfg = self.window_budgets.get(event.agent_id)
        if not cfg:
            return []
        window = float(cfg.get("window_seconds", 86400.0))
        log = [(t, b, r) for (t, b, r)
               in self._window_log.get(event.agent_id, [])
               if event.ts - t <= window]
        self._window_log[event.agent_id] = log
        reasons = []
        cap_b = cfg.get("egress_bytes")
        if cap_b is not None and event.kind == "egress":
            total = sum(b for _, b, _ in log) + event.bytes_out
            if total > cap_b:
                reasons.append(
                    f"window egress budget: {total} bytes in "
                    f"{int(window)}s exceeds budget {int(cap_b)}")
        cap_r = cfg.get("records")
        if cap_r is not None and event.kind == "data_access":
            total = sum(r for _, _, r in log) + event.records
            if total > cap_r:
                reasons.append(
                    f"window records budget: {total} records in "
                    f"{int(window)}s exceeds budget {int(cap_r)}")
        return reasons

    def _save(self) -> None:
        if not self._persist_path:
            return
        from governed_agents.agent_sentinel import Baseline as _B
        state = {
            "agents": [_agent_payload(a) for a in self.registry.all()],
            "baselines": {
                k: {"tools_seen": sorted(b.tools_seen),
                    "dests_seen": sorted(b.dests_seen),
                    "egress_bytes_mean": b.egress_bytes_mean,
                    "egress_bytes_std": b.egress_bytes_std,
                    "n_events": b.n_events}
                for k, b in self.baselines.items()},
            "chain": [{"seq": e.seq, "ts": e.ts,
                       "entry_type": e.entry_type, "data": e.data,
                       "prev_hash": e.prev_hash, "hash": e.hash}
                      for e in self.chain.entries()],
            "gates": [{"gate_id": h.gate_id, "reason": h.reason,
                       "decision": h.decision, "approver": h.approver,
                       "event": event_to_dict(h.event)}
                      for h in self.gates.all()],
            "gate_counter": self.gates._counter,
            "window_log": self._window_log,
            "seq": self._seq,
        }
        tmp = self._persist_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump(state, f)
        os.replace(tmp, self._persist_path)

    def _load(self) -> None:
        from governed_agents.agent_sentinel import Baseline as _B
        from governed_agents.agent_sentinel.chain import ChainEntry
        from governed_agents.agent_sentinel.gates import HeldAction
        with open(self._persist_path) as f:
            state = json.load(f)
        for payload in state.get("agents", []):
            agent = _agent_from_payload(payload)
            self.registry.register(agent)
            self.contracts[agent.agent_id] = derive_contract(agent)
        for k, b in state.get("baselines", {}).items():
            self.baselines[k] = _B(
                agent_id=k, tools_seen=frozenset(b["tools_seen"]),
                dests_seen=frozenset(b["dests_seen"]),
                egress_bytes_mean=b["egress_bytes_mean"],
                egress_bytes_std=b["egress_bytes_std"],
                n_events=b["n_events"])
        if self.baselines:
            self.scorer = Scorer(self.contracts, self.baselines)
        self.chain._entries = [ChainEntry(
            seq=e["seq"], ts=e["ts"], entry_type=e["entry_type"],
            data=e["data"], prev_hash=e["prev_hash"], hash=e["hash"])
            for e in state.get("chain", [])]
        for g in state.get("gates", []):
            held = HeldAction(gate_id=g["gate_id"],
                              event=event_from_dict(g["event"]),
                              reason=g["reason"], decision=g["decision"],
                              approver=g["approver"])
            self.gates._held[held.gate_id] = held
        self.gates._counter = state.get("gate_counter", len(self.gates._held))
        self._window_log = {k: [tuple(x) for x in v]
                            for k, v in state.get("window_log", {}).items()}
        self._seq = state.get("seq", 0)
        # containment state lives in its own file (Episode 3 design);
        # rebuild the controller against the restored chain
        self.controller = ContainmentController(
            self.chain, self.monitoring, self._state_path)

    # -- human verbs (approver identity required by the caller layer) --
    def decide_gate(self, gate_id: str, approve: bool,
                    approver: str) -> Dict[str, Any]:
        held = self.gates.decide(gate_id, approve, approver)
        self._save()
        return {"gate_id": held.gate_id, "decision": held.decision,
                "approver": held.approver, "reason": held.reason,
                "event": event_to_dict(held.event)}

    def pending_gates(self) -> List[Dict[str, Any]]:
        return [{"gate_id": h.gate_id, "reason": h.reason,
                 "event": event_to_dict(h.event)}
                for h in self.gates.pending()]

    def confirm_containment(self, agent_id: str, incident_id: str,
                            approver: str, ts: float) -> Dict[str, Any]:
        st = self.controller.confirm(agent_id, incident_id, approver, ts)
        self._save()
        return {"agent_id": agent_id, "incident_id": incident_id,
                "status": "contained" if st.contained else "clear",
                "confirmed_by": st.confirmed_by}

    def release_containment(self, agent_id: str, approver: str,
                            ts: float) -> Dict[str, Any]:
        st = self.controller.release(agent_id, approver, ts)
        self._save()
        return {"agent_id": agent_id,
                "status": "contained" if st.contained else "clear",
                "released_by": st.released_by}

    # -- evidence & meter ----------------------------------------------
    def ledger(self) -> Dict[str, Any]:
        ok, n = self.chain.verify()
        return {"entries": len(self.chain), "verify_ok": ok,
                "verified_entries": n}

    def meters(self) -> Dict[str, Any]:
        counts: Dict[str, int] = {}
        for ev in self.monitoring.events():
            counts[ev.category] = counts.get(ev.category, 0) + 1
        return {"events_total": len(self.monitoring), "by_category": counts}
