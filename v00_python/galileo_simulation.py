# -*- coding: utf-8 -*-
"""
Created on Fri Oct 11 11:13:10 2024

@author: ferrucci
"""

import pandas as pd
import numpy as np
from scipy.integrate import solve_ivp
import plotly.graph_objs as go
from plotly.subplots import make_subplots
import plotly.offline as py
from scipy.optimize import minimize
import galileo_to_arduino as galileo

#%% Moment of inertia of a rod:
def moment_of_inertia_rod(M, L, D):
    """
    Computes the moment of inertia of a rod of mass M, length L
    rotating about an axis perpendicular to its length, at a distance D from one end.
    
    :param M: Mass of the rod (kg)
    :param L: Length of the rod (m)
    :param D: Distance from the axis of rotation to one end of the rod (m)
    :return: Moment of inertia (kg.m^2)
    """
    # Moment of inertia about the center of mass of the rod
    I_center = (1/12) * M * L**2
    
    # Distance from the center of mass to the axis of rotation
    d_cm_to_axis = (L / 2) - D
    
    # Applying the parallel axis theorem
    I = I_center + M * d_cm_to_axis**2
    
    return I

# # Example usage
# M = 2.0  # Mass in kg
# L = 1.0  # Length in meters
# D = 0.2  # Distance from one end of the rod in meters

# I = moment_of_inertia_rod(M, L, D)
# print(f"Moment of Inertia: {I:.4f} kg.m^2")

#%% Moment of inertia of a hollow cylinder:
def moment_of_inertia_hollow_cylinder(M, Din, Dout, L, d):
    """
    Computes the moment of inertia of a hollow cylinder of mass M, inner diameter Din, outer diameter Dout, and length L
    rotating about an axis perpendicular to its length, at a distance d from one end.
    
    :param M: Mass of the hollow cylinder (kg)
    :param Din: Inner diameter of the hollow cylinder (m)
    :param Dout: Outer diameter of the hollow cylinder (m)
    :param L: Length of the hollow cylinder (m)
    :param d: Distance from one end of the hollow cylinder to the axis of rotation (m)
    :return: Moment of inertia (kg.m^2)
    """
    # Moment of inertia about the center of mass of the hollow cylinder
    I_center = (1/12) * M * (3 * ((Din**2 + Dout**2) / 4) + L**2)
    
    # Distance from the center of mass to the axis of rotation
    d_cm_to_axis = d
    
    # Applying the parallel axis theorem
    I = I_center + M * d_cm_to_axis**2
    
    return I

# # Example usage
# M = 5.0  # Mass in kg
# Din = 0.1  # Inner diameter in meters
# Dout = 0.2  # Outer diameter in meters
# L = 1.0  # Length in meters
# d = 0.3  # Distance from one end to the axis in meters

# I = moment_of_inertia_hollow_cylinder(M, Din, Dout, L, d)
# print(f"Moment of Inertia: {I:.4f} kg.m^2")

#%% Moment of inertia of a cylinder rotating about its own axis:
def moment_of_inertia_cylinder(M, D):
    """
    Computes the moment of inertia of a solid cylinder of mass M, length L, and diameter D
    rotating about its central axis (longitudinal axis).
    
    :param M: Mass of the cylinder (kg)
    :param D: Diameter of the cylinder (m)
    :return: Moment of inertia (kg.m^2)
    """
    # Moment of inertia about the central (longitudinal) axis
    I = (1/8) * M * D**2
    
    return I

# # Example usage
# M = 10.0  # Mass in kg
# D = 0.5  # Diameter in meters

# I = moment_of_inertia_cylinder(M, D)
# print(f"Moment of Inertia: {I:.4f} kg.m^2")

#%% Moment of inertia of the complete physical pendulum:
def physical_pendulum_parameters(weight_dist=0.45, axis_M=0.06054):
    
    # Rod:
    rod_M = 0.0874
    rod_L = 0.5
    rod_dist = 0.015
    rod_I = moment_of_inertia_rod(rod_M, rod_L, rod_dist)
    
    # Weight:
    weight_M = 0.262
    weight_Dout = 0.0322
    weight_Din = 0.0127
    weight_L = 0.048
    # weight_dist = 0.43 + weight_L/2
    weight_I = moment_of_inertia_hollow_cylinder(weight_M, weight_Din, 
                                                 weight_Dout, weight_L, 
                                                 weight_dist)
    
    # Metal axis:
    # axis_M = 0.06054
    axis_D = 0.009
    axis_I = moment_of_inertia_cylinder(axis_M, axis_D)

    # Total mass:
    total_mass = rod_M + weight_M + axis_M

    # Center of mass:
    center_of_mass = (rod_M * (rod_L/2-rod_dist) + weight_M * weight_dist) / (rod_M + weight_M)
    
    # Total moment of inertia:
    I = rod_I + weight_I + axis_I    
    
    return total_mass, center_of_mass, I

