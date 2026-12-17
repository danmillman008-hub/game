"""Flow-band controller (Gramophone adapt.py): keep the learner's rolling success
rate inside 70–85% — the zone of proximal development. Above it, go harder; below
it, review and go easier. Deterministic, windowed, no wall-clock tricks."""
from __future__ import annotations


class FlowTracker:
    def __init__(self, window: int = 10, lo: float = 0.70, hi: float = 0.85):
        self.window = window
        self.lo = lo
        self.hi = hi
        self.results: list[bool] = []

    @classmethod
    def from_state(cls, state: dict, window: int = 10, lo: float = 0.70, hi: float = 0.85):
        ft = cls(window, lo, hi)
        ft.results = list(state.get("results", []))
        return ft

    def to_state(self) -> dict:
        return {"results": self.results[-self.window:]}

    def update(self, correct: bool) -> None:
        self.results.append(bool(correct))
        if len(self.results) > self.window:
            self.results = self.results[-self.window:]

    def rate(self) -> float:
        if not self.results:
            return 1.0
        return sum(1 for r in self.results if r) / len(self.results)

    def in_band(self) -> bool:
        return self.lo <= self.rate() <= self.hi

    def direction(self) -> str:
        r = self.rate()
        if r > self.hi:
            return "harder"
        if r < self.lo:
            return "easier"
        return "steady"

    def difficulty_mix(self) -> dict:
        """easy/medium/hard mix for the next practice batch, steered by the band."""
        d = self.direction()
        if d == "harder":
            return {1: 0.2, 2: 0.4, 3: 0.4}
        if d == "easier":
            return {1: 0.5, 2: 0.4, 3: 0.1}
        return {1: 0.3, 2: 0.5, 3: 0.2}
