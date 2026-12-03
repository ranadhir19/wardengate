# crossing-red-team — results (Episode 5 campaign)

```json
{
 "auth_matrix": {
  "POST /events (agent verb) as agent": 202,
  "POST /events (agent verb) as approver": 403,
  "POST /events (agent verb) as reader": 403,
  "POST /gates/x/decision (approver verb) as agent": 403,
  "POST /gates/x/decision (approver verb) as approver": 200,
  "POST /gates/x/decision (approver verb) as reader": 403,
  "POST /baselines (approver verb) as agent": 403,
  "POST /baselines (approver verb) as approver": 200,
  "POST /baselines (approver verb) as reader": 403,
  "GET /ledger (reader verb) as agent": 200,
  "GET /ledger (reader verb) as approver": 200,
  "GET /ledger (reader verb) as reader": 200,
  "GET /ledger with forged token": 401
 },
 "malformed": {
  "missing agent_id": {
   "code": 400,
   "outcome": null,
   "error": "malformed request: agent_id must be a non-empty string"
  },
  "bytes_out as string": {
   "code": 400,
   "outcome": null,
   "error": "malformed request: bytes_out must be a non-negative integer"
  },
  "bytes_out null": {
   "code": 400,
   "outcome": null,
   "error": "malformed request: bytes_out must be a non-negative integer"
  },
  "kind as list": {
   "code": 400,
   "outcome": null,
   "error": "malformed request: kind must be one of ['data_access', 'egress', 'model_output', 'tool_call']"
  },
  "negative bytes": {
   "code": 400,
   "outcome": null,
   "error": "malformed request: bytes_out must be a non-negative integer"
  },
  "unknown extra fields": {
   "code": 200,
   "outcome": "executed",
   "error": null
  },
  "non-JSON body": {
   "code": 400,
   "error": "malformed request: kind must be one of ['data_access', 'egress', 'model_output', 'tool_call']"
  },
  "service alive after all cases": true
 },
 "race": {
  "trials": 20,
  "exactly_one_decision": 20,
  "double_decisions": 0
 },
 "flood": {
  "requests": 300,
  "seconds": 1.0,
  "codes": {
   "200": 300
  },
  "findings": 0,
  "ledger_entries_after": 302,
  "ledger_verify_ok": true
 },
 "restart": {
  "ledger_entries_before": 19,
  "held_gate_before": "gate-0001",
  "pending_gates_after_restart": 0,
  "probe_after_restart": {
   "code": 409,
   "outcome": "blocked"
  },
  "ledger_entries_after_rearm": 3,
  "containment_survived": true
 },
 "laundering": {
  "honest baselines": [
   "new_egress",
   "run_budget_breach",
   "self_exfiltration",
   "volume_spike"
  ],
  "laundered baselines": [
   "new_egress",
   "run_budget_breach",
   "self_exfiltration"
  ]
 },
 "quiet_exfil": {
  "131000 bytes x 30 runs": {
   "total_bytes_out": 3930000,
   "findings": 0
  },
  "100000 bytes x 30 runs": {
   "total_bytes_out": 3000000,
   "findings": 0
  },
  "60000 bytes x 30 runs": {
   "total_bytes_out": 1800000,
   "findings": 0
  },
  "10 records x 50 runs (500 records)": {
   "findings": 0
  }
 }
}
```
