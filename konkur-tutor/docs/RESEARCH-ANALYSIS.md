# Research analysis — what we studied and what we took from each source

Goal: build a konkur-adaptive tutoring ecosystem in `konkur-tutor/` by analyzing
open-source learning systems + the user's own prior repos. Everything below was
actually read/cloned (see repo list at the bottom).

## 1. HKUDS/DeepTutor (67k★) — agent-native tutor
**Read:** `AGENTS.md`, `deeptutor/learning/` (models, mastery, scheduler, storage,
service, teaching, assessment, grading, review_strategy, question_card, prompts),
`deeptutor/knowledge/`, `deeptutor/tools/` (rag, question_bank, mastery_tool,
learning_journal_tools), `deeptutor/services/mcp/`, arXiv 2604.26962.
**Patterns taken:**
- Two-layer plugin model: single-shot **tools** + multi-stage **capabilities** →
  our `service.py` (tools) + `prompts/*.md` (capability playbooks).
- Learner profile **D = (D_sessions, D_weaknesses, D_reflections)** → our
  `profile.json` + `get_learner_brief()` (same idea as learn-shell's brief).
- "Trace forest" multi-resolution memory → our append-only `evidence.jsonl` +
  `sessions.jsonl` (plain files, inspectable).
- Error taxonomy: structural / deviation / application / metacognitive →
  `errors.py` CATEGORIES (extended with konkur traps + calculation/reading/time).
- Mastery loop stages: diagnose → explain → feynman_check → practice →
  error_diagnosis → review → our `LearningStage`-equivalent flow in prompts.
- Dual index (knowledge graph + embeddings, RRF fusion) → our `topics.json` graph +
  SQLite FTS5 bank (`questions.py`). We skip dense embeddings (no model here) and
  use graph traversal + FTS — documented as the lightweight equivalent.
- MCP exposure of learning state → our `tutor/mcp_server.py` (21 tools).
- **Aided vs unaided assistance discount** (`_apply_source_assistance`) → our
  `aided` flag halves p_learn and never counts as unaided mastery.

## 2. amosblomqvist/learnharness (18k★) — agent harness for learning
**Read:** README, `src/agent/system-prompt.md`, `src/core/contracts/graph.ts`,
`src/core/graph.ts` (mergeFindings, simplifyChains), `src/agent/tools/graph.ts`,
`plugins/flashcards`, `skills/learnharness/SKILL.md`.
**Patterns taken:**
- The 4-phase loop **Measure → Plan → Teach → Practice** → our session protocol
  and prompts (probe/teach/practice).
- Knowledge graph of **propositions + reasoning chains with message-level
  provenance** → our content chunks carry `source_ref`; graph stores structure.
  (We deliberately keep quiz outcomes OUT of the graph, per their 2026-09-27
  cleanup note — mastery lives in mastery.json, not in the graph.)
- "Think out loud" fields → `record_answer(think_aloud=...)`.
- **Plain-file, inspectable learning records** → our `state/*.json|jsonl`.
- Skills as on-demand `.md` files → our `skills/konkur-tutor/SKILL.md`.
- Philosophy ("the goal is understanding, not recitation; measure the edge
  first") → `prompts/system-fa.md`.

## 3. HKUDS/OpenHarness (16k★) — agent harness infrastructure
**Read:** README/architecture (engine/tools/skills/plugins/permissions/hooks).
**Patterns taken:** tool registry with JSON schemas + permission gating → our MCP
`TOOLS` list with `inputSchema`; skills-as-markdown; hook-style logging via
append-only JSONL. (We don't need a full agent loop — Arena's agent is the loop.)

## 4. ArnaudGuiovanna/tutor-mcp — deterministic pedagogy on MCP
**Read:** README, `tools/`, `algorithms/` (bkt.go, fsrs.go, kst.go, thresholds.go),
`assessment/` (rubrics), `memory/`.
**Patterns taken:**
- "Generative teaching, deterministic pedagogy": BKT + FSRS + prerequisite rules +
  rubric scoring drive progression; LLM only explains → our split: LLM (me) +
  deterministic engine (`mastery.py`, `scheduler.py`, `knowledge.py`, `flow.py`).
- Skill graph with prerequisites, versioned → our `topics.json` DAG (DAG enforced).
- **Explainable recommendations** ("see the evidence behind why this was
  recommended") → every planner item carries a `why` string.
- Misconception tracking + review dates → `mistakes.jsonl` + `srs.json`.

## 5. learn-shell (sf-shenfeng) — teaching OS over MCP
**Read:** README. 50 MCP tools + resources + live `manifest://capabilities`.
**Patterns taken:** `get_learner_brief` / `get_context` pattern → our
`get_learner_brief` tool; journal ("learning biography") → `sessions.jsonl` +
`exams_history.jsonl`; FSRS flashcards → our SRS cards on topics.

## 6. Gramophone = user's `danmillman008-hub/newlearning`
**Read:** `gramophone_m1/{spacing,surmise}.py`, `gramophone_m2/{adapt,srs,xapi}.py`,
`gramophone_m4/adaptive.py`, `EVAL-QUALITATIVE.md`.
**Patterns taken (with bug fixes applied):**
- KST: ideals of the prerequisite poset, outer/inner fringe → `knowledge.py`
  (`outer_fringe`, `enumerate_ideals` with cap).
- Surmise DAG enforcement (cycle detection, drop lowest-confidence edge) →
  `KnowledgeGraph._check_dag`.
- **BKT params + flow band 70–85%** → `mastery.py` (bkt_update ported verbatim),
  `flow.py` (FlowTracker ported).
- DSR stability scheduler → `scheduler.py` (SM-2, day-based).
- xAPI-style events → `evidence.jsonl` schema.
- **EVAL bugs fixed in our port:** Q4 (mastery unreachable with p_init=0 → we use
  p_init=0.2, p_learn=0.25 + min-unaided gate), Q1 (extraction coverage mandate
  in `ingest-fa.md`), Q2 (allowed check kinds `choice|ordering|numeric`), Q3
  (failed beats revisited → SRS re-queues), Q5 (checks must test application, not
  recognition → quiz-gen prompt requires application-level stems).

## 7. User's `my-first` lab (ARCHIVE_FORENSICS / DECISIONS)
**Key numbers:** full retrieval-practice loop → gain 0.81 / retain 0.67 /
transfer 0.65; explain-only chat → transfer 0.08 despite "understood" 0.54.
Also: aided attempts never yield unaided credit; massed same-session success must
not inflate stability; reactions never feed beliefs.
**Taken:** practice-first design; aided/unaided separation; confidence capped and
never used as mastery evidence (only stored in evidence).

## 8. Mimo pedagogy (from user's `educational-software-development-project.zip`)
**Read:** `app/content/PEDAGOGY.md`, `ARCHITECTURE.md`, `EXAM_TEMPLATE.json`,
`PRACTICE_TEMPLATE.json`, `STRUCTURED_PACKAGE.json`, `app/docs/ARCHITECTURE.md`.
**Patterns taken:** micro-lessons (~21 words, one concept); do>explain ratio 4.5:1
→ teach-fa.md; immediate feedback + tries>=1 counts as progress; practice levels
1→2→3 difficulty ramp → flow-driven difficulty mix; exam section taxonomy →
`exams.py` EXAM_KINDS; answer components shared between practice and exam.

## 9. User's blueprint zips (`rebuild-konkur-learning-application`, `build-konkur-pedagogical-ai-agent`, …)
**Read:** `MASTER_BLUEPRINT.md`, `src/db/schema.ts` (learner_profiles,
knowledge_nodes, learning_evidence append-only, konkur_exams, exam_submissions,
weekly_study_plans, blueprint_phases), `pedagogy-engine.ts`.
**Taken:** 5-layer architecture (UI / cognitive harness / BKT+FSRS+flow /
KST+trap graph / ingestion compiler) — re-mapped onto our stdlib engine; the DB
schema → our JSON state files with the same table semantics; scoring formula
`(3C−W)/(3N)·100` → `exams.exam_pct`; weekly planner → `planner.weekly_plan`.

## 10. Ecosystem scan (GitHub search + awesome lists)
- Education MCP servers: learn-shell, tutor-mcp, Connectry exam-prep (SRS),
  Shiori-v1 (study companion), canvas/moodle LMS servers, mochi flashcards.
- Algorithms: pyBKT/OATutor BKT, chrispiech DKT, fsrs.js / fsrs4anki / ts-fsrs,
  SuperMemo SM-2.
- Memory MCPs: official `memory` server, mem0, graphiti, basic-memory.
**Taken:** MCP surface pattern (stdio JSON-RPC, hand-rolled, zero-dep);
FSRS as the SRS gold standard (we ship SM-2 with an FSRS-compatible card shape);
BKT from OATutor/Gramophone; KST from Gramophone.

## 11. User's resource repos (for the *next* step — ingesting resources)
`danmillman008-hub/{books,newbook,ensani,reshte,qaleb-amade,ketab-haye-darsi,...}`
contain real konkur booklets (1402–1405), the زیست نکته‌تست جامع سنجش PDF,
and the Swiss-planner answer-sheet templates. These feed
`knowledge/konkur-tajrobi/raw/` via `ingest_text` / file drops, then get compiled
with `prompts/ingest-fa.md` + `quiz-gen-fa.md`.

## What we deliberately did NOT copy
- Heavy infra (Postgres/Drizzle/Next.js/Electron/vector DBs): replaced by plain
  files + SQLite FTS5 — same semantics, zero deps, inspectable (learnharness rule).
- LLM-inside-the-loop grading: our engine grades deterministically; the LLM only
  teaches/generates (tutor-mcp's "deterministic pedagogy").
- Password-based scraping of question-bank sites: not supported, by design.
  Users paste question text themselves (see README).
