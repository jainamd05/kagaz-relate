# Architecture

```mermaid
flowchart LR
  subgraph Laptop["Student's laptop (offline)"]
    UI["Browser UI<br/>static/ + Cytoscape.js"] -->|JSON| API["Flask app.py"]
    API --> P["planner.py<br/>(only writer)"]
    API --> A["ask.py<br/>cite-or-refuse"]
    P <-->|"Cypher, read-write txn"| R[("data/kagaz.rl<br/>Relate single file")]
    A -->|"Cypher, read_only=True"| R
    M["mcp_server.py<br/>(read-only tools)"] -->|"read_only=True"| R
    RM["relate serve --mcp<br/>--read-only"] --> R
  end
  Agent["Claude Desktop / Claude Code / any MCP host"] --> M
  Agent --> RM
  A -. "optional, ANTHROPIC_API_KEY" .-> Claude["Claude API<br/>(tool use over the same read-only tools)"]
```

## Graph model

```mermaid
graph LR
  Student -- HOLDS --> Document
  Scheme -- HAS_CRITERION --> Criterion
  Scheme -- REQUIRES --> Document
  Document -- NEEDS --> Document
  Document -- ISSUED_AT --> Office
  Criterion -- SUPPORTED_BY --> Source
  Document -- SUPPORTED_BY --> Source
  Scheme -- SUPPORTED_BY --> Source
  Student -. ELIGIBLE_FOR .-> Scheme
  Student -. NOT_ELIGIBLE_FOR .-> Scheme
  Student -. MUST_GET .-> Document
```

Dotted edges are the derived layer that `planner.recompute()` writes.

| Element | Key properties |
|---|---|
| `Scheme` | `id, name, provider, deadline (date), benefit, aliases` |
| `Criterion` | `field, op (eq/in/lte/gte), value_json, text` |
| `Document` | `id, name, days (typical processing), validity_days, how, aliases` |
| `REQUIRES` | `accepts_receipt` (an application receipt is enough to submit), `when_json` (conditional, e.g. only for reserved categories), `source` |
| `NEEDS` | `group` (same group = alternatives, any one is enough), `source` |
| `HOLDS` | `issued_on, expires_on` |
| `ELIGIBLE_FOR` | `status (ready/on_track/tight/not_possible/missed), ready_on, slack_days, critical_path, checked_on` |
| `NOT_ELIGIBLE_FOR` | `failed` (criterion ids), `unknown` |
| `MUST_GET` | `start_day, ready_day, schemes, critical, receipt_only, replaces_expired` |

## The planner

1. **Eligibility.** Evaluate each `Criterion` against the student's properties: pass, fail or unknown.
   Unknown never counts as eligible.
2. **Requirements.** For each eligible scheme, collect `REQUIRES` edges whose `when` condition matches.
3. **Earliest finish** over the `NEEDS` DAG, memoised per deadline:
   - a paper held and valid through the deadline costs 0 days;
   - otherwise `finish(doc) = max(finish(all plain prerequisites), min(finish(alternatives)) per OR-group) + days(doc)`;
   - for `accepts_receipt` requirements, the scheme only waits for the prerequisites plus one day to apply.
4. **Status** = deadline minus earliest ready date: `ready`, `on_track` (> 10 days spare), `tight`,
   `not_possible`, or `missed`.
5. **Critical chain** = the longest chain; its documents get `critical = true` when the scheme is tight
   or not possible.
6. **Write-back** in one transaction: delete the student's old derived edges, create the new ones.

Every UI panel then reads the derived edges with plain Cypher (`trips`, `leverage`, `reuse`, `expiring`).
All statements are in `planner.Q` and shown in the UI under "Cypher behind this page".

## Why one short-lived connection per call

A Relate connection belongs to the thread that opened it, and a writer locks the file. Kagaz opens,
uses and closes a connection for each request (cheap for an embedded store), and runs Flask with one
worker thread. That lets the MCP servers open the same file read-only between requests.

## Safety model

- Only `planner.py` writes, and only derived edges plus `HOLDS` when the student ticks a paper.
- The Ask box, the LLM mode and both MCP servers open the store with `read_only=True`; Relate itself
  rejects writes.
- Answers cite `Source` nodes. The router refuses when nothing in the graph matches; the LLM prompt
  requires citations and forbids inventing schemes, dates or amounts.
