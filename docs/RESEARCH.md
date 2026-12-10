# Research: why Kagaz

Researched on 9 Dec 2026, from the Devpost page, the project gallery, Neo4j's blog and the Relate docs.

## 1. The hackathon

**Relate by Neo4j Hackathon** (relate.devpost.com). Theme: *"Context, connected."* Build something that
shows how connected data helps agents, apps or people find and use the relationships that matter.
No tracks. Online, open worldwide, individuals or teams. About 1,700 participants and 300+ projects in
the gallery at the time of research.

**Deadline:** 11 Dec 2026, 6:00 PM PST (12 Dec, 7:30 AM IST).

**Prizes:** 1st Mac Studio (M5 Max), 2nd Mac mini (M6, 32 GB), 3rd Mac mini (M6, 16 GB).

**Must have**
- Relate actually running (CLI, Rust, Python, Node or WASM; can also talk Bolt/HTTP/MCP).
- Public GitHub repo with the topic **`relate`** (also add `relate-neo4j-hackathon`).
- README covering setup, how and why Relate is used, and which mode: in-memory, directory or single file.
- A **persistent store** (directory or single file) judges can inspect.
- A 1 to 2 minute demo video.
- Judges must be able to clone, run and see the graph without asking anything.

**Judging (100 points)**

| Criterion | Points | How Kagaz targets it |
|---|---|---|
| Relate and connected context | 30 | Three-layer graph in one `.rl` file; answers are paths (SHORTEST, variable-length, OR-groups); verdicts written back as edges; two MCP servers over the same file |
| Functionality and completeness | 25 | Working UI, Q&A, MCP, tests, write-back loop ("I have it now" re-plans instantly) |
| Usefulness | 20 | Real, recurring pain for millions of Indian students; the output is a dated to-do list |
| Creativity | 10 | Paperwork as a dependency graph with critical-path timing; not another agent-memory store |
| Documentation and reproducibility | 15 | `pip install` + `python app.py`, store committed, CLI queries, architecture and demo docs |

**Judges** are all Neo4j people (developer relations and product). They will look hard at whether
the graph is *necessary* and whether Relate is used well.

## 2. What competitors are building

Sampled ~72 of 300+ gallery projects (pages 1 to 3). Clear clusters:

| Cluster | Examples | Crowding |
|---|---|---|
| Agent memory / context for coding agents | ContextMesh, ContextLoom, ContextGraph, CodeContext Graph, TraceGraph (x3), trace-to-graph, Paper Trail, Rulegate | Very crowded |
| "What breaks if I change X" impact analysis | Cascade, Handover, SwitchOff, ExitGraph, Data Impact Graph, TRACEFORGE, Evidence Atlas | Crowded |
| Provenance / evidence / cite-or-refuse | ProofGate, Proofline, Pakistan Graph QA, ISNAD, Runway Ledger, Supersede | Crowded |
| Compliance / finance | Casefold (KYC), PaidOnce, Trailmark, DutyPath, TraceNetX | Medium |
| Health / personal | MyHealthCoach, PainFree CareGraph, LabelPath, Caregiver Permission Check | Medium |
| Science / knowledge | Axiom Trace, Prometheus (patents), PaperGraph, CyberGraph | Medium |
| Education | ConceptTrace, ConnectMe, Proof Please! | Thin |
| India / public services | Paisa Saarthi, QuickBill | Very thin |

Nobody in the sample tackles **government paperwork dependencies** or **scholarships**.

## 3. What has won Neo4j hackathons before

- **Hack the Video Agent Context Graph:** 1st MealPrep (finds contradictions across sources, refuses to
  guess), 2nd Rehearsal (advice restricted to a fixed graph of techniques), 3rd ZooVision (provenance
  graph; deterministic rules set severity, models are not allowed to).
- **HackwithBay 3.0** ("graph used right"): 1st VeriGraph (verdicts as edges, only deterministic code
  writes, the agent reads via NL-to-Cypher, idempotent MERGE), 2nd Constructor (append-only ledger,
  typed schema), 3rd Social Passport (person-to-person edges, community detection, variable-length paths).

**Patterns that win:** the graph answers questions a vector store can't (multi-hop, cross-source);
the data model does work; provenance on every claim; deterministic writes and read-only agents;
a finished, runnable demo.

## 4. Ideas considered

| Idea | Relate fit | Useful | Original | Risk |
|---|---|---|---|---|
| **Kagaz: scholarship paperwork planner** | High: DAG + OR-groups + timing, private single file | High | High (empty niche) | Seed data accuracy, handled by citing sources and labelling it sample |
| Offline disaster relief router | High (offline file) | High | Medium (similar to user's past Aapda Awaaz) | Hard to make realistic in a day |
| Agent memory / coding context | Medium | Medium | Low (most crowded cluster) | Lost in the crowd |
| Exam syllabus prerequisite graph | Medium | Medium | Low (ConceptTrace exists) | Weak "why graph" story |
| Drug interaction graph | High | High | Low (LabelPath exists) | Medical liability |

## 5. Why Kagaz

1. **The graph is the product.** Every answer is a path or a dependency calculation; remove the graph
   and nothing is left. That is the 30-point criterion.
2. **Single-file Relate has a real reason to exist here:** sensitive personal data that should never sit
   on a server, carried as one portable file, usable offline.
3. **Copies what wins:** cited rules, verdicts as edges, one deterministic writer, read-only agents.
4. **Empty niche** in a 300-project field, and a story judges remember: "a student lost their
   scholarship because of the order of the papers, not their marks."
5. **Plays to the team's strengths:** Python, data pipelines, agentic tooling (MCP), plus a domain the
   team lives in (Maharashtra engineering colleges, MahaDBT).

## Sources

- Hackathon page and gallery: relate.devpost.com, relate.devpost.com/project-gallery
- Announcement: neo4j.com/blog/graph-database/announcing-the-relate-by-neo4j-hackathon-2026-build-ai-agents-on-an-embedded-graph-database/
- Past winners: neo4j.com/blog/developer/one-starter-repo-three-winners-neo4j-at-hack-the-video-agent-context-graph/ and neo4j.com/blog/developer/graph-used-right-built-fast-neo4j-at-hackwithbay-3-0/
- Relate docs: relatedb.ai/docs (install, Python, Cypher dialect, MCP)
- Idea list from the organisers: github.com/jexp/relate-ideas
