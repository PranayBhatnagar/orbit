# Orbit Upskill Challenge — Gamification Protocol & 30-Week Roadmap

**Purpose:** This is the authoritative progression, scoring, scheduling, assessment and daily plan specification for the challenge. Orbit must implement the rules as written, with persistence. The companion **Master Curriculum & Competency Checklist** defines the complete topic inventory.

## 1. Challenge structure
- 30 weeks / 210 days.
- 6 study days per week + Day 7 revision, assessment, reflection and planning.
- Target 180 focused minutes/day. A study day is not complete merely by opening a resource or marking a topic.
- Schedule is fixed as the intended plan. The app may let me reschedule or defer, but must preserve the intended assignment and track completion/missed work rather than silently replacing it.
- Daily study spans multiple tracks. The dominant topic for the day is listed below; cross-track blocks are expected as described in the daily template.
- A missed day should be recoverable. No streak shaming, automatic level loss or calendar-based level unlocks.

## 2. Daily study template (180 minutes)
Default template:
- **DSA — 60 min:** concept/pattern, 1–3 problem attempts, complexity and notes.
- **System Design / Core CS — 40 min:** alternate design and CS topics, or combine according to the week's schedule.
- **AI/ML/GenAI — 40 min:** concepts, implementation, experiment or evaluation.
- **Practical / project — 30 min:** code, tests, diagrams, implementation or lab.
- **Revision — 10 min:** spaced-repetition due items, mistake log and recall.

Weekly assessment day may reallocate time (e.g. 60–90 minutes assessment, remaining time remediation and review) while keeping a target of three hours. Record actual focused minutes separately from planned minutes.

## 3. XP rules
XP is awarded only for focused, verifiable effort. Passive videos, browsing resources, opening the app, copying code, or checking boxes without work do not earn XP.

| Action | XP | Rules |
|---|---:|---|
| Focused study session | +10 | At least one focused block; log what was learned |
| Independently solved DSA problem | +10 | No copied solution; record approach and complexity; difficulty may be tracked |
| Practical implementation | +15 | Working change, code or lab evidence |
| Concept explained without notes | +10 | Recall/explain-back recorded or assessed |
| System design exercise | +15 | Diagram or structured design with trade-offs |
| Weekly assessment passed | +25 | Pass threshold met; one award per weekly assessment |
| Milestone project completed | +50 | Accepted milestone and evidence |
| Mock interview completed | +30 | Completed mock plus feedback/review |

Recommended guardrails: no duplicate awards for the same evidence/action; activity logs should include date, activity, track, minutes, XP, evidence, and notes. The app may suggest XP but user-confirmed activity or verifiable completion should control awards. Avoid exploit loops.

## 4. Levels (20 ranks)
Levels progress from **Initiate** to **Master Engineer**. Levels require both XP threshold and competency gate. Calendar advancement alone never unlocks a level. The XP thresholds below are suggested cumulative thresholds; they should be stored/configurable, not hard-coded in presentation.

| Level | Rank | Suggested cumulative XP | Competency gate |
|---:|---|---:|---|
| 1 | Initiate | 0 | Challenge started; baseline diagnostic recorded |
| 2 | Apprentice | 150 | Foundation recall and basic array/string problems |
| 3 | Problem Solver | 350 | Hashing/prefix/two-pointer basics independently demonstrated |
| 4 | Coder | 600 | Search/sort and stack/queue patterns assessed |
| 5 | Engineer | 900 | Linked-list competency and working tested mini-project |
| 6 | Developer | 1,250 | Recursion/backtracking basics plus caching practical |
 | 7 | Analyst | 1,650 | Tree traversal and reliable async/message workflow assessed |
 | 8 | Architect | 2,100 | BST fundamentals and first system design case defended |
 | 9 | Specialist | 2,600 | Graph traversal and containerized service demonstrated |
 | 10 | Advanced Engineer | 3,150 | Shortest paths/MST basics plus deployment/cloud assessment |
 | 11 | System Builder | 3,750 | DP foundations and ML fundamentals assessment passed |
 | 12 | Backend Engineer | 4,400 | Production-style backend with auth, DB, migrations and tests demonstrated |
 | 13 | AI Engineer | 5,100 | Advanced RAG pipeline implemented and explained |
 | 14 | AI Specialist | 5,850 | Stateful agent, evaluation and AI security competency gate passed |
 | 15 | Senior Problem Solver | 6,650 | Advanced DSA and machine coding timed gate passed |
 | 16 | System Architect | 7,500 | Distributed systems design and architecture gate passed |
 | 17 | Production Engineer | 8,400 | Deployment, observability, debugging and RCA practical gate passed |
 | 18 | Interview Ready | 9,350 | Project deep dives, STAR set and mock interview gate passed |
 | 19 | Elite Engineer | 10,350 | Capstone and full interview-loop readiness review passed |
 | 20 | Master Engineer | 11,400 | Final comprehensive assessment passed across all six tracks |

**Level gate mechanics:**
- Each level has XP threshold AND an assessment/gate.
- If XP is reached early, rank remains pending until the gate passes.
- If gate passes but XP is short, gate remains complete and level activates once XP threshold is met.
- Failed assessment triggers remediation tasks and a retake; no punitive XP loss.
- The weekly roadmap's milestone level is a target, not an automatic unlock.

