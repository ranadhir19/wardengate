"""crossing_service: the governed-agent platform as a running service.

Episodes 1-3 of the design built the crossing as a library: registry,
contracts, scorer, gates, containment, ledger, meter. A library governs
nothing until something calls it. This package puts the crossing behind
an authenticated HTTP boundary so real systems cross it:

  - every caller authenticates with a token mapped to a ROLE
    (agent / approver / reader); authority is checked at the door,
    on every request, with constant-time comparison;
  - an agent's action arrives as an event; the service scores it,
    holds it at the human gate when the contract says hold, blocks it
    when the agent is contained, and records everything on the same
    hash-chained ledger the library used;
  - the human approver gets a surface of their own: an approval inbox
    (server-rendered, no framework) listing held actions with the
    contract numbers that held them;
  - the meter and the ledger are exposed read-only: the integration
    surface other systems (auditors, dashboards, finance) consume.

Standard library only, like the rest of the repository.
"""

from governed_agents.crossing_service.service import CrossingService
from governed_agents.crossing_service.server import make_server, serve

__all__ = ["CrossingService", "make_server", "serve"]
