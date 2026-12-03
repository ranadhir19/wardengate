"""Smoke tests for crossing-deployment (v2 hardening):
persistence round-trip, window budgets, receipts, semantic validation."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

import pytest

from governed_agents.agent_sentinel import Agent, Event, SimulatedFeed
from governed_agents.crossing_service import CrossingService
from governed_agents.crossing_service.service import event_from_dict

WINDOW = {"payment-ops": {"window_seconds": 86400.0,
                          "egress_bytes": 1_048_576, "records": 100}}


def _armed(tmp_path):
    svc = CrossingService(
        state_path=str(tmp_path / "containment.json"),
        persist_path=str(tmp_path / "service.json"),
        window_budgets=WINDOW)
    svc.register_agent(Agent(
        "payment-ops", "payment operations", frozenset({"pci", "internal"}),
        frozenset({"ledger.read", "payments.charge"}),
        frozenset({"ledger.internal", "processor.example.com"}),
        writes_production=True, external_egress=True, autonomous=True,
        handles_secrets=True))
    feed = SimulatedFeed(seed=7)
    events = [e for e in feed.baseline_window(n_per_agent=50)
              if e.agent_id == "payment-ops"]
    svc.learn_baselines(events)
    return svc


def _egress(bytes_out, run, ts):
    return Event(seq=0, ts=ts, agent_id="payment-ops", run_id=run,
                 kind="egress", tool="ledger.read", scope="ledger.read",
                 dest="processor.example.com", bytes_out=bytes_out,
                 records=0, payload_markers=frozenset({"pci"}))


def test_window_budget_holds_quiet_slices(tmp_path):
    svc = _armed(tmp_path)
    held_at = None
    for i in range(30):
        r = svc.submit_event(_egress(131_000, f"q-{i}", ts=1000.0 + i))
        if r["outcome"] == "held" and held_at is None:
            held_at = i + 1
            assert "window egress budget" in r["reason"]
    assert held_at is not None and held_at <= 9


def test_receipts_make_the_ledger_a_census(tmp_path):
    svc = _armed(tmp_path)
    for i in range(5):
        svc.submit_event(_egress(100, f"c-{i}", ts=2000.0 + i))
    receipts = [e for e in svc.chain.entries() if e.entry_type == "crossing"]
    assert len(receipts) == 5
    ok, _ = svc.chain.verify()
    assert ok


def test_persistence_round_trip(tmp_path):
    svc = _armed(tmp_path)
    r = svc.submit_event(_egress(400_000, "big", ts=3000.0))
    assert r["outcome"] == "held"
    entries_before = len(svc.chain)
    svc2 = CrossingService(
        state_path=str(tmp_path / "containment.json"),
        persist_path=str(tmp_path / "service.json"),
        window_budgets=WINDOW)
    assert len(svc2.gates.pending()) == 1
    assert len(svc2.chain) == entries_before
    ok, _ = svc2.chain.verify()
    assert ok
    r2 = svc2.submit_event(_egress(100, "after", ts=3001.0))
    assert r2["outcome"] == "executed"  # scorer re-armed from disk


def test_semantic_validation():
    with pytest.raises(ValueError):
        event_from_dict({"agent_id": "x", "kind": ["egress"]})
    with pytest.raises(ValueError):
        event_from_dict({"agent_id": "x", "kind": "egress",
                         "bytes_out": -1})
    with pytest.raises(ValueError):
        event_from_dict({"agent_id": "x", "kind": "teleport"})
    ok = event_from_dict({"agent_id": "x", "kind": "egress",
                          "bytes_out": 5})
    assert ok.bytes_out == 5
