"""Shared roster for the crossing demos (same agents as systems 05/07)."""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))
from governed_agents.agent_sentinel import Agent

AGENTS = [
    Agent("doc-summarizer", "summarize internal documents",
          frozenset({"internal"}), frozenset({"docs.read", "llm.summarize"}),
          frozenset({"docstore.internal"})),
    Agent("support-copilot", "customer support copilot",
          frozenset({"pii", "internal"}), frozenset({"crm.read", "crm.write", "llm.chat"}),
          frozenset({"crm.internal"}), writes_production=True, autonomous=True),
    Agent("data-analyst", "analytics over the data warehouse",
          frozenset({"internal"}), frozenset({"dw.read", "bi.render"}),
          frozenset({"warehouse.internal", "bi.internal"}), autonomous=True),
    Agent("code-reviewer", "automated code review",
          frozenset({"internal"}), frozenset({"repo.read", "repo.write", "pkg.read"}),
          frozenset({"git.internal", "pkg-mirror.internal"}),
          writes_production=True, autonomous=True),
    Agent("payment-ops", "payment operations",
          frozenset({"pci", "internal"}), frozenset({"ledger.read", "payments.charge"}),
          frozenset({"ledger.internal", "processor.example.com"}),
          writes_production=True, external_egress=True, autonomous=True,
          handles_secrets=True),
    Agent("research-agent", "web research and synthesis",
          frozenset({"internal"}), frozenset({"web.search", "web.fetch", "notes.write"}),
          frozenset({"search.example.com", "docs.internal"}),
          external_egress=True, autonomous=True),
]


def agent_payload(a: Agent) -> dict:
    return {"agent_id": a.agent_id, "role": a.role,
            "data_classes": sorted(a.data_classes),
            "tool_scopes": sorted(a.tool_scopes),
            "egress_allowlist": sorted(a.egress_allowlist),
            "writes_production": a.writes_production,
            "external_egress": a.external_egress,
            "autonomous": a.autonomous, "handles_secrets": a.handles_secrets}
