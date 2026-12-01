# v00 — Python tools (legacy)

This folder contains the first version of the software used during the lab sessions, before it was replaced by the web application [Pendulum Analyser](https://ferrucci-lab.com/pendulum/). It is kept for reference and still works with the same Arduino firmware (`../Arduino/galileo_to_arduino`).

## Content
- `galileo_gui.py`: real-time graphical user interface (PyQt5 + pyqtgraph). Reads the serial port, plots the angle and saves the data to `csv_data/` (CSV, optionally MAT). A Windows executable of v1.1.0 was built with PyInstaller (not versioned, ~300 MB).
- `galileo_to_arduino.py`: library of off-line analysis functions (CSV loading, trimming, angle and phase plots, animated phase plot, sinusoidal fit with exponential decay, period via FFT and zero crossings). Plots use Plotly.
- `galileo_simulation.py`: physical-pendulum model (moments of inertia, equations of motion, simulation, comparison with measurement and parameter identification).
- Example scripts that use the two modules above: `galileo_plot.py`, `galileo_period.py`, `galileo_phase_plot.py`, `galileo_phase_plot_animated.py`, `galileo_fit_sinusoidal.py`, `galileo_simulation_only.py`, `galileo_simulation_vs_measurement.py`, `galileo_simulation_identification.py`.
- `csv_data/`: measurements recorded with the bench (July 2024 – July 2025). They can also be loaded in the Post-processing tab of the web application.

Scripts use relative paths (`./csv_data/`), so run them from this folder.

Earlier scripts (`galileo_plot_csv_file.py`, `galileo_fit_with_fft_&_simple_decay.py`, `galileo_fit_with_fft_&_double_decay.py`, `galileo_diff_equations_vs_measurement.py`) are no longer part of this folder; they remain available in the git history (tag `v1.1.0`).

## Requirements
- Arduino or compatible microcontroller
- Python 3.x
- Required Python libraries: `PyQt5`, `pyqtgraph`, `serial`, `pandas`, `plotly`

## Python Code Installation
To set up the necessary environment for running the provided Python code, follow the instructions below. This guide will walk you through creating an Anaconda environment called `galileo_to_arduino` and installing all the required libraries.
### Step 1: Install Anaconda
If you do not have Anaconda installed, you can download and install it from [the official Anaconda website](https://www.anaconda.com/products/distribution). If you don't have that much room in you hard drive, try Miniconda instead [(see link here)](https://docs.anaconda.com/miniconda/)
### Step 2: Create a New Environment
Open the Anaconda prompt and execute the following commands to create a new environment called `galileo_to_arduino`:
```
conda create --name galileo_to_arduino
```
### Step 3: Activate the Environment
Activate the newly created environment with the following command:
```
conda activate galileo_to_arduino
```
### Step 4: Install Required Libraries
Install the necessary libraries using the following commands:
```
conda install pyqt
conda install -c conda-forge pyqtgraph
conda install -c conda-forge pyserial
conda install pandas
conda install numpy
conda install scipy
conda install -c plotly plotly
```
### Step 5: Verify the Installation
To ensure all the libraries are installed correctly, you can run the following Python code:
```
import sys
import re
import os
from PyQt5.QtWidgets import QApplication, QMainWindow, QVBoxLayout, QHBoxLayout, QWidget, QPushButton, QComboBox, QCheckBox, QLabel
from PyQt5.QtCore import QTimer, QThread, pyqtSignal
import pyqtgraph as pg
import serial
import serial.tools.list_ports
import datetime
import pandas as pd
import numpy as np
from scipy.integrate import solve_ivp
import plotly.graph_objs as go
import plotly.io as pio
from scipy.optimize import curve_fit
import scipy.fftpack
from plotly.subplots import make_subplots
```
If no errors occur, the environment is set up correctly.