## 5. Weekly assessment rubric
Score each weekly assessment out of 100:
- DSA/problem solving: 30 points (correctness, edge cases, complexity, independence)
- Concept recall/explanation: 20 points (clear, accurate explanation without notes)
- Practical implementation: 20 points (working artifact, tests, quality)
- System design/architecture: 20 points (requirements, model, trade-offs, failure cases)
- Reflection/revision discipline: 10 points (mistake log, recall, next actions)
**Pass:** 75/100 overall AND minimum 40% in each applicable section. For a track-specific milestone, the relevant gate must also be passed. Weekly Day 7 assessment may be lighter in early weeks and progressively cumulative later.

Assessment statuses: scheduled → in_progress → passed / needs_remediation. Store score, section scores, attempts, feedback, evidence, remediation, and next retake date. A retake should use a fresh or variant task where possible.

## 6. Achievement badges
- DSA: first 10, 25, 50, 100, 150, 200 independent solves.
- Consistency: 7-, 30-, 50-, 100-day streaks (count focused study days; allow rest/recovery rules).
- Design: first system design; 5 designs completed.
- Build: first deployed backend; first production-style API; first machine-coding set.
- AI: first RAG; first tool-using agent; first evaluation pipeline; first AI-security review.
- Career: first mock; 10 mocks; two project deep dives; 10 STAR stories.
- Rank: Level 10, Level 15 and Level 20.
Badges are milestones, not substitutes for competency gates.

## 7. Spaced repetition and revision
Use review intervals of **1, 3, 7, 14 and 30 days** from initial learning or last successful review. Each review should be active recall, a short quiz, re-solving, explaining or re-implementing—not rereading alone. Successful recall advances the interval; failed recall resets to a shorter interval and creates a remediation item. Orbit should surface due reviews on the daily plan and allow snooze/reschedule with a reason.

## 8. Weekly cadence
- Days 1–5: new concepts plus guided/independent practice.
- Day 6: integration/practical build, cumulative problems and catch-up.
- Day 7: revision, weekly assessment, reflection, and next-week planning.
- Each week includes a milestone deliverable and target rank. Level promotion remains assessment-gated.

## 9. Thirty-week progression overview

### Week 1 — Foundations I
**Focus:** Complexity, arrays/strings, Python basics, HTTP/client-server, LLM/token basics
**Target rank:** Initiate
- **Day 1 (Day 1):** Kickoff: baseline diagnostic; set up DSA repository and mistake log; Big-O intuition; Python variables/functions; client-server overview; LLM/token basics.
- **Day 2 (Day 2):** Array/list traversal and indexing; time/space analysis of common operations; Python loops/functions practice; HTTP request/response structure.
- **Day 3 (Day 3):** In-place operations, insert/delete and shifting; mutable vs immutable/reference basics; analyze nested loops; prompt/token/context-window concepts.
- **Day 4 (Day 4):** String traversal and transformations; frequency counting intro; Python slicing/unpacking; HTTP methods/status codes; call a hosted LLM API from a minimal script.
- **Day 5 (Day 5):** Hash map/set intro and duplicate/anagram patterns; recursion/base-case intro; Git commits/branches; write a small FastAPI endpoint that invokes an LLM safely.
- **Day 6 (Day 6):** Solve 3–5 foundational array/string problems independently; explain complexities; clean repo, README and a short reflection; identify weak spots.
- **Day 7 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** baseline and starter repository

### Week 2 — Foundations II
**Focus:** Hashing, prefix sums, two pointers, iterators, SQL joins, REST pagination, embeddings
**Target rank:** Apprentice
- **Day 8 (Day 1):** Hash maps/sets and frequency tables; Python comprehensions and iterable concepts; relational keys; build CRUD endpoint plan.
- **Day 9 (Day 2):** Prefix and suffix sums; range-sum problems; SQL INNER/LEFT joins; REST pagination and response contracts.
- **Day 10 (Day 3):** Difference-array intuition and anagram/grouping patterns; Python iterators/generators; SQL join exercises; add pagination to API.
- **Day 11 (Day 4):** Two-pointer patterns: opposite direction; merge sorted sequences; SQL aggregation/grouping; API validation with Pydantic.
- **Day 12 (Day 5):** Sliding-window intro and fixed windows; decorator/context-manager basics; embedding concepts and similarity use cases; add DB persistence to CRUD app.
- **Day 13 (Day 6):** Weekly review: redo missed problems; explain hashing/prefix sums/two pointers; SQL join quiz; test CRUD API and document its endpoints.
- **Day 14 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** CRUD API with persistence and pagination

### Week 3 — Foundations III
**Focus:** Binary search/sorting, Python OOP, OS processes/threads, DB indexes, TCP/UDP/TLS, vector search
**Target rank:** Problem Solver
- **Day 15 (Day 1):** Linear vs binary search; invariant and boundary reasoning; Python classes/objects; process vs thread basics.
- **Day 16 (Day 2):** Lower/upper bound and first/last occurrence; sorting fundamentals; OOP encapsulation; relational indexes and their purpose.
- **Day 17 (Day 3):** Rotated-array search; custom keys/comparators; inheritance vs composition; TCP/UDP characteristics.
- **Day 18 (Day 4):** Merge sort and quicksort concepts; recursion call stack; TLS/certificate/handshake overview; inspect a DB query plan.
- **Day 19 (Day 5):** Matrix search/traversal; stable vs unstable sorting; Python reference/copy behavior; vector embeddings and similarity search.
- **Day 20 (Day 6):** Timed search/sort practice; OOP explain-back; networking quiz; build a tiny semantic-search prototype and review mistakes.
- **Day 21 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** semantic-search prototype

