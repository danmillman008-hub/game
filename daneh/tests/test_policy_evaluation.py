from math import isfinite

from konkoor.evaluation import evaluate


def test_weak_learner_has_paired_synthetic_baseline_and_low_confidence():
    report = evaluate(
        learners=8,
        items=12,
        seed=17,
        levels={"weak": -1.5},
    )
    assert report["evidence"] == "SYNTHETIC_SIMULATION_ONLY"
    assert report["confidence"] == "LOW_SYNTHETIC_ONLY"
    assert report["real_world_effect"] is None
    assert report["real_coverage_percent"] is None

    weak = report["levels"]["weak"]
    assert weak["baseline_fixed_d3"]["mean_difficulty"] == 3
    assert weak["adaptive"]["sample_size"] == 96
    assert weak["baseline_fixed_d3"]["sample_size"] == 96
    assert weak["adaptive"]["mean_difficulty"] < 3
    assert len(weak["paired_target_gap"]["normal_approximation_ci95"]) == 2
    assert all(
        isfinite(value)
        for value in weak["paired_target_gap"]["normal_approximation_ci95"]
    )


def test_evaluation_is_deterministic():
    a = evaluate(learners=3, items=6, seed=99, levels={"weak": -1.5})
    b = evaluate(learners=3, items=6, seed=99, levels={"weak": -1.5})
    assert a == b
