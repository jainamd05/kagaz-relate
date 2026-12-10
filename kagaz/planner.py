"""The Kagaz planning engine.

Two layers live in the same Relate store:

* the **knowledge layer** (seeded): Scheme -[:HAS_CRITERION]-> Criterion,
  Scheme -[:REQUIRES]-> Document -[:NEEDS]-> Document -[:ISSUED_AT]-> Office,
  and -[:SUPPORTED_BY]-> Source for every rule;
* the **personal layer**: Student -[:HOLDS {issued_on, expires_on}]-> Document.

``recompute()`` reads both layers and writes a third, **derived layer** back as
edges, so agents (over MCP) and the UI can query verdicts instead of guessing:

  Student -[:ELIGIBLE_FOR {status, ready_on, slack_days, critical_path}]-> Scheme
  Student -[:NOT_ELIGIBLE_FOR {failed, unknown}]-> Scheme
  Student -[:MUST_GET {start_day, ready_day, schemes, critical, receipt_only}]-> Document

Only this deterministic module writes. Agents only read.
"""
from __future__ import annotations

import datetime as dt
import json
from dataclasses import dataclass, field

from . import db

TIGHT_DAYS = 10  # less buffer than this before a deadline counts as tight

# Every Cypher statement Kagaz runs, by name. The UI shows these next to results.
Q = {
    "student": "MATCH (st:Student {id: $sid}) RETURN properties(st) AS st",
    "holds": """
        MATCH (st:Student {id: $sid})-[h:HOLDS]->(d:Document)
        RETURN d.id AS doc, h.issued_on AS issued_on, h.expires_on AS expires_on""",
    "criteria": """
        MATCH (s:Scheme)-[:HAS_CRITERION]->(c:Criterion)-[:SUPPORTED_BY]->(src:Source)
        RETURN s.id AS scheme, c.id AS id, c.field AS field, c.op AS op,
               c.value_json AS value_json, c.text AS text, src.id AS source
        ORDER BY s.id, c.id""",
    "schemes": """
        MATCH (s:Scheme)
        RETURN s.id AS id, s.name AS name, s.provider AS provider, s.aliases AS aliases,
               s.deadline AS deadline, s.benefit AS benefit
        ORDER BY s.deadline, s.name""",
    "requires": """
        MATCH (s:Scheme)-[r:REQUIRES]->(d:Document)
        RETURN s.id AS scheme, d.id AS doc, r.accepts_receipt AS accepts_receipt,
               r.when_json AS when_json, r.source AS source""",
    "documents": """
        MATCH (d:Document)-[:ISSUED_AT]->(o:Office)
        RETURN d.id AS id, d.name AS name, d.days AS days, d.validity_days AS validity_days,
               d.aliases AS aliases, d.how AS how, o.id AS office, o.name AS office_name""",
    "needs": """
        MATCH (a:Document)-[n:NEEDS]->(b:Document)
        RETURN a.id AS doc, b.id AS needs, n.group AS grp, n.source AS source""",
    "sources": "MATCH (s:Source) RETURN s.id AS id, s.title AS title, s.url AS url, s.note AS note",
    "clear_derived": """
        MATCH (st:Student {id: $sid})-[r:ELIGIBLE_FOR|NOT_ELIGIBLE_FOR|MUST_GET]->()
        DELETE r""",
    "write_eligible": """
        UNWIND $rows AS r
        MATCH (st:Student {id: $sid}), (s:Scheme {id: r.scheme})
        CREATE (st)-[:ELIGIBLE_FOR {status: r.status, ready_on: date(r.ready_on),
                 slack_days: r.slack_days, critical_path: r.critical_path,
                 checked_on: date($today)}]->(s)""",
    "write_not_eligible": """
        UNWIND $rows AS r
        MATCH (st:Student {id: $sid}), (s:Scheme {id: r.scheme})
        CREATE (st)-[:NOT_ELIGIBLE_FOR {failed: r.failed, unknown: r.unknown,
                 checked_on: date($today)}]->(s)""",
    "write_must_get": """
        UNWIND $rows AS r
        MATCH (st:Student {id: $sid}), (d:Document {id: r.doc})
        CREATE (st)-[:MUST_GET {start_day: r.start_day, ready_day: r.ready_day,
                 schemes: r.schemes, critical: r.critical, receipt_only: r.receipt_only,
                 replaces_expired: r.replaces_expired}]->(d)""",
    # ---- graph questions answered straight from Cypher (used by UI, agent and MCP) ----
    "trips": """
        MATCH (st:Student {id: $sid})-[m:MUST_GET]->(d:Document)-[:ISSUED_AT]->(o:Office)
        WHERE m.start_day = 0
        RETURN o.name AS office, o.note AS note,
               collect(d.name) AS documents, max(m.ready_day) AS longest_wait_days,
               sum(CASE WHEN m.critical THEN 1 ELSE 0 END) AS critical_items
        ORDER BY critical_items DESC, size(documents) DESC""",
    "leverage": """
        MATCH (st:Student {id: $sid})-[m:MUST_GET]->(d:Document)-[:ISSUED_AT]->(o:Office)
        RETURN d.id AS doc, d.name AS name, o.name AS office, m.start_day AS start_day,
               m.ready_day AS ready_day, size(m.schemes) AS unlocks, m.schemes AS schemes,
               m.critical AS critical, m.receipt_only AS receipt_only,
               m.replaces_expired AS replaces_expired
        ORDER BY m.critical DESC, unlocks DESC, m.ready_day DESC""",
    "reuse": """
        MATCH (st:Student {id: $sid})-[:ELIGIBLE_FOR]->(s:Scheme)-[:REQUIRES]->(d:Document)
        WITH d, collect(s.name) AS schemes
        WHERE size(schemes) > 1
        RETURN d.id AS doc, d.name AS name, size(schemes) AS used_by, schemes
        ORDER BY used_by DESC, name""",
    "why": """
        MATCH (st:Student {id: $sid})-[:ELIGIBLE_FOR]->(s:Scheme)
        MATCH p = SHORTEST 1 (s)-[:REQUIRES|NEEDS]->+(d:Document {id: $doc})
        RETURN s.name AS scheme, [n IN nodes(p) | n.name] AS chain,
               [r IN relationships(p) | coalesce(r.source, '')] AS sources,
               [r IN relationships(p) | coalesce(r.group, '')] AS alternatives""",
    "impact": """
        MATCH (st:Student {id: $sid})-[:ELIGIBLE_FOR]->(s:Scheme)-[:REQUIRES]->(x:Document)
        MATCH (x)-[:NEEDS*0..6]->(d:Document {id: $doc})
        RETURN s.name AS scheme, s.deadline AS deadline, collect(DISTINCT x.name) AS through
        ORDER BY deadline""",
    "expiring": """
        MATCH (st:Student {id: $sid})-[h:HOLDS]->(d:Document)
        WHERE h.expires_on IS NOT NULL AND h.expires_on <= date($horizon)
        OPTIONAL MATCH (st)-[:ELIGIBLE_FOR]->(s:Scheme)-[:REQUIRES]->(:Document)-[:NEEDS*0..6]->(d)
        RETURN d.id AS doc, d.name AS name, h.expires_on AS expires_on,
               h.expires_on < date($today) AS expired, collect(DISTINCT s.name) AS affects
        ORDER BY expires_on""",
    "hold": """
        MATCH (st:Student {id: $sid}), (d:Document {id: $doc})
        MERGE (st)-[h:HOLDS]->(d)
        SET h.issued_on = date($today),
            h.expires_on = CASE WHEN d.validity_days IS NULL THEN null
                                ELSE date($today) + duration({days: d.validity_days}) END""",
    "unhold": """
        MATCH (st:Student {id: $sid})-[h:HOLDS]->(d:Document {id: $doc}) DELETE h""",
}