### Week 4 — Foundations IV
**Focus:** Stacks/queues, OOP/SOLID/patterns, auth/transactions, RAG introduction, notification service
**Target rank:** Coder
- **Day 22 (Day 1):** Stack/queue operations and use cases; OOP abstraction/polymorphism; API auth vs authorization.
- **Day 23 (Day 2):** Circular queue/deque; SOLID overview; transaction/ACID basics; RAG pipeline components.
- **Day 24 (Day 3):** Balanced parentheses and min-stack; Strategy/Factory patterns; JWT concepts; build a basic notification API design.
- **Day 25 (Day 4):** Monotonic stack intro; dependency injection; DB transaction boundaries; RAG chunking and metadata fundamentals.
- **Day 26 (Day 5):** Next/previous greater element; unit tests/mocking; authorization checks; implement a small notification service with tests.
- **Day 27 (Day 6):** Review stacks/queues and pattern choices; explain SOLID/patterns; auth/transaction quiz; demo notification service and record issues.
- **Day 28 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** tested notification service

### Week 5 — Foundations V
**Focus:** Linked lists, cycle detection, LRU, testing/async, RAG ingestion/chunking, document Q&A
**Target rank:** Engineer
- **Day 29 (Day 1):** Linked-list node and traversal; Python pytest/fixtures; document parsing and ingestion stages.
- **Day 30 (Day 2):** Insert/delete/reverse linked list; iterative vs recursive reasoning; mocking; fixed and recursive chunking trade-offs.
- **Day 31 (Day 3):** Middle node and Floyd cycle detection/entry; async/await overview; chunk overlap and metadata; implement ingestion pipeline.
- **Day 32 (Day 4):** Merge lists and remove nth-from-end; integration testing; embedding generation/storage; document retrieval design.
- **Day 33 (Day 5):** Reverse in groups (guided then independent); LRU concept; async API practice; build a basic document Q&A/RAG prototype.
- **Day 34 (Day 6):** Redo linked-list problems; testing/async recap; trace RAG ingestion and retrieval; demo Q&A, record retrieval failure cases.
- **Day 35 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** document Q&A prototype

### Week 6 — Intermediate I
**Focus:** Recursion/backtracking, reverse proxies/load balancers/Redis, hybrid retrieval, cache prototype
**Target rank:** Developer
- **Day 36 (Day 1):** Recursion state/base cases and recursion-tree thinking; reverse proxy vs load balancer; cache motivation.
- **Day 37 (Day 2):** Subsets/subsequences; fixed/variable backtracking state; Redis primitives and cache-aside pattern.
- **Day 38 (Day 3):** Permutations/combinations; caching TTL and invalidation; hybrid retrieval concept (keyword + semantic).
- **Day 39 (Day 4):** Combination sum/backtracking; API timeout/retry design; implement Redis cache for a read-heavy endpoint.
- **Day 40 (Day 5):** Backtracking pruning; longest/shortest window revision; hybrid search experiment; add cache metrics or hit/miss logging.
- **Day 41 (Day 6):** Review recursion and window patterns; explain proxy/load balancer; compare cache strategies; measure prototype and assess.
- **Day 42 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** cache prototype with metrics

### Week 7 — Intermediate II
**Focus:** Trees, BFS/DFS, microservices, Kafka/queues, retries/DLQ/idempotency, tool-calling agent
**Target rank:** Analyst
- **Day 43 (Day 1):** Binary-tree terminology and recursive DFS traversals; monolith vs microservices; async queue purpose.
- **Day 44 (Day 2):** Preorder/inorder/postorder and iterative traversals; Kafka topics/partitions/consumer groups concepts.
- **Day 45 (Day 3):** Level-order BFS and tree height/depth; producer/consumer flow; ordering and delivery semantics.
- **Day 46 (Day 4):** Tree diameter/balance; retries/backoff/DLQ; idempotency keys; design reliable task processing.
- **Day 47 (Day 5):** Tree path problems; LLM tool schemas/function calling; build a constrained single-tool agent or tool-calling demo.
- **Day 48 (Day 6):** Tree traversal quiz and timed problems; messaging failure scenarios; demo tool-calling workflow; review logs and safety.
- **Day 49 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** tool-calling workflow

### Week 8 — Intermediate III
**Focus:** BST, LCA, kth, serialization, requirements/estimation/APIs/data models/replication/sharding/eventual consistency
**Target rank:** Architect
- **Day 50 (Day 1):** BST property/search/insert; system design requirements and scope; functional vs non-functional requirements.
- **Day 51 (Day 2):** BST validation/delete concepts; back-of-envelope estimation; API endpoint design and data modeling.
- **Day 52 (Day 3):** LCA and kth smallest/largest; serialization/deserialization; replication and read replicas.
- **Day 53 (Day 4):** Reconstruct tree from traversals; sharding/partitioning/consistent hashing; eventual consistency trade-offs.
- **Day 54 (Day 5):** Tree views and mixed tree practice; design a URL shortener (requirements, APIs, schema, high-level architecture).
- **Day 55 (Day 6):** Full URL-shortener review presentation; estimate scale and defend trade-offs; BST timed assessment; capture design feedback.
- **Day 56 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** URL-shortener design document

