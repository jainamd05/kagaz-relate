"""Ask Kagaz: answers questions about a student's paperwork, cite-or-refuse.

Two modes, same rules:

* **graph router** (default, no keys): spots the intent and the documents or
  schemes named in the question, runs fixed read-only Cypher, and writes the
  answer from the rows it got back.
* **LLM mode** (when ANTHROPIC_API_KEY is set and ``anthropic`` is installed):
  Claude gets the same read-only tools and must cite the Source ids returned.

Either way the answer carries the evidence rows and the Source citations.
If the graph has nothing on the question, Kagaz says so instead of guessing.
"""
from __future__ import annotations

import json
import os
import re

from . import db, planner

REFUSAL = ("I can only answer from the Kagaz graph, and it has nothing that settles this. "
           "Try asking which schemes you qualify for, what to do first, why a document is needed, "
           "or what an expired document affects.")


# --------------------------------------------------------------------------- helpers
def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", text.lower())


def _find(question: str, items: dict[str, dict]) -> list[str]:
    """Match names and aliases as whole words, longest match first."""
    q = f" {_norm(question)} "
    hits: list[tuple[int, str]] = []
    for key, item in items.items():
        names = [item["name"], *(item.get("aliases") or [])]
        for name in names:
            n = _norm(name).strip()
            if n and f" {n} " in q:
                hits.append((len(n), key))
                break
    hits.sort(reverse=True)
    seen, out = set(), []
    for _, key in hits:
        if key not in seen:
            seen.add(key)
            out.append(key)
    return out


def _cite(ids) -> list[str]:
    return sorted({i for i in ids if i})


def _days(n: int) -> str:
    return "today" if n == 0 else ("1 day" if n == 1 else f"{n} days")


# --------------------------------------------------------------------------- tools
# Each tool returns (text, evidence rows, cited source ids). Used by both modes.
def tool_eligibility(sid: str, rep: dict) -> tuple[str, list, list]:
    lines, cites = [], []
    for s in rep["schemes"]:
        if s["eligible"]:
            lines.append(f"- **{s['name']}**: you qualify. Status: {s['status'].replace('_', ' ')}, "
                         f"deadline {s['deadline']}.")
            cites += [c["source"] for c in s["criteria"]]
        else:
            why = "; ".join(c["text"] for c in s["criteria"] if c["result"] != "pass")
            lines.append(f"- {s['name']}: not eligible. The rule is: {why}.")
            cites += [c["source"] for c in s["criteria"] if c["result"] != "pass"]
    n = sum(s["eligible"] for s in rep["schemes"])
    return (f"You qualify for {n} of {len(rep['schemes'])} schemes in the graph.\n\n" + "\n".join(lines),
            [{"scheme": s["name"], "eligible": s["eligible"], "failed": s["failed"]} for s in rep["schemes"]],
            _cite(cites))


def tool_first(sid: str, rep: dict) -> tuple[str, list, list]:
    todo = rep["to_get"]
    if not todo:
        return "Nothing is missing. Every scheme you qualify for has its papers in hand.", [], []
    now = [t for t in todo if t["start_day"] == 0]
    top = sorted(now, key=lambda t: (not t["critical"], -t["unlocks"], -t["ready_day"]))[:3]
    lines = []
    for t in top:
        tag = " It is on the critical path." if t["critical"] else ""
        lines.append(f"- **{t['name']}** at {t['office']}: ready in {_days(t['ready_day'])}, "
                     f"unlocks {t['unlocks']} scheme(s).{tag}")
    trips = rep["trips"]
    trip_line = ""
    if trips:
        t0 = trips[0]
        trip_line = (f"\n\nOne trip to **{t0['office']}** covers: " + ", ".join(t0["documents"]) + ".")
    return ("Start with these today, because nothing else is waiting on them:\n\n" + "\n".join(lines) + trip_line,
            top, ["src_kagaz_sample"])


def tool_status(sid: str, rep: dict, scheme_ids: list[str] | None = None) -> tuple[str, list, list]:
    rows, cites = [], []
    for s in rep["schemes"]:
        if scheme_ids and s["id"] not in scheme_ids:
            continue
        if not s["eligible"]:
            if scheme_ids:
                why = "; ".join(c["text"] for c in s["criteria"] if c["result"] != "pass")
                rows.append(f"- {s['name']}: you don't qualify ({why}).")
                cites += [c["source"] for c in s["criteria"] if c["result"] != "pass"]
            continue
        chain = " → ".join(rep["documents"][d]["name"] for d in s["critical_path"]) or "nothing left"
        verdict = {
            "ready": "you can apply today",
            "on_track": f"on track, ready by {s['ready_on']} with {s['slack_days']} days to spare",
            "tight": f"tight, ready by {s['ready_on']} with only {s['slack_days']} days to spare",
            "not_possible": f"not possible this cycle: the earliest date is {s['ready_on']}, after the {s['deadline']} deadline",
            "missed": "the deadline has passed",
        }[s["status"]]
        rows.append(f"- **{s['name']}** (deadline {s['deadline']}): {verdict}. Longest chain: {chain}.")
        cites += [r["source"] for r in s["requirements"]]
    if not rows:
        return REFUSAL, [], []
    return "\n".join(rows), [], _cite(cites)


