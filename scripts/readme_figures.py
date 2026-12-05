"""สร้างกราฟสำหรับ README ทั้งแบบพื้นสว่างและพื้นมืด

uv run python scripts/readme_figures.py
"""

from pathlib import Path

import matplotlib

matplotlib.use("agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib import font_manager
from matplotlib.patches import Rectangle

from hcsr04_sampling_rate_characterization.analyze import add_distance, summarize

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs" / "figures" / "readme"
ROUND1 = ROOT / "data/raw/sweep_16.5cm_20261205_215944.csv"
ROUND2 = ROOT / "data/raw/sweep_16.5cm_20261205_221748.csv"

THEMES = {
    "light": {
        "surface": "#ffffff", "ink": "#191919", "ink2": "#666666", "grid": "#e7e7e7", "axis": "#c2c2c2",
        "muted": "#d4d4d4", "band": "#f3f3f3", "s1": "#257de0", "s2": "#f47230", "s3": "#00b894",
    },
    "dark": {
        "surface": "#191919", "ink": "#efefef", "ink2": "#9c9c9c", "grid": "#303030", "axis": "#474747",
        "muted": "#474747", "band": "#232323", "s1": "#338ced", "s2": "#e76624", "s3": "#00a888",
    },
}
W = 10  # นิ้ว


# matplotlib ไม่เห็น IBM Plex Sans Thai จาก cache เดิม จึงลงทะเบียนไฟล์ตรง ๆ ถ้าเครื่องไม่มีจะใช้ Noto Sans Thai แทน
for f in Path("/usr/share/fonts/truetype/ibm-plex").glob("IBMPlexSansThai-*.ttf"):
    font_manager.fontManager.addfont(str(f))


def setup(t: dict) -> None:
    plt.rcParams.update({
        "font.family": ["IBM Plex Sans Thai", "Noto Sans Thai", "DejaVu Sans"],
        "font.size": 11,
        "figure.facecolor": t["surface"], "axes.facecolor": t["surface"], "savefig.facecolor": t["surface"],
        "text.color": t["ink"], "axes.labelcolor": t["ink2"], "xtick.color": t["ink2"], "ytick.color": t["ink2"],
        "axes.edgecolor": t["axis"], "axes.grid": False, "grid.color": t["grid"], "grid.linewidth": 0.8,
        "xtick.major.size": 0, "ytick.major.size": 0, "xtick.major.pad": 6, "ytick.major.pad": 6,
        "axes.spines.top": False, "axes.spines.right": False, "axes.spines.left": False,
        "legend.frameon": False, "legend.fontsize": 10, "lines.solid_capstyle": "round",
    })


def heading(fig, title: str, subtitle: str, t: dict) -> None:
    fig.text(0.04, 0.955, title, fontsize=15, fontweight="semibold", color=t["ink"], va="top")
    fig.text(0.04, 0.955 - 0.075 * 4.6 / fig.get_figheight(), subtitle, fontsize=10.5, color=t["ink2"], va="top")


def fig_headline(t: dict, path: Path) -> None:
    rows = [
        ("ค่าที่ datasheet แนะนำ", "ทุก 60 ms", 16.7),
        ("รอบที่ 1", "ทุก 10 ms", 100.0),
        ("รอบที่ 2", "ทุก 7 ms", 142.9),
    ]
    fig, ax = plt.subplots(figsize=(W, 3.6))
    fig.subplots_adjust(left=0.25, right=0.9, top=0.68, bottom=0.08)
    for k, (name, every, hz) in enumerate(rows):
        y = len(rows) - 1 - k
        ax.barh(y, hz, height=0.56, color=t["s1"] if k == len(rows) - 1 else t["muted"], edgecolor="none")
        ax.text(-4, y + 0.1, name, ha="right", va="center", fontsize=11.5, color=t["ink"])
        ax.text(-4, y - 0.2, every, ha="right", va="center", fontsize=9.5, color=t["ink2"])
        ratio = f"   {hz / rows[0][2]:.1f} เท่า" if k else ""
        ax.text(hz + 2.5, y, f"{hz:g} ครั้ง/วินาที", va="center", fontsize=11.5, color=t["ink"], fontweight="semibold" if k == 2 else "normal")
        if ratio:
            ax.text(hz + 2.5, y - 0.27, ratio.strip(), va="center", fontsize=9.5, color=t["ink2"])
    ax.set_xlim(0, 160)
    ax.set_ylim(-0.5, len(rows) - 0.5)
    ax.axis("off")
    ax.plot([0, 0], [-0.4, len(rows) - 0.6], color=t["axis"], lw=1)
    heading(fig, "วัดระยะได้ 142.9 ครั้งต่อวินาที เร็วกว่าค่าที่ datasheet แนะนำ 8.6 เท่า",
            "HC-SR04 ต่อกับ ESP32 เป้าห่าง 16.5 cm  ·  นับเฉพาะครั้งที่ได้ค่า", t)
    fig.savefig(path, dpi=180)
    plt.close(fig)


def fig_cliff(summary: pd.DataFrame, t: dict, path: Path) -> None:
    fig, axes = plt.subplots(1, 2, figsize=(W, 4.6), sharey=True)
    fig.subplots_adjust(left=0.08, right=0.97, top=0.72, bottom=0.13, wspace=0.08)
    panels = [("fixed", "สั่งวัดทุก ๆ x ms", 6.5), ("gap", "พัก x ms หลังวัดเสร็จแต่ละครั้ง", 3.5)]
    series = [(5000, "timeout 5 ms", t["s1"]), (30000, "timeout 30 ms", t["s2"])]
    for ax, (mode, xlabel, edge) in zip(axes, panels):
        d = summary[summary["mode"] == mode]
        lo = d["param_ms"].min() - 0.5
        ax.axvspan(lo, edge, color=t["band"], lw=0, zorder=0)
        ax.text(lo + 0.15, 152, "โมดูลรับคำสั่งไม่ทัน\nได้ค่าครั้งเว้นครั้ง", fontsize=9, color=t["ink2"], va="top", linespacing=1.4)
        for timeout_us, label, color in series:
            g = d[d["timeout_us"] == timeout_us].sort_values("param_ms")
            ax.plot(g["param_ms"], g["valid_hz"], color=color, lw=2, zorder=3, label=label)
            ax.scatter(g["param_ms"], g["valid_hz"], s=46, color=color, edgecolor=t["surface"], linewidth=2, zorder=4)
        ax.yaxis.grid(True)
        ax.set_axisbelow(True)
        ax.set_xlim(lo, d["param_ms"].max() + 0.5)
        ax.set_ylim(0, 160)
        ax.set_xticks(sorted(d["param_ms"].unique()))
        ax.set_xlabel(xlabel)
        best = d.loc[d["valid_hz"].idxmax()]
        ax.annotate(f"{best['valid_hz']:.1f}", (best["param_ms"], best["valid_hz"]), xytext=(10, 4),
                    textcoords="offset points", fontsize=10, color=t["ink"], fontweight="semibold")
    # ป้ายกำกับเส้นที่ปลายซ้ายของกราฟแรก ฝั่งที่สองเส้นแยกกัน
    first = summary[(summary["mode"] == "fixed") & (summary["param_ms"] == 5)].set_index("timeout_us")["valid_hz"]
    for timeout_us, label, color in series:
        axes[0].annotate(label, (5, first[timeout_us]), xytext=(0, -16 if timeout_us == 30000 else 9),
                         textcoords="offset points", fontsize=9.5, color=t["ink"], ha="left")
    axes[0].set_ylabel("ค่าที่ได้ต่อวินาที")
    axes[1].text(6, 96, "ฝั่งที่รับทัน สองเส้นทับกัน\ntimeout ไม่มีผล", fontsize=9, color=t["ink2"], ha="right", va="top", linespacing=1.4)
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper right", bbox_to_anchor=(0.97, 0.86), ncol=2, handlelength=1.6)
    heading(fig, "ถ้าสั่งเร็วกว่ารอบของโมดูล จะได้ค่าแค่ครึ่งเดียว",
            "ซ้าย: เว้นช่วงตายตัว  ·  ขวา: เว้นช่วงนับจากตอนวัดเสร็จ  ·  ทำซ้ำ 3 รอบ สุ่มลำดับ รวม 39,000 ครั้ง", t)
    fig.savefig(path, dpi=180)
    plt.close(fig)


def fig_cycle(t: dict, path: Path) -> None:
    fig, ax = plt.subplots(figsize=(W, 3.4))
    fig.subplots_adjust(left=0.04, right=0.96, top=0.62, bottom=0.2)
    gap = 0.03  # ช่องว่างระหว่างช่วง (ms)
    segs = [
        (0.0, 2.25, "รอก่อนส่ง Echo", "2.25 ms", t["s1"]),
        (2.25, 3.23, "Echo", "0.98 ms", t["s2"]),
        (3.23, 6.23, "พักก่อนรับคำสั่งใหม่", "อย่างน้อย 3 ms", t["s3"]),
    ]
    h = 0.5
    for a, b, name, dur, color in segs:
        ax.add_patch(Rectangle((a + gap / 2, -h / 2), b - a - gap, h, fc=color, ec="none"))
        ax.text((a + b) / 2, 0.06, name, ha="center", va="center", color="#ffffff", fontsize=10.5, fontweight="semibold")
        ax.text((a + b) / 2, -0.12, dur, ha="center", va="center", color="#ffffff", fontsize=9.5)
    # ช่วงที่ยังไม่รู้แน่ (6.23 ถึง 7 ms)
    ax.add_patch(Rectangle((6.23 + gap / 2, -h / 2), 0.77 - gap, h, fc="none", ec=t["s3"], lw=1.2, hatch="////", alpha=0.9))
    for x, label in [(0, "trigger"), (7, "trigger ถัดไป\nเร็วสุดที่ทดสอบผ่าน")]:
        ax.plot([x, x], [-0.42, 0.42], color=t["ink"], lw=1.5)
        ax.text(x, 0.5, label, ha="center", va="bottom", fontsize=9.5, color=t["ink"], linespacing=1.3)
    ax.annotate("", xy=(6.23, -0.42), xytext=(7, -0.42), arrowprops=dict(arrowstyle="<->", color=t["ink2"], lw=1))
    ax.text(6.615, -0.5, "ยังไม่รู้แน่", ha="center", va="top", fontsize=9, color=t["ink2"])
    ax.set_xlim(-0.2, 7.4)
    ax.set_ylim(-0.75, 0.85)
    ax.set_yticks([])
    ax.spines["bottom"].set_position(("data", -0.33))
    ax.spines["bottom"].set_visible(False)
    ax.set_xticks(range(8))
    ax.set_xticklabels([f"{x} ms" for x in range(8)])
    ax.tick_params(axis="x", pad=34)
    heading(fig, "การวัดหนึ่งครั้งของ HC-SR04 ใช้เวลาเท่าไร",
            "ที่ระยะ 16.5 cm  ·  ช่วงแรกและช่วงพักไม่มีบอกใน datasheet ได้มาจากการทดลอง", t)
    fig.savefig(path, dpi=180)
    plt.close(fig)


def fig_levels(valid: pd.DataFrame, t: dict, path: Path) -> None:
    counts = valid["echo_us"].value_counts().sort_index()
    fig, ax = plt.subplots(figsize=(W, 4.2))
    fig.subplots_adjust(left=0.1, right=0.97, top=0.7, bottom=0.14)
    ax.bar(counts.index, counts.values, width=0.8, color=t["s1"], edgecolor="none")
    ax.set_yscale("log")
    ax.set_ylim(0.8, counts.max() * 14)
    ax.minorticks_off()
    ax.set_yticks([1, 10, 100, 1000, 10000])
    ax.set_yticklabels(["1", "10", "100", "1,000", "10,000"])
    levels = [918, 937, 956, 975, 994]
    for x in levels:
        ax.axvline(x, color=t["ink2"], lw=0.8, ls=(0, (2, 3)), zorder=0)
        ax.text(x, counts.max() * 6, f"{x} µs", ha="center", fontsize=9.5, color=t["ink"],
                bbox=dict(fc=t["surface"], ec="none", pad=1.5))
    ax.annotate("", xy=(956.6, 120), xytext=(974.4, 120), arrowprops=dict(arrowstyle="<->", color=t["ink2"], lw=1))
    ax.text(965.5, 170, "ห่างกัน 19 µs ≈ 3.3 mm", ha="center", va="bottom", fontsize=9.5, color=t["ink2"])
    ax.yaxis.grid(True)
    ax.set_axisbelow(True)
    ax.set_xlabel("ความกว้างพัลส์ Echo (µs)")
    ax.set_ylabel("จำนวนครั้ง (สเกล log)")
    ax.set_xlim(905, 1005)
    heading(fig, "ค่าที่อ่านได้เป็นขั้น ขั้นละประมาณ 19 µs",
            f"ความละเอียดจริงของเซนเซอร์ตัวนี้จึงอยู่ที่ราว 3.3 mm  ·  รวมข้อมูลทั้งสองรอบ {len(valid):,} ครั้ง", t)
    fig.savefig(path, dpi=180)
    plt.close(fig)


def fig_drift(df2: pd.DataFrame, t: dict, path: Path) -> None:
    valid = df2[~df2["timeout"]].assign(far=lambda d: d["echo_us"] >= 984)
    b = valid.groupby("block").agg(far=("far", "mean"), repeat=("repeat", "first"))
    fig, ax = plt.subplots(figsize=(W, 4.2))
    fig.subplots_adjust(left=0.08, right=0.97, top=0.7, bottom=0.14)
    starts = [b.index[b["repeat"] == r].min() for r in (1, 2, 3)] + [b.index.max() + 1]
    for r in range(3):
        if r % 2:
            ax.axvspan(starts[r] - 0.5, starts[r + 1] - 0.5, color=t["band"], lw=0, zorder=0)
        ax.text((starts[r] + starts[r + 1] - 1) / 2, 107, f"รอบที่ {r + 1}", ha="center", fontsize=9.5, color=t["ink2"])
    ax.scatter(b.index, b["far"] * 100, s=34, color=t["s1"], edgecolor=t["surface"], linewidth=1.5, zorder=3)
    ax.plot(b.index, b["far"].rolling(5, center=True).mean() * 100, color=t["ink"], lw=2, zorder=4)
    last = b["far"].rolling(5, center=True).mean().dropna()
    ax.annotate("ค่าเฉลี่ย 5 บล็อก", (last.index[-1], last.iloc[-1] * 100), xytext=(6, 0), textcoords="offset points",
                fontsize=9.5, color=t["ink"], va="center")
    ax.yaxis.grid(True)
    ax.set_axisbelow(True)
    ax.set_ylim(-4, 115)
    ax.set_yticks([0, 25, 50, 75, 100])
    ax.set_yticklabels([f"{v}%" for v in (0, 25, 50, 75, 100)])
    ax.set_xlim(0, b.index.max() + 6)
    ax.set_xlabel("บล็อก เรียงตามเวลาที่วัด (บล็อกละ 500 ครั้ง)")
    ax.set_ylabel("สัดส่วนที่อ่านได้ขั้น 994 µs")
    heading(fig, "ขั้นที่อ่านได้เปลี่ยนตามเวลา ไม่ได้ขึ้นกับว่าวัดถี่แค่ไหน",
            "สุ่มลำดับเงื่อนไขทุกรอบ  ·  permutation test p = 0.999  ·  บล็อกที่ติดกันมีค่าคล้ายกัน (autocorrelation 0.55)", t)
    fig.savefig(path, dpi=180)
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    df1 = add_distance(pd.read_csv(ROUND1))
    df2 = add_distance(pd.read_csv(ROUND2))
    summary = summarize(df2)
    valid = pd.concat([df1, df2])
    valid = valid[~valid["timeout"]]

    for name, t in THEMES.items():
        setup(t)
        fig_headline(t, OUT / f"headline-{name}.png")
        fig_cliff(summary, t, OUT / f"cliff-{name}.png")
        fig_cycle(t, OUT / f"cycle-{name}.png")
        fig_levels(valid, t, OUT / f"levels-{name}.png")
        fig_drift(df2, t, OUT / f"drift-{name}.png")
    print(f"บันทึกกราฟไว้ที่ {OUT}")


if __name__ == "__main__":
    main()
