"""สั่ง ESP32 (firmware/rate_sweep) ให้วัดระยะตามชุดเงื่อนไขที่กำหนด แล้วบันทึกเป็น CSV ใน data/raw/

แต่ละเงื่อนไขคือ (โหมด, ค่าพารามิเตอร์, timeout)
  fixed: เริ่ม ping ทุก param_ms นับจากต้น ping ก่อนหน้า
  gap:   เริ่ม ping ใหม่หลัง ping ก่อนหน้าจบไปแล้ว param_ms
"""

import argparse
import csv
import random
import time
from datetime import datetime
from pathlib import Path

import serial

DEFAULT_INTERVALS_MS = [100, 60, 40, 30, 20, 15, 10, 5]
FIELDS = ["distance_cm", "block", "repeat", "mode", "param_ms", "timeout_us", "i", "t_us", "echo_us", "temp_c", "rh"]
COMMANDS = {"fixed": "RUN", "gap": "GAP"}


def read_line(ser: serial.Serial) -> str:
    return ser.readline().decode(errors="replace").strip()


def wait_ready(ser: serial.Serial, timeout_s: float = 10) -> None:
    # เปิดพอร์ตแล้วบอร์ดไม่ได้รีเซ็ตเองเสมอไป จึงสั่ง RTS ดึงขา EN ลงเพื่อรีเซ็ต (วิธีเดียวกับ esptool)
    # แล้วรอให้ firmware พิมพ์ READY ขยะช่วงบูตที่ 115200 จะถูกข้ามไปเอง
    ser.dtr = False
    ser.rts = True
    time.sleep(0.1)
    ser.rts = False
    ser.reset_input_buffer()
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if read_line(ser) == "READY":
            return
    raise TimeoutError(f"ไม่ได้รับ READY จากบอร์ดภายใน {timeout_s} วินาที ลองกดปุ่ม EN แล้วรันใหม่")


def run_block(
    ser: serial.Serial, mode: str, param_ms: float, n: int, timeout_us: int, label: str = ""
) -> tuple[list[dict], float, float]:
    ser.write(f"{COMMANDS[mode]} {round(param_ms * 1000)} {n} {timeout_us}\n".encode())

    temp_c = rh = float("nan")
    rows = []
    # เผื่อเวลาให้ทุก ping โดน timeout ได้
    deadline = time.monotonic() + n * (param_ms / 1000 + timeout_us / 1e6 + 0.002) + 5
    while time.monotonic() < deadline:
        line = read_line(ser)
        if not line:
            continue
        parts = line.split(",")
        if parts[0] == "ENV":
            temp_c, rh = float(parts[1]), float(parts[2])
        elif parts[0] == "S" and len(parts) == 4:
            rows.append({"i": int(parts[1]), "t_us": int(parts[2]), "echo_us": int(parts[3])})
            if len(rows) % 25 == 0:
                print(f"\r{label}{progress_bar(len(rows), n)}", end="", flush=True)
        elif line == "DONE":
            return rows, temp_c, rh
        elif line == "ERR":
            raise RuntimeError("บอร์ดไม่รู้จักคำสั่ง ตรวจว่าอัปโหลด firmware/rate_sweep รุ่นล่าสุดแล้ว")
    raise TimeoutError(f"{mode} {param_ms} ms ไม่จบภายในเวลาที่คาดไว้")


def build_plan(intervals: list[float], gaps: list[float], timeouts: list[int], repeats: int, seed: int | None) -> list[dict]:
    """รายการเงื่อนไขที่จะวัด ถ้าให้ seed จะสุ่มลำดับภายในแต่ละรอบ เพื่อไม่ให้เงื่อนไขปนกับเวลา"""
    configs = [("fixed", p) for p in intervals] + [("gap", p) for p in gaps]
    rng = random.Random(seed)
    plan = []
    for r in range(1, repeats + 1):
        round_ = [{"repeat": r, "mode": m, "param_ms": p, "timeout_us": t} for m, p in configs for t in timeouts]
        if seed is not None:
            rng.shuffle(round_)
        plan += round_
    return plan


def progress_bar(done: int, total: int, width: int = 30) -> str:
    filled = width * done // total
    return f"[{'#' * filled}{'.' * (width - filled)}] {done}/{total}"