def tool_why(sid: str, rep: dict, doc: str) -> tuple[str, list, list]:
    paths = planner.why(sid, doc)
    name = rep["documents"][doc]["name"]
    if not paths:
        return (f"None of the schemes you qualify for needs the {name}, directly or through another paper.",
                [], [])
    lines = [f"- {p['scheme']}: " + " → ".join(p["chain"][1:]) for p in paths]
    cites = [c for p in paths for c in p["sources"]]
    return (f"You need the **{name}** for {len(paths)} scheme(s):\n\n" + "\n".join(lines), paths, _cite(cites))


def tool_impact(sid: str, rep: dict, doc: str) -> tuple[str, list, list]:
    rows = planner.impact(sid, doc)
    name = rep["documents"][doc]["name"]
    if not rows:
        return f"Nothing you're applying for depends on the {name}.", [], []
    lines = [f"- {r['scheme']} (deadline {r['deadline']}), through " + ", ".join(r["through"]) for r in rows]
    held = rep["holds"].get(doc, "missing")
    state = ""
    if doc in rep["holds"]:
        exp = rep["holds"][doc]
        if not exp:
            state = " Yours has no expiry date."
        elif exp < rep["today"]:
            state = f" Yours expired on {exp}, so these are waiting on a new one."
        else:
            state = f" Yours is valid until {exp}."
    return (f"If the **{name}** is missing or expired, {len(rows)} scheme(s) are affected.{state}\n\n" + "\n".join(lines),
            rows, ["src_kagaz_sample"] if held else [])


def tool_doc(sid: str, rep: dict, doc: str) -> tuple[str, list, list]:
    d = rep["documents"][doc]
    rows = db.run("""
        MATCH (d:Document {id: $doc})
        OPTIONAL MATCH (d)-[n:NEEDS]->(p:Document)
        OPTIONAL MATCH (d)-[:SUPPORTED_BY]->(src:Source)
        RETURN collect(DISTINCT {name: p.name, grp: n.group}) AS needs, collect(DISTINCT src.id) AS src""",
                  {"doc": doc})
    needs = [n for n in rows[0]["needs"] if n["name"]] if rows else []
    plain = [n["name"] for n in needs if not n["grp"]]
    alts = [n["name"] for n in needs if n["grp"]]
    have = doc in rep["holds"]
    parts = [f"**{d['name']}**: {d['how']}. Issued at {d['office']}, usually about {d['days']} days."]
    if plain:
        parts.append("It needs: " + ", ".join(plain) + ".")
    if alts:
        parts.append("Plus any one of: " + ", ".join(alts) + ".")
    parts.append("You already have it." if have else "You don't have it yet.")
    return " ".join(parts), rows, _cite(rows[0]["src"] if rows else [])


# --------------------------------------------------------------------------- router
INTENTS = [
    ("impact", r"\b(what if|lose|lost|expire|expired|expiring|affect|affects|impact|depends? on|break)\b"),
    ("why", r"\bwhy\b.*\b(need|needed|require|required)\b|\bwhy do i\b"),
    ("first", r"\b(first|start|today|next|priority|priorities|begin|what should i do|plan)\b"),
    ("eligible", r"\b(eligible|eligibility|qualify|qualifies|which schemes|what schemes|can i get|apply for)\b"),
    ("status", r"\b(deadline|on time|make it|when|ready|status|late|miss)\b"),
]


def route(sid: str, question: str) -> dict:
    rep = planner.report(sid)
    docs = {k: {"name": v["name"], "aliases": None} for k, v in rep["documents"].items()}
    for row in db.run("MATCH (d:Document) RETURN d.id AS id, d.aliases AS aliases"):
        docs[row["id"]]["aliases"] = row["aliases"]
    schemes = {s["id"]: {"name": s["name"], "aliases": s.get("aliases")} for s in rep["schemes"]}
    doc_hits = _find(question, docs)
    scheme_hits = _find(question, schemes)
    q = question.lower()
    intent = next((name for name, rx in INTENTS if re.search(rx, q)), None)

    if intent == "impact" and doc_hits:
        text, ev, cites = tool_impact(sid, rep, doc_hits[0])
    elif intent == "why" and doc_hits:
        text, ev, cites = tool_why(sid, rep, doc_hits[0])
    elif intent == "why" and scheme_hits:
        text, ev, cites = tool_status(sid, rep, scheme_hits)
    elif scheme_hits:
        text, ev, cites = tool_status(sid, rep, scheme_hits)
    elif intent == "first":
        text, ev, cites = tool_first(sid, rep)
    elif intent == "eligible":
        text, ev, cites = tool_eligibility(sid, rep)
    elif intent == "status":
        text, ev, cites = tool_status(sid, rep)
    elif doc_hits:
        text, ev, cites = tool_doc(sid, rep, doc_hits[0])
    else:
        text, ev, cites = REFUSAL, [], []
    return {"answer": text, "evidence": ev, "citations": [rep["sources"][c] for c in cites if c in rep["sources"]],
            "mode": "graph router", "intent": intent, "matched": {"documents": doc_hits, "schemes": scheme_hits}}


