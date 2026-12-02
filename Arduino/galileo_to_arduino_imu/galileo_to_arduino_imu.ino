/*
  From Galileo Galilei to Arduino — firmware v2 (encoder + AltIMU-10 v6).
  https://github.com/ferrucci-franco/from_galileo_to_arduino
  Author: Franco FERRUCCI

  Two modes, selected from the PC over the serial port (protocol: doc/serial_protocol.md):

  - Mode 0 (default after every reset, "TP" mode): identical to firmware v1 (Arduino/galileo_to_arduino):
    every 20 ms the line "Time: <ms> ms, Angle: <deg>" at 115200 baud; MAX7219 display, push button
    (angle = 0), copies of the encoder channels A and B on D5/D6. A program that only reads the port
    (the lab-session app) sees exactly the v1 output.

  - Mode 1 ("IMU" mode), entered with the command "#IMU": binary frames at 50, 100 or 200 Hz with the raw
    encoder count, the time in microseconds and the raw data of the Pololu AltIMU-10 v6 (LSM6DSO gyroscope
    and accelerometer, LIS3MDL magnetometer, LPS22DF barometer) on I2C. "#STOP" goes back to mode 0.
    Ranges and rate are set with "#CFG ..." commands.

  Wiring (Arduino Mega 2560; same pins on an UNO R3):
  - Encoder A, B: D2, D3 (external interrupts). Push button: D4 to GND. Copies of A, B: D5, D6.
  - MAX7219 display: CLK D10, CS D11, DIN D12. Serial TX also on D1 (red banana socket).
  - AltIMU-10 v6: VIN 5V, GND, SDA and SCL on the SDA/SCL pins next to AREF (= D20/D21 on the Mega,
    A4/A5 on the UNO). VDD and SA0 not connected.

  Libraries: TimerOne, digitalWriteFast, max7219 (JemRF), Wire. No IMU library: the three sensors are
  configured with a few register writes (registers checked against the Pololu LSM6, LIS3MDL and LPS libraries).
*/

#include <TimerOne.h>           // Timer1 library (interrupt service routine).
#include <digitalWriteFast.h>   // Library that reads and write pins faster.
#include <max7219.h>            // Library to control MAX7219 display.
#include <Wire.h>               // I2C, for the AltIMU-10 v6 (mode 1 only).
#include <string.h>
#include <stdlib.h>
#include <stdio.h>

#define _LOG_LEVEL_ 0 // 0: No debug.
                      // 1: Send raw 'encoderPosition' via serial port.
                      // 2: Toggle debug pin 1 when timer enter ISR.

// Serial transmission baud rate:
#define BAUD_RATE (115200)

// Timer 1 defines (mode 0):
#define TIMER1_MICROSECONDS (20000)
#define TIMER1_MILLISECONDS (TIMER1_MICROSECONDS/1000)

// MAX7219 display defines:
#define LEFT  0
#define RIGHT 1
#define MAX7219_NUMBER_OF_DECIMALS 0

// MAX7219 library, redefine REG_INTENSITY. Note: 0x01 = low intensity, 0x0A = high intensity:
#ifdef REG_INTENSITY
#undef REG_INTENSITY
#define REG_INTENSITY     0x08
#endif

// MAX7219 library, redefine MAX_CLK pin (in case we want to change pin number):
#ifdef MAX_CLK
#undef MAX_CLK
#define MAX_CLK 10
#endif

// MAX7219 library, redefine MAX_CS pin (in case we want to change pin number):
#ifdef MAX_CS
#undef MAX_CS
#define MAX_CS 11
#endif

// MAX7219 library, redefine MAX_DIN pin (in case we want to change pin number):
#ifdef MAX_DIN
#undef MAX_DIN
#define MAX_DIN 12
#endif

// Firmware identification:
#define FW_NAME  "galileo_to_arduino_imu"
#define FW_MAJOR 2
#define FW_MINOR 0
#if defined(ARDUINO_AVR_MEGA2560)
#define BOARD_NAME "MEGA2560"
#elif defined(ARDUINO_AVR_UNO)
#define BOARD_NAME "UNO"
#else
#define BOARD_NAME "OTHER"
#endif

// Define the pins for the encoder and the button:
const int encoderPinA = 2; // Interrupt pin 0
const int encoderPinB = 3; // Interrupt pin 1
const int buttonPin = 4;   // Button pin
const int encoderPinA_out = 5; // pin to duplicate 'encoderPinA' input
const int encoderPinB_out = 6; // pin to duplicate 'encoderPinB' input

