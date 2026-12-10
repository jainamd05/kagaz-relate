# Demo video script (about 1 minute 50 seconds)

Record at 1440p or 1080p, browser zoom 90%. Start the app with `python app.py` and open
http://127.0.0.1:5050. Reset the demo first (button top right) so the data is fresh.

| Time | Screen | Say |
|---|---|---|
| 0:00 to 0:12 | Title card or the Kagaz header | "Every year students in India lose scholarships they qualify for. Not because of marks, but because of the order of their papers. This is Kagaz." |
| 0:12 to 0:30 | Priya selected. Point at the headline and the scheme list | "Priya qualifies for three schemes. Kagaz knows each one's rules and deadline, and the papers each paper needs. Two are tight for the 31st, and the reason is one expired income certificate." |
| 0:30 to 0:45 | Click **Income certificate** in the graph, show Why and Impact | "Why does she need it? Kagaz walks the graph: these shortest chains, each hop cited to the portal it came from. If it's expired, all three schemes stall." |
| 0:45 to 1:00 | Point at "Get these first" and "Trips you can make today" | "So: one trip to the notary for a self-declaration, the fastest of three accepted income proofs, and her income certificate is back in 16 days. One college visit covers the bonafide and fee receipt." |
| 1:00 to 1:15 | Switch to **Rahul**. Point at the red critical chain | "Rahul's chain is domicile, then caste, then caste validity: 45 days, and he has 53. Kagaz tells him the domicile certificate is the one he can't delay." |
| 1:15 to 1:25 | Click a document, press **I have it now** | "When he gets a paper, he ticks it and the plan is recomputed and written back into the graph." |
| 1:25 to 1:40 | Ask box: "Why can't I get Pragati?" (Aisha), then "What's the capital of France?" | "Ask in plain words. Answers come only from the graph with citations, and it refuses when the graph has nothing." |
| 1:40 to 1:50 | Terminal: `relate --database data/kagaz.rl --read-only "MATCH (s)-[e:ELIGIBLE_FOR]->(x) RETURN s.name, x.name, e.status"` or Claude Desktop calling the `kagaz` MCP tool | "It's all one Relate file on the student's own laptop. No server, nothing leaves the device, and any agent can read it over MCP." |

Tips: keep the mouse slow; zoom the graph with the scroll wheel before clicking; cut dead air.