### Week 9 — Intermediate IV
**Focus:** Heaps/top-K/greedy/intervals, CAP/leader election/saga/outbox/circuit breakers, rate limiter design
**Target rank:** Architect
- **Day 57 (Day 1):** Heap operations and priority queues; CAP trade-off framing; availability and partition scenarios.
- **Day 58 (Day 2):** Top-K problems; greedy reasoning; leader election/consensus at a conceptual level.
- **Day 59 (Day 3):** Intervals: sort/merge/scheduling; Saga and Outbox pattern; transaction boundaries across services.
- **Day 60 (Day 4):** Circuit breakers and bulkheads; retries/backpressure; design rate limiter requirements and algorithms.
- **Day 61 (Day 5):** Implement or sketch rate limiter (fixed/sliding window/token bucket); heap/greedy timed problems; discuss distributed counters.
- **Day 62 (Day 6):** Review heaps, intervals and greedy; distributed-failure quiz; present rate limiter design; remediation for weak areas.
- **Day 63 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** rate-limiter implementation/design

### Week 10 — Intermediate V
**Focus:** Graphs BFS/DFS/components/cycles, observability, Kubernetes intro, Docker Compose
**Target rank:** Specialist
- **Day 64 (Day 1):** Graph representation; BFS/DFS; logs vs metrics vs traces; Docker images/containers refresher.
- **Day 65 (Day 2):** Connected components; cycle detection; observability signals; Compose services, networks and volumes.
- **Day 66 (Day 3):** Directed/undirected graph traversal; structured logging and health endpoints; Dockerfile best practices.
- **Day 67 (Day 4):** Graph edge cases and complexity; Prometheus/Grafana concepts; instrument a small API.
- **Day 68 (Day 5):** Solve graph traversal problems; Compose a backend+DB+cache stack; add health checks and logs.
- **Day 69 (Day 6):** Graph assessment; inspect container health; explain logs/metrics/traces; demo compose stack and review.
- **Day 70 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** containerized multi-service stack

### Week 11 — Advanced I
**Focus:** Bipartite, topo sort, DSU, Kubernetes config/networking/secrets/storage/probes/limits; local cluster
**Target rank:** Specialist
- **Day 71 (Day 1):** Bipartite checking via BFS/DFS coloring; K8s control-plane/node concepts; namespace and workload basics.
- **Day 72 (Day 2):** Topological sorting and Kahn's algorithm; Pods/Deployments/ReplicaSets; config vs secrets.
- **Day 73 (Day 3):** DSU union/find, path compression and union-by-size/rank; Services and basic cluster networking.
- **Day 74 (Day 4):** Cycle detection and DAG scheduling; ConfigMaps/Secrets; persistent volumes/PVC concepts.
- **Day 75 (Day 5):** Practice graph algorithms; liveness/readiness/startup probes and resource requests/limits; deploy a sample app locally if environment permits.
- **Day 76 (Day 6):** Graph pattern review; Kubernetes architecture quiz; validate a deployment and its probes/config; weekly assessment.
- **Day 77 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** local Kubernetes deployment exercise

### Week 12 — Advanced II
**Focus:** Shortest paths/MST, notification/file/task queue designs, cloud/Terraform/CI/CD
**Target rank:** Advanced Engineer
- **Day 78 (Day 1):** Dijkstra and shortest-path constraints; design notification service requirements/API/data model.
- **Day 79 (Day 2):** Bellman-Ford and negative edges; notification delivery/retries/idempotency; cloud service categories.
- **Day 80 (Day 3):** Floyd-Warshall and all-pairs use cases; file-storage design and object storage; CI pipeline stages.
- **Day 81 (Day 4):** Prim and Kruskal MST; distributed task queue design; Terraform/IaC state and safe changes.
- **Day 82 (Day 5):** Multi-source BFS and weighted graph practice; implement a small queue-backed worker or CI pipeline exercise.
- **Day 83 (Day 6):** Shortest-path/MST quiz; present notification/file/task queue design; review Terraform/CI concepts and artifacts.
- **Day 84 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** notification/file/task design + cloud pipeline exercise

### Week 13 — Advanced III
**Focus:** DP foundations and ML fundamentals: recursion→memoization→tabulation, evaluation, data splits
**Target rank:** Advanced Engineer
- **Day 85 (Day 1):** DP identification, state/transition/base cases; supervised vs unsupervised; train/validation/test split.
- **Day 86 (Day 2):** Fibonacci/climbing stairs memoization and tabulation; classification vs regression; overfit/underfit.
- **Day 87 (Day 3):** House robber/1D DP; feature engineering and preprocessing; data leakage examples.
- **Day 88 (Day 4):** Grid DP basics; linear/logistic regression intuition; metrics confusion matrix/precision/recall/F1.
- **Day 89 (Day 5):** DP space optimization; trees/ensembles and clustering overview; evaluate a small ML experiment.
- **Day 90 (Day 6):** Solve two DP problems under time; ML concept recall; discuss metric selection and leakage; weekly assessment.
- **Day 91 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** small ML evaluation notebook or experiment