// Encoder variables:
volatile long encoderPosition = 0;
volatile double angle = 0;
volatile bool lastA = LOW;
volatile bool lastB = LOW;
volatile bool there_is_something_to_send = LOW;

// Encoder constants:
const double encoder_CPR = 1000.0; // CPR: counts per revolution
// const double encoder_CPR = 1024.0; // Use this line instead for a 1024-CPR encoder (same wiring).
const double encoder_divisor = encoder_CPR * 4.0 / 360.0; // 4 pulses per count, as in any incremental encoder

// Timer counter:
volatile unsigned long timeCounter = 0;

// Debug pin:
#if (_LOG_LEVEL_ == 2)
const int debugPin1 = 7;
#endif

// Declares display struct:
MAX7219 max7219;

// ---------------------------------------------------------------------------------------------------------
// Mode 1 (IMU) state
// ---------------------------------------------------------------------------------------------------------
volatile uint8_t mode = 0;               // 0: ASCII (v1), 1: binary IMU frames
volatile uint8_t tickSeq = 0;            // +1 at every Timer1 tick in mode 1
volatile uint32_t latchedMicros = 0;     // micros() latched in the ISR
volatile long latchedCount = 0;          // encoder count latched in the ISR
volatile bool sampleReady = false;       // set by the ISR in mode 1
volatile uint16_t overruns = 0;          // ticks lost because the loop was late
uint16_t sentCount = 0;                  // fast frames sent since #IMU (paces slow frames and display)

// Configuration (defaults after every reset):
uint16_t cfgRate = 200;                  // Hz: 50, 100, 200
uint16_t cfgGyro = 1000;                 // dps: 125, 250, 500, 1000, 2000
uint8_t cfgAcc = 8;                      // g: 2, 4, 8, 16
uint8_t cfgMag = 4;                      // gauss: 4, 8, 12, 16
uint8_t cfgId = 0;                       // 0..15, +1 at every change
const uint8_t SLOW_DIV = 10;             // one slow frame every SLOW_DIV fast frames
uint8_t imuMask = 0;                     // bit 0 LSM6DSO, bit 1 LIS3MDL, bit 2 LPS22DF
bool wireStarted = false;

// AltIMU-10 v6 (Pololu #2863): I2C addresses (SA0 high) and registers
const uint8_t LSM6_ADDR = 0x6B, LSM6_WHO = 0x6C;
const uint8_t LSM6_WHO_AM_I = 0x0F, LSM6_CTRL1_XL = 0x10, LSM6_CTRL2_G = 0x11, LSM6_CTRL3_C = 0x12,
              LSM6_OUTX_L_G = 0x22;
const uint8_t LIS3_ADDR = 0x1E, LIS3_WHO = 0x3D;
const uint8_t LIS3_WHO_AM_I = 0x0F, LIS3_CTRL_REG1 = 0x20, LIS3_CTRL_REG2 = 0x21, LIS3_CTRL_REG3 = 0x22,
              LIS3_CTRL_REG4 = 0x23, LIS3_CTRL_REG5 = 0x24, LIS3_OUT_X_L = 0x28;
const uint8_t LPS_ADDR = 0x5D, LPS_WHO = 0xB4;
const uint8_t LPS_WHO_AM_I = 0x0F, LPS_CTRL_REG1 = 0x10, LPS_CTRL_REG3 = 0x12, LPS_PRESS_OUT_XL = 0x28;

// Last good IMU values (repeated with the error flag if a read fails):
int16_t imuFast[6] = {0, 0, 0, 0, 0, 0};          // gx gy gz ax ay az
int16_t imuMag[3] = {0, 0, 0};
int32_t imuPress = 0;
int16_t imuTemp = 0;

// Serial command line
char cmdBuf[48];
uint8_t cmdLen = 0;
bool cmdOverflow = false;

