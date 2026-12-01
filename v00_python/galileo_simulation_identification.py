# -*- coding: utf-8 -*-
"""
Created on Fri Oct 11 12:33:46 2024

@author: Franco FERRUCCI, franco.ferrucci@upf.pf
"""

#%% User parameters:
    
# File name:
file_name = 'galileo_2024-10-10_14-43-24.csv'

# Simulation start time (seconds):
T_start=3

# Simulation span (seconds):
T_span=40

#%% DO NOT MODIFY ANYTHING BELOW THIS POINT!



#%% Imports
import galileo_simulation as galileo_sim

#%% Full file path
base_directory = './csv_data/'

# Combine base directory and file name
filename = base_directory + file_name

#%% Simulation & optimization based on a measurement:
galileo_sim.optimize_parameters(filename,T_start=T_start, T_span=T_span)