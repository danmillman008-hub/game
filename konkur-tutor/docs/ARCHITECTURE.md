# Architecture — konkur-tutor

```
┌──────────────────────────────────────────────────────────────────────────┐
│  INTERFACES (any of these drives the same service)                        │
│   • MCP stdio server   python3 -m tutor.mcp_server --root .   (23 tools)  │
│   • HTML dashboard     python3 -m tutor.cli --root . → «dashboard»      │
│   • CLI REPL           python3 -m tutor.cli --root .                      │
│   • You (the agent) in this chat, calling the same service via tools    │
├──────────────────────────────────────────────────────────────────────────┤
│  tutor/service.py  TutorService — orchestration, the only mutation path    │
├──────────────────────────────────────────────────────────────────────────┤
│  DETERMINISTIC ENGINE (never calls an LLM — tutor-mcp principle)           │
│   knowledge.py  prerequisite DAG, KST fringes, exam shares, ideals      │
│   mastery.py    BKT posterior + aided/unaided guard (Q4 fixed)          │
│   scheduler.py  SM-2 spaced repetition (due list)                          │
│   flow.py       70–85% flow-band controller → difficulty mix            │
│   errors.py     mistake taxonomy + trap tags                           │
│   questions.py  4-choice bank: JSONL source of truth + SQLite FTS5      │
│   exams.py      exam builder, official (3C−W)/3N scoring, تراز estimate  │
│   planner.py    phases, plan_today, weekly_plan, next_topic (with `why`)   │
├──────────────────────────────────────────────────────────────────────────┤
│  GENERATIVE LAYER (the LLM — me / any MCP client)                         │
│   tutor/prompts/*.md — system/probe/teach/practice/error-diagnosis/       │
│     quiz-gen/ingest/exam-sim playbooks in Persian                        │
├──────────────────────────────────────────────────────────────────────────┤
│  DATA (plain files — LearnHarness "inspectable records" rule)            │
│   config.json · knowledge/konkur-tajrobi/topics.json (the graph)          │
│   knowledge/.../content/*.md · knowledge/.../raw/*.txt                    │
│   state/*.json|jsonl — mastery, srs, flow, evidence, mistakes,         │
│     exams, sessions, profile, questions (+ derived bank.db FTS index)  │
└──────────────────────────────────────────────────────────────────────────┘
```

## Session protocol (what happens each time we meet)
1. `get_learner_brief()` → profile + today plan + due reviews + stats.
2. Review block: serve due topics (`get_due_reviews`), `record_answer` each.
3. Teach block: `get_next_topic()` (outer fringe, weighted) → teach via
   `prompts/teach-fa.md`, micro-checks via `record_answer`.
4. Practice block: sample bank questions with the flow-adjusted mix
   (`prompts/practice-fa.md`); wrong answers → `log_mistake` + SRS penalty.
5. Phase 3: weekly `start_exam(kind="full")` → `finish_exam` → per-subject
   results + estimated تراز + mistakes enqueued automatically.
6. Close: `add_reflection(...)` summarizing what worked (goes into D_r).

## Data flow of one answer
```
user answers → record_answer(topic_id, correct, aided, ...)
   ├─ mastery.json   BKT update (aided ⇒ discounted p_learn, no unaided credit)
   ├─ srs.json       SM-2 card update → next due date
   ├─ flow.json      rolling window append → direction (harder/easier/steady)
   ├─ evidence.jsonl append-only event (confidence, think_aloud kept, never
   │              used as mastery evidence — lab lesson)
   └─ if wrong: mistakes.jsonl entry with category + trap
```

## Ingestion flow (resources step)
```
user drops file / pastes text (e.g. Monta questions, booklet pages)
   → ingest_text() saves raw under knowledge/.../raw/
   → agent compiles with prompts/ingest-fa.md + quiz-gen-fa.md
   → add_content() (md chunks w/ source_ref) + add_questions() (bank, FTS-indexed)
   → optionally extend topics.json (DAG-checked)
```

## Running
```bash
cd konkur-tutor
python3 -m unittest discover -s tests -v      # tests
python3 -m tutor.cli --root .                    # interactive CLI
python3 -m tutor.mcp_server --root .             # MCP stdio server
```
MCP client config (Claude Desktop / Codex / …):
```json
{"mcpServers": {"konkur-tutor": {"command": "python3",
  "args": ["-m", "tutor.mcp_server", "--root", "/abs/path/to/konkur-tutor"]}}}
```
