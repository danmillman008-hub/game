"""TutorService — the orchestration layer shared by the MCP server and the CLI.
All state lives in plain files under state/ (LearnHarness principle). The
service itself never calls an LLM; the LLM (me, or any MCP client) drives it
through tools and reads the prompts/ directory for pedagogy."""
from __future__ import annotations

import json
from pathlib import Path

from . import errors as err_mod
from . import exams as exams_mod
from . import planner as planner_mod
from . import scheduler as sched
from .flow import FlowTracker
from .knowledge import KnowledgeGraph
from .mastery import MasteryModel
from .models import new_evidence, new_id, new_mistake, new_question, today_str
from .questions import QuestionBank, validate_question
from .store import Store


class TutorService:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.cfg = json.loads((self.root / "config.json").read_text(encoding="utf-8"))
        self.store = Store(self.root)
        topics_doc = json.loads(
            (self.root / "knowledge" / "konkur-tajrobi" / "topics.json").read_text(encoding="utf-8"))
        self.graph = KnowledgeGraph(
            topics_doc, {sid: s.get("weight", 0) for sid, s in self.cfg["subjects"].items()})
        self.model = MasteryModel(self.cfg)
        self.bank = QuestionBank(self.store)
        self._ensure_seed()

    def _ensure_seed(self) -> None:
        """Load all bundled question files (questions/*.jsonl) once, when the
        bank is empty — seed.jsonl plus curated real-book questions."""
        qdir = self.root / "knowledge" / "konkur-tajrobi" / "questions"
        if qdir.exists() and not self.store.read_jsonl("questions.jsonl"):
            for seed in sorted(qdir.glob("*.jsonl")):
                for line in seed.read_text(encoding="utf-8").splitlines():
                    line = line.strip()
                    if line:
                        self.bank.add(json.loads(line))

    def render_dashboard(self, path: str | None = None) -> dict:
        """Render the static HTML dashboard (RTL Persian) from live state."""
        from .dashboard import render_dashboard
        out = path or str(self.store.state / "dashboard.html")
        render_dashboard(self, out)
        return {"path": out}

    # ── connector sync (Linear / Supabase / Calendar / Vercel) ────
    def prepare_sync(self, targets: list[str] | None = None) -> dict:
        """Build ready-to-push payloads for the connected apps into state/sync/
        and return the manifest. The agent pushes them via the connector tools
        and logs returned remote ids back with record_remote()."""
        from .integrations.sync import prepare_sync
        return prepare_sync(self, targets)

    def record_remote(self, target: str, data: dict) -> dict:
        """Log a pushed remote id (linear project/issue ids, supabase project_ref,
        calendar_id, vercel deployment url) into state/sync/remote.jsonl."""
        from .integrations.sync import record_remote
        return record_remote(self, target, data)

    # ── state accessors ────────────────────────────────────────
    def mastery_state(self) -> dict:
        return self.store.load_json("mastery.json", {})

    def _save_mastery(self, s: dict) -> None:
        self.store.save_json("mastery.json", s)

    def srs_state(self) -> dict:
        return self.store.load_json("srs.json", {})

    def _save_srs(self, s: dict) -> None:
        self.store.save_json("srs.json", s)

    def flow_state(self) -> dict:
        return self.store.load_json("flow.json", {"results": []})

    def _flow(self) -> FlowTracker:
        f = self.cfg.get("flow", {})
        return FlowTracker.from_state(self.flow_state(), f.get("window", 10),
                                       f.get("lo", 0.70), f.get("hi", 0.85))

    def flow_mix(self) -> dict:
        return self._flow().difficulty_mix()

    def log_session(self, kind: str, summary: str) -> None:
        from .models import new_session
        self.store.append_jsonl("sessions.jsonl", new_session(kind, summary))

    # ── profile (DeepTutor D = (D_sessions, D_weaknesses, D_reflections)) ──
    def get_profile(self) -> dict:
        prof = self.store.load_json("profile.json", {})
        prof.setdefault("created", today_str())
        prof.setdefault("reflections", [])
        prof["history_summary"] = {
            "sessions": len(self.store.read_jsonl("sessions.jsonl")),
            "evidence_events": len(self.store.read_jsonl("evidence.jsonl")),
            "exams_taken": len(self.store.read_jsonl("exams_history.jsonl")),
            "questions_in_bank": len(self.bank.all()),
        }
        prof["weaknesses"] = err_mod.mistake_stats(self.store.read_jsonl("mistakes.jsonl"))
        return prof

    def add_reflection(self, text: str) -> None:
        prof = self.store.load_json("profile.json", {"created": today_str(), "reflections": []})
        prof.setdefault("reflections", []).append({"ts": today_str(), "text": text})
        self.store.save_json("profile.json", prof)

    # ── core learning ops ────────────────────────────────────────
    def record_answer(self, topic_id: str, correct: bool, aided: bool,
                      question_id: str | None = None, confidence: int | None = None,
                      think_aloud: str | None = None, source: str = "chat",
                      difficulty: int | None = None, category: str | None = None,
                      trap: str | None = None) -> dict:
        if topic_id not in self.graph.nodes:
            raise ValueError(f"unknown topic_id: {topic_id}")
        ms = self.mastery_state()
        m = self.model.record(ms, topic_id, correct, aided)
        self._save_mastery(ms)
        ss = self.srs_state()
        card = sched.record_review(ss, topic_id, correct, aided)
        self._save_srs(ss)
        ft = self._flow()
        ft.update(correct)
        self.store.save_json("flow.json", ft.to_state())
        ev = new_evidence(topic_id, correct, aided, question_id, confidence,
                          think_aloud, source, difficulty)
        self.store.append_jsonl("evidence.jsonl", ev)
        if not correct:
            self.log_mistake(topic_id, category or "application",
                             f"پاسخ غلط در {question_id or source}",
                             question_id=question_id, trap=trap, source=source)
        return {
            "topic_id": topic_id, "p": round(m["p"], 4),
            "mastery_pct": self.model.display(m),
            "mastered": self.model.is_mastered(m),
            "unaided_correct": m.get("unaided_correct", 0),
            "srs_due": card["due"], "srs_interval_days": card["interval"],
            "flow_rate": round(ft.rate(), 3), "flow_direction": ft.direction(),
        }

    def log_mistake(self, topic_id: str, category: str, description: str,
                    question_id: str | None = None, trap: str | None = None,
                    source: str = "chat") -> dict:
        if not err_mod.valid_category(category):
            raise ValueError(f"bad category {category}; one of {list(err_mod.CATEGORIES)}")
        if trap and not err_mod.valid_trap(trap):
            raise ValueError(f"bad trap {trap}; one of {list(err_mod.TRAPS)}")
        rec = new_mistake(topic_id, category, description, question_id, trap, source)
        self.store.append_jsonl("mistakes.jsonl", rec)
        return rec

    # ── navigation / planning ────────────────────────────────────
    def get_due_reviews(self, today: str | None = None) -> list[dict]:
        today = today or today_str()
        due = sched.due_topics(self.srs_state(), today)
        ms = self.mastery_state()
        out = []
        for t in due:
            n = len(self.bank.by_topic(t))
            out.append({"topic_id": t, "title": self.graph.nodes[t]["title"],
                        "subject": self.graph.nodes[t]["subject_name"],
                        "due": self.srs_state()[t]["due"],
                        "mastery_pct": self.model.display(ms.get(t)),
                        "questions_available": n})
        return out

    def get_next_topic(self) -> dict | None:
        return planner_mod.next_topic(self.graph, self.mastery_state(), self.model,
                                      self._flow().direction())

    def get_plan_today(self, hours: float | None = None, today: str | None = None) -> dict:
        today = today or today_str()
        return planner_mod.plan_today(self.cfg, self.graph, self.mastery_state(),
                                      self.model, self.srs_state(), self._flow(),
                                      self.bank, today, hours)

    def get_weekly_plan(self) -> dict:
        return planner_mod.weekly_plan(self.cfg, self.graph, self.mastery_state(),
                                        self.model,
                                        self.cfg["profile"].get("hours_per_day", 8))

    # ── knowledge access ─────────────────────────────────────────
    def get_topic(self, topic_id: str) -> dict:
        if topic_id not in self.graph.nodes:
            raise ValueError(f"unknown topic_id: {topic_id}")
        n = self.graph.nodes[topic_id]
        ms = self.mastery_state()
        ss = self.srs_state()
        content = []
        for f in sorted(self.store.content.glob("*.md")):
            head = f.read_text(encoding="utf-8")[:400]
            if topic_id in head:
                content.append(f.name)
        return {
            **{k: n.get(k) for k in ("id", "title", "subject", "subject_name", "chapter_title",
                                    "weight", "bloom", "prereqs")},
            "exam_share": round(self.graph.exam_share(topic_id), 4),
            "neighbors": self.graph.neighbors(topic_id),
            "mastery_pct": self.model.display(ms.get(topic_id)),
            "mastered": self.model.is_mastered(ms.get(topic_id)),
            "srs": ss.get(topic_id),
            "question_count": len(self.bank.by_topic(topic_id)),
            "content_files": content,
        }

    # subject key -> raw textbook file prefix (knowledge/.../raw/textbook-<prefix><grade>.txt)
    RAW_SUBJECT_PREFIX = {"zist": "bio", "shimi": "chem", "fizik": "phys", "riazi": "math",
                          "zamin": "geol", "farsi": "farsi", "din": "din"}

    def search_knowledge(self, query: str, subject: str | None = None, limit: int = 10) -> list[dict]:
        hits = self.bank.search(query, subject=subject, limit=limit)
        content_hits = []
        q_low = query.lower()
        for f in sorted(self.store.content.glob("*.md")):
            txt = f.read_text(encoding="utf-8")
            if q_low in txt.lower():
                content_hits.append({"file": f.name, "snippet": txt[:300]})
        # raw textbook corpus (raw/*.txt) — snippet around the first match
        raw_dir = self.root / "knowledge" / "konkur-tajrobi" / "raw"
        if raw_dir.exists():
            prefix = self.RAW_SUBJECT_PREFIX.get(subject or "", None)
            for f in sorted(raw_dir.glob("*.txt")):
                if prefix and not f.name.startswith(f"textbook-{prefix}"):
                    continue
                txt = f.read_text(encoding="utf-8")
                i = txt.lower().find(q_low)
                if i >= 0:
                    content_hits.append({"file": f"raw/{f.name}",
                                         "snippet": txt[max(0, i - 200): i + 500]})
        return {"questions": [{k: q[k] for k in ("id", "stem", "topic_id", "subject", "difficulty", "source")}
                              for q in hits],
                "content": content_hits[:8]}

    def list_questions(self, topic_id: str | None = None, subject: str | None = None,
                         difficulty: int | None = None, limit: int = 50) -> list[dict]:
        qs = self.bank.all()
        if topic_id:
            qs = [q for q in qs if q.get("topic_id") == topic_id]
        if subject:
            qs = [q for q in qs if q.get("subject") == subject]
        if difficulty:
            qs = [q for q in qs if q.get("difficulty") == difficulty]
        return qs[:limit]

    def get_question(self, question_id: str) -> dict:
        q = self.bank.get(question_id)
        if not q:
            raise ValueError(f"unknown question_id: {question_id}")
        return q

    # ── resources / ingestion ────────────────────────────────────
    def ingest_text(self, source: str, text: str) -> dict:
        """Store raw pasted text (e.g. questions copied from a question bank site)
        under knowledge/../raw/. Compilation into structured questions is done by
        the agent using prompts/quiz-gen-fa.md, then add_question(s)."""
        safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in source)[:60] or "src"
        path = self.store.save_raw(f"{today_str()}_{safe}.txt", text)
        return {"saved_to": str(path), "chars": len(text),
                "next_step": "agent compiles with prompts/quiz-gen-fa.md then calls add_questions"}

    def add_content(self, subject: str, title: str, body_md: str,
                    topic_id: str | None = None, source_ref: str = "") -> dict:
        header = f"# {title}\n<!-- subject: {subject} topic: {topic_id or ''} source: {source_ref} -->\n\n"
        fname = f"{subject}_{(topic_id or 'general')}_{today_str()}.md"
        path = self.store.save_content(fname, header + body_md)
        return {"saved_to": str(path)}

    def add_question(self, q: dict) -> dict:
        q = dict(q)
        q.setdefault("id", new_id("q"))
        q.setdefault("created_at", today_str())
        return self.bank.add(q)

    def add_questions(self, questions: list[dict]) -> list[dict]:
        return self.bank.add_many(questions)

    # ── exams ────────────────────────────────────────────────────
    def start_exam(self, kind: str, subject: str | None = None, n: int | None = None) -> dict:
        ex = exams_mod.start_exam(self, kind, subject, n)
        return exams_mod.public_exam(ex, self.bank)

    def get_exam(self, exam_id: str) -> dict:
        ex = self.store.load_json("exams.json", {}).get(exam_id)
        if not ex:
            raise ValueError(f"unknown exam_id: {exam_id}")
        return exams_mod.public_exam(ex, self.bank)

    def submit_exam_answer(self, exam_id: str, index: int, choice: int | None,
                           flag: str | None = None) -> dict:
        return exams_mod.submit_answer(self, exam_id, index, choice, flag)

    def finish_exam(self, exam_id: str) -> dict:
        return exams_mod.finish_exam(self, exam_id)

    # ── analytics ────────────────────────────────────────────────
    def get_stats(self) -> dict:
        ms = self.mastery_state()
        ev = self.store.read_jsonl("evidence.jsonl")
        ft = self._flow()
        recent = [e["correct"] for e in ev[-ft.window:]]
        return {
            "profile": self.cfg["profile"],
            "program": self.cfg.get("program", {}).get("name"),
            "subjects": self.graph.subject_progress(ms, self.model),
            "fringe_ready": len(self.graph.outer_fringe(ms, self.model)),
            "mastered_topics": len(self.graph.mastered(ms, self.model)),
            "due_reviews": len(sched.due_topics(self.srs_state())),
            "evidence_events": len(ev),
            "recent_accuracy": round(sum(recent) / len(recent), 3) if recent else None,
            "flow": {"rate": round(ft.rate(), 3), "band": [ft.lo, ft.hi],
                     "direction": ft.direction(), "in_band": ft.in_band()},
            "mistakes": err_mod.mistake_stats(self.store.read_jsonl("mistakes.jsonl")),
            "exams_history": self.store.read_jsonl("exams_history.jsonl"),
            "questions_in_bank": len(self.bank.all()),
        }

    def get_learner_brief(self) -> dict:
        """The one-call context dump an agent should read at session start
        (learn-shell's get_learner_brief)."""
        return {
            "profile": self.get_profile(),
            "config": self.cfg["profile"],
            "plan_today": self.get_plan_today(),
            "next_topic": self.get_next_topic(),
            "due_reviews": self.get_due_reviews()[:10],
            "stats": self.get_stats(),
        }

    def export_state(self) -> dict:
        """Full backup of all state files (for git-committing progress snapshots)."""
        out = {}
        for name in ["mastery.json", "srs.json", "flow.json", "profile.json", "exams.json"]:
            out[name] = self.store.load_json(name, None)
        for name in ["evidence.jsonl", "mistakes.jsonl", "sessions.jsonl",
                     "exams_history.jsonl", "questions.jsonl"]:
            out[name] = self.store.read_jsonl(name)
        return out
