// Stage 3: รับคำสั่งจาก Python แล้ววัดระยะตามโหมดที่กำหนด
//
// คำสั่ง:
//   RUN <interval_us> <n> [timeout_us]   โหมด fixed: เริ่ม ping ทุก interval_us นับจากต้น ping ก่อนหน้า
//   GAP <gap_us> <n> [timeout_us]        โหมด gap:   เริ่ม ping ใหม่หลัง ping ก่อนหน้าจบไปแล้ว gap_us
//                                        (ping จบเมื่อ Echo ลงหรือครบ timeout) ใช้หาเวลาพักขั้นต่ำของโมดูล
//   timeout_us ไม่ใส่ = 30000
//
// ตอบกลับ: ENV,<temp_c>,<rh>   แล้วตามด้วย S,<i>,<t_us>,<echo_us> จำนวน n บรรทัด แล้วปิดด้วย DONE
#include <DHT.h>

#define TRIG_PIN 5
#define ECHO_PIN 18
#define DHT_PIN 4
#define DEFAULT_TIMEOUT_US 30000  // ~5 m ไปกลับ
#define BAUD 921600               // บรรทัดละ ~0.3 ms ไม่ไปรบกวนช่วงห่างสั้น ๆ

DHT dht(DHT_PIN, DHT22);

unsigned long pingUs(unsigned long timeoutUs) {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  return pulseIn(ECHO_PIN, HIGH, timeoutUs);
}

void runSweep(bool gapMode, unsigned long paramUs, int n, unsigned long timeoutUs) {
  Serial.printf("ENV,%.2f,%.2f\n", dht.readTemperature(), dht.readHumidity());

  unsigned long next = micros();
  for (int i = 0; i < n; i++) {
    while ((long)(micros() - next) < 0) {}
    unsigned long t0 = micros();
    unsigned long echo = pingUs(timeoutUs);
    // fixed: นับจากต้น ping (ถ้า ping นานกว่าช่วงห่าง รอบถัดไปเริ่มทันที)
    // gap:   นับจากตอนที่ ping นี้จบ
    next = gapMode ? micros() + paramUs : t0 + paramUs;
    Serial.printf("S,%d,%lu,%lu\n", i, t0, echo);
  }
  Serial.println("DONE");
}

void setup() {
  Serial.begin(BAUD);
  pinMode(TRIG_PIN, OUTPUT);
  pinMode(ECHO_PIN, INPUT);
  dht.begin();
  delay(2000);  // DHT22 ต้องการเวลาหลังจ่ายไฟก่อนอ่านค่าแรก
  Serial.println("READY");
}

void loop() {
  if (!Serial.available()) return;

  String cmd = Serial.readStringUntil('\n');
  char mode[4] = "";
  unsigned long paramUs, timeoutUs = DEFAULT_TIMEOUT_US;
  int n;
  int got = sscanf(cmd.c_str(), "%3s %lu %d %lu", mode, &paramUs, &n, &timeoutUs);
  bool fixed = strcmp(mode, "RUN") == 0, gap = strcmp(mode, "GAP") == 0;

  if (got >= 3 && (fixed || gap) && n > 0 && timeoutUs > 0 && (gap || paramUs > 0)) {
    runSweep(gap, paramUs, n, timeoutUs);
  } else {
    Serial.println("ERR");
  }
}
