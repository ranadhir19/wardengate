# wardengate

Six general-purpose, open implementations of governed agent operations — the concepts behind
running autonomous agents safely in production: improve them, advise on their architecture,
consult experts, twin workers without surveillance, watch them at runtime, and govern their
delivery.

Each application is a complete, runnable system: a Python library (`src/governed_agents/`),
a demo with measured results, and a passing test suite. Everything is deterministic and
seeded — re-running reproduces every number. Standard library plus numpy/scipy/matplotlib only.

## Watch it built

The systems in this repo are built and measured on camera at **[The Architect's AI Workshop](https://www.youtube.com/@ArchitectsAIWorkshop)** — *first principles on the whiteboard, built live in the editor, measured honestly.* Browse the episodes: [youtube.com/@ArchitectsAIWorkshop/videos](https://www.youtube.com/@ArchitectsAIWorkshop/videos)

Episodes from this repo:

- [The Circuit Breaker Every AI Agent Needs](https://youtu.be/VFYAUkWT3X0) — agent-sentinel
- [The AI Twin Agreed 96% of the Time. It Wasn't Trusted.](https://youtu.be/YwwQeoyB-U4) — work-twin
- [0.217 to 0.960 in 7 Rounds: The Critic-Gated Loop That Caught Its Own Drift](https://youtu.be/FxIdHCGD4iA) — improvement-loop
- [It Scored 7.67 and Could Not Score: A Review Board of Agents Rejects Its Own Top Pick](https://youtu.be/BE8UQObgXrc) — architecture-board
- [It Posted F1 0.810 on Recall It Could Not Miss — and Training Made Its Verdict Worse](https://youtu.be/k5gihs90CEQ) — expert-council
- [Two Saved, One Refused: The Production Project Had No URL Anyone Could Open](https://youtu.be/x8fL0WRffls) — design-registry

The governed enterprise agent platform is also Series 1 of the channel, built end to end: [Ep 1 — Why Your Company Won't Let You Ship AI Agents](https://youtu.be/9dTXRng7Ipk) · [Ep 2 — AI Agent Architecture: One Design, Three Clouds](https://youtu.be/5NTGNU2S73U)

| # | Application | What it does | Headline result |
|---|-------------|--------------|-----------------|
| 01 | [improvement-loop](01-improvement-loop/) | Autonomous critic-gated improvement loop for long-running agents: propose → critique → diagnose → revise, with self-healing, safe checkpoints and explicit termination | 0.217 → 0.960 in 7 iterations; fault recovered, drift re-aligned |
| 02 | [architecture-board](02-architecture-board/) | Multi-agent architecture advisory board: 5 specialists, 44-pattern catalogue, design critic, policy compliance, ADR output | Critic caught a retrieval-only pick for a scoring task; optimiser fixed it |
| 03 | [expert-council](03-expert-council/) | Orchestrated 8-expert reference system: merit verdicts on 6 dimensions, continuous cultivation, knowledge-graph Q&A | Routing F1 0.810; all experts Practitioner → Senior in 3 cycles |
| 04 | [work-twin](04-work-twin/) | Principal-split worker twin: discretion measured not asserted, shadow mode, L0–L5 autonomy ladder | Planted discretion recovered; both leakage traps caught; 0.963 shadow agreement |
| 05 | [agent-sentinel](05-agent-sentinel/) | Runtime security for agents: contracts, detect-only scoring, human gates, reversible containment, continuous evals | 1.00 detection on 8 finding types; 0 FP on 720 clean events |
| 06 | [design-registry](06-design-registry/) | Design-to-delivery governance registry: one record per project, strict validation, completeness, reachability probes | Bad saves refused with actionable messages; corrupt store degrades gracefully |
| 07 | [crossing-service](07-crossing-service/) | The governed crossing as a service: authenticated HTTP boundary, role-checked verbs, approval inbox, ledger + meter read APIs | 726 events crossed over HTTP; 3 rogue holds denied, borderline hold approved, probe blocked 409 |
| 08 | [crossing-red-team](08-crossing-red-team/) | The Ep 5 campaign against the crossing: auth matrix, malformed payloads, approver races, flood, restart, baseline laundering, quiet-exfiltration hunt | Race 20/20 single decision; laundering washes out volume_spike only; 3.93 MB quiet exfil, zero findings (per-run accounting blind spot) |
| 09 | [crossing-deployment](09-crossing-deployment/) | Ep 6 production shape: persistence, crossing receipts, window budgets, semantic validation, soak + ROI worksheet | Restart: 73 gates + 828-entry chain survive; quiet exfil held at slice 7; ~24 crossings/s with persistence on |

## Quick start

```bash
pip install -e .
PYTHONPATH=src python3 examples/01_improvement_loop_demo.py
```

Each application also runs standalone from its own directory — see its README.

## Design principles

- **General, not branded.** These are open implementations of widely-applicable concepts.
- **Measured, not asserted.** Every claim carries a seeded experiment behind it.
- **Deterministic.** Same seed, same numbers, on any machine.
- **Honest limits.** Each README documents what its simulations do not prove.

## License

MIT — see [LICENSE](LICENSE).
