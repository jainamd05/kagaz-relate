# Kagaz · the paperwork graph for scholarships

> *Kagaz* (कागज़) means "paper" in Hindi. Every scholarship form is really a chain of other papers.

Every year, Indian students lose scholarships they qualify for, not because of marks or income,
but because of **paperwork order**. A Post-Matric scholarship wants a caste validity certificate,
which wants a caste certificate, which wants a domicile certificate, which wants a school leaving
certificate and a ration card. Each step sits in a different office and takes weeks. Find out about
the chain two weeks before the deadline and the money is gone.

Kagaz turns that hidden chain into a graph you can query. Give it a student profile and the papers
they already hold, and it tells them:

* **which schemes they qualify for**, and the exact cited rule that rules them out otherwise;
* **whether they can still make each deadline**, with the critical chain of documents that decides it;
* **what to do today**: the papers with no blockers, ranked by how many schemes they unlock;
* **which trips to batch**: one visit to the Setu kiosk can start three applications;
* **what an expired paper breaks**: an expired income certificate quietly blocks 3 schemes;
* and **answers to plain questions**, cite-or-refuse, from the graph only.

Everything runs on the student's own machine in one embedded [Relate](https://relatedb.ai) file.
No server, no sign-up, no personal documents leaving the laptop.

<!-- Add a screenshot here: docs/screenshot.png -->

---

## Run it in 60 seconds

Needs Python 3.10+.

```bash
git clone https://github.com/jainamd05/kagaz-relate.git kagaz && cd kagaz
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python app.py                                           # http://127.0.0.1:5050
```

The repo ships the store, `data/kagaz.rl`, already built. To rebuild it from the seed JSON:

```bash
python -m kagaz.seed
```

Run the tests (each test uses its own temporary store):

```bash
pip install -r requirements-dev.txt && pytest -q
```

### Inspect the graph without the app