#%% Differential equations for pendulum motion with moment of inertia from physical pendulum
def physical_pendulum_equations(t, y, b, weight_dist, axis_M):
    g = 9.81  # Gravitational acceleration
    theta, omega = y  # Unpack the state variables (angular displacement and velocity)
    
    # Use the total mass, center of mass, and moment of inertia from the system
    total_mass, L_cm, J = physical_pendulum_parameters(weight_dist, axis_M)  # Get the total mass, center of mass, and moment of inertia
    
    # Differential equations
    dtheta_dt = omega  # Angular velocity
    domega_dt = -(b * omega + total_mass * g * L_cm * np.sin(theta)) / J  # Angular acceleration

    return [dtheta_dt, domega_dt]

#%% Compute the natural frequency of a physical pendulum for small angles:
def natural_frequency_small_angles(weight_dist, axis_M):
    g = 9.81  # Gravitational acceleration in m/s^2
    total_mass, L_cm, J = physical_pendulum_parameters(weight_dist, axis_M)
    omega_0 = np.sqrt(total_mass * g * L_cm / J)
    return omega_0

#%% Simulate physical pendulum for selected parameters:
def simulate_pendulum(T_span=30, 
                      theta_0=np.deg2rad(5),  # Initial angle in radians
                      omega_0=0.0,            # Initial angular velocity
                      b=0.00125,              # Friction coefficient
                      weight_dist=0.535,      # Initial distance of the weight
                      axis_M=0.06054,         # Mass of the axis
                      num_points=40e3):       # Numer of simulation points
    # Time span for simulation
    t_span = (0, T_span)
    t_eval = np.linspace(t_span[0], t_span[1], int(num_points))  # Time points where the solution is evaluated
    
    # Solve the differential equations
    sol = solve_ivp(physical_pendulum_equations, t_span, [theta_0, omega_0], args=(b, weight_dist, axis_M), t_eval=t_eval)
    
    # Extract the results
    t_sim = sol.t
    theta_sim = np.rad2deg(sol.y[0])  # Convert the simulation results to degrees
    
    # Create plot
    fig = make_subplots(rows=1, cols=1, subplot_titles=('Angle vs Time'))

    # Plot angle vs time
    fig.add_trace(go.Scatter(x=t_sim, y=theta_sim, mode='lines', name='Simulation', line=dict(width=5)), row=1, col=1)
    
    # Update layout
    title = f'<b>SIMULATED PHYSICAL PENDULUM</b><br>'
    fig.update_layout(
        title=dict(
            text=title,
            x=0.5,
            y=0.96,
            xanchor='center',
            yanchor='top'
        ),
        margin=dict(t=80),  # Increase the top margin to provide space for the title
        xaxis_title='Time (s)',
        yaxis_title='Theta (deg)',
        showlegend=True,
        template='plotly'
    )

    # Show the plot in offline mode
    py.iplot(fig)
    
    # Natural frequency for small angles
    T_natural_small_angles = 2 * np.pi / natural_frequency_small_angles(weight_dist, axis_M)
    print(f"Natural period (T0): {T_natural_small_angles:.3f} s")

    return t_sim, theta_sim

