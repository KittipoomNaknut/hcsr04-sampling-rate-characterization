# การศึกษาคุณลักษณะของเซนเซอร์อัลตราโซนิก HC-SR04 ที่อัตราการวัดต่าง ๆ

HC-SR04 Sampling Rate Characterization

Stage 3 ของโปรเจกต์ HC-SR04: หาว่าวัดระยะได้ถี่สุดเท่าไรก่อนที่ค่าจะเริ่มเพี้ยน และดูว่าความคลาดเคลื่อนเปลี่ยนไปอย่างไรเมื่อวัดถี่ขึ้น

**ผลโดยสรุป:** ที่ระยะ 16.5 cm วัดได้ 142.9 ครั้งต่อวินาที (ทุก 7 ms) เร็วกว่าที่ datasheet แนะนำ 8.6 เท่า อ่านรายงานได้ที่ [docs/report.md](docs/report.md)

แผนการทดลองอยู่ใน [docs/plan.md](docs/plan.md)

## โครงสร้าง

```
.
├── docs/plan.md               แผนการทดลอง
├── docs/report.md             รายงานผล
├── docs/figures/              กราฟที่ใช้ในรายงาน
├── notebooks/                 วิเคราะห์และเล่าผลการทดลองแต่ละชุด
├── firmware/rate_sweep/       โค้ด ESP32 รับคำสั่งจาก Python แล้ววัดระยะ
├── src/hcsr04_sampling_rate_characterization/
│   ├── capture.py             เก็บข้อมูลจากบอร์ดลง data/raw/
│   └── analyze.py             สรุปผลและสร้างกราฟ
├── tests/                     ทดสอบส่วนวิเคราะห์ด้วยข้อมูลจำลอง
├── data/raw/                  ข้อมูลดิบ (เก็บใน git)
├── data/processed/            ตารางสรุป (สร้างใหม่ได้ ไม่เก็บใน git)
└── reports/figures/           กราฟ (สร้างใหม่ได้ ไม่เก็บใน git)
```

## การต่อสาย

ESP32 บนบอร์ดขยาย jumper ไฟที่ 3.3V

| อุปกรณ์ | ขา |
|---|---|
| HC-SR04 Trig | D5 |
| HC-SR04 Echo | D18 |
| DHT22 Data | D4 |

## เริ่มใช้งาน

ต้องมี [uv](https://docs.astral.sh/uv/) ก่อน

```bash
uv sync                 # สร้าง .venv และติดตั้ง dependencies
uv run pytest           # ทดสอบส่วนวิเคราะห์
```

ต้องติดตั้ง DHT sensor library (Adafruit) ใน Arduino IDE แล้วอัปโหลด `firmware/rate_sweep/rate_sweep.ino` จากนั้นปิด Serial Monitor ก่อนรันคำสั่งด้านล่าง

```bash
# เก็บข้อมูล ใส่ระยะจริงที่วัดด้วยตลับเมตร
uv run hcsr04-capture --distance-cm 80

# วิเคราะห์ ใส่ได้หลายไฟล์พร้อมกัน
uv run hcsr04-analyze data/raw/*.csv
```

ทดลองหลายเงื่อนไขพร้อมกัน สุ่มลำดับ และทำซ้ำ:

```bash
uv run hcsr04-capture --distance-cm 16.5 \
  --intervals 5,6,7,8,9,10 --gaps 0,1,2,3,4,5,6 \
  --timeouts-us 5000,30000 --repeats 3 --shuffle
```

- `--intervals` โหมด fixed: เริ่ม ping ทุก x ms นับจากต้น ping ก่อนหน้า
- `--gaps` โหมด gap: เริ่ม ping ใหม่หลัง ping ก่อนหน้าจบไปแล้ว x ms
- `--timeouts-us` เวลาที่รอเสียงสะท้อนสูงสุด ต้องมากกว่าเวลาไปกลับของระยะไกลสุดที่จะวัด

ตัวเลือกอื่นดูได้จาก `--help`

## ผลการทดลอง

| notebook | เนื้อหา |
|---|---|
| [01_baseline_16cm](notebooks/01_baseline_16cm.ipynb) | ชุดแรกที่ 16.5 cm: วัดได้ถึง 100 Hz, ค่าคลาดเคลื่อนเป็น 3 ค่าตายตัว, การสลับค่าขึ้นกับเวลา |
| [02_overclock_16cm](notebooks/02_overclock_16cm.ipynb) | ดันถึงขีดสุด: 142.9 Hz ที่ 7 ms, เวลาภายในของโมดูล, ความละเอียด 3.3 mm, ทดสอบว่าการกระโดดของค่าขึ้นกับเวลา |

เปิด notebook ด้วย `uv run jupyter lab`