With the [Relate CLI](https://relatedb.ai/docs/get-started/install/) installed:

```bash
relate --database data/kagaz.rl --read-only "MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n"
```

`cypher/explore.cypher` has more queries to paste in. Or from Python: `python -c "import relate; print(relate.connect('data/kagaz.rl', read_only=True).execute('MATCH (s:Scheme) RETURN s.name').fetchall())"`

### Use it from an AI agent (MCP)

`.mcp.json` registers two servers for Claude Code / Claude Desktop / any MCP host:

| Server | What it gives the agent |
|---|---|
| `kagaz` (`python -m kagaz.mcp_server`) | Domain tools: `eligibility`, `paperwork_plan`, `why_needed`, `impact_of`, `ask`, `read_cypher`. All read-only. |
| `relate` (`relate serve --mcp stdio --read-only`) | Relate's own `read_cypher` and `get_schema` over the same file. Needs the Relate CLI. |

Try: *"Using kagaz, what should Rahul do this week so he doesn't miss the SC scholarship?"*

### Optional: Claude for the Ask box

The Ask box works with no keys (a graph router picks the intent and runs fixed Cypher). Set
`ANTHROPIC_API_KEY` (see `.env.example`) and `pip install anthropic` to let Claude call the same
read-only graph tools instead. It must cite the `Source` id of every rule it uses or say the graph
doesn't cover the question.

---

## How Kagaz uses Relate, and why

**Mode: single file (`data/kagaz.rl`).** We chose the single-file store on purpose:

1. **Privacy.** A student's documents, caste, income and disability are sensitive. They live in one
   file on their own device, never in a cloud database.
2. **Portable.** A student, a parent or a college scholarship cell can copy, back up or hand over one
   file. A college could ship a pre-filled `kagaz.rl` with its own forms.
3. **Inspectable.** Judges can open the exact store the app uses, read-only, with the CLI or Python.
4. **Works offline.** Government offices and hostels have bad internet; Kagaz needs none.

### Where the data lives

The persistent store is the single file **`data/kagaz.rl`**, committed to this repo. It is built from
`seed/kagaz_seed.json` by `python -m kagaz.seed` and then updated by the app (the planner writes the
derived edges; "I have it now" writes `HOLDS`). "Reset demo" in the UI rebuilds it from the seed.
Open it read-only with the CLI (`relate --database data/kagaz.rl --read-only`) or from Python
(`relate.connect("data/kagaz.rl", read_only=True)`).

**Three layers in one graph.**

```
Knowledge layer (seeded)          Personal layer             Derived layer (written by the planner)
(:Scheme)-[:HAS_CRITERION]->(:Criterion)
(:Scheme)-[:REQUIRES {accepts_receipt, when_json}]->(:Document)
(:Document)-[:NEEDS {group}]->(:Document)        (:Student)-[:HOLDS {issued_on, expires_on}]->(:Document)
(:Document)-[:ISSUED_AT]->(:Office)              (:Student)-[:ELIGIBLE_FOR {status, ready_on, slack_days, critical_path}]->(:Scheme)
(*)-[:SUPPORTED_BY]->(:Source)                   (:Student)-[:NOT_ELIGIBLE_FOR {failed}]->(:Scheme)
                                                 (:Student)-[:MUST_GET {start_day, ready_day, schemes, critical}]->(:Document)
```

**The graph does real work.**

| Question | How the graph answers it |
|---|---|
| Why do I need my ration card? | `SHORTEST 1 (scheme)-[:REQUIRES|NEEDS]->+(doc)` from every eligible scheme, with the `source` of each hop |
| What does my expired income certificate break? | reverse traversal `(scheme)-[:REQUIRES]->()-[:NEEDS*0..6]->(doc)` |
| Can I still make the deadline? | earliest-finish over the `NEEDS` DAG, with **OR-groups** (income proof = Talathi report *or* ITR *or* self-declaration, pick the fastest) and **receipt-is-enough** edges (caste validity can be "applied for") |
| What should I do first? | `MUST_GET` edges ranked by being on a critical chain and by how many schemes they unlock |
| Which trips can I batch? | `MUST_GET` with `start_day = 0`, grouped by `ISSUED_AT` office |
| Which single paper serves the most schemes? | `(student)-[:ELIGIBLE_FOR]->(s)-[:REQUIRES]->(d)` grouped by `d` |

A vector store can't answer any of these. They are path, dependency and timing questions.

**Only deterministic code writes; agents only read.** `kagaz/planner.py` is the single writer. It
writes verdicts as edges (`ELIGIBLE_FOR`, `NOT_ELIGIBLE_FOR`, `MUST_GET`) inside one transaction. The
Ask box, the LLM mode and both MCP servers open the store with `read_only=True`, so Relate itself
refuses any write (`WriteOnReadOnlyAccessDatabase`), whatever the agent tries.

**Rules are data.** Eligibility rules are `Criterion` nodes (`field`, `op`, `value`, cited
`Source`). Adding a new scholarship is adding nodes and edges to `seed/kagaz_seed.json`, not code.

---

## Project layout

```
app.py                  Flask server + JSON API + graph view builder
kagaz/db.py             Relate connection helpers (one short-lived connection per call)
kagaz/seed.py           seed/kagaz_seed.json -> data/kagaz.rl (idempotent MERGE)
kagaz/planner.py        eligibility, earliest-finish planner, derived-edge writer, all Cypher in Q
kagaz/ask.py            cite-or-refuse Q&A: graph router, optional Claude tool use
kagaz/mcp_server.py     MCP server exposing read-only domain tools
static/                 single-page UI (vanilla JS + vendored Cytoscape.js, works offline)
data/kagaz.rl           the Relate store judges can inspect
seed/kagaz_seed.json    schemes, rules, documents, offices, sources, 3 sample students
cypher/explore.cypher   queries to run with the Relate CLI
docs/                   research, architecture, demo script, submission checklist
tests/                  pytest smoke tests
```

## Sample students

| Student | Profile | What Kagaz shows |
|---|---|---|
| Priya Jadhav | OBC, B.Tech yr 2, hostel, family income Rs 3.2 L | 3 schemes; an **expired income certificate** blocks all of them; two are tight for 31 Dec |
| Rahul Kamble | SC, B.E. yr 1, income Rs 1.9 L | 1 scheme; a **45-day chain** domicile → caste → caste validity leaves 7 days to spare |
| Aisha Shaikh | Open, B.Tech yr 3, 45% disability | EBC is ready today, hostel allowance on track; **Saksham is not possible** this cycle (UDID takes 60 days) |

Change the planning date with `KAGAZ_TODAY=2026-12-20 python app.py` to watch statuses move.

## Honest limits

* **Sample data.** Schemes, rules, deadlines and processing times are hand-modelled on public
  portals (MahaDBT, NSP, AICTE, Aaple Sarkar) and simplified. They are illustrative, not official.
  Each rule links the portal it was modelled on; always verify there.
  [docs/DATA_CHECK.md](docs/DATA_CHECK.md) lists what was checked against the portals on 9 Dec 2026.
* Processing times are typical estimates; real offices vary.
* No document upload or OCR yet: the student ticks what they hold.

## Roadmap

* Load schemes from official portal exports and let colleges publish their own `kagaz.rl` packs.
* Browser build on Relate's WebAssembly target, so the whole app runs from a static page.
* Reminders when a held paper is about to expire before a deadline.
* Marathi and Hindi UI.

## Tools and AI used

* **Relate** (relate-db, single-file mode) for storage, Cypher queries and the MCP server.
* **Python, Flask** for the planner and web API; **Cytoscape.js** for the graph view; **pytest** for tests.
* **Optional LLM:** the Ask box can use Anthropic's Claude through the Anthropic API. Enter your own key
  as `ANTHROPIC_API_KEY` in a `.env` file (copy `.env.example`); `KAGAZ_MODEL` picks the model. Without a
  key the Ask box uses the built-in graph router, so everything else works with no keys.
* **AI assistance:** Claude (Anthropic) was used as a coding assistant to help research, write and test
  this project during the hackathon.
* **Sample data:** scheme rules are modelled on public portals (MahaDBT, NSP, AICTE); see
  `docs/DATA_CHECK.md`.

## License

MIT. Cytoscape.js is vendored under its own MIT license (`static/cytoscape.LICENSE.txt`).
