# -*- coding: utf-8 -*-
"""
Created on Fri Oct 11 12:33:46 2024

@author: Franco FERRUCCI, franco.ferrucci@upf.pf
"""

#%% User parameters:
    
# File name:
file_name = 'galileo_2024-10-10_14-43-24.csv'

# Initial angle in degrees:
theta_0 = 179  

# Initial angular velocity (deg/sec):
omega_0 = 0.0  

# Friction coefficient:
b = 0.00125          

# Initial distance of the weight:
weight_dist = 0.45  

# Mass of the axis 
axis_M = 0.06054

# Simulation start time (seconds):
T_start=3

# Simulation span (seconds):
T_span=10

#%% DO NOT MODIFY ANYTHING BELOW THIS POINT!



#%% Imports
import galileo_simulation as galileo_sim
import numpy as np

#%% Full file path
base_directory = './csv_data/'

# Combine base directory and file name
filename = base_directory + file_name

#%% Simulation vs. measurement:

# Run simulation:
galileo_sim.simulate_pendulum(T_span=T_span, 
                              theta_0=np.deg2rad(theta_0), 
                              omega_0=np.deg2rad(omega_0),
                              b=b, weight_dist=weight_dist, axis_M=axis_M,
                              num_points=50e3)
