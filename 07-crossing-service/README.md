# crossing-service

**The governed-agent platform as a running service: the Episode 3 library behind an authenticated HTTP door, with a human approval inbox.**

The library governs nothing until something calls it. This package wraps `agent-sentinel` in a standard-library HTTP service:

- **Roles at the door** — every request carries a token mapped to a role (`agent`, `approver`, `reader`); authority is checked per request with constant-time comparison. Unknown token: 401. Wrong role for the verb: 403.
- **Three outcomes, no fourth** — a submitted event is `executed`, `held` (202, at the human gate; nothing ran), or `blocked` (409, the agent is contained). An unregistered agent is rejected (422): nothing acts that is not written down.
- **The approval inbox** — `GET /inbox` renders the held actions as a readable page: the action, the reason, the contract numbers behind it, and an approve/deny form. The human surface of the gate queue.
- **Human verbs stay human** — gate decisions and containment confirm/release require the approver role; a decided gate refuses re-decision (409).
- **Evidence and meter, read-only** — `GET /ledger` (hash chain + verification) and `GET /meters` (monitoring bus) are the integration surface for auditors and dashboards.

Demo tokens in `demo.py` are labelled demo tokens inside the demo process only; the library ships no credentials.

## Run

```bash
python3 07-crossing-service/demo.py   # boots on an ephemeral port, drives it over HTTP
pytest 07-crossing-service/tests/     # auth boundaries, crossing outcomes, rejection
```

Results: [results/results.md](results/results.md)
