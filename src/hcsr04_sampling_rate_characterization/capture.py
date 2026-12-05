"""สั่ง ESP32 (firmware/rate_sweep) ให้วัดระยะทุกช่วงห่าง แล้วบันทึกเป็น CSV ใน data/raw/"""

import argparse
import csv
import time
from datetime import datetime
from pathlib import Path

import serial

DEFAULT_INTERVALS_MS = [100, 60, 40, 30, 20, 15, 10, 5]
FIELDS = ["distance_cm", "interval_ms", "i", "t_us", "echo_us", "temp_c", "rh"]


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


def run_interval(ser: serial.Serial, interval_ms: float, n: int, label: str = "") -> tuple[list[dict], float, float]:
    ser.write(f"RUN {round(interval_ms * 1000)} {n}\n".encode())

    temp_c = rh = float("nan")
    rows = []
    # เผื่อเวลาให้ทุก ping โดน timeout 30 ms ได้
    deadline = time.monotonic() + n * (interval_ms / 1000 + 0.04) + 5
    while time.monotonic() < deadline:
        line = read_line(ser)
        if not line:
            continue
        parts = line.split(",")
        if parts[0] == "ENV":
            temp_c, rh = float(parts[1]), float(parts[2])
        elif parts[0] == "S" and len(parts) == 4:
            rows.append({"interval_ms": interval_ms, "i": int(parts[1]), "t_us": int(parts[2]), "echo_us": int(parts[3])})
            if len(rows) % 25 == 0:
                print(f"\r{label}{progress_bar(len(rows), n)}", end="", flush=True)
        elif line == "DONE":
            return rows, temp_c, rh
        elif line == "ERR":
            raise RuntimeError("บอร์ดไม่รู้จักคำสั่ง ตรวจว่าอัปโหลด firmware/rate_sweep แล้ว")
    raise TimeoutError(f"ช่วงห่าง {interval_ms} ms ไม่จบภายในเวลาที่คาดไว้")


def progress_bar(done: int, total: int, width: int = 30) -> str:
    filled = width * done // total
    return f"[{'#' * filled}{'.' * (width - filled)}] {done}/{total}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--distance-cm", type=float, required=True, help="ระยะจริงที่วัดด้วยตลับเมตร")
    parser.add_argument("--port", default="/dev/ttyUSB0")
    parser.add_argument("--baud", type=int, default=921600)
    parser.add_argument("--intervals", default=",".join(map(str, DEFAULT_INTERVALS_MS)), help="ช่วงห่าง (ms) คั่นด้วยจุลภาค")
    parser.add_argument("--n", type=int, default=500, help="จำนวนครั้งต่อช่วงห่าง")
    parser.add_argument("--out", type=Path, default=Path("data/raw"))
    args = parser.parse_args()

    intervals = [float(x) for x in args.intervals.split(",")]
    args.out.mkdir(parents=True, exist_ok=True)
    out_file = args.out / f"sweep_{args.distance_cm:g}cm_{datetime.now():%Y%m%d_%H%M%S}.csv"

    est_s = sum(args.n * i / 1000 for i in intervals)
    print(f"พอร์ต {args.port} @ {args.baud}  ระยะจริง {args.distance_cm:g} cm")
    print(f"วัด {len(intervals)} ช่วงห่าง ช่วงละ {args.n} ครั้ง ใช้เวลาอย่างน้อย {est_s / 60:.1f} นาที ห้ามขยับเซนเซอร์และเป้า")
    print("กำลังรีเซ็ตบอร์ดและรอ READY ...", end="", flush=True)

    rows_written = 0
    try:
        with serial.Serial(args.port, args.baud, timeout=1) as ser, out_file.open("w", newline="") as f:
            wait_ready(ser)
            print(" พร้อม")
            writer = csv.DictWriter(f, fieldnames=FIELDS)
            writer.writeheader()
            for k, interval_ms in enumerate(intervals, 1):
                label = f"[{k}/{len(intervals)}] {interval_ms:>5g} ms "
                print(f"{label}{progress_bar(0, args.n)}", end="", flush=True)
                started = time.monotonic()
                rows, temp_c, rh = run_interval(ser, interval_ms, args.n, label)
                for row in rows:
                    writer.writerow({**row, "distance_cm": args.distance_cm, "temp_c": temp_c, "rh": rh})
                f.flush()  # ถ้ารอบหลังพัง ข้อมูลรอบก่อนยังอยู่
                rows_written += len(rows)
                timeouts = sum(r["echo_us"] == 0 for r in rows)
                missing = args.n - len(rows)
                note = f", หาย {missing} บรรทัด" if missing else ""
                if temp_c != temp_c:  # NaN
                    note += " (อ่าน DHT22 ไม่ได้ ใช้ 343 m/s)"
                print(
                    f"\r{label}{len(rows)} ครั้ง, timeout {timeouts}, {time.monotonic() - started:.0f} วิ, "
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
