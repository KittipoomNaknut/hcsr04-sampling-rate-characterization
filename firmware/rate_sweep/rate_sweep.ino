// Stage 3: รับคำสั่งจาก Python แล้ววัดระยะด้วยช่วงห่างที่กำหนด
// คำสั่ง:  RUN <interval_us> <n>\n
// ตอบกลับ: ENV,<temp_c>,<rh>   แล้วตามด้วย S,<i>,<t_us>,<echo_us> จำนวน n บรรทัด แล้วปิดด้วย DONE
#include <DHT.h>

#define TRIG_PIN 5
#define ECHO_PIN 18
#define DHT_PIN 4
#define ECHO_TIMEOUT_US 30000  // ~5 m ไปกลับ เกินนี้ถือว่าไม่ได้ค่า (echo_us = 0)
#define BAUD 921600            // บรรทัดละ ~0.3 ms ไม่ไปรบกวนช่วงห่าง 5 ms

DHT dht(DHT_PIN, DHT22);

unsigned long pingUs() {
  digitalWrite(TRIG_PIN, LOW);
  delayMicroseconds(2);
  digitalWrite(TRIG_PIN, HIGH);
  delayMicroseconds(10);
  digitalWrite(TRIG_PIN, LOW);
  return pulseIn(ECHO_PIN, HIGH, ECHO_TIMEOUT_US);
}

void runSweep(unsigned long intervalUs, int n) {
  Serial.printf("ENV,%.2f,%.2f\n", dht.readTemperature(), dht.readHumidity());

  unsigned long next = micros();
  for (int i = 0; i < n; i++) {
    while ((long)(micros() - next) < 0) {}
    unsigned long t0 = micros();
    next = t0 + intervalUs;  // ถ้า ping ใช้เวลานานกว่าช่วงห่าง รอบถัดไปจะเริ่มทันที อัตราจริงดูจาก t_us
    unsigned long echo = pingUs();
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
  unsigned long intervalUs;
  int n;
  if (sscanf(cmd.c_str(), "RUN %lu %d", &intervalUs, &n) == 2 && intervalUs > 0 && n > 0) {
    runSweep(intervalUs, n);
  } else {
    Serial.println("ERR");
  }
}
