# Submission checklist (for you to do)

Deadline: **12 Dec 2026, 7:30 AM IST** (11 Dec, 6:00 PM PST). Aim to submit by the evening of 11 Dec IST.

- [ ] Run it yourself: `pip install -r requirements.txt && python app.py`, click through all three students.
- [ ] Optional: install the Relate CLI (relatedb.ai/docs/get-started/install) and run a query from `cypher/explore.cypher`.
- [ ] Optional: try the MCP server in Claude Desktop or Claude Code with `.mcp.json`.
- [ ] Take a screenshot, save it as `docs/screenshot.png`, and uncomment the image line in the README.
- [ ] Create a **public** GitHub repo, push everything **including `data/kagaz.rl`**.
- [ ] Add repo topics: **`relate`** (required) and `relate-neo4j-hackathon` (recommended).
- [x] README clone link points to github.com/jainamd05/kagaz-relate (change it if you pick another name).
- [ ] Record the 1 to 2 minute video using `docs/DEMO_SCRIPT.md`, upload to YouTube (unlisted is fine).
- [ ] Fill in the Devpost form with the text below. Add team members if any.
- [ ] Before you submit, read the rules page yourself and accept the terms there; that part is yours.

## Devpost text (draft, edit freely)

**Name:** Kagaz: the paperwork graph for scholarships

**Tagline:** Every scholarship form, traced back to the paper you need first.

**Inspiration.** In Maharashtra alone, lakhs of students apply for MahaDBT and NSP scholarships each
year. Many miss out because a caste validity certificate needs a caste certificate, which needs a
domicile certificate, which needs a school leaving certificate, each from a different office, each
taking weeks. The rules are public. The chain is not.

**What it does.** Kagaz models schemes, their cited eligibility rules, required documents, the
documents those documents need (including "any one of" alternatives), and the offices that issue
them, as a graph in a single Relate file. Add what a student holds and it tells them which schemes
they qualify for, whether each deadline is still reachable, the critical chain of papers, what to do
today, which office trips to batch, and what an expired paper breaks. A cite-or-refuse Ask box and an
MCP server let people and agents query the same graph.

**How we built it.** Python + Relate (single-file mode, `data/kagaz.rl`), Flask, vanilla JS with
Cytoscape.js. The planner runs an earliest-finish calculation over the `NEEDS` DAG with OR-groups and
"receipt is enough" edges, then writes verdicts back as `ELIGIBLE_FOR`, `NOT_ELIGIBLE_FOR` and
`MUST_GET` edges in one transaction. Everything else (UI, Q&A, MCP) reads those edges with Cypher
through read-only connections, so agents can't change a student's records.

**Why Relate, and which mode.** Single file. The data is personal (caste, income, disability), so it
should live on the student's device, work offline, and be easy to back up or hand to a scholarship
cell. Judges can open the same file read-only.

**Challenges.** Modelling alternatives ("income proof = Talathi report OR ITR OR self-declaration")
and documents where an application receipt is enough, without losing simple Cypher paths.

**What's next.** Load real scheme exports, WASM build for a zero-install web page, expiry reminders,
Marathi and Hindi UI.

**Built with:** relate, neo4j, cypher, python, flask, cytoscape.js, mcp
