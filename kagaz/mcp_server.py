"""Kagaz as an MCP server, so any agent (Claude Desktop, Claude Code, Cursor...) can
plan paperwork from the same Relate store the app uses.

    python -m kagaz.mcp_server          # stdio transport

All tools are read-only. The store is opened with read_only=True on every call,
so an agent cannot change a student's records even if it tries.
"""
from __future__ import annotations

try:  # mcp >= 2
    from mcp.server.mcpserver import MCPServer as _Server
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP as _Server

from . import ask as ask_mod
from . import db, planner

mcp = _Server("kagaz")


@mcp.tool()
def list_students() -> list[dict]:
    """List the student profiles in the Kagaz store (id, name, course)."""
    return planner.students()


@mcp.tool()
def eligibility(student_id: str) -> list[dict]:
    """Which scholarship schemes the student qualifies for, and the cited rule that fails otherwise."""
    rep = planner.report(student_id)
    return [{"scheme": s["name"], "eligible": s["eligible"], "deadline": s["deadline"],
             "rules": [{"text": c["text"], "result": c["result"], "source": c["source"]} for c in s["criteria"]]}
            for s in rep["schemes"]]


@mcp.tool()
def paperwork_plan(student_id: str) -> dict:
    """Per-scheme status (ready / on track / tight / not possible), the critical chain of documents,
    the documents to get with their start and ready day offsets, and office trips to batch."""
    rep = planner.report(student_id)
    return {
        "planning_date": rep["today"],
        "schemes": [{k: s.get(k) for k in ("name", "deadline", "status", "ready_on", "slack_days", "critical_path")}
                    for s in rep["schemes"] if s["eligible"]],
        "documents_to_get": rep["to_get"],
        "trips_today": rep["trips"],
        "expiring_or_expired": rep["expiring"],
    }


@mcp.tool()
def why_needed(student_id: str, document_id: str) -> list[dict]:
    """Shortest REQUIRES/NEEDS chain from each eligible scheme down to a document, with Source ids."""
    return planner.why(student_id, document_id)


@mcp.tool()
def impact_of(student_id: str, document_id: str) -> list[dict]:
    """Eligible schemes that depend on a document directly or through other documents."""
    return planner.impact(student_id, document_id)


@mcp.tool()
def ask(student_id: str, question: str) -> dict:
    """Plain-language question answered cite-or-refuse from the graph."""
    return ask_mod.route(student_id, question)


@mcp.tool()
def read_cypher(query: str) -> list[dict]:
    """Run a read-only Cypher query on the Kagaz store (max 100 rows)."""
    return db.run(query, read_only=True)[:100]


if __name__ == "__main__":
    mcp.run()
