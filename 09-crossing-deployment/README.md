# crossing-deployment

**Episode 6: the platform, production-shaped — the Episode 5 fix list, applied and re-measured.**

The v2 crossing-service (in `07-crossing-service`'s package) carries the campaign's fixes:

- **Persistence** — registry, baselines, gate queue, hash chain, and window state write through to a JSON state file on every mutation (atomic replace) and reload on boot. The Ep 5 restart test, re-run: 73 pending gates survive, the chain continues at 828 entries and verifies, and the first post-restart crossing executes with no re-arm.
- **Crossing receipts** — every crossing appends a compact chain entry, executed, held, or blocked: the ledger is a census, not only a charge sheet (726 receipts for 726 stream events).
- **Window budgets** — per-agent trailing-window budgets across runs. The quiet exfiltration, re-run: 786,000 bytes execute, the seventh slice is held ("window egress budget … exceeds budget 1,048,576"). The ceiling skim is held at run 5 — the stream had already spent 60 of the day's 100 records, which is what a shared budget means.
- **Semantic validation** — kinds are an enum; counts are non-negative integers; violations answer 400.

The demo also runs a 600-crossing soak (p50 28.6 ms, p95 122.5 ms, ~24 crossings/s with write-through persistence on one small machine — the persistence design's cost, stated) and the ROI worksheet against Episode 1's business case, every line labelled MEASURED, ASSUMED, or CLIENT-CLAIM.

## Run

```bash
python3 09-crossing-deployment/demo.py
pytest 09-crossing-deployment/tests/
```

Results: [results/results.md](results/results.md)