### Week 14 — Advanced IV
**Focus:** Knapsack/subset/partition/coin change/LCS/LIS; neural nets, backprop, NLP, attention, transformers
**Target rank:** Advanced Engineer
- **Day 92 (Day 1):** 0/1 knapsack state and transition; neurons/layers/activations; loss functions.
- **Day 93 (Day 2):** Subset sum/partition; gradient descent, SGD, Adam; training loop intuition.
- **Day 94 (Day 3):** Coin change variants; backpropagation concept; tokenization and embeddings.
- **Day 95 (Day 4):** LCS and LIS; attention/self-attention; why transformer architecture matters.
- **Day 96 (Day 5):** DP variants and reconstruction; encoder/decoder, positional encoding, BERT vs GPT; pretraining/fine-tuning.
- **Day 97 (Day 6):** Timed DP practice; explain training/backprop/attention; make a concept map from ML to transformer; assess.
- **Day 98 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** transformer concept map and experiment summary

### Week 15 — Advanced V
**Focus:** Edit distance/string/grid/tree DP; FastAPI auth/RBAC/SQLAlchemy/Alembic/async/production backend
**Target rank:** System Builder / Backend Engineer
- **Day 99 (Day 1):** Edit distance; backend request/response lifecycle; Pydantic validation and typed contracts.
- **Day 100 (Day 2):** String/grid DP; authn vs authz, JWT and RBAC design; SQLAlchemy ORM and query basics.
- **Day 101 (Day 3):** Tree DP introduction; Alembic migrations and safe schema changes; async DB/API patterns.
- **Day 102 (Day 4):** Mixed DP review; middleware, centralized errors, logging and configuration; API test design.
- **Day 103 (Day 5):** Build/extend production-style FastAPI service with auth, DB, migration, tests and docs; review security basics.
- **Day 104 (Day 6):** DP assessment; API code review checklist; demo backend and defend design; level gate review.
- **Day 105 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** production-style backend with tests

### Week 16 — AI Specialization I
**Focus:** Tries/bit/GCD/LCM/sieve; LLM sampling/context/structured outputs/tools/streaming/model comparison
**Target rank:** Backend Engineer
- **Day 106 (Day 1):** Trie fundamentals and prefix search; LLM tokens/tokenizer and context window.
- **Day 107 (Day 2):** Bit operations and XOR patterns; temperature/top-p/top-k; structured output validation.
- **Day 108 (Day 3):** GCD/LCM and number theory; tool/function calling; proprietary vs open-weight model trade-offs.
- **Day 109 (Day 4):** Prime sieve; streaming and multi-turn context; quantization/inference/cost overview.
- **Day 110 (Day 5):** Segment/Fenwick introduction or practice; compare models using a small task and controlled prompt; record quality/cost/latency.
- **Day 111 (Day 6):** Advanced-pattern quiz; LLM concepts explain-back; validate structured tool output; review experiments.
- **Day 112 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** LLM comparison experiment report

### Week 17 — AI Specialization II
**Focus:** Segment/Fenwick/advanced binary/sweep; PDF/OCR/layout, chunking, rewriting, hybrid retrieval, reranking
**Target rank:** AI Engineer
- **Day 113 (Day 1):** Segment-tree purpose and range queries; document ingestion architecture and parser choices.
- **Day 114 (Day 2):** Fenwick tree and updates; OCR/layout extraction failure modes; normalize extracted text.
- **Day 115 (Day 3):** Advanced binary-search-on-answer and sweep line; hierarchical/semantic chunking and metadata.
- **Day 116 (Day 4):** Segment/Fenwick practice; query rewriting/multi-query retrieval; hybrid keyword+vector search.
- **Day 117 (Day 5):** Reranking and context assembly; implement an advanced retrieval pipeline improvement and test against baseline.
- **Day 118 (Day 6):** Algorithm review; map document failure modes; compare baseline/improved retrieval; record evidence and next review.
- **Day 119 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** advanced retrieval improvement report

### Week 18 — AI Specialization III
**Focus:** Mixed DSA and evaluation: golden sets, retrieval metrics, context relevance, faithfulness, LLM judge, regression
**Target rank:** AI Engineer
- **Day 120 (Day 1):** Create a golden dataset with representative and adversarial questions; mixed array/hash DSA warm-up.
- **Day 121 (Day 2):** Retrieval precision/recall; build evaluation script for retrieved chunks; baseline measurements.
- **Day 122 (Day 3):** MRR/NDCG intuition and calculation; context relevance/answer relevance rubrics; score sample outputs.
- **Day 123 (Day 4):** Faithfulness/groundedness/hallucination evaluation; compare evaluator outputs with human labels.
- **Day 124 (Day 5):** Prompt/model regression suite and A/B comparison; improve one failure class; document evaluation limits.
- **Day 125 (Day 6):** Mixed timed DSA set; review eval metrics and test results; present evaluation pipeline and gate assessment.
- **Day 126 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** RAG evaluation report and test suite

