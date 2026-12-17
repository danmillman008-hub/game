"""konkur-tutor — agent-native adaptive tutoring engine for Iran's Konkur (سراسری).

Architecture is distilled from open-source learning systems (see docs/RESEARCH-ANALYSIS.md):
DeepTutor (tools/capabilities, learner profile, trace memory), LearnHarness
(measure→plan→teach→practice, proposition graph, plain-file storage), tutor-mcp
(deterministic BKT+FSRS pedagogy, explainable recommendations), learn-shell
(MCP surface + learner brief), Gramophone/newlearning (KST fringe, surmise DAG,
flow band 70–85%), and Mimo's pedagogy stats (micro-lessons, retrieval practice).

Pure stdlib. Storage is plain JSON/JSONL files under state/ so everything stays
inspectable — the LearnHarness principle.
"""

__version__ = "0.1.0"