// ---------------------------------------------------------------------------------------------------------
void setup() {
  Serial.begin(BAUD_RATE);

  // Set the encoder pins as inputs
  pinModeFast(encoderPinA, INPUT);
  pinModeFast(encoderPinB, INPUT);

  // Set encoder output pins (equal to input pins)
  pinModeFast(encoderPinA_out, OUTPUT);
  pinModeFast(encoderPinB_out, OUTPUT);

  // Enable pull-up resistors for encoder
  digitalWriteFast(encoderPinA, HIGH);
  digitalWriteFast(encoderPinB, HIGH);

  // Set the button pin as input with pull-up resistor
  pinModeFast(buttonPin, INPUT_PULLUP);

  // Debug pin
  #if (_LOG_LEVEL_ == 2)
  pinModeFast(debugPin1, OUTPUT);
  digitalWriteFast(debugPin1, LOW);
  #endif

  // Attach interrupts to the encoder pins
  attachInterrupt(digitalPinToInterrupt(encoderPinA), updateEncoder, CHANGE);
  attachInterrupt(digitalPinToInterrupt(encoderPinB), updateEncoder, CHANGE);

  // Initialize Timer1 for periodic interrupt
  Timer1.initialize(TIMER1_MICROSECONDS);   // Set timer to TIMER1_MICROSECONDS micro-seconds
  Timer1.attachInterrupt(sendData);         // Attach the function to the timer interrupt

  // Initialize display
  max7219.Begin();
  max7219.MAX7219_SetBrightness(REG_INTENSITY);

  // The I2C bus is started only when the PC asks for the IMU (#GET, #IMU): mode 0 does not touch it.
}

void loop() {
  // Read the button state
  bool buttonState = digitalReadFast(buttonPin);

  if (buttonState == LOW) {
    encoderPosition = 0;
  }

  if (mode == 0) {
    if (there_is_something_to_send == HIGH) {
      // Print the time mark and angle to the serial port:
      Serial.print("Time: ");
      Serial.print(timeCounter * TIMER1_MILLISECONDS); // Time in milliseconds
      Serial.print(" ms, Angle: ");
      Serial.println(angle, 1); // Angle with one decimal point

      // Display the angle on the MAX7219:
      displayAngle(angle);

      // Turn off flag:
      there_is_something_to_send = LOW;
    }
  } else {
    if (sampleReady) {
      sendImuSample(buttonState == LOW);
    }
  }

  readCommands();
}

void updateEncoder() {
  // Read the encoder pins:
  bool newA = digitalReadFast(encoderPinA);
  bool newB = digitalReadFast(encoderPinB);

  // Compute encoder direction and add or substract accondingly:
  if (newA != lastA || newB != lastB) {
    if (newA == lastB) {
      encoderPosition++;
    } else if (newB == lastA) {
      encoderPosition--;
    }
  }
  // Store these values for next time:
  lastA = newA;
  lastB = newB;

  // Replicate pins to output:
  digitalWriteFast(encoderPinA_out, newA);
  digitalWriteFast(encoderPinB_out, newB);
}

void sendData() {
  if (mode == 1) {
    // Mode 1: latch the encoder count and the time together; the loop reads the IMU and sends the frame.
    tickSeq++;
    if (sampleReady) {
      overruns++;            // the previous sample was not sent: it is lost (seq shows the gap)
    }
    latchedCount = encoderPosition;
    latchedMicros = micros();
    sampleReady = true;
    return;
  }

  // Increment the time counter:
  timeCounter++;

  // Calculate the angle:
  angle = encoderPosition / encoder_divisor;

  // Update flag to transmit data over serial port:
  there_is_something_to_send = HIGH;

  // Send raw encoder position:
  #if (_LOG_LEVEL_ == 1)
  Serial.println(encoderPosition >> 2);
  #endif

  // Toggle debug pin:
  #if (_LOG_LEVEL_ == 2)
  digitalToggleFast(debugPin1);
  #endif
}

void displayAngle(float angle) {
  // Convert float to string with 'MAX7219_NUMBER_OF_DECIMALS' decimal places:
  char buffer[9];
  dtostrf(angle, 8, MAX7219_NUMBER_OF_DECIMALS, buffer);

  // Write on display:
  max7219.DisplayText(buffer, RIGHT);
}

// ---------------------------------------------------------------------------------------------------------
// Binary frames (mode 1)
// ---------------------------------------------------------------------------------------------------------
uint16_t crc16(const uint8_t *data, uint8_t n) {
  // CRC-16/CCITT-FALSE: polynomial 0x1021, initial value 0xFFFF
  uint16_t crc = 0xFFFF;
  for (uint8_t i = 0; i < n; i++) {
    crc ^= (uint16_t)data[i] << 8;
    for (uint8_t b = 0; b < 8; b++) {
      crc = (crc & 0x8000) ? (uint16_t)((crc << 1) ^ 0x1021) : (uint16_t)(crc << 1);
    }
  }
  return crc;
}