### Week 19 — AI Specialization IV
**Focus:** Graph/DP revision; agents, ReAct, tool selection, LangGraph, state, persistence, checkpoints, multi-agent
**Target rank:** AI Specialist
- **Day 127 (Day 1):** Graph/DP revision set; agent vs deterministic workflow; define tool boundaries.
- **Day 128 (Day 2):** ReAct/planning loop and tool selection; design agent state and memory.
- **Day 129 (Day 3):** LangGraph graph/state concepts; conditional routes and node responsibilities.
- **Day 130 (Day 4):** Persistence/checkpoint/resume; retries and recovery; parallel tools and concurrency risks.
- **Day 131 (Day 5):** Multi-agent patterns and when not to use them; build a small stateful agent workflow with traceability.
- **Day 132 (Day 6):** Graph/DP quiz; agent architecture oral explanation; test timeout/retry/checkpoint cases; review.
- **Day 133 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** stateful agent demo with trace

### Week 20 — AI Specialization V
**Focus:** DSA revision; AI security, prompt injection, ACLs, PII, tool permissions, retries/fallbacks/cost/latency
**Target rank:** AI Specialist
- **Day 134 (Day 1):** Threat model an AI feature; prompt and indirect injection; untrusted input boundaries.
- **Day 135 (Day 2):** Data leakage and tenant isolation; RAG ACL/filter design; PII minimization and safe logging.
- **Day 136 (Day 3):** Tool permission design/least privilege; output validation; human approval for sensitive operations.
- **Day 137 (Day 4):** Provider failure, timeout, retry/backoff, fallback and model routing; latency/cost budgets.
- **Day 138 (Day 5):** Cache/semantic cache and rate limits; run adversarial test cases; write security/reliability checklist.
- **Day 139 (Day 6):** DSA mixed review; AI security threat-model assessment; demo safe behavior and failure handling; level gate.
- **Day 140 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** AI threat model and mitigations

### Week 21 — Architecture & Problem Solving I
**Focus:** Advanced DSA patterns; LRU, rate limiter, scheduler, crawler/search designs; LLD; senior-level practice
**Target rank:** Senior Problem Solver
- **Day 141 (Day 1):** Review monotonic stack and binary-search-on-answer; LRU cache design and operations.
- **Day 142 (Day 2):** Advanced backtracking/DP optimization; rate limiter algorithms and trade-offs.
- **Day 143 (Day 3):** Segment/Fenwick review; job scheduler requirements, data structures and failure cases.
- **Day 144 (Day 4):** Sweep-line/interval patterns; crawler/search architecture; dedupe, queue, politeness and indexing.
- **Day 145 (Day 5):** Machine-code one component under time; write tests and complexity; design trade-off explanation.
- **Day 146 (Day 6):** Timed mixed DSA; LLD review; present LRU/rate limiter/scheduler/crawler; identify interview gaps.
- **Day 147 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** advanced machine-coding/design bundle

### Week 22 — Architecture & Problem Solving II
**Focus:** Chat/news feed/e-commerce/payment/ride-hailing/video designs; mixed DSA + design mock
**Target rank:** Senior Problem Solver
- **Day 148 (Day 1):** Chat system: requirements, WebSocket, storage, presence, ordering and delivery.
- **Day 149 (Day 2):** News feed: fan-out strategies, ranking, cache, pagination and consistency.
- **Day 150 (Day 3):** E-commerce checkout/payment: inventory, idempotency, payment states, saga and failure handling.
- **Day 151 (Day 4):** Ride-hailing: location updates, matching, geospatial indexes, latency and reliability.
- **Day 152 (Day 5):** Video streaming: upload/transcode, object storage, CDN, adaptive bitrate and telemetry; compare architectures.
- **Day 153 (Day 6):** Full mixed DSA + system-design mock; time-boxed; score communication, correctness, trade-offs and gaps.
- **Day 154 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** five large-scale design write-ups

### Week 23 — Architecture & Problem Solving III
**Focus:** Consistency, replication, sharding, hashing, Kafka delivery, Saga/Outbox/backpressure/fault tolerance; distributed task system
**Target rank:** System Architect
- **Day 155 (Day 1):** Consistency models and replication; choose consistency for use cases.
- **Day 156 (Day 2):** Sharding, consistent hashing, partition rebalancing and hot partitions.
- **Day 157 (Day 3):** Kafka ordering/delivery semantics, consumer groups and idempotency; failure/replay strategy.
- **Day 158 (Day 4):** Saga, Outbox, retries, DLQ and backpressure; distributed failure analysis.
- **Day 159 (Day 5):** Design a distributed task-processing system end-to-end with observability and recovery.
- **Day 160 (Day 6):** Present distributed task system; draw failure flows; quiz consistency/partitioning; design assessment.
- **Day 161 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** distributed task system design

### Week 24 — Architecture & Problem Solving IV
**Focus:** Docker/Kubernetes/autoscale/CI/CD/rollout/canary/Terraform/IAM/networking/deploy/rollback
**Target rank:** System Architect
- **Day 162 (Day 1):** Review Docker image layers, multi-stage builds, networks and volumes; optimize a Dockerfile.
- **Day 163 (Day 2):** Kubernetes Deployment/Service/Ingress/ConfigMap/Secret; deploy and inspect a containerized app.
- **Day 164 (Day 3):** Autoscaling, probes, requests/limits, IAM/service accounts and networking review.
- **Day 165 (Day 4):** CI/CD pipeline: build, test, scan, artifact, deploy; rolling vs blue-green vs canary.
- **Day 166 (Day 5):** Terraform state/plan/apply concepts; deployment/rollback exercise; document release strategy.
- **Day 167 (Day 6):** Practical deployment assessment: explain each resource, failure signal, rollout and rollback; weekly review.
- **Day 168 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** deploy/rollback exercise

