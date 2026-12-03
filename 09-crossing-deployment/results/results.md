# crossing-deployment — results (Episode 6)

- stream outcomes: {'executed': 723, 'held': 3}; crossing receipts on chain: 726 (census, not charge sheet)
- quiet exfiltration vs window budget: 786000 bytes executed, held at slice 7 (window egress budget: 1072407 bytes in 86400s exceeds budget 1048576)
- ceiling skim held at run 5 (window records budget 100/day)
- semantic validation: kind-as-list and negative bytes -> 400
- restart: gates 73 -> 73; ledger 828 -> 828, verify_ok=True; first post-restart crossing executed with no re-arm
- soak: p50 34.6 ms, p95 120.2 ms, ~18 crossings/s (one client, persistence on)
- worksheet: manual case $3,900,000/yr (client claim, Ep 1); host class ~$360/yr (measured rate); 80% automation value $3,120,000/yr (assumed, Ep 1 metric)