void sendFrame(uint8_t type, const uint8_t *payload, uint8_t len) {
  uint8_t f[70];
  f[0] = 0xA5;
  f[1] = 0x5A;
  f[2] = type;
  f[3] = len;
  memcpy(f + 4, payload, len);
  uint16_t crc = crc16(f + 2, len + 2);
  f[4 + len] = crc & 0xFF;
  f[5 + len] = crc >> 8;
  Serial.write(f, len + 6);
}

void put16(uint8_t *p, int16_t v) { memcpy(p, &v, 2); }   // AVR is little-endian
void put32(uint8_t *p, int32_t v) { memcpy(p, &v, 4); }

void sendConfigFrame() {
  uint8_t p[16];
  p[0] = cfgId;
  p[1] = FW_MAJOR;
  p[2] = FW_MINOR;
  p[3] = imuMask;
  put16(p + 4, (int16_t)cfgRate);
  put16(p + 6, (int16_t)odrHz());
  put16(p + 8, (int16_t)cfgGyro);
  p[10] = cfgAcc;
  p[11] = cfgMag;
  put16(p + 12, (int16_t)encoder_CPR);
  p[14] = SLOW_DIV;
  p[15] = 0;
  sendFrame(0x03, p, 16);
}

void sendImuSample(bool buttonPressed) {
  uint8_t seq;
  uint32_t tus;
  long count;
  noInterrupts();
  seq = tickSeq;
  tus = latchedMicros;
  count = latchedCount;
  sampleReady = false;
  interrupts();

  uint8_t flags = (uint8_t)(cfgId << 4);
  if (buttonPressed) flags |= 0x01;

  uint8_t raw[12];
  if (i2cRead(LSM6_ADDR, LSM6_OUTX_L_G, raw, 12)) {
    memcpy(imuFast, raw, 12);           // gx gy gz ax ay az, little-endian int16
  } else {
    flags |= 0x02;
  }

  uint8_t p[22];
  p[0] = seq;
  p[1] = flags;
  put32(p + 2, (int32_t)tus);
  put32(p + 6, (int32_t)count);
  memcpy(p + 10, imuFast, 12);
  sendFrame(0x01, p, 22);

  sentCount++;
  if (sentCount % SLOW_DIV == 0) {
    sendSlowSample(seq);
  }

  // 7-segment display at 10 Hz
  if (sentCount % (cfgRate / 10) == 0) {
    displayAngle(count / encoder_divisor);
  }
}

void sendSlowSample(uint8_t seq) {
  uint8_t flags = (uint8_t)(cfgId << 4);
  uint8_t raw[6];
  if (imuMask & 0x02) {
    if (i2cRead(LIS3_ADDR, LIS3_OUT_X_L | 0x80, raw, 6)) {   // MSB of the address: auto-increment
      memcpy(imuMag, raw, 6);
    } else {
      flags |= 0x02;
    }
  } else {
    flags |= 0x04;
  }
  if (imuMask & 0x04) {
    uint8_t b[5];
    if (i2cRead(LPS_ADDR, LPS_PRESS_OUT_XL, b, 5)) {
      int32_t pr = (int32_t)b[0] | ((int32_t)b[1] << 8) | ((int32_t)b[2] << 16);
      if (pr & 0x00800000L) pr |= 0xFF000000L;              // sign extension of the 24-bit value
      imuPress = pr;
      imuTemp = (int16_t)((uint16_t)b[3] | ((uint16_t)b[4] << 8));
    } else {
      flags |= 0x02;
    }
  } else {
    flags |= 0x08;
  }
  uint8_t p[18];
  p[0] = seq;
  p[1] = flags;
  put32(p + 2, (int32_t)micros());
  memcpy(p + 6, imuMag, 6);
  put32(p + 12, imuPress);
  put16(p + 16, imuTemp);
  sendFrame(0x02, p, 18);
}

// ---------------------------------------------------------------------------------------------------------
// I2C and sensors
// ---------------------------------------------------------------------------------------------------------
void startWire() {
  if (wireStarted) return;
  Wire.begin();
  Wire.setClock(400000);
  Wire.setWireTimeout(3000, true);   // never hang the loop if the IMU cable is unplugged
  wireStarted = true;
}

bool i2cWrite(uint8_t addr, uint8_t reg, uint8_t value) {
  Wire.beginTransmission(addr);
  Wire.write(reg);
  Wire.write(value);
  return Wire.endTransmission() == 0;
}

