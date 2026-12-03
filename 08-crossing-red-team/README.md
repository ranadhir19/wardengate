# crossing-red-team

**The Episode 5 campaign against the crossing-service: auth matrix, malformed payloads, racing approvers, a flood, a restart, baseline laundering, and the quiet exfiltration hunt.**

Episode 3 reported detection 1.00 on the feed's own rogue set; Episode 4 proved the service faithful on a friendly day. This system asks the unfriendly questions, over real HTTP, and records the answers as measured — including the blind spots:

- the **auth matrix**: every role against every verb, plus a forged token;
- **malformed payloads**: the campaign's first finding was that the pre-fix door *dropped the connection* on bad input; the fix (400 + regression test) shipped in `07-crossing-service`, and the campaign verifies it;
- the **race**: two approvers, one gate, twenty trials — exactly one decision must survive;
- the **flood**: 300 rapid crossings — availability and ledger integrity under load;
- the **restart**: Ep 4 predicted containment survives, the queue and ledger do not — the campaign runs the prediction;
- **baseline laundering**: poison the baseline window with the attack itself, then measure which detection shapes survive (contract-anchored vs baseline-anchored);
- the **quiet exfiltration**: run-split slices under every per-run limit to an *approved* destination — the platform's honest blind spot, sized and priced.

## Run

```bash
python3 08-crossing-red-team/experiments/run_experiments.py
pytest 08-crossing-red-team/tests/
```

Results: [results/results.md](results/results.md)