def parse_list(text: str, cast=float) -> list:
    return [cast(x) for x in text.split(",") if x.strip()]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--distance-cm", type=float, required=True, help="ระยะจริงที่วัดด้วยตลับเมตร")
    parser.add_argument("--port", default="/dev/ttyUSB0")
    parser.add_argument("--baud", type=int, default=921600)
    parser.add_argument("--intervals", default=",".join(map(str, DEFAULT_INTERVALS_MS)), help="โหมด fixed: ช่วงห่าง (ms) คั่นด้วยจุลภาค ใส่ '' ถ้าไม่ใช้")
    parser.add_argument("--gaps", default="", help="โหมด gap: เวลาพักหลัง ping จบ (ms) คั่นด้วยจุลภาค")
    parser.add_argument("--timeouts-us", default="30000", help="timeout ของ pulseIn (µs) คั่นด้วยจุลภาค")
    parser.add_argument("--repeats", type=int, default=1, help="จำนวนรอบที่ทำซ้ำทุกเงื่อนไข")
    parser.add_argument("--shuffle", action="store_true", help="สุ่มลำดับเงื่อนไขในแต่ละรอบ")
    parser.add_argument("--seed", type=int, default=None, help="seed สำหรับสุ่มลำดับ (ไม่ใส่ = สุ่มจากเวลา)")
    parser.add_argument("--n", type=int, default=500, help="จำนวนครั้งต่อเงื่อนไข")
    parser.add_argument("--out", type=Path, default=Path("data/raw"))
    args = parser.parse_args()

    seed = (args.seed if args.seed is not None else int(time.time())) if args.shuffle else None
    plan = build_plan(parse_list(args.intervals), parse_list(args.gaps), parse_list(args.timeouts_us, int), args.repeats, seed)
    if not plan:
        parser.error("ต้องมี --intervals หรือ --gaps อย่างน้อยหนึ่งค่า")

    args.out.mkdir(parents=True, exist_ok=True)
    out_file = args.out / f"sweep_{args.distance_cm:g}cm_{datetime.now():%Y%m%d_%H%M%S}.csv"

    est_s = sum(args.n * (b["param_ms"] + 1.5) / 1000 for b in plan)
    print(f"พอร์ต {args.port} @ {args.baud}  ระยะจริง {args.distance_cm:g} cm")
    print(f"วัด {len(plan)} บล็อก บล็อกละ {args.n} ครั้ง ใช้เวลาอย่างน้อย {est_s / 60:.1f} นาที ห้ามขยับเซนเซอร์และเป้า")
    if seed is not None:
        print(f"สุ่มลำดับด้วย seed {seed}")
    print("กำลังรีเซ็ตบอร์ดและรอ READY ...", end="", flush=True)

    rows_written = 0
    try:
        with serial.Serial(args.port, args.baud, timeout=1) as ser, out_file.open("w", newline="") as f:
            wait_ready(ser)
            print(" พร้อม")
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            for block, b in enumerate(plan, 1):
                label = f"[{block}/{len(plan)}] {b['mode']:>5} {b['param_ms']:>4g} ms | TO {b['timeout_us'] / 1000:g} ms "
                print(f"{label}{progress_bar(0, args.n)}", end="", flush=True)
                started = time.monotonic()
                rows, temp_c, rh = run_block(ser, b["mode"], b["param_ms"], args.n, b["timeout_us"], label)
                for row in rows:
                    writer.writerow({**row, **b, "block": block, "distance_cm": args.distance_cm, "temp_c": temp_c, "rh": rh})
                f.flush()  # ถ้าบล็อกหลังพัง ข้อมูลบล็อกก่อนยังอยู่
                rows_written += len(rows)
                timeouts = sum(r["echo_us"] == 0 for r in rows)
                missing = args.n - len(rows)
                note = f", หาย {missing} บรรทัด" if missing else ""
                if temp_c != temp_c:  # NaN
                    note += " (อ่าน DHT22 ไม่ได้)"
                print(
                    f"\r{label}timeout {timeouts}/{len(rows)}, {time.monotonic() - started:.1f} วิ, "
                    f"T={temp_c:.1f}°C RH={rh:.0f}%{note}" + " " * 10
                )
    except KeyboardInterrupt:
        print("\nหยุดกลางคัน")
    finally:
        if rows_written == 0:
            out_file.unlink(missing_ok=True)  # ไม่เก็บไฟล์ที่มีแต่หัวตาราง

    if rows_written:
        print(f"บันทึกแล้ว: {out_file} ({rows_written} แถว)")
    else:
        print("ไม่มีข้อมูล ไม่ได้บันทึกไฟล์")


if __name__ == "__main__":
    main()
