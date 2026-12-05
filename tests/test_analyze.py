import pandas as pd
import pytest

from hcsr04_sampling_rate_characterization.analyze import add_distance, recommend, speed_of_sound, summarize

TEMP, RH, DIST = 25.0, 50.0, 80.0
C = 331.3 + 0.606 * TEMP + 0.0124 * RH


def echo_for(cm: float) -> int:
    return round(cm * 2 / (C / 1e4))


def make_run(interval_ms: float, echoes: list[int], start_us: int = 0) -> pd.DataFrame:
    step = int(interval_ms * 1000)
    return pd.DataFrame(
        {
            "distance_cm": DIST,
            "interval_ms": interval_ms,
            "i": range(len(echoes)),
            "t_us": [(start_us + k * step) % 2**32 for k in range(len(echoes))],
            "echo_us": echoes,
            "temp_c": TEMP,
            "rh": RH,
        }
    )


def test_speed_of_sound_falls_back_when_sensor_missing():
    c = speed_of_sound(pd.Series([25.0, float("nan")]), pd.Series([50.0, float("nan")]))
    assert c[0] == pytest.approx(C)
    assert c[1] == 343.0


def test_distance_conversion_and_timeout():
    df = add_distance(make_run(30, [echo_for(DIST), 0]))
    assert df.loc[0, "dist_cm"] == pytest.approx(DIST, abs=0.02)
    assert df.loc[1, "timeout"]
    assert pd.isna(df.loc[1, "dist_cm"])


def test_summary_and_recommendation():
    good = [echo_for(DIST)] * 100
    # ช่วง 5 ms: ghost echo 10 ครั้ง (ระยะสั้น) และ timeout 5 ครั้ง
    bad = [echo_for(DIST)] * 85 + [echo_for(40)] * 10 + [0] * 5
    df = add_distance(pd.concat([make_run(30, good), make_run(10, good), make_run(5, bad)], ignore_index=True))
    s = summarize(df).set_index("interval_ms")

    assert s.loc[30, "outlier_rate"] == 0
    assert s.loc[30, "achieved_hz"] == pytest.approx(1e6 / 30_000)
    assert s.loc[5, "timeout_rate"] == pytest.approx(0.05)
    assert s.loc[5, "outlier_rate"] == pytest.approx(10 / 95)
    assert s.loc[5, "short_outlier_rate"] == pytest.approx(10 / 95)
    assert s.loc[5, "bias_cm"] == pytest.approx(0, abs=0.02)

    assert recommend(s.reset_index()) == 10


def test_achieved_rate_survives_micros_wraparound():
    df = add_distance(make_run(20, [echo_for(DIST)] * 10, start_us=2**32 - 50_000))
    assert summarize(df).loc[0, "achieved_hz"] == pytest.approx(50)


def test_achieved_rate_counts_timeout_stalls():
    # 5 ms ที่โดน timeout สลับ: ช่วงห่างจริงสลับ 5 ms กับ 30 ms
    df = make_run(5, [0, echo_for(DIST)] * 5)
    df["t_us"] = [sum(5_000 if k % 2 else 30_000 for k in range(i)) for i in range(10)]
    s = summarize(add_distance(df)).iloc[0]
    assert s["achieved_hz"] == pytest.approx(1e6 * 9 / df["t_us"].iloc[-1])
    assert s["valid_hz"] == pytest.approx(s["achieved_hz"] * 0.5)
