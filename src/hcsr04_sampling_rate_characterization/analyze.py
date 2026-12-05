"""สรุปผลไฟล์จาก capture: ค่าคลาดเคลื่อน outlier timeout แยกตามระยะและช่วงห่าง พร้อมกราฟ"""

import argparse
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd

# DejaVu Sans ไม่มีอักษรไทย ให้ matplotlib หยิบ Noto Sans Thai มาแทนเฉพาะตัวอักษรที่ขาด
plt.rcParams["font.family"] = ["DejaVu Sans", "Noto Sans Thai"]

FALLBACK_SPEED = 343.0  # m/s ใช้เมื่ออ่าน DHT22 ไม่ได้
OUTLIER_CM = 2.0
MAX_BAD_RATE = 0.01


def speed_of_sound(temp_c: pd.Series, rh: pd.Series) -> pd.Series:
    return (331.3 + 0.606 * temp_c + 0.0124 * rh).fillna(FALLBACK_SPEED)


def add_distance(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df["timeout"] = df["echo_us"] == 0
    c = speed_of_sound(df["temp_c"], df["rh"])
    df["dist_cm"] = (df["echo_us"] * c / 1e4 / 2).where(~df["timeout"])  # m/s -> cm/us, หารสองเพราะไปกลับ
    df["error_cm"] = df["dist_cm"] - df["distance_cm"]
    return df


def summarize(df: pd.DataFrame, outlier_cm: float = OUTLIER_CM) -> pd.DataFrame:
    rows = []
    for (distance, interval), g in df.groupby(["distance_cm", "interval_ms"]):
        dt_us = g["t_us"].diff().dropna() % 2**32  # micros() วนกลับที่ 2^32
        err = g["error_cm"].dropna()
        center = err.median()
        dev = err - center
        normal = err[dev.abs() <= outlier_cm]
        rows.append(
            {
                "distance_cm": distance,
                "interval_ms": interval,
                "n": len(g),
                # ใช้เวลารวมจริง ไม่ใช้ median ของช่วงห่าง เพราะถ้า timeout สลับกับค่าปกติ
                # (5 ms, 30 ms, 5 ms, ...) median จะได้ 5 ms ซึ่งเร็วเกินจริง
                "achieved_hz": 1e6 * len(dt_us) / dt_us.sum() if len(dt_us) else float("nan"),
                "valid_hz": 1e6 * len(dt_us) / dt_us.sum() * (1 - g["timeout"].mean()) if len(dt_us) else float("nan"),
                "timeout_rate": g["timeout"].mean(),
                "outlier_rate": (dev.abs() > outlier_cm).mean(),
                "short_outlier_rate": (dev < -outlier_cm).mean(),  # ghost echo จะสั้นกว่าระยะจริง
                "bias_cm": center,
                "std_cm": normal.std(),
                "mad_cm": (normal - normal.median()).abs().median(),
            }
        )
    return pd.DataFrame(rows)


def recommend(summary: pd.DataFrame, max_bad_rate: float = MAX_BAD_RATE) -> float | None:
    """ช่วงห่างที่สั้นที่สุดที่ผ่านเกณฑ์ทุกระยะ และทุกช่วงที่ยาวกว่าก็ผ่านด้วย"""
    ok = (summary["outlier_rate"] <= max_bad_rate) & (summary["timeout_rate"] <= max_bad_rate)
    ok_by_interval = ok.groupby(summary["interval_ms"]).all().sort_index(ascending=False)
    best = None
    for interval, passed in ok_by_interval.items():
        if not passed:
            break
        best = interval
    return best


def plot(df: pd.DataFrame, summary: pd.DataFrame, out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    distances = sorted(df["distance_cm"].unique())

    fig, axes = plt.subplots(1, len(distances), figsize=(5 * len(distances), 4), squeeze=False, sharey=True)
    for ax, distance in zip(axes[0], distances):
        d = df[df["distance_cm"] == distance]
        intervals = sorted(d["interval_ms"].unique(), reverse=True)
        ax.boxplot([d.loc[d["interval_ms"] == i, "error_cm"].dropna() for i in intervals], tick_labels=[f"{i:g}" for i in intervals])
        ax.axhline(0, color="gray", lw=0.8)
        ax.set_title(f"ระยะจริง {distance:g} cm")
        ax.set_xlabel("ช่วงห่าง (ms)")
    axes[0][0].set_ylabel("ค่าคลาดเคลื่อน (cm)")
    fig.tight_layout()
    box_path = out_dir / "error_boxplot.png"
    fig.savefig(box_path, dpi=150)
    plt.close(fig)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10, 4))
    for distance, s in summary.groupby("distance_cm"):
        s = s.sort_values("achieved_hz")
        ax1.plot(s["achieved_hz"], s["std_cm"], "o-", label=f"{distance:g} cm")
        ax2.plot(s["achieved_hz"], s["outlier_rate"] * 100, "o-", label=f"{distance:g} cm")
    ax1.set(xlabel="อัตราการวัดจริง (Hz)", ylabel="ส่วนเบี่ยงเบนมาตรฐานของค่าปกติ (cm)")
    ax2.set(xlabel="อัตราการวัดจริง (Hz)", ylabel="outlier (%)")
    ax2.axhline(MAX_BAD_RATE * 100, color="red", ls="--", lw=0.8)
    ax1.legend()
    fig.tight_layout()
    rate_path = out_dir / "rate_vs_quality.png"
    fig.savefig(rate_path, dpi=150)
    plt.close(fig)

    return [box_path, rate_path]


def main() -> None:
    plt.switch_backend("agg")  # CLI บันทึกเป็นไฟล์อย่างเดียว ส่วน notebook ยังแสดงกราฟได้ตามปกติ
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("files", nargs="+", type=Path, help="ไฟล์ CSV จาก hcsr04-capture")
    parser.add_argument("--outlier-cm", type=float, default=OUTLIER_CM)
    parser.add_argument("--figures", type=Path, default=Path("reports/figures"))
    parser.add_argument("--processed", type=Path, default=Path("data/processed"))
    args = parser.parse_args()

    df = add_distance(pd.concat([pd.read_csv(f) for f in args.files], ignore_index=True))
    summary = summarize(df, args.outlier_cm)

    args.processed.mkdir(parents=True, exist_ok=True)
    summary_path = args.processed / "summary.csv"
    summary.to_csv(summary_path, index=False)

    with pd.option_context("display.width", 200, "display.float_format", "{:.3f}".format):
        print(summary.to_string(index=False))
    print()
    for path in plot(df, summary, args.figures):
        print(f"กราฟ: {path}")
    print(f"ตารางสรุป: {summary_path}")

    best = recommend(summary)
    if best is None:
        print("ไม่มีช่วงห่างไหนผ่านเกณฑ์ ลองตรวจการตั้งเซนเซอร์และเป้า")
    else:
        hz = summary.loc[summary["interval_ms"] == best, "achieved_hz"].min()
        print(f"แนะนำ: ช่วงห่าง {best:g} ms (ประมาณ {hz:.0f} Hz)")


if __name__ == "__main__":
    main()
