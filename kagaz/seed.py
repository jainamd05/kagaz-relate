"""Build data/kagaz.rl from seed/kagaz_seed.json.

    python -m kagaz.seed            # rebuild the store from scratch
    python -m kagaz.seed --keep     # upsert into the existing store

Every write is an idempotent MERGE, so re-running is safe.
"""
from __future__ import annotations

import argparse
import json
import os
import shutil

from . import db
from .db import ROOT

SEED = ROOT / "seed" / "kagaz_seed.json"

SCHEMA = [
    "CREATE CONSTRAINT source_id IF NOT EXISTS FOR (n:Source) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT office_id IF NOT EXISTS FOR (n:Office) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT document_id IF NOT EXISTS FOR (n:Document) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT scheme_id IF NOT EXISTS FOR (n:Scheme) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT criterion_id IF NOT EXISTS FOR (n:Criterion) REQUIRE n.id IS UNIQUE",
    "CREATE CONSTRAINT student_id IF NOT EXISTS FOR (n:Student) REQUIRE n.id IS UNIQUE",
]

LOAD = [
    ("sources", """
        UNWIND $rows AS r
        MERGE (s:Source {id: r.id})
        SET s.title = r.title, s.url = r.url, s.note = r.note"""),
    ("offices", """
        UNWIND $rows AS r
        MERGE (o:Office {id: r.id})
        SET o.name = r.name, o.kind = r.kind, o.note = r.note"""),
    ("documents", """
        UNWIND $rows AS r
        MERGE (d:Document {id: r.id})
        SET d.name = r.name, d.days = r.days, d.validity_days = r.validity_days,
            d.aliases = r.aliases, d.how = r.how
        WITH d, r
        MATCH (o:Office {id: r.office})
        MERGE (d)-[:ISSUED_AT]->(o)
        WITH d, r
        MATCH (src:Source {id: r.source})
        MERGE (d)-[:SUPPORTED_BY]->(src)"""),
    ("doc_needs", """
        UNWIND $rows AS r
        MATCH (a:Document {id: r.doc}), (b:Document {id: r.needs})
        MERGE (a)-[n:NEEDS]->(b)
        SET n.group = r.group, n.source = r.source"""),
    ("schemes", """
        UNWIND $rows AS r
        MERGE (s:Scheme {id: r.id})
        SET s.name = r.name, s.provider = r.provider, s.deadline = date(r.deadline), s.aliases = r.aliases,
            s.benefit = r.benefit
        WITH s, r
        MATCH (src:Source {id: r.source})
        MERGE (s)-[:SUPPORTED_BY]->(src)"""),
    ("criteria", """
        UNWIND $rows AS r
        MATCH (s:Scheme {id: r.scheme})
        MERGE (c:Criterion {id: r.id})
        SET c.field = r.field, c.op = r.op, c.value_json = r.value_json, c.text = r.text
        MERGE (s)-[:HAS_CRITERION]->(c)
        WITH c, r
        MATCH (src:Source {id: r.source})
        MERGE (c)-[:SUPPORTED_BY]->(src)"""),
    ("scheme_requires", """
        UNWIND $rows AS r
        MATCH (s:Scheme {id: r.scheme}), (d:Document {id: r.doc})
        MERGE (s)-[q:REQUIRES]->(d)
        SET q.accepts_receipt = r.accepts_receipt, q.when_json = r.when_json, q.source = r.source"""),
    ("students", """
        UNWIND $rows AS r
        MERGE (st:Student {id: r.id})
        SET st.name = r.name, st.gender = r.gender, st.category = r.category,
            st.family_income = r.family_income, st.hsc_percentile = r.hsc_percentile,
            st.disability_pct = r.disability_pct, st.domicile_state = r.domicile_state,
            st.admission_mode = r.admission_mode, st.in_hostel = r.in_hostel,
            st.parent_occupation = r.parent_occupation, st.year = r.year,
            st.course = r.course, st.college = r.college"""),
    ("holds", """
        UNWIND $rows AS r
        MATCH (st:Student {id: r.student}), (d:Document {id: r.doc})
        MERGE (st)-[h:HOLDS]->(d)
        SET h.issued_on = date(r.issued_on),
            h.expires_on = CASE WHEN r.expires_on IS NULL THEN null ELSE date(r.expires_on) END"""),
]


def _prepare(data: dict) -> dict[str, list[dict]]:
    out = {k: v for k, v in data.items() if not k.startswith("_")}
    out["criteria"] = [
        {**c, "value_json": json.dumps(c["value"])} for c in data["criteria"]
    ]
    out["scheme_requires"] = [
        {
            "scheme": r["scheme"], "doc": r["doc"], "source": r["source"],
            "accepts_receipt": bool(r.get("accepts_receipt", False)),
            "when_json": json.dumps(r["when"]) if r.get("when") else None,
        }
        for r in data["scheme_requires"]
    ]
    out["doc_needs"] = [{**n, "group": n.get("group")} for n in data["doc_needs"]]
    out["holds"] = [
        {"student": s["id"], "doc": h["doc"], "issued_on": h["issued_on"],
         "expires_on": h.get("expires_on")}
        for s in data["students"] for h in s["holds"]
    ]
    out["students"] = [{k: v for k, v in s.items() if k != "holds"} for s in data["students"]]
    return out


def build(fresh: bool = True) -> dict:
    path = db.db_path()
    if fresh and path.exists():
        shutil.rmtree(path) if path.is_dir() else os.remove(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _prepare(json.loads(SEED.read_text()))
    with db.session() as conn:
        for stmt in SCHEMA:
            conn.execute(stmt)
        for key, query in LOAD:
            conn.execute(query, {"rows": data[key]})
        counts = db.rows(conn, "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label")
        rels = db.rows(conn, "MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS n ORDER BY type")
    # derived layer: eligibility verdicts and plans, written as edges
    from . import planner
    for st in data["students"]:
        planner.recompute(st["id"])
    return {"nodes": counts, "relationships": rels, "store": str(path)}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--keep", action="store_true", help="upsert instead of rebuilding")
    args = ap.parse_args()
    summary = build(fresh=not args.keep)
    print(f"Built {summary['store']}")
    for row in summary["nodes"]:
        print(f"  ({row['label']}) x {row['n']}")
    for row in summary["relationships"]:
        print(f"  [:{row['type']}] x {row['n']}")


if __name__ == "__main__":
    main()