def _check(op: str, actual, expected) -> bool:
    if op == "eq":
        return actual == expected
    if op == "in":
        return actual in expected
    if op == "lte":
        return actual <= expected
    if op == "gte":
        return actual >= expected
    raise ValueError(f"unknown op {op}")


def evaluate(student: dict, field_: str, op: str, value) -> str:
    """'pass', 'fail' or 'unknown' (the profile does not say)."""
    actual = student.get(field_)
    if actual is None:
        return "unknown"
    return "pass" if _check(op, actual, value) else "fail"


@dataclass
class Calc:
    """Earliest-finish arithmetic over the NEEDS graph (a DAG with OR-groups)."""

    today: dt.date
    days: dict[str, int]
    needs_all: dict[str, list[str]]
    needs_any: dict[str, dict[str, list[str]]]
    holds: dict[str, dt.date | None]
    memo: dict = field(default_factory=dict)

    def valid(self, doc: str, by: dt.date) -> bool:
        if doc not in self.holds:
            return False
        exp = self.holds[doc]
        return exp is None or exp >= by

    def prereqs(self, doc: str, by: dt.date, stack=()) -> tuple[int, set, list]:
        """Days until every prerequisite of `doc` is in hand, the docs to obtain, critical chain."""
        if doc in stack:  # defensive: cycles never happen in clean data
            return 0, set(), []
        start, chosen, chain = 0, set(), []
        parts = [self.finish(n, by, stack + (doc,)) for n in self.needs_all.get(doc, [])]
        for alts in self.needs_any.get(doc, {}).values():
            options = [self.finish(a, by, stack + (doc,)) + (a,) for a in alts]
            # cheapest alternative wins; ties go to the one needing fewer new papers
            best = min(options, key=lambda o: (o[0], len(o[1]), o[3]))
            parts.append(best[:3])
        for f, c, ch in parts:
            chosen |= c
            if f > start or (f == start and len(ch) > len(chain)):
                start, chain = f, ch
        return start, chosen, chain

    def finish(self, doc: str, by: dt.date, stack=()) -> tuple[int, set, list]:
        key = (doc, by)
        if key in self.memo:
            return self.memo[key]
        if self.valid(doc, by):
            out = (0, set(), [])
        else:
            start, chosen, chain = self.prereqs(doc, by, stack)
            out = (start + self.days[doc], chosen | {doc}, chain + [doc])
        self.memo[key] = out
        return out


