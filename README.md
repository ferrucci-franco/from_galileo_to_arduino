# From Galileo Galilei to Arduino
This page presents a low-budget (under USD 100) didactic tool for a simple pendulum with angle measurement and real-time plotting. 

The project involves measuring the angle of a pendulum and plotting the data in real-time using a incremental encoder, an Arduino UNO R3 board (an Arduino Mega 2560 works too: same pins, same code) and a computer running the web application [Pendulum Analyser](https://ferrucci-lab.com/pendulum/). The first version of the computer software, written in Python, is kept in [`v00_python/`](v00_python/).

This tool, designed by [Franco FERRUCCI](mailto:franco.ferrucci@upf.pf) is part of the 'Introduction to Practical Work' sessions in the first year of the 'Engineering Science' bachelor's program at the University of French Polynesia.

You will find here all the necessary information to replicate this piece of equipment, such as the bill of material, the 3D models (for 3D printing), the code running in the Arduino board and the programs that run on the computer.


<p align="center">
  <img src="media/ver00/photos/IMG_0462.JPEG" alt="Intoductory photo" width="500">
</p>

### How does it work?
The Arduino board reads signals from the incremental encoder, computes the pendulum angle, and displays it on a physical display. Simultaneously, it sends the data via a serial interface to a computer. A tool on the computer plots the pendulum angle in real time and allows the user to save the data to disk as a CSV file. Since 2025 this tool is the web application [Pendulum Analyser](https://ferrucci-lab.com/pendulum/); before, it was the Python GUI in [`v00_python/`](v00_python/).

### Web application: Pendulum Analyser
**[https://ferrucci-lab.com/pendulum/](https://ferrucci-lab.com/pendulum/)**

The web application is used during the lab sessions. It runs in the browser, without installation, and is available in English, French and Spanish. Its tabs are:
- **Introduction**: historical context (Galileo, Huygens, Newton, Foucault) and description of the bench.
- **Acquisition & Simulation**: real-time acquisition from the Arduino over the serial port (Web Serial API, Chrome or Edge), or simulation of the pendulum with an animation.
- **Post-processing**: analysis of the recorded CSV files (period, damping, phase plot, system identification).
- **Lab guides**: the lab-session handouts.

An offline version (.zip) can be downloaded from the application footer.

The lab session follows the guide *Lab guides → TP Découverte* of the application, together with the handout [`doc/TP_GALILEE_v02.pdf`](doc/TP_GALILEE_v02.pdf) (in French), which also covers the oscilloscope measurements (encoder signals and serial transmission).

<p align="center">
<img src="media/web_app/pendulum_web_app.png" alt="Pendulum Analyser web application: simulated angle and pendulum animation" width="800">
</p>

### IMU extension: encoder + AltIMU-10 v6
An AltIMU-10 v6 (Pololu: LSM6DSO gyroscope and accelerometer, LIS3MDL magnetometer, LPS22DF barometer) can be fixed on the pendulum arm. The encoder then serves as the reference to calibrate the IMU and to compare angle estimators (gyroscope integration, accelerometer tilt, complementary and Kalman filters), and the gyroscope gives a much less noisy angular velocity than the derivative of the encoder.

- **Firmware v2** [`Arduino/galileo_to_arduino_imu`](Arduino/galileo_to_arduino_imu/): after each reset it behaves exactly as firmware v1 (TP mode, ASCII at 50 Hz), so the lab session and the app Pendulum Analyser are unchanged. The command `#IMU` switches it to binary frames at 50/100/200 Hz with the raw encoder count and the raw IMU data; ranges and rate are set with `#CFG` commands. Protocol: [`doc/serial_protocol.md`](doc/serial_protocol.md).
- **Web app [Pendulum IMU](https://ferrucci-lab.com/pendulum-imu/)** (Chrome or Edge): connection, commands, live plots, live estimators, CSV recording; it also has a simulation mode that works without the bench. Source: [`pendulum-imu/`](https://github.com/ferrucci-franco/electronics/tree/main/pendulum-imu) in the repository `ferrucci-franco/electronics`.
- **Python tools** [`python/`](python/): acquisition, calibration of the IMU against the encoder, comparison of the estimators, simulator of the bench (tests without hardware).
- Wiring: [`doc/wiring/wiring_diagram_uno_altimu.svg`](doc/wiring/wiring_diagram_uno_altimu.svg) (UNO R3) or [`doc/wiring/wiring_diagram_mega_altimu.svg`](doc/wiring/wiring_diagram_mega_altimu.svg) (Mega 2560).

<p align="center">
<img src="media/web_app/pendulum_imu_app.png" alt="Pendulum IMU web application: encoder angle and IMU estimates, angular velocity, accelerometer" width="800">
</p>

## Table of Contents
- [Web application: Pendulum Analyser](#web-application-pendulum-analyser)
- [IMU extension: encoder + AltIMU-10 v6](#imu-extension-encoder--altimu-10-v6)
- [Repository recap](#repository-recap)
- [Wiring (Arduino UNO R3 or Mega 2560)](#wiring-arduino-uno-r3-or-mega-2560)
- [Videos](#videos)
- [Photos & Screenshots](#photos--screenshots)
  - [Photos](#photos)
  - [Real-Time Plot](#real-time-plot)
  - [Exported CSV file visualisation](#exported-csv-file-visualisation)
  - [Curve fitting](#curve-fitting)
- [Python tools (v00)](#python-tools-v00)
- [Contribution](#contribution)
- [Contact](#contact)

## Repository recap
In this repository you will find the following elements:
- [`Arduino/`](Arduino/): Arduino code (Arduino UNO R3; also runs unchanged on a Mega 2560). [`galileo_to_arduino`](Arduino/galileo_to_arduino/): firmware v1, used with the web application and with the Python tools. [`galileo_to_arduino_imu`](Arduino/galileo_to_arduino_imu/): firmware v2, same behaviour by default plus the IMU mode (see above). The encoder resolution is set by `encoder_CPR` (1000 by default; a commented line gives 1024).
- [`python/`](python/): Python tools of the IMU extension (acquisition, calibration with or without the encoder, estimators, simulator).
- [`data/`](data/): bench recordings with the IMU (raw CSV from the web application) and their processed data (all estimates and their errors against the encoder).
- [`v00_python/`](v00_python/): first version of the computer software (Python), replaced by the web application:
  - The real-time graphical user interface (GUI)
  - An off-line data visualization tool of CSV measured data (using Plotly library).
  - A script with a curve-fitting tool for a sinusoidal curve with exponential decay.
  - A script with the numerical integration of the equations of motion of a physical pendulum and comparison with measurement (with an example!).
  - Measured data (`csv_data/`).
- [`CAD/`](CAD/): CAD files and 3D printer files (I used Creality K1 printer), in two versions: `ver_00` and `ver_01`. The `.gcode` files are ready to print on a Creality K1 (0.4 mm nozzle, PLA); the settings of each file are summarised in [`CAD/README.md`](CAD/README.md). In a future commit I will upload the Fusion360 files.
- [`BOM/`](BOM/): weight of the components.
- [`doc/`](doc/): serial protocol of firmware v2 ([`serial_protocol.md`](doc/serial_protocol.md)), wiring diagrams ([`wiring/`](doc/wiring/)), current lab-session handout [`TP_GALILEE_v02`](doc/TP_GALILEE_v02.pdf) (French, PDF and DOCX), encoder slides, encoder drawing and QR code. The handouts of the Python version (2024, FR/EN) are in [`doc/v00/`](doc/v00/).
- [`media/`](media/): pictures and screenshots.
- Bill of material (comming soon).
- Electrical diagram: see [Wiring](#wiring-arduino-uno-r3-or-mega-2560).

## Wiring (Arduino UNO R3 or Mega 2560)
<p align="center">
<img src="doc/wiring/wiring_diagram_uno.svg" alt="Wiring diagram: Arduino UNO R3, incremental encoder, MAX7219 display, front panel and PC" width="900">

The bench is designed for an Arduino UNO R3. Some benches were built with an Arduino Mega 2560 instead: the pins and the firmware are the same, see [`doc/wiring/wiring_diagram_mega.svg`](doc/wiring/wiring_diagram_mega.svg).
</p>

The diagrams are generated by [`doc/wiring/make_wiring_diagram.py`](doc/wiring/make_wiring_diagram.py) (`python3 make_wiring_diagram.py --all`: SVG, and a PNG copy in the same folder). [`doc/wiring/app/`](doc/wiring/app/) holds the simplified UNO R3 version shown in the web application, in English, French and Spanish.

With the IMU extension: the AltIMU-10 v6 on the pendulum arm, connected to the I²C pins SDA/SCL next to AREF (D20/D21 on the Mega, A4/A5 on an UNO), 5V and GND (VDD and SA0 not connected): see [`doc/wiring/wiring_diagram_uno_altimu.svg`](doc/wiring/wiring_diagram_uno_altimu.svg) (UNO R3) or [`doc/wiring/wiring_diagram_mega_altimu.svg`](doc/wiring/wiring_diagram_mega_altimu.svg) (Mega 2560). Use thin, flexible wires fixed along the arm near the pivot: the cable adds friction to the pendulum.

| Arduino pin | Connected to |
|---|---|
| D2, D3 | Encoder channels A and B (external interrupts) |
| D4 | Push button (reset of the angle to zero) |
| D5, D6 | Copy of encoder channels A and B, to green banana sockets (oscilloscope) |
| D1 (TX) | Red banana socket, to observe the transmitted serial frame on an oscilloscope |
| D10, D11, D12 | MAX7219 7-segment display: CLK, CS, DIN |
| 5V, GND | Encoder and display supply |

## Videos
For an overview and demonstration of the project, you can watch the following videos:
- [Video 1 (YouTube)](https://youtu.be/FJ6ZPmrugeg?si=X3V44YTVULSpro3k)
- [Video 2 (YouTube)](https://youtube.com/shorts/YBjDby0IXsI?si=bWYj2W4k94o8iF31)
## Photos & Screenshots
Here are some photos and screenshots of the project in action:

### Photos
<p align="center">
<img src="media/ver00/photos/IMG_0450.JPEG" alt="Photo 1" width="600">
</p>
<p align="center">
<img src="media/ver00/photos/IMG_0419.JPEG" alt="Photo 2" width="600">
</p>
<p align="center">
<img src="media/ver00/photos/IMG_0443.JPEG" alt="Photo 2" width="600">
</p>

The three screenshots below come from the Python tools (v00).

### Real-Time Plot
<p align="center">
<img src="media/ver00/screenshots/screenshot_02.png" alt="Real-Time Plot" width="600">
</p>

### Exported CSV file visualisation
<p align="center">
<img src="media/ver00/screenshots/screenshot_03.png" alt="Data Acquisition" width="600">
</p>

### Curve fitting
<p align="center">
<img src="media/ver00/screenshots/screenshot_05.png" alt="Example Data Plot" width="600">
</p>

## Python tools (v00)
The requirements and installation instructions of the Python tools are in [`v00_python/README.md`](v00_python/README.md).

## Contribution
Feel free to contribute to this project by providing feedback, bug reports, or enhancements. You can also fork the repository and submit a pull request.
## Contact
For any questions or further information, please contact [Franco FERRUCCI](mailto:franco.ferrucci@upf.pf).