### Week 25 — Architecture & Problem Solving V
**Focus:** Logs/metrics/traces, Prometheus/Grafana/Loki/OTel, load/stress/profiling, debug, bottlenecks, RCA
**Target rank:** Production Engineer
- **Day 169 (Day 1):** Structured logs and correlation IDs; log levels; design useful dashboards.
- **Day 170 (Day 2):** Metrics, Prometheus and Grafana; choose service/infra metrics and alert thresholds.
- **Day 171 (Day 3):** Distributed traces and OpenTelemetry; trace a slow request across components.
- **Day 172 (Day 4):** Load/stress testing, profiling and bottleneck diagnosis across CPU, memory, DB and API.
- **Day 173 (Day 5):** Run incident simulation; RCA timeline, contributing causes, corrective/preventive actions; reliability review.
- **Day 174 (Day 6):** Observability practical: explain logs/metrics/traces; identify bottleneck from evidence; produce RCA and assessment.
- **Day 175 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** observability dashboard + incident RCA

### Week 26 — Interview Preparation I
**Focus:** Two primary project deep dives, architecture diagrams, APIs, DB/performance/reliability/AI/eval/cost/latency; presentation
**Target rank:** Production Engineer
- **Day 176 (Day 1):** Choose two flagship projects and one backup; outline business context, role and measurable outcomes.
- **Day 177 (Day 2):** Draw architecture diagrams; explain component boundaries, deployment and data flow.
- **Day 178 (Day 3):** Deep dive APIs, contracts, data model, auth, DB transactions and integration choices.
- **Day 179 (Day 4):** Deep dive performance, reliability, scaling, incidents, optimization and trade-offs.
- **Day 180 (Day 5):** Deep dive AI architecture/evaluation/security/cost/latency; rehearse 10-minute technical walkthrough.
- **Day 181 (Day 6):** Mock project interview; score clarity, ownership, defensibility and depth; update project notes.
- **Day 182 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** project deep-dive package

### Week 27 — Interview Preparation II
**Focus:** STAR behavioral library, ownership/conflict/incident/failure/ambiguity/learning/prioritization/switch; coding & behavioral mocks
**Target rank:** Interview Ready
- **Day 183 (Day 1):** Draft STAR stories for challenge, ownership and conflict; refine concise tell-me-about-yourself.
- **Day 184 (Day 2):** Stories for incident, mistake/failure, learning and feedback; practice without memorized-sounding scripts.
- **Day 185 (Day 3):** Stories for ambiguity, prioritization, deadline pressure and improvement; company/role motivation.
- **Day 186 (Day 4):** Behavioral mock; follow-up probing; strengthen evidence and reflection.
- **Day 187 (Day 5):** Coding mock and project mock; rehearse salary/switch conversation; build targeted-company notes.
- **Day 188 (Day 6):** Mock day: coding + behavioral; review rubric; finalize 10 STAR stories and readiness gaps.
- **Day 189 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** STAR library + mock feedback

### Week 28 — Interview Preparation III
**Focus:** Capstone: full-stack AI document intelligence with auth, DB, upload, parsing, ingestion, retrieval, RAG, evaluation, security, cache, jobs, monitoring, containerization, deploy, tests/docs
**Target rank:** Interview Ready
- **Day 190 (Day 1):** Capstone scope, requirements, user personas, non-functional requirements, architecture diagram, repo setup and milestones.
- **Day 191 (Day 2):** Backend API, auth/RBAC, database schema/migrations, upload contract, validation and test strategy.
- **Day 192 (Day 3):** Parsing/ingestion pipeline, background jobs, chunking, metadata, embeddings and vector store.
- **Day 193 (Day 4):** Retrieval: hybrid search, filters, query rewrite/rerank, citations and grounded answer flow.
- **Day 194 (Day 5):** Evaluation dataset and metrics; security threat model; caching, retries, monitoring, cost/latency; containerize and deploy a working slice.
- **Day 195 (Day 6):** Capstone review: tests, docs, architecture, demo script and backlog; check functionality against acceptance criteria.
- **Day 196 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** AI document-intelligence capstone working slice

### Week 29 — Interview Preparation IV
**Focus:** Target-company research, backend/system design/AI/CS/advanced DSA, resume/LinkedIn/GitHub, mocks
**Target rank:** Elite Engineer
- **Day 197 (Day 1):** Create target-company list and role criteria; map job descriptions to skill gaps.
- **Day 198 (Day 2):** Tailor resume for backend/AI engineering; validate every metric/claim and bullet.
- **Day 199 (Day 3):** Review backend and CS fundamentals with flash explanations and weak-topic list.
- **Day 200 (Day 4):** Advanced DSA timed set; system design mock; practice clear trade-offs.
- **Day 201 (Day 5):** AI/ML/GenAI interview review; capstone/project mock; update GitHub/LinkedIn presentation.
- **Day 202 (Day 6):** Full mock loop; finalize company research, resume, intro, project narratives and practice plan.
- **Day 203 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** target-company preparation pack