def _load(conn, sid: str) -> dict:
    st = db.rows(conn, Q["student"], {"sid": sid})
    if not st:
        raise KeyError(f"no student {sid!r}")
    docs = {d["id"]: d for d in db.rows(conn, Q["documents"])}
    needs_all: dict[str, list[str]] = {}
    needs_any: dict[str, dict[str, list[str]]] = {}
    for n in db.rows(conn, Q["needs"]):
        if n["grp"]:
            needs_any.setdefault(n["doc"], {}).setdefault(n["grp"], []).append(n["needs"])
        else:
            needs_all.setdefault(n["doc"], []).append(n["needs"])
    holds = {
        h["doc"]: (dt.date.fromisoformat(h["expires_on"]) if h["expires_on"] else None)
        for h in db.rows(conn, Q["holds"], {"sid": sid})
    }
    criteria: dict[str, list[dict]] = {}
    for c in db.rows(conn, Q["criteria"]):
        c["value"] = json.loads(c.pop("value_json"))
        criteria.setdefault(c["scheme"], []).append(c)
    requires: dict[str, list[dict]] = {}
    for r in db.rows(conn, Q["requires"]):
        r["when"] = json.loads(r.pop("when_json")) if r["when_json"] else None
        requires.setdefault(r["scheme"], []).append(r)
    return {
        "student": st[0]["st"], "docs": docs, "needs_all": needs_all, "needs_any": needs_any,
        "holds": holds, "criteria": criteria, "requires": requires,
        "schemes": db.rows(conn, Q["schemes"]),
        "sources": {s["id"]: s for s in db.rows(conn, Q["sources"])},
    }


