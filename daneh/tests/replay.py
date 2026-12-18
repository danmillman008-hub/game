"""Fixed-seed model sanity check, deliberately synthetic. No learning effect assumed."""

from konkoor import policy
from random import Random
from statistics import mean
from math import exp


def replay():
    rng = Random(1405)
    for skill in (-1.5, 0.0, 1.5):
        before = []
        after = []
        brier = []
        anchor = []
        for _ in range(60):
            rows = []
            for ordinal in range(24):
                profile = policy.state(rows, 0)

                def utility(d):
                    p, information = profile["scores"][d]
                    return (
                        -abs(p - profile["target"])
                        + 0.55 * information
                        - (0.22 * (d - 1) if not rows else 0)
                        - (0.2 if d >= 4 and not profile["challenge_ready"] else 0)
                    )

                d = max(range(1, 6), key=utility)
                pred = profile["scores"][d][0]
                # Different from the tutor's assumed slope, asymptotes and location.
                actual = 0.24 + 0.73 / (1 + exp(-1.13 * (skill - 0.92 * (d - 3))))
                ok = int(rng.random() < actual)
                (before if ordinal < 5 else after).append(d)
                brier.append((pred - ok) ** 2)
                anchor.append((0.70 - ok) ** 2)
                rows.insert(
                    0,
                    dict(
                        q=str(ordinal),
                        ok=ok,
                        confidence=2,
                        secs=30,
                        target=90,
                        hint=False,
                        d=d,
                        stamp=0,
                        choice=1 if ok else 2,
                    ),
                )
        print(skill, *[round(mean(a), 4) for a in (before, after, brier, anchor)])


if __name__ == "__main__":
    replay()
