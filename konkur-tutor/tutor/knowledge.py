"""Knowledge graph over topics.json: prerequisite DAG (surmise-style, always
acyclic — enforced here), KST outer/inner fringe (spacing.py pattern), exam
shares, and ideal enumeration for analytics."""
from __future__ import annotations


class KnowledgeGraph:
    def __init__(self, doc: dict, subject_weights: dict[str, float] | None = None):
        self.doc = doc
        self.nodes: dict[str, dict] = {}
        self.prereqs: dict[str, list[str]] = {}
        # pass 1: register all nodes; pass 2: resolve prereqs (ids may forward-ref)
        for sid, s in doc.get("subjects", {}).items():
            for ch in s.get("chapters", []):
                for t in ch.get("topics", []):
                    node = dict(t)
                    node["subject"] = sid
                    node["subject_name"] = s.get("name", sid)
                    node["chapter"] = ch["id"]
                    node["chapter_title"] = ch.get("title", "")
                    self.nodes[t["id"]] = node
        for tid, node in self.nodes.items():
            self.prereqs[tid] = [p for p in node.get("prereqs", []) if p in self.nodes]
        self.subject_weights = subject_weights or {sid: 1.0 for sid in doc.get("subjects", {})}
        self.children: dict[str, list[str]] = {n: [] for n in self.nodes}
        for t, pres in self.prereqs.items():
            for p in pres:
                self.children[p].append(t)
        self._check_dag()

    def _check_dag(self) -> None:
        """Surmise enforcement: the prereq graph must be a DAG."""
        color = {n: 0 for n in self.nodes}  # 0 white, 1 gray, 2 black
        for start in self.nodes:
            if color[start] != 0:
                continue
            stack = [(start, iter(self.prereqs[start]))]
            color[start] = 1
            while stack:
                node, it = stack[-1]
                advanced = False
                for p in it:
                    if color[p] == 1:
                        raise ValueError(f"prerequisite cycle: {node} <-> {p}")
                    if color[p] == 0:
                        color[p] = 1
                        stack.append((p, iter(self.prereqs[p])))
                        advanced = True
                        break
                if not advanced:
                    color[node] = 2
                    stack.pop()

    # ── weights ─────────────────────────────────────────────
    def exam_share(self, topic_id: str) -> float:
        n = self.nodes[topic_id]
        return n["weight"] * self.subject_weights.get(n["subject"], 0.0)

    def neighbors(self, topic_id: str) -> dict:
        return {"prereqs": self.prereqs[topic_id], "children": self.children[topic_id]}

    # ── KST fringes ─────────────────────────────────────────────
    def outer_fringe(self, mastery_state: dict, model) -> list[str]:
        """Not mastered yet, but every prerequisite is → ready to learn."""
        def mastered(t):
            return model.is_fringe_mastered(mastery_state.get(t))
        return [t for t in self.nodes
                if not mastered(t) and all(mastered(p) for p in self.prereqs[t])]

    def learning_zone(self, mastery_state: dict, model) -> list[str]:
        """Started but not mastered, with unmet prereqs (blocked-ish)."""
        def mastered(t):
            return model.is_fringe_mastered(mastery_state.get(t))
        return [t for t in self.nodes
                if not mastered(t) and not all(mastered(p) for p in self.prereqs[t])]

    def mastered(self, mastery_state: dict, model) -> list[str]:
        return [t for t in self.nodes if model.is_fringe_mastered(mastery_state.get(t))]

    def enumerate_ideals(self, cap: int = 50000) -> dict:
        """All knowledge states (downward-closed sets of the prereq poset).
        Ported from Gramophone spacing.py; deterministic, capped."""
        items = sorted(self.nodes)
        prereqs = self.prereqs
        states: list[list[str]] = [[]]
        overflow = False
        stack: list[tuple[frozenset, list[str], int, set]] = [
            (frozenset(), sorted(i for i in items if not prereqs[i]), 0, set())
        ]
        while stack:
            if len(states) >= cap:
                overflow = True
                break
            state, ordered, idx, excluded = stack[-1]
            if idx >= len(ordered):
                stack.pop()
                continue
            stack[-1] = (state, ordered, idx + 1, excluded)
            cand = ordered[idx]
            new_state = state | {cand}
            new_excluded = set(excluded) | set(ordered[:idx])
            states.append(sorted(new_state))
            avail = sorted(m for m in items
                           if m not in new_state and m not in new_excluded
                           and all(p in new_state for p in prereqs[m]))
            stack.append((frozenset(new_state), avail, 0, new_excluded))
        return {"states": states, "overflow": overflow}

    # ── per-subject rollups ──────────────────────────────────────
    def subject_progress(self, mastery_state: dict, model) -> dict:
        out = {}
        for sid, s in self.doc["subjects"].items():
            topics = [t for t, n in self.nodes.items() if n["subject"] == sid]
            ps = [mastery_state.get(t, {}).get("p", model.p_init) for t in topics]
            out[sid] = {
                "name": s.get("name", sid),
                "weight": self.subject_weights.get(sid, 0),
                "topics": len(topics),
                "avg_mastery": round(100 * sum(ps) / len(ps), 1) if ps else 0,
                "mastered": len(self.mastered(mastery_state, model)) if sid == sid else 0,
            }
            m = [t for t in topics if model.is_fringe_mastered(mastery_state.get(t))]
            out[sid]["mastered"] = len(m)
            out[sid]["fringe_ready"] = len([t for t in self.outer_fringe(mastery_state, model) if self.nodes[t]["subject"] == sid])
            out[sid]["learning"] = len([t for t in self.learning_zone(mastery_state, model) if self.nodes[t]["subject"] == sid])
        return out