#%% Simulate physical pendulum for selected parameter and compares it to measurement:
def simuation_vs_measurement_plot(filename, T_start=0, T_span=30, 
                                  b=0.00125,           # Friction coefficient
                                  weight_dist=0.535,   # Initial distance of the weight
                                  axis_M =0.06054,     # Mass of the axis    
                                  num_points=40e3):    # Numer of simulation points
    # Load observed data
    t_obs, theta_obs = galileo.load_csv_data(filename, T_start)
    
    # Find the first time with zero derivative (angular velocity) after T_start
    t_zero, theta_zero = galileo.find_first_zero_derivative(t_obs, theta_obs)
    
    # Trim the data to span T_span after the zero angular velocity point
    t_obs_trimmed = t_obs[(t_obs >= t_zero) & (t_obs <= t_zero + T_span)] - t_zero
    theta_obs_trimmed = theta_obs[(t_obs >= t_zero) & (t_obs <= t_zero + T_span)]
    
    # Set the initial conditions from the data
    theta_0 = np.deg2rad(theta_zero)
    omega_0 = 0.0  # Since the derivative is zero
    
    # Time span for simulation
    t_span = (0, T_span)
    t_eval = np.linspace(t_span[0], t_span[1], int(num_points))  # Time points where the solution is evaluated
    
    # Solve the differential equations
    sol = solve_ivp(physical_pendulum_equations, t_span, [theta_0, omega_0], args=(b, weight_dist, axis_M), t_eval=t_eval)
    
    # Extract the results
    t_sim = sol.t
    theta_sim = np.rad2deg(sol.y[0])  # Convert the simulation results to degrees
    
    # Calculate observed periods using zero crossings
    crossing_times_sbs = galileo.find_positive_zero_crossings(t_obs_trimmed, theta_obs_trimmed)
    periods_obs, period_times_obs = galileo.calculate_periods(crossing_times_sbs)
    
    # Calculate periods using zero crossings
    crossing_times = galileo.find_positive_zero_crossings(t_sim, theta_sim)
    periods, period_times = galileo.calculate_periods(crossing_times)
    
    # Create subplots
    fig = make_subplots(rows=1, cols=2, subplot_titles=('Angle vs Time', 'Period vs Time'))
    
    # Plot angle vs time
    fig.add_trace(go.Scatter(x=t_sim, y=theta_sim, mode='lines', name='Simulation', line=dict(width=5)), row=1, col=1)
    fig.add_trace(go.Scatter(x=t_obs_trimmed, y=theta_obs_trimmed, mode='lines+markers', name='Measurement', marker=dict(size=5)), row=1, col=1)
    
    # Plot periods vs time
    fig.add_trace(go.Scatter(x=period_times, y=periods, mode='lines+markers', name='Period vs Time, simulation', marker=dict(size=5)), row=1, col=2)
    fig.add_trace(go.Scatter(x=period_times_obs, y=periods_obs, mode='lines+markers', name='Period vs Time, measurement', marker=dict(size=5)), row=1, col=2)
    
    # Update layout
    title =  f'<b>FROM GALILEO GALILEI TO ARDUINO</b><br><b>Pendulum Simulation vs Measured data</b><br>'
    title += f'File: <i>{filename}</i><br>'
    
    fig.update_layout(
        title=dict(
            text=title,
            x=0.5,
            y=0.96,
            xanchor='center',
            yanchor='top'
        ),
        margin=dict(t=110),  # Increase the top margin to provide space for the title
        xaxis_title='Time (s)',
        yaxis_title='Theta (deg)',
        xaxis2_title='Time (s)',
        yaxis2_title='Period (s)',
        showlegend=True,
        template='plotly'
    )
    
    # Link x-axis if corresponding flag is True:
    i_want_to_fix_x_axis = True
    if i_want_to_fix_x_axis:
        fig.update_xaxes(matches='x')
            
    # Show the plot in offline mode
    py.iplot(fig)
    
    # Natural frequency for small angles
    T_natural_small_angles = 2 * np.pi / natural_frequency_small_angles(weight_dist, axis_M)
    print(f"Natural period (T0): {T_natural_small_angles:.3f} s")

#%% Simulate and optimize parameters according to measured data:

# Parameter estimation function
def cost_function(params, theta_obs_trimmed, t_obs_trimmed, theta_0, omega_0, t_span, t_eval):
    """
    Cost function to minimize the difference between simulation and measurement.
    
    :param params: List containing [b, weight_dist, axis_M] to optimize.
    :param theta_obs_trimmed: Observed angular displacement (trimmed data).
    :param t_obs_trimmed: Observed time (trimmed data).
    :param theta_0: Initial angular displacement in radians.
    :param omega_0: Initial angular velocity.
    :param t_span: Time span for the simulation.
    :param t_eval: Time points where the solution is evaluated.
    :return: The sum of squared errors between simulated and measured angle.
    """
    # Unpack parameters
    b, weight_dist, axis_M = params
    
    # Solve the differential equations using the current parameters
    sol = solve_ivp(physical_pendulum_equations, t_span, [theta_0, omega_0], args=(b, weight_dist, axis_M), t_eval=t_eval)
    theta_sim = np.rad2deg(sol.y[0])  # Convert to degrees
    
    # Interpolate simulation results to match observation times
    theta_sim_interpolated = np.interp(t_obs_trimmed, sol.t, theta_sim)
    
    # Calculate the sum of squared differences (cost)
    error = np.sum((theta_obs_trimmed - theta_sim_interpolated) ** 2)
    
    return error

