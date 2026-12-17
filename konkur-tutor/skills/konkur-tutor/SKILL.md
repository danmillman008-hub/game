---
name: konkur-tutor
description: Read and use a learner's konkur-tutor data — profile, evidence log, SRS cards, mistakes ledger, exams, question bank, knowledge graph — to teach, practice, and plan adaptively. Use whenever a request involves this learner's progress or study planning.
license: MIT
compatibility: Python 3.10+; stdlib only; no network required.
---

# konkur-tutor learner data

Plain files under `konkur-tutor/` — everything is inspectable JSON/JSONL/MD.

## Layout
```
konkur-tutor/
  config.json                     profile, subject weights, BKT/FSRS params, phases
  knowledge/konkur-tajrobi/
    topics.json                   knowledge graph: subject→chapter→topic, prereqs, weights
    content/*.md                  compiled study chunks (header comment carries subject/topic/source)
    raw/*.txt                     raw ingested text (pasted exam questions, book excerpts)
  state/                          runtime state (git-ignored; export_state() for snapshots)
    mastery.json                  per-topic {p (BKT), unaided_correct, aided_correct, attempts}
    srs.json                      per-topic SM-2 card {ease, interval, reps, due}
    flow.json                     rolling last-10 results (70–85% band target)
    evidence.jsonl                append-only graded attempts (xAPI-style events)
    mistakes.jsonl                misconception ledger {category, trap, topic_id, ..}
    exams.json / exams_history.jsonl
    questions.jsonl               the 4-choice bank (+ bank.db FTS5 index, derived)
    sessions.jsonl, profile.json  sessions + D=(history, weaknesses, reflections)
  tutor/                          engine (store/knowledge/mastery/scheduler/flow/errors/
                                  questions/exams/planner/service) + mcp_server.py + cli.py
  tutor/prompts/*.md              pedagogy prompts (probe/teach/practice/error-diagnosis/..)
```

## Reading the learner
1. `python3 -m tutor.cli --root konkur-tutor` → `brief` — or call MCP tool `get_learner_brief`.
2. Mastery: BKT posterior `p` per topic; "mastered" = p ≥ 0.80 **and** ≥3 unaided corrects.
   Aided answers (with hints) never count as unaided — by design.
3. Review queue: topics whose `srs.json` card `due` ≤ today (`get_due_reviews`).
4. Next topic: outer fringe of the prerequisite DAG — all prereqs mastered, topic not yet
   (`get_next_topic` returns it with an explanation).
5. Weaknesses: `mistakes.jsonl` aggregated by category/trap/topic (`get_stats`).
6. Flow: last-10 accuracy; keep it in 70–85% — too high → harder questions, too low → review.

## Writing the learner
- Every graded attempt → `record_answer(..)` (never skip; this drives BKT+SRS+flow).
- Every mistake → `log_mistake(..)` with a category and trap tag.
- New resources → `ingest_text` (raw) then compile with `tutor/prompts/ingest-fa.md` / `quiz-gen-fa.md`
  → `add_content` + `add_questions`.
- Never store passwords, tokens, or logged-in sessions of external sites. Only pasted text.
