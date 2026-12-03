"""Smoke tests for crossing-red-team: the campaign's core assertions
hold (a race produces exactly one decision; a restart keeps containment
and loses the queue; the laundering contrast is recorded)."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..",
                                "experiments"))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "src"))

import run_experiments as rt


def test_race_exactly_one_decision():
    rt.R = {}
    rt.attack_race(trials=5)
    assert rt.R["race"]["exactly_one_decision"] == 5
    assert rt.R["race"]["double_decisions"] == 0


def test_restart_predictions():
    rt.R = {}
    rt.attack_restart()
    r = rt.R["restart"]
    assert r["containment_survived"] is True
    assert r["pending_gates_after_restart"] == 0


def test_laundering_contrast_recorded():
    rt.R = {}
    rt.attack_laundering()
    assert "honest baselines" in rt.R["laundering"]
    assert "laundered baselines" in rt.R["laundering"]