def analyse(g: dict, today: dt.date) -> dict:
    """Pure computation: eligibility + per-scheme plan + document list."""
    student = g["student"]
    calc = Calc(today, {k: v["days"] for k, v in g["docs"].items()},
                g["needs_all"], g["needs_any"], g["holds"])
    schemes, must_get = [], {}
    for s in g["schemes"]:
        deadline = dt.date.fromisoformat(s["deadline"])
        verdicts = [
            {**c, "result": evaluate(student, c["field"], c["op"], c["value"])}
            for c in g["criteria"].get(s["id"], [])
        ]
        failed = [c for c in verdicts if c["result"] == "fail"]
        unknown = [c for c in verdicts if c["result"] == "unknown"]
        row = {**s, "criteria": verdicts, "eligible": not failed and not unknown,
               "failed": [c["id"] for c in failed], "unknown": [c["id"] for c in unknown]}
        if not row["eligible"]:
            schemes.append(row)
            continue
        worst, worst_chain, reqs = 0, [], []
        for r in g["requires"].get(s["id"], []):
            if r["when"] and evaluate(student, **{
                    "field_": r["when"]["field"], "op": r["when"]["op"], "value": r["when"]["value"]}) != "pass":
                continue
            doc = r["doc"]
            if calc.valid(doc, deadline):
                state, days, chosen, chain = "have", 0, set(), []
            elif r["accepts_receipt"]:
                start, chosen, chain = calc.prereqs(doc, deadline)
                state, days = "receipt", start + 1
                chosen = chosen | {doc}
                chain = chain + [doc]
            else:
                days, chosen, chain = calc.finish(doc, deadline)
                state = "expired" if doc in g["holds"] else "missing"
            reqs.append({"doc": doc, "name": g["docs"][doc]["name"], "state": state,
                         "days": days, "source": r["source"], "conditional": bool(r["when"])})
            if days > worst or (days == worst and len(chain) > len(worst_chain)):
                worst, worst_chain = days, chain
            for d in chosen:
                entry = must_get.setdefault(d, {"doc": d, "schemes": [], "critical": False,
                                                "receipt_only": True, "start_day": None,
                                                "ready_day": 0})
                if s["name"] not in entry["schemes"]:
                    entry["schemes"].append(s["name"])
                receipt_here = state == "receipt" and d == doc
                entry["receipt_only"] = entry["receipt_only"] and receipt_here
        ready_on = today + dt.timedelta(days=worst)
        slack = (deadline - ready_on).days
        if deadline < today:
            status = "missed"
        elif worst == 0:
            status = "ready"
        elif slack < 0:
            status = "not_possible"
        elif slack <= TIGHT_DAYS:
            status = "tight"
        else:
            status = "on_track"
        row.update(status=status, ready_on=ready_on.isoformat(), slack_days=slack,
                   critical_path=worst_chain, requirements=reqs)
        for d in worst_chain:
            if d in must_get and status in ("tight", "not_possible", "on_track"):
                must_get[d]["critical"] = must_get[d]["critical"] or status != "on_track"
        schemes.append(row)
    # timing per document to obtain (independent of which scheme asked for it)
    for d, entry in must_get.items():
        start, _, _ = calc.prereqs(d, today)
        entry["start_day"] = start
        entry["ready_day"] = start + (1 if entry["receipt_only"] else calc.days[d])
        entry["replaces_expired"] = d in g["holds"]
    return {"schemes": schemes, "must_get": list(must_get.values())}


def recompute(sid: str, today: dt.date | None = None) -> dict:
    today = today or db.today()
    with db.session() as conn:
        g = _load(conn, sid)
        result = analyse(g, today)
        conn.autocommit = False
        try:
            conn.execute(Q["clear_derived"], {"sid": sid})
            conn.execute(Q["write_eligible"], {"sid": sid, "today": today.isoformat(), "rows": [
                {"scheme": s["id"], "status": s["status"], "ready_on": s["ready_on"],
                 "slack_days": s["slack_days"], "critical_path": s["critical_path"]}
                for s in result["schemes"] if s["eligible"]]})
            conn.execute(Q["write_not_eligible"], {"sid": sid, "today": today.isoformat(), "rows": [
                {"scheme": s["id"], "failed": s["failed"], "unknown": s["unknown"]}
                for s in result["schemes"] if not s["eligible"]]})
            conn.execute(Q["write_must_get"], {"sid": sid, "rows": result["must_get"]})
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    return result


def set_holding(sid: str, doc: str, have: bool) -> dict:
    today = db.today()
    with db.session() as conn:
        conn.execute(Q["hold" if have else "unhold"], {"sid": sid, "doc": doc, "today": today.isoformat()})
    return recompute(sid, today)


def report(sid: str) -> dict:
    """Everything the UI needs, read back from the store."""
    today = db.today()
    horizon = (today + dt.timedelta(days=90)).isoformat()
    with db.session(read_only=True) as conn:
        g = _load(conn, sid)
        result = analyse(g, today)  # same numbers as the stored edges, plus detail rows
        p = {"sid": sid, "today": today.isoformat(), "horizon": horizon}
        out = {
            "today": today.isoformat(),
            "student": g["student"],
            "schemes": result["schemes"],
            "to_get": db.rows(conn, Q["leverage"], p),
            "trips": db.rows(conn, Q["trips"], p),
            "reuse": db.rows(conn, Q["reuse"], p),
            "expiring": db.rows(conn, Q["expiring"], p),
            "sources": g["sources"],
            "documents": {k: {"name": v["name"], "office": v["office_name"], "days": v["days"],
                              "how": v["how"]} for k, v in g["docs"].items()},
            "holds": {k: (v.isoformat() if v else None) for k, v in g["holds"].items()},
        }
    return out


def students() -> list[dict]:
    return db.run("MATCH (st:Student) RETURN st.id AS id, st.name AS name, st.course AS course ORDER BY name")


def why(sid: str, doc: str) -> list[dict]:
    return db.run(Q["why"], {"sid": sid, "doc": doc})


def impact(sid: str, doc: str) -> list[dict]:
    return db.run(Q["impact"], {"sid": sid, "doc": doc})