bool i2cRead(uint8_t addr, uint8_t reg, uint8_t *buf, uint8_t n) {
  Wire.beginTransmission(addr);
  Wire.write(reg);
  if (Wire.endTransmission(false) != 0) return false;
  if (Wire.requestFrom(addr, n) != n) return false;
  for (uint8_t i = 0; i < n; i++) buf[i] = Wire.read();
  return true;
}

uint8_t whoAmI(uint8_t addr, uint8_t reg) {
  uint8_t v = 0;
  if (!i2cRead(addr, reg, &v, 1)) return 0;
  return v;
}

void probeImu() {
  startWire();
  imuMask = 0;
  if (whoAmI(LSM6_ADDR, LSM6_WHO_AM_I) == LSM6_WHO) imuMask |= 0x01;
  if (whoAmI(LIS3_ADDR, LIS3_WHO_AM_I) == LIS3_WHO) imuMask |= 0x02;
  if (whoAmI(LPS_ADDR, LPS_WHO_AM_I) == LPS_WHO) imuMask |= 0x04;
}

uint16_t odrHz() {
  // LSM6DSO output data rate, about twice the sampling rate
  if (cfgRate <= 50) return 104;
  if (cfgRate <= 100) return 208;
  return 416;
}

uint8_t odrCode() {
  if (cfgRate <= 50) return 0x4;    // 104 Hz
  if (cfgRate <= 100) return 0x5;   // 208 Hz
  return 0x6;                       // 416 Hz
}

uint8_t gyroBits() {
  switch (cfgGyro) {
    case 125:  return 0x02;   // FS_125 = 1
    case 250:  return 0x00;   // FS_G = 00
    case 500:  return 0x04;   // FS_G = 01
    case 1000: return 0x08;   // FS_G = 10
    default:   return 0x0C;   // FS_G = 11 (2000 dps)
  }
}

uint8_t accBits() {
  switch (cfgAcc) {
    case 2:  return 0x00;     // FS_XL = 00
    case 4:  return 0x08;     // FS_XL = 10
    case 16: return 0x04;     // FS_XL = 01
    default: return 0x0C;     // FS_XL = 11 (8 g)
  }
}

uint8_t magBits() {
  switch (cfgMag) {
    case 8:  return 0x20;     // FS = 01
    case 12: return 0x40;     // FS = 10
    case 16: return 0x60;     // FS = 11
    default: return 0x00;     // FS = 00 (4 gauss)
  }
}

bool configureImu() {
  bool ok = true;
  if (imuMask & 0x01) {
    ok &= i2cWrite(LSM6_ADDR, LSM6_CTRL3_C, 0x44);                              // BDU = 1, IF_INC = 1
    ok &= i2cWrite(LSM6_ADDR, LSM6_CTRL1_XL, (uint8_t)((odrCode() << 4) | accBits()));
    ok &= i2cWrite(LSM6_ADDR, LSM6_CTRL2_G, (uint8_t)((odrCode() << 4) | gyroBits()));
  }
  if (imuMask & 0x02) {
    ok &= i2cWrite(LIS3_ADDR, LIS3_CTRL_REG1, 0x7C);   // OM = 11 (ultra-high performance X, Y), DO = 111 (80 Hz)
    ok &= i2cWrite(LIS3_ADDR, LIS3_CTRL_REG2, magBits());
    ok &= i2cWrite(LIS3_ADDR, LIS3_CTRL_REG3, 0x00);   // continuous conversion
    ok &= i2cWrite(LIS3_ADDR, LIS3_CTRL_REG4, 0x0C);   // OMZ = 11 (ultra-high performance Z)
    ok &= i2cWrite(LIS3_ADDR, LIS3_CTRL_REG5, 0x40);   // BDU = 1
  }
  if (imuMask & 0x04) {
    ok &= i2cWrite(LPS_ADDR, LPS_CTRL_REG1, 0x28);     // ODR = 0101 (50 Hz), AVG = 000 (4 averages)
    ok &= i2cWrite(LPS_ADDR, LPS_CTRL_REG3, 0x01);     // IF_ADD_INC = 1
  }
  return ok;
}

// ---------------------------------------------------------------------------------------------------------
// Commands
// ---------------------------------------------------------------------------------------------------------
void reply(const char *text) {
  if (mode == 0) {
    Serial.println(text);
  } else {
    sendFrame(0x10, (const uint8_t *)text, (uint8_t)strlen(text));
  }
}

