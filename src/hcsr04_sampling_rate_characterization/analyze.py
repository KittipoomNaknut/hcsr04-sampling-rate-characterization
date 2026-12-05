"""สรุปผลไฟล์จาก capture: อัตราการวัด timeout outlier แยกตามระยะ โหมด timeout และพารามิเตอร์ พร้อมกราฟ"""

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


CONFIG = ["distance_cm", "mode", "timeout_us", "param_ms"]


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """แปลงไฟล์รุ่นแรก (มีแค่ interval_ms) ให้มีคอลัมน์เหมือนรุ่นใหม่"""
    if "param_ms" in df:
        return df
    df = df.rename(columns={"interval_ms": "param_ms"})
    df["mode"] = "fixed"
    df["timeout_us"] = 30000
    df["repeat"] = 1
    df["block"] = df.groupby(["distance_cm", "param_ms"], sort=False).ngroup() + 1
    return df


def add_distance(df: pd.DataFrame) -> pd.DataFrame:
    df = normalize(df.copy())
    df["timeout"] = df["echo_us"] == 0
    c = speed_of_sound(df["temp_c"], df["rh"])
    df["dist_cm"] = (df["echo_us"] * c / 1e4 / 2).where(~df["timeout"])  # m/s -> cm/us, หารสองเพราะไปกลับ
    df["error_cm"] = df["dist_cm"] - df["distance_cm"]
    # ห่างจากครั้งก่อนภายในบล็อกเดียวกัน, micros() วนกลับที่ 2^32
    df["dt_us"] = df.groupby(["distance_cm", "block"])["t_us"].diff() % 2**32
    return df


def summarize(df: pd.DataFrame, outlier_cm: float = OUTLIER_CM) -> pd.DataFrame:
    rows = []
    for key, g in df.groupby(CONFIG):
        dt_us = g["dt_us"].dropna()
        err = g["error_cm"].dropna()
        center = err.median()
        dev = err - center
        normal = err[dev.abs() <= outlier_cm]
        # ใช้เวลารวมจริง ไม่ใช้ median ของช่วงห่าง เพราะถ้า timeout สลับกับค่าปกติ
        # (5 ms, 30 ms, 5 ms, ...) median จะได้ 5 ms ซึ่งเร็วเกินจริง
        achieved = 1e6 * len(dt_us) / dt_us.sum() if len(dt_us) else float("nan")
        rows.append(
            {
                **dict(zip(CONFIG, key)),
                "repeats": g["repeat"].nunique(),
                "n": len(g),
                "achieved_hz": achieved,
                "valid_hz": achieved * (1 - g["timeout"].mean()),
                "timeout_rate": g["timeout"].mean(),
                "outlier_rate": (dev.abs() > outlier_cm).mean(),
                "short_outlier_rate": (dev < -outlier_cm).mean(),  # ghost echo จะสั้นกว่าระยะจริง
                "bias_cm": center,
                "std_cm": normal.std(),
                "mad_cm": (normal - normal.median()).abs().median(),
            }
        )
    return pd.DataFrame(rows)


def recommend(summary: pd.DataFrame, max_bad_rate: float = MAX_BAD_RATE) -> pd.Series | None:
    """เงื่อนไขที่ให้ค่าที่ใช้ได้ต่อวินาทีสูงสุด โดยผ่านเกณฑ์ outlier และ timeout ทุกระยะ"""
    s = summary.assign(ok=(summary["outlier_rate"] <= max_bad_rate) & (summary["timeout_rate"] <= max_bad_rate))
    per_config = s.groupby(["mode", "timeout_us", "param_ms"]).agg(ok=("ok", "all"), valid_hz=("valid_hz", "min"))
    passed = per_config[per_config["ok"]]
    if passed.empty:
        return None
    best = passed["valid_hz"].idxmax()
    return pd.Series({"mode": best[0], "timeout_us": best[1], "param_ms": best[2], "valid_hz": passed.loc[best, "valid_hz"]})


def plot(summary: pd.DataFrame, out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4))
    styles = ["-", "--", ":", "-."]
    for k, (distance, d) in enumerate(summary.groupby("distance_cm")):
        for (mode, timeout_us), g in d.groupby(["mode", "timeout_us"]):
            g = g.sort_values("param_ms")
            label = f"{mode}, TO {timeout_us / 1000:g} ms, {distance:g} cm"
            ax1.plot(g["param_ms"], g["valid_hz"], "o" + styles[k % 4], label=label)
            ax2.plot(g["param_ms"], g["timeout_rate"] * 100, "o" + styles[k % 4], label=label)
    ax1.set(xlabel="พารามิเตอร์ (ms): ช่วงห่างของ fixed / เวลาพักของ gap", ylabel="ค่าที่ใช้ได้ต่อวินาที (Hz)")
    ax2.set(xlabel="พารามิเตอร์ (ms)", ylabel="timeout (%)")
    ax2.axhline(MAX_BAD_RATE * 100, color="red", ls="--", lw=0.8)
    ax1.legend(fontsize=8)
    fig.tight_layout()
    path = out_dir / "rate_by_config.png"
    fig.savefig(path, dpi=150)
    plt.close(fig)
    return path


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
    print(f"กราฟ: {plot(summary, args.figures)}")
    print(f"ตารางสรุป: {summary_path}")

    best = recommend(summary)
    if best is None:
        print("ไม่มีเงื่อนไขไหนผ่านเกณฑ์ ลองตรวจการตั้งเซนเซอร์และเป้า")
    else:
        print(
            f"แนะนำ: โหมด {best['mode']} {best['param_ms']:g} ms, timeout {best['timeout_us'] / 1000:g} ms "
            f"ได้ค่าที่ใช้ได้ {best['valid_hz']:.0f} ครั้งต่อวินาที"
        )


if __name__ == "__main__":
    main()