# --------------------------------------------------------------------------- LLM mode
LLM_SYSTEM = """You are Kagaz, a paperwork planner for Indian students applying for scholarships.
Answer ONLY from tool results. Every claim about a rule, requirement or deadline must cite the
Source id it came from, like [src_mahadbt]. If the tools return nothing relevant, say plainly that
the Kagaz graph does not cover it. Never invent schemes, documents, offices, dates or amounts.
Keep answers short: lead with the answer, then at most five bullet points. Student id: {sid}.
Planning date: {today}."""

LLM_TOOLS = [
    {"name": "report", "description": "Eligibility verdicts, per-scheme status and the papers to get, for the student.",
     "input_schema": {"type": "object", "properties": {}}},
    {"name": "why_needed", "description": "Shortest chains from each eligible scheme to a document id.",
     "input_schema": {"type": "object", "properties": {"doc": {"type": "string"}}, "required": ["doc"]}},
    {"name": "impact", "description": "Which eligible schemes depend on a document id, directly or transitively.",
     "input_schema": {"type": "object", "properties": {"doc": {"type": "string"}}, "required": ["doc"]}},
    {"name": "read_cypher", "description": "Run one read-only Cypher query against the Kagaz Relate store.",
     "input_schema": {"type": "object", "properties": {"query": {"type": "string"}}, "required": ["query"]}},
]


def _compact_report(rep: dict) -> dict:
    return {
        "student": rep["student"],
        "schemes": [{k: s.get(k) for k in ("id", "name", "deadline", "eligible", "status", "ready_on",
                                           "slack_days", "critical_path", "failed")} |
                    {"rules": [{"text": c["text"], "result": c["result"], "source": c["source"]} for c in s["criteria"]]}
                    for s in rep["schemes"]],
        "to_get": rep["to_get"], "trips": rep["trips"], "expiring": rep["expiring"],
        "document_ids": {k: v["name"] for k, v in rep["documents"].items()},
    }


def _llm_tool(sid: str, name: str, args: dict):
    if name == "report":
        return _compact_report(planner.report(sid))
    if name == "why_needed":
        return planner.why(sid, args["doc"])
    if name == "impact":
        return planner.impact(sid, args["doc"])
    if name == "read_cypher":
        return db.run(args["query"], read_only=True)[:50]  # read-only open: writes are refused by Relate
    return {"error": f"unknown tool {name}"}


def llm_available() -> bool:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return False
    try:
        import anthropic  # noqa: F401
    except ImportError:
        return False
    return True


def ask_llm(sid: str, question: str) -> dict:
    import anthropic

    client = anthropic.Anthropic()
    model = os.environ.get("KAGAZ_MODEL", "claude-sonnet-5-5")
    messages = [{"role": "user", "content": question}]
    evidence = []
    for _ in range(6):
        resp = client.messages.create(model=model, max_tokens=1024, tools=LLM_TOOLS, messages=messages,
                                      system=LLM_SYSTEM.format(sid=sid, today=db.today().isoformat()))
        messages.append({"role": "assistant", "content": resp.content})
        uses = [b for b in resp.content if b.type == "tool_use"]
        if not uses:
            text = "".join(b.text for b in resp.content if b.type == "text")
            cited = sorted(set(re.findall(r"\[(src_[a-z_]+)\]", text)))
            sources = {s["id"]: s for s in db.run(planner.Q["sources"])}
            return {"answer": text, "evidence": evidence, "citations": [sources[c] for c in cited if c in sources],
                    "mode": f"LLM ({model}) over graph tools"}
        results = []
        for u in uses:
            try:
                out = _llm_tool(sid, u.name, u.input)
            except Exception as exc:  # surfaced to the model, which must then refuse or retry
                out = {"error": str(exc)}
            evidence.append({"tool": u.name, "input": u.input})
            results.append({"type": "tool_result", "tool_use_id": u.id, "content": json.dumps(out, default=str)[:20000]})
        messages.append({"role": "user", "content": results})
    return {"answer": REFUSAL, "evidence": evidence, "citations": [], "mode": "LLM (gave up)"}


def ask(sid: str, question: str) -> dict:
    if llm_available():
        try:
            return ask_llm(sid, question)
        except Exception as exc:  # fall back rather than fail the demo
            out = route(sid, question)
            out["mode"] += f" (LLM unavailable: {type(exc).__name__})"
            return out
    return route(sid, question)