### Week 30 — Final Mastery
**Focus:** Final assessments across DSA, system design, AI, CS, backend, practical, capstone, mock interview, retrospective
**Target rank:** Master Engineer
- **Day 204 (Day 1):** Final DSA exam: timed mixed patterns; explain complexity; revisit unsolved/flagged problems.
- **Day 205 (Day 2):** System-design exam: select a design prompt; requirements, estimates, APIs, schema, architecture, scaling, failures and trade-offs.
- **Day 206 (Day 3):** AI exam: RAG, agents, evaluation, productionization and security oral + practical review.
- **Day 207 (Day 4):** CS/backend exam: Python, SQL/DBMS, OS, networking, FastAPI, testing and engineering practices.
- **Day 208 (Day 5):** Practical/capstone verification: deploy/run, tests, logs, documentation, security, failure paths; mock interview loop.
- **Day 209 (Day 6):** Final comprehensive assessment and retrospective; verify Level 20 criteria; document strengths, gaps and 90-day continuation plan.
- **Day 210 (Day 7 / weekly review):** Assessment using the weekly rubric; review this week's mistakes and spaced-repetition due items; record score and evidence; create remediation tasks; plan the next week. **Deliverable:** final capstone and interview-loop evidence

## 10. Level assessment gates (suggested gates to implement)
These gate definitions must be presented in Orbit as clear evidence requirements, not just descriptions. The weekly assessments still apply; these are promotion milestone checks.
- **L1 Initiate:** diagnostic, goal setup and baseline logged.
- **L2 Apprentice:** explain complexity and solve basic array/string tasks; pass W2 foundation quiz.
- **L3 Problem Solver:** demonstrate hashing, prefix sums and two-pointer/window patterns.
- **L4 Coder:** binary search/sorting and stacks/queues assessed.
- **L5 Engineer:** linked-list patterns assessed and tested document Q&A prototype delivered.
- **L6 Developer:** recursion/backtracking and cache practical demonstrated.
- **L7 Analyst:** tree traversals plus messaging/tool workflow reliability explained.
- **L8 Architect:** BST competency and URL shortener design defended.
- **L9 Specialist:** graph traversal/cycle/component skills and Docker Compose practical.
- **L10 Advanced Engineer:** weighted graph/MST fundamentals and cloud/CI practical.
- **L11 System Builder:** DP foundations and ML evaluation fundamentals passed.
- **L12 Backend Engineer:** backend capstone component with auth, schema/migrations, async, tests and docs accepted.
- **L13 AI Engineer:** advanced RAG retrieval/grounding and measurable improvement delivered.
- **L14 AI Specialist:** stateful agent + evaluation + security/threat review passed.
- **L15 Senior Problem Solver:** timed mixed advanced DSA and machine coding assessment passed.
- **L16 System Architect:** distributed system design with consistency, partitioning, messaging and failure handling defended.
- **L17 Production Engineer:** deploy/scale/observe/debug and produce RCA evidence.
- **L18 Interview Ready:** project deep dives and 10 STAR stories, plus mock-loop score ≥75.
- **L19 Elite Engineer:** capstone acceptance, target-company prep and full mock loop score ≥80.
- **L20 Master Engineer:** comprehensive final assessment score ≥85, no critical section below 70%, capstone meets acceptance criteria, retrospective and next plan completed.

## 11. Capstone acceptance checklist
The capstone is a document-intelligence / AI knowledge system. Required acceptance evidence:
- [ ] Requirements, use cases and architecture diagram
- [ ] Auth/authz and user/tenant isolation
- [ ] Database schema and migration strategy
- [ ] Upload and validation
- [ ] Parsing/extraction pipeline and background jobs
- [ ] Chunking/metadata and embeddings
- [ ] Vector store plus hybrid retrieval and filters
- [ ] Query rewrite/rerank if justified
- [ ] Grounded answers with source citations
- [ ] Golden evaluation dataset and metrics
- [ ] Prompt injection / access control / PII threat review
- [ ] Caching, retries, rate limits, failure/fallback paths
- [ ] Logs, metrics, traces and health checks
- [ ] Dockerized application; deployment and rollback plan
- [ ] Tests, API docs, README, demo script
- [ ] Performance/cost/latency review

## 12. Weekly reflection template
- What did I learn that I can now explain without notes?
- Which problem/pattern did I solve independently?
- Where did I need hints or look at a solution?
- What did I build or improve?
- What concept is still fuzzy?
- What mistake will I revisit?
- Which spaced reviews are due?
- Assessment score and section scores?
- Did I pass the competency gate? If not, what is remediation?
- Next week's top priority and realistic calendar placement?

## 13. Orbit implementation expectations for this protocol
- Persist daily plan, completion, minutes, journal, XP events, level state, assessment attempts, badges, revision queue and capstone progress.
- Keep curriculum topics linked to planned days, assessments and evidence. Topics can be planned multiple times for practice/revision.
- Provide an honest dashboard: today's tasks, time target vs actual, XP earned, current rank, next gate, overdue reviews, weekly progress and track mastery.
- Allow reschedule/defer, but never silently delete or rewrite assignments; show backlog and a recovery plan.
- Make user-configurable study time and XP thresholds, but preserve these defaults on initial setup.
- Do not award XP for passive consumption or arbitrary checkbox completion.
- Keep the experience motivating and game-like without punishment: no rank loss, no streak shaming, and no forced catch-up pileup.
