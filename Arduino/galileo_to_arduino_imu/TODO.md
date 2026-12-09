# TODO — firmware `galileo_to_arduino_imu`

Neither item is urgent: the decoding is correct (all 8 valid transitions checked), and a 397 s recording
(8 Dec 2026) shows no lost count (encoder and accelerometer agree within 0.004° at the rest before and after
6.5 min of motion; one count is 0.09°). Both changes need the board to be reflashed.

## 1. Atomic reset of the encoder count (minor bug)

`encoderPosition` is a `volatile long` (4 bytes) changed by the encoder interrupts. Two places in `loop()` set
it to zero with interrupts enabled:

- the push button: `if (buttonState == LOW) { encoderPosition = 0; }`
- the command `#ZERO` in `handleCommand()`.

On an 8-bit AVR the 4 bytes are written one at a time; an encoder edge between two of these writes can leave a
wrong count. It only happens when zeroing while the pendulum moves. Fix:

```cpp
noInterrupts();
encoderPosition = 0;
interrupts();
```

The same line exists in firmware v1 (`Arduino/galileo_to_arduino/galileo_to_arduino.ino`, push button).

## 2. Optional: state-table decoding with an error counter (for teaching)

`updateEncoder()` counts +1 if `newA == lastB`, −1 if `newB == lastA`, and nothing when both channels changed
at once (a missed edge: the direction is unknown). Possible change:

- decode with the classic 16-entry table indexed by `(lastA, lastB, newA, newB)`: +1, −1, 0 (no change) or
  "invalid" (both channels changed);
- count the invalid transitions in a `volatile uint16_t`, latched with the count in the Timer1 interrupt;
- send that counter in the fast frame of mode 1 (new field: update `doc/serial_protocol.md`, the decoder in
  `python/galileo_imu/protocol.py`, the web app `pendulum-imu/bench.html` and the simulators), and show it in
  the app next to "Lost" and "CRC errors".

Then every recording proves by itself that no count was lost.
