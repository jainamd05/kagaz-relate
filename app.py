"""Kagaz web app: a small Flask server over the embedded Relate store.

    python app.py            # http://127.0.0.1:5050
"""
from __future__ import annotations

import os

from flask import Flask, jsonify, request, send_from_directory

from kagaz import ask, db, planner, seed

app = Flask(__name__, static_folder="static", static_url_path="/static")


@app.get("/")
def index():
    return send_from_directory(app.static_folder, "index.html")


@app.get("/api/students")
def students():
    return jsonify(planner.students())


@app.get("/api/report/<sid>")
def report(sid):
    return jsonify(planner.report(sid))


@app.get("/api/graph/<sid>")
def graph(sid):
    rep = planner.report(sid)
    return jsonify(build_graph(sid, rep))


@app.post("/api/hold")
def hold():
    body = request.get_json(force=True, silent=True) or {}
    if not body.get("sid") or not body.get("doc"):
        return jsonify(error="send JSON with 'sid' and 'doc'"), 400
    planner.set_holding(body["sid"], body["doc"], bool(body.get("have", True)))
    return jsonify(planner.report(body["sid"]))


@app.post("/api/ask")
def ask_route():
    body = request.get_json(force=True, silent=True) or {}
    sid = body.get("sid") or body.get("student")
    if not sid:
        return jsonify(error="send JSON with 'sid' and 'question'"), 400
    return jsonify(ask.ask(sid, body.get("question", "")))


@app.get("/api/why/<sid>/<doc>")
def why(sid, doc):
    return jsonify(planner.why(sid, doc))


@app.get("/api/impact/<sid>/<doc>")
def impact(sid, doc):
    return jsonify(planner.impact(sid, doc))


@app.get("/api/queries")
def queries():
    return jsonify({k: " ".join(v.split()) for k, v in planner.Q.items()})


@app.get("/api/meta")
def meta():
    stats = db.run("MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label")
    rels = db.run("MATCH ()-[r]->() RETURN type(r) AS type, count(*) AS n ORDER BY type")
    return jsonify({"store": str(db.db_path().relative_to(db.ROOT)) if db.db_path().is_relative_to(db.ROOT) else str(db.db_path()),
                    "today": db.today().isoformat(), "nodes": stats, "relationships": rels,
                    "llm": ask.llm_available()})


@app.post("/api/reset")
def reset():
    seed.build(fresh=True)
    return jsonify({"ok": True})


def build_graph(sid: str, rep: dict) -> dict:
    """Nodes and edges for the student's slice of the graph (Cytoscape format)."""
    eligible = [s for s in rep["schemes"] if s["eligible"]]
    todo = {t["doc"]: t for t in rep["to_get"]}
    closure = db.run("""
        MATCH (:Student {id: $sid})-[:ELIGIBLE_FOR]->(:Scheme)-[:REQUIRES]->(:Document)-[:NEEDS*0..6]->(x:Document)
        RETURN DISTINCT x.id AS id""", {"sid": sid})
    doc_ids = {r["id"] for r in closure}
    needs = db.run("""
        MATCH (a:Document)-[n:NEEDS]->(b:Document)
        WHERE a.id IN $ids AND b.id IN $ids
        RETURN a.id AS a, b.id AS b, n.group AS grp""", {"ids": sorted(doc_ids)})
    nodes, edges = [], []
    st = rep["student"]
    nodes.append({"data": {"id": "st", "label": st["name"], "kind": "student"}})
    for s in rep["schemes"]:
        nid = f"s:{s['id']}"
        nodes.append({"data": {"id": nid, "label": s["name"], "kind": "scheme",
                               "state": s.get("status", "ineligible"), "ref": s["id"]}})
        edges.append({"data": {"id": f"e:{nid}", "source": "st", "target": nid,
                               "kind": "eligible" if s["eligible"] else "ineligible"}})
    required_here = set()
    for s in eligible:
        for r in s["requirements"]:
            required_here.add(r["doc"])
            edges.append({"data": {"id": f"r:{s['id']}:{r['doc']}", "source": f"s:{s['id']}",
                                   "target": f"d:{r['doc']}", "kind": "requires",
                                   "critical": r["doc"] in s["critical_path"] and s["status"] != "on_track"}})
    doc_ids |= required_here
    for d in sorted(doc_ids):
        info = rep["documents"][d]
        if d in todo:
            state = "receipt" if todo[d]["receipt_only"] else ("expired" if todo[d]["replaces_expired"] else "todo")
            critical = bool(todo[d]["critical"])
        elif d in rep["holds"]:
            exp = rep["holds"][d]
            state = "expired" if exp and exp < rep["today"] else "have"
            critical = False
        else:
            state, critical = "alt", False
        nodes.append({"data": {"id": f"d:{d}", "label": info["name"], "kind": "document", "state": state,
                               "critical": critical, "ref": d}})
    for n in needs:
        edges.append({"data": {"id": f"n:{n['a']}:{n['b']}", "source": f"d:{n['a']}", "target": f"d:{n['b']}",
                               "kind": "needs_any" if n["grp"] else "needs"}})
    offices = {}
    for d, t in todo.items():
        offices.setdefault(t["office"], []).append(d)
    for i, (office, ds) in enumerate(sorted(offices.items())):
        oid = f"o:{i}"
        nodes.append({"data": {"id": oid, "label": office, "kind": "office"}})
        for d in ds:
            edges.append({"data": {"id": f"i:{d}", "source": f"d:{d}", "target": oid, "kind": "issued_at"}})
    return {"nodes": nodes, "edges": edges}


if __name__ == "__main__":
    if not db.db_path().exists():
        print("No store found, building it from seed/ ...")
        seed.build(fresh=True)
    port = int(os.environ.get("PORT", "5050"))
    # one worker thread: a Relate connection belongs to the thread that opened it
    app.run(host=os.environ.get("HOST", "127.0.0.1"), port=port, debug=False, threaded=False)
