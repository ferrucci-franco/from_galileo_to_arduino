# -*- coding: utf-8 -*-
"""
Created on Fri Oct 11 12:33:46 2024

@author: Franco FERRUCCI, franco.ferrucci@upf.pf
"""

#%% User parameters:
    
# File name:
file_name = 'galileo_2024-10-10_14-43-24.csv'

# Start time (seconds):
T_start = 100

# Number of periods to fit:
N_periods = 5

#%% DO NOT MODIFY ANYTHING BELOW THIS POINT!



#%% Imports
import galileo_to_arduino as galileo

#%% Full file path
base_directory = './csv_data/'

# Combine base directory and file name
filename = base_directory + file_name

#%% Fit measurement with sinusoidal with exponential decay:
galileo.fit_sinusoidal_and_plot(filename, N_periods=N_periods, T_start=T_start)    