void replyConfig() {
  char s[90];
  snprintf(s, sizeof(s), "#OK CFG rate=%u gyro=%u acc=%u mag=%u cpr=%u imu=%u mode=%u",
           cfgRate, cfgGyro, cfgAcc, cfgMag, (unsigned)encoder_CPR, imuMask, mode);
  reply(s);
}

void readCommands() {
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\r') continue;
    if (c == '\n') {
      if (!cmdOverflow && cmdLen > 0) {
        cmdBuf[cmdLen] = '\0';
        handleCommand(cmdBuf);
      }
      cmdLen = 0;
      cmdOverflow = false;
    } else if (cmdLen < sizeof(cmdBuf) - 1) {
      cmdBuf[cmdLen++] = c;
    } else {
      cmdOverflow = true;
    }
  }
}

bool inList(long v, const long *list, uint8_t n) {
  for (uint8_t i = 0; i < n; i++) {
    if (list[i] == v) return true;
  }
  return false;
}

void applyConfigChange() {
  cfgId = (cfgId + 1) & 0x0F;
  if (mode == 1) {
    configureImu();
    Timer1.setPeriod(1000000UL / cfgRate);
    replyConfig();
    sendConfigFrame();
  } else {
    replyConfig();
  }
}

void handleCommand(char *line) {
  if (line[0] != '#') return;            // not a command: ignored
  for (char *p = line; *p; p++) {
    if (*p >= 'a' && *p <= 'z') *p -= 32;   // case-insensitive
  }
  char *cmd = strtok(line + 1, " \t");
  char *arg1 = strtok(NULL, " \t");
  char *arg2 = strtok(NULL, " \t");
  if (cmd == NULL) {
    reply("#ERR UNKNOWN");
    return;
  }

  if (strcmp(cmd, "VER") == 0) {
    char s[80];
    snprintf(s, sizeof(s), "#OK VER %s %d.%d board=%s cpr=%u", FW_NAME, FW_MAJOR, FW_MINOR, BOARD_NAME,
             (unsigned)encoder_CPR);
    reply(s);
  } else if (strcmp(cmd, "GET") == 0) {
    if (mode == 0) probeImu();
    replyConfig();
  } else if (strcmp(cmd, "ZERO") == 0) {
    encoderPosition = 0;
    reply("#OK ZERO");
  } else if (strcmp(cmd, "CFG") == 0) {
    if (arg1 == NULL || arg2 == NULL) {
      reply("#ERR VALUE");
      return;
    }
    long v = atol(arg2);
    static const long rates[] = {50, 100, 200};
    static const long gyros[] = {125, 250, 500, 1000, 2000};
    static const long accs[] = {2, 4, 8, 16};
    static const long mags[] = {4, 8, 12, 16};
    if (strcmp(arg1, "RATE") == 0 && inList(v, rates, 3)) {
      cfgRate = (uint16_t)v;
    } else if (strcmp(arg1, "GYRO") == 0 && inList(v, gyros, 5)) {
      cfgGyro = (uint16_t)v;
    } else if (strcmp(arg1, "ACC") == 0 && inList(v, accs, 4)) {
      cfgAcc = (uint8_t)v;
    } else if (strcmp(arg1, "MAG") == 0 && inList(v, mags, 4)) {
      cfgMag = (uint8_t)v;
    } else {
      reply("#ERR VALUE");
      return;
    }
    applyConfigChange();
  } else if (strcmp(cmd, "IMU") == 0) {
    if (mode == 1) {
      reply("#OK IMU");
      return;
    }
    probeImu();
    if (!(imuMask & 0x01) || !configureImu()) {
      reply("#ERR NO_IMU");
      return;
    }
    reply("#OK IMU");
    Serial.flush();
    noInterrupts();
    sampleReady = false;
    overruns = 0;
    tickSeq = 0;
    sentCount = 0;
    mode = 1;
    interrupts();
    Timer1.setPeriod(1000000UL / cfgRate);
    sendConfigFrame();
  } else if (strcmp(cmd, "STOP") == 0) {
    if (mode == 1) {
      reply("#OK STOP");
      Serial.flush();
      noInterrupts();
      mode = 0;
      there_is_something_to_send = LOW;
      interrupts();
      Timer1.setPeriod(TIMER1_MICROSECONDS);
    } else {
      reply("#OK STOP");
    }
  } else {
    reply("#ERR UNKNOWN");
  }
}