# Optimization, simulation and plot:
def optimize_parameters(filename,T_start=3, T_span=50, num_points=40e3):
    """
    Function to optimize the pendulum parameters (b, weight_dist, axis_M)
    by minimizing the difference between simulated and measured data.
    
    :param filename: CSV file with the observed data.
    :param T_start: start time, so data is trimmed before that.
    :param T_span: span time (simulation and measurement).
    
    """

    # Load observed data
    t_obs, theta_obs = galileo.load_csv_data(filename, T_start=T_start)
    
    # Find the first time with zero derivative (angular velocity) after T_start
    t_zero, theta_zero = galileo.find_first_zero_derivative(t_obs, theta_obs)
    
    # Trim the data to span T_span after the zero angular velocity point
    t_obs_trimmed = t_obs[(t_obs >= t_zero) & (t_obs <= t_zero + T_span)] - t_zero
    theta_obs_trimmed = theta_obs[(t_obs >= t_zero) & (t_obs <= t_zero + T_span)]
    
    # Set the initial conditions from the data
    theta_0 = np.deg2rad(theta_zero)
    omega_0 = 0.0  # Since the derivative is zero
    
    # Time span for simulation
    t_span = (0, T_span)
    t_eval = np.linspace(t_span[0], t_span[1], int(num_points))  # Time points where the solution is evaluated
    
    # Initial guess for the parameters to be optimized: [b, weight_dist, axis_M]
    initial_guess = [0.00125, 0.535, 0.06054]
    
    # Perform optimization using the minimize function (method: Nelder-Mead)
    result = minimize(cost_function, initial_guess, args=(theta_obs_trimmed, t_obs_trimmed, theta_0, omega_0, t_span, t_eval), method='Nelder-Mead')
    
    # Extract optimized parameters
    b_opt, weight_dist_opt, axis_M_opt = result.x
    print(f"Optimized parameters:\n b = {b_opt:.6f}\n weight_dist = {weight_dist_opt:.6f}\n axis_M = {axis_M_opt:.6f}")    

    # Solve the differential equations using the optimized parameters
    sol = solve_ivp(physical_pendulum_equations, t_span, [theta_0, omega_0], args=(b_opt, weight_dist_opt, axis_M_opt), t_eval=t_eval)
    
    # Extract the results
    t_sim = sol.t
    theta_sim = np.rad2deg(sol.y[0])  # Convert the simulation results to degrees
    
    # Calculate observed periods using zero crossings
    crossing_times_sbs = galileo.find_positive_zero_crossings(t_obs_trimmed, theta_obs_trimmed)
    periods_obs, period_times_obs = galileo.calculate_periods(crossing_times_sbs)
    
    # Calculate periods using zero crossings
    crossing_times = galileo.find_positive_zero_crossings(t_sim, theta_sim)
    periods, period_times = galileo.calculate_periods(crossing_times)
    
    # Create subplots
    fig = make_subplots(rows=1, cols=2, subplot_titles=('Angle vs Time', 'Period vs Time'))
    
    # Plot angle vs time
    fig.add_trace(go.Scatter(x=t_sim, y=theta_sim, mode='lines', name='Optimized Simulation', line=dict(width=5)), row=1, col=1)
    fig.add_trace(go.Scatter(x=t_obs_trimmed, y=theta_obs_trimmed, mode='lines+markers', name='Measurement', marker=dict(size=5)), row=1, col=1)
    
    # Plot periods vs time
    fig.add_trace(go.Scatter(x=period_times, y=periods, mode='lines+markers', name='Period vs Time, optimized simulation', marker=dict(size=5)), row=1, col=2)
    fig.add_trace(go.Scatter(x=period_times_obs, y=periods_obs, mode='lines+markers', name='Period vs Time, measurement', marker=dict(size=5)), row=1, col=2)
    
    # Update layout
    title =  f'<b>FROM GALILEO GALILEI TO ARDUINO</b><br><b>Optimized Pendulum Simulation vs Measured Data</b><br>'
    title += f'File: <i>{filename}</i><br>'
    
    fig.update_layout(
        title=dict(
            text=title,
            x=0.5,
            y=0.96,
            xanchor='center',
            yanchor='top'
        ),
        margin=dict(t=110),  # Increase the top margin to provide space for the title
        xaxis_title='Time (s)',
        yaxis_title='Theta (deg)',
        xaxis2_title='Time (s)',
        yaxis2_title='Period (s)',
        showlegend=True,
        template='plotly'
    )
    
    # Link x-axis if corresponding flag is True:
    i_want_to_fix_x_axis = True
    if i_want_to_fix_x_axis:
        fig.update_xaxes(matches='x')
            
    # Show the plot in offline mode
    py.iplot(fig)
    
    # Natural frequency for small angles
    T_natural_small_angles = 2 * np.pi / natural_frequency_small_angles(weight_dist_opt, axis_M_opt)
    print(f"Natural period (T0): {T_natural_small_angles:.3f} s")

#%%