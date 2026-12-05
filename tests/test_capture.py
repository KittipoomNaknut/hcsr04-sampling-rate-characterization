from hcsr04_sampling_rate_characterization.capture import build_plan


def test_plan_covers_every_config_each_repeat_and_shuffle_is_reproducible():
    plan = build_plan([5, 10], [2], [3000, 30000], repeats=3, seed=42)
    assert len(plan) == 3 * 3 * 2
    for r in (1, 2, 3):
        configs = {(b["mode"], b["param_ms"], b["timeout_us"]) for b in plan if b["repeat"] == r}
        assert len(configs) == 6
    assert plan == build_plan([5, 10], [2], [3000, 30000], repeats=3, seed=42)
    assert build_plan([5, 10], [2], [3000], repeats=1, seed=None)[0]["param_ms"] == 5  # ไม่สุ่ม = ตามลำดับ
