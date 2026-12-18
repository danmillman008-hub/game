"""Fixed-seed synthetic selector evaluation; never evidence of learning effect."""

from math import exp, sqrt
from random import Random
from statistics import mean, stdev

from . import policy


DEFAULT_LEVELS = {"weak": -1.5, "middle": 0.0, "strong": 1.5}


def _actual_probability(skill, difficulty):
    # Deliberately different slope, location and asymptotes from policy.p_item.
    return 0.24 + 0.73 / (1 + exp(-1.13 * (skill - 0.92 * (difficulty - 3))))


def _run_arm(skill, uniforms, adaptive):
    rows = []
    records = []
    for ordinal, uniform in enumerate(uniforms):
        stamp = float(ordinal * 1800)
        profile = policy.state(rows, stamp)
        difficulty = (
            max(
                range(1, 6),
                key=lambda d: policy.difficulty_utility(
                    profile, d, bool(rows), exam=False
                ),
            )
            if adaptive
            else 3
        )
        predicted = profile["scores"][difficulty][0]
        ok = int(uniform < _actual_probability(skill, difficulty))
        records.append(
            dict(
                difficulty=difficulty,
                predicted=predicted,
                ok=ok,
                gap=abs(predicted - profile["target"]),
                brier=(predicted - ok) ** 2,
            )
        )
        rows.insert(
            0,
            dict(
                q=str(ordinal),
                ok=ok,
                confidence=2,
                secs=30,
                target=90,
                hint=False,
                d=difficulty,
                stamp=stamp,
                choice=1 if ok else 2,
            ),
        )
    return records


def _metrics(records):
    count = len(records)
    brier = [r["brier"] for r in records]
    return dict(
        sample_size=count,
        mean_difficulty=round(mean(r["difficulty"] for r in records), 4),
        mean_target_gap=round(mean(r["gap"] for r in records), 4),
        brier=round(mean(brier), 4),
        brier_standard_error=(
            round(stdev(brier) / sqrt(count), 4) if count > 1 else None
        ),
        hard_item_ratio=round(
            mean(r["difficulty"] >= 4 for r in records), 4
        ),
        simulated_success_ratio=round(mean(r["ok"] for r in records), 4),
    )


def _paired(runs_a, runs_b, field):
    differences = [
        mean(r[field] for r in a) - mean(r[field] for r in b)
        for a, b in zip(runs_a, runs_b)
    ]
    center = mean(differences)
    error = stdev(differences) / sqrt(len(differences)) if len(differences) > 1 else None
    return dict(
        mean_adaptive_minus_baseline=round(center, 4),
        normal_approximation_ci95=(
            [round(center - 1.96 * error, 4), round(center + 1.96 * error, 4)]
            if error is not None
            else None
        ),
        interpretation="منفی به نفع adaptive فقط در همین response model ساختگی است",
    )


def evaluate(learners=60, items=24, seed=1405, levels=None):
    if learners < 2 or items < 5:
        raise ValueError("حداقل ۲ یادگیرندهٔ مصنوعی و ۵ سؤال برای ارزیابی لازم است")
    levels = levels or DEFAULT_LEVELS
    output = {}
    for level_index, (name, skill) in enumerate(levels.items()):
        rng = Random(seed + 1009 * level_index)
        adaptive_runs = []
        baseline_runs = []
        for _ in range(learners):
            # Common random numbers pair the two selectors within a learner.
            uniforms = [rng.random() for _ in range(items)]
            adaptive_runs.append(_run_arm(skill, uniforms, adaptive=True))
            baseline_runs.append(_run_arm(skill, uniforms, adaptive=False))
        adaptive = [r for run in adaptive_runs for r in run]
        baseline = [r for run in baseline_runs for r in run]
        output[name] = dict(
            skill=skill,
            adaptive=_metrics(adaptive),
            baseline_fixed_d3=_metrics(baseline),
            paired_target_gap=_paired(adaptive_runs, baseline_runs, "gap"),
            paired_brier=_paired(adaptive_runs, baseline_runs, "brier"),
        )
    return dict(
        schema="daneh-synthetic-policy-evaluation-v1",
        evidence="SYNTHETIC_SIMULATION_ONLY",
        confidence="LOW_SYNTHETIC_ONLY",
        real_world_effect=None,
        real_coverage_percent=None,
        seed=seed,
        learners_per_level=learners,
        items_per_learner=items,
        baseline="fixed difficulty 3",
        adaptive="the same policy.difficulty_utility used by item pick",
        response_model="0.24 + 0.73 / (1 + exp(-1.13 * (skill - 0.92 * (d - 3))))",
        caveat=(
            "اعداد فقط از یادگیرنده و پاسخ‌های مصنوعی با seed ثابت آمده‌اند. "
            "CI عدم‌قطعیت simulation را توصیف می‌کند، نه تعمیم به داوطلب واقعی."
        ),
        levels=output,
    )
