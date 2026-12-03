# crossing-service — results (seeded demo, real HTTP)

- auth: no token -> 401; agent token deciding a gate -> 403
- registered agents: 6 (contracts derived at the door)
- baselines learned through the API: 2400 events
- live stream: 726 events posted; outcomes {'executed': 723, 'held': 3, 'blocked': 0, 'rejected': 0}
- findings returned: 14 (matches the in-process run)
- gates held inline: ['gate-0001', 'gate-0002', 'gate-0003'] (the stream's rogue events) plus gate-0004 (borderline 120-record read); the three rogue holds DENIED, gate-0004 APPROVED, re-decision refused (409)
- containment: INC-0001 proposed by the breaker, human-confirmed; probe event blocked (409); released by approver
- ledger: 753 entries, verify_ok=True
- meter events: 23
