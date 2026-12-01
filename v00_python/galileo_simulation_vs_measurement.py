# -*- coding: utf-8 -*-
"""
Created on Fri Oct 11 12:33:46 2024

@author: Franco FERRUCCI, franco.ferrucci@upf.pf
"""

#%% User parameters:
    
# File name:
file_name = 'galileo_2024-10-10_14-43-24.csv'

# Friction coefficient:
b = 0.00125          

# Initial distance of the weight:
weight_dist = 0.45  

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

#%% Simulation vs. measurement:
# Mass of the axis 
axis_M = 0.06054

# Run simulation:
galileo_sim.simuation_vs_measurement_plot(filename,T_start,T_span,b,weight_dist,axis_M)