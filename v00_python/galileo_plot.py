# -*- coding: utf-8 -*-
"""
Created on Fri Oct 11 12:33:46 2024

@author: Franco FERRUCCI, franco.ferrucci@upf.pf
"""

#%% User parameters:
    
# File name:
file_name = 'galileo_2024-10-10_14-43-24.csv'

# Choose to trim or not to the first zero-crossing:
trim_to_first_zero_crossing = True

#%% DO NOT MODIFY ANYTHING BELOW THIS POINT!



#%% Imports
import galileo_to_arduino as galileo

#%% Full file path
base_directory = './csv_data/'

# Combine base directory and file name
filename = base_directory + file_name

#%% Test, plot, simple:
galileo.plot_angle_vs_time(filename, trim_to_first_zero_crossing)