// Kagaz: queries to explore data/kagaz.rl with the Relate CLI, read-only:
//   relate --database data/kagaz.rl --read-only "<query>"

// 1. What is in the store
MATCH (n) RETURN labels(n)[0] AS label, count(*) AS n ORDER BY label;

// 2. The full chain behind one scholarship (every paper, directly or through other papers)
MATCH (:Scheme {id: 'sc_postmatric'})-[:REQUIRES]->(d:Document)-[:NEEDS*0..6]->(x:Document)
RETURN d.name AS required, collect(DISTINCT x.name) AS chain;

// 3. Why does Priya need a ration card? Shortest chain from each scheme she qualifies for
MATCH (:Student {id: 'priya'})-[:ELIGIBLE_FOR]->(s:Scheme)
MATCH p = SHORTEST 1 (s)-[:REQUIRES|NEEDS]->+(d:Document {id: 'ration_card'})
RETURN s.name AS scheme, [n IN nodes(p) | n.name] AS chain;

// 4. What an expired income certificate breaks for Priya
MATCH (:Student {id: 'priya'})-[:ELIGIBLE_FOR]->(s:Scheme)-[:REQUIRES]->(x:Document)
MATCH (x)-[:NEEDS*0..6]->(:Document {id: 'income_cert'})
RETURN s.name AS scheme, s.deadline AS deadline, collect(DISTINCT x.name) AS through;

// 5. Verdicts the planner wrote back as edges
MATCH (st:Student)-[e:ELIGIBLE_FOR]->(s:Scheme)
RETURN st.name, s.name, e.status, e.ready_on, e.slack_days, e.critical_path ORDER BY st.name;

// 6. Why someone is NOT eligible, with the cited rule
MATCH (st:Student)-[e:NOT_ELIGIBLE_FOR]->(s:Scheme)-[:HAS_CRITERION]->(c:Criterion)-[:SUPPORTED_BY]->(src:Source)
WHERE c.id IN e.failed
RETURN st.name, s.name, c.text, src.url;

// 7. Today's trips: papers with no blockers, grouped by office
MATCH (:Student {id: 'rahul'})-[m:MUST_GET]->(d:Document)-[:ISSUED_AT]->(o:Office)
WHERE m.start_day = 0
RETURN o.name AS office, collect(d.name) AS start_today;

// 8. OR-groups: papers that can stand in for each other
MATCH (a:Document)-[n:NEEDS]->(b:Document) WHERE n.group IS NOT NULL
RETURN a.name AS paper, n.group AS group, collect(b.name) AS any_one_of;
