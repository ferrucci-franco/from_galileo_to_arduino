# -*- coding: utf-8 -*-
"""
Created on Mon Oct  7 08:28:26 2024

@author: ferrucci
"""

import numpy as np
import pandas as pd
from scipy.optimize import curve_fit
import scipy.fftpack
import plotly.graph_objs as go
import plotly.io as pio
import plotly.offline as py
from plotly.subplots import make_subplots
import os

# Enable offline mode
py.init_notebook_mode(connected=False)
pio.renderers.default = 'browser'

#%% Function to load CSV data and trim from T_start:
def load_csv_data(filename, T_start=0.0):
    data = pd.read_csv(filename)
    
    # Ensure the CSV has the correct columns
    if 'Time' not in data.columns or 'Angle' not in data.columns:
        raise ValueError("CSV file must contain 'Time' and 'Angle' columns")
    
    time = data['Time'].values
    angle = data['Angle'].values

    # Apply time filter (remove values before T_start)
    start_index = np.where(time >= T_start)[0]
    if len(start_index) == 0:
        raise ValueError(f"T_start {T_start} is beyond the recorded data time.")
    
    # Shift time to start from 0:
    start_index = start_index[0]
    time_trimmed = time[start_index:] - time[start_index]  
    angle_trimmed = angle[start_index:]
    
    return time_trimmed, angle_trimmed

#%% Trim data to first positive zero-crossing:
def trim_to_first_zero_crossing(time, angle):
    # Find the first positive zero crossing
    zero_crossings = np.where(np.diff(np.sign(angle)) > 0)[0]
    
    if len(zero_crossings) == 0:
        raise ValueError("No positive zero crossing found in the data")
    
    first_zero_crossing = zero_crossings[0]
    
    # Trim data to start from the first positive zero crossing
    time_trimmed = time[first_zero_crossing:] - time[first_zero_crossing]
    angle_trimmed = angle[first_zero_crossing:]
    
    return time_trimmed, angle_trimmed

#%% Trim tail:
def trim_tail(time, angle, threshold):
    """
    Trims the tail of the time and angle arrays where the absolute value of the angle 
    falls below a given threshold.
    
    :param time: Array of time values.
    :param angle: Array of angle values.
    :param threshold: Threshold below which the angle values are trimmed from the tail.
    :return: Trimmed time and angle arrays.
    """
    # Find the last index where abs(angle) is greater than or equal to the threshold
    last_valid_index = np.max(np.where(np.abs(angle) >= threshold))
    
    # Trim time and angle arrays up to the last valid index
    time_trimmed = time[:last_valid_index + 1]
    angle_trimmed = angle[:last_valid_index + 1]
    
    return time_trimmed, angle_trimmed
    

#%% Trim data at startup:
# def trim_data_to_start_time(time, angle, T_start):
#     """
#     Trim the data to start from a specific time T_start.
#     """
#     start_index = np.where(time >= T_start)[0]
#     if len(start_index) == 0:
#         raise ValueError(f"T_start {T_start} is beyond the recorded data time.")
    
#     start_index = start_index[0]
#     time_trimmed = time[start_index:] - time[start_index]  # Shift time to start from 0
#     angle_trimmed = angle[start_index:]
    
#     return time_trimmed, angle_trimmed

#%% Extract the the first N periods:
def trim_to_first_N_periods(time, angle, N_periods):
    # Compute period via FFT
    period_fft, _, _ = compute_period_via_fft(time, angle)

    # Total time required for N periods
    total_time_for_N_periods = N_periods * period_fft

    # Check if the data length is sufficient for N periods
    if time[-1] < total_time_for_N_periods:
        # If less than N periods, return the full dataset
        print(f"Warning: Less than {N_periods} periods detected. Using full dataset for fitting.")
        return time, angle

    # Find the index where the total time for N periods ends
    end_index = np.where(time >= total_time_for_N_periods)[0][0]

    # Return only the time and angle for the first N periods
    return time[:end_index], angle[:end_index]

#%% Function to find the first time with zero angular velocity (zero derivative)
def find_first_zero_derivative(t_csv, theta_csv):
    # Compute the derivative (angular velocity)
    dtheta_dt = np.gradient(theta_csv, t_csv)

    # Find the first zero crossing of the derivative (angular velocity close to zero)
    zero_crossings = np.where(np.diff(np.sign(dtheta_dt)))[0]

    if len(zero_crossings) == 0:
        raise ValueError("No zero crossing found in the angular velocity")

    first_zero_index = zero_crossings[0]
    return t_csv[first_zero_index], theta_csv[first_zero_index]

#%% Plot angle vs time:
def plot_angle_vs_time(filename, trim_to_zero_crossing=True):
    
    # Load and filter data based on T_start
    time, angle = load_csv_data(filename)
    
    # Trim data if necesary:
    if trim_to_zero_crossing:
        time, angle = trim_to_first_zero_crossing(time, angle)
    
    trimmed_filename = os.path.basename(filename)
    
    # Create a simple plot with Plotly
    fig = go.Figure()

    fig.add_trace(go.Scatter(x=time, y=angle, mode='lines', name='Angle vs Time'))

    # Add title and labels
    title =  f'<b>FROM GALILEO GALILEI TO ARDUINO</b><br>'
    title += f'<b><i>Angle vs. Time</b></i><br>'
    title += f'File name : <i>{trimmed_filename}</i><br>'

    # Add layout information
    fig.update_layout(
        title=dict(
            text=title,
            x=0.5,
            y=0.96,
            xanchor='center',
            yanchor='top'
        ),
        margin=dict(t=90),  # Increase the top margin to provide space for the title
        legend=dict(
            x=1,
            y=1,
            traceorder='normal',
            yanchor='top',
            font=dict(
                family='sans-serif',
                size=12,
                color='black'
            ),
            bgcolor='LightSteelBlue',
            bordercolor='Black',
            borderwidth=0
        ),
        xaxis_title='Time (sec)',
        yaxis_title='Angle (°)',
    )
    # Show the plot in offline mode
    py.iplot(fig)


#%% Phase plot:
def phase_plot(filename, T_start=0.0, T_span=None):
    # Load and filter data based on T_start
    t_obs, theta_obs = load_csv_data(filename, T_start)

    # Trim the data after the zero crossing point
    t_obs_trimmed, theta_obs_trimmed = trim_to_first_zero_crossing(t_obs, theta_obs)

    if T_span is not None:
        mask_span = t_obs_trimmed <= T_span
        t_obs_trimmed = t_obs_trimmed[mask_span]
        theta_obs_trimmed = theta_obs_trimmed[mask_span]

    # Compute the angular velocity (derivative of the angle)
    omega_obs_trimmed = np.gradient(theta_obs_trimmed, t_obs_trimmed)

    # Plotting with Plotly
    fig = make_subplots(rows=2, cols=2, subplot_titles=(
        "Angle vs Time", "Phase Diagram (Angle vs Angular Speed)", "Angular Speed vs Time"),
                        specs=[[{"colspan": 1}, {"rowspan": 2}], [{"colspan": 1}, None]])

    # Angle vs Time (Top-left: subplot(2,2,1))
    fig.add_trace(go.Scatter(x=t_obs_trimmed, y=theta_obs_trimmed, mode='lines', name='Angle vs Time'),
                  row=1, col=1)

    # Angular Speed vs Time (Bottom-left: subplot(2,2,3))
    fig.add_trace(go.Scatter(x=t_obs_trimmed, y=omega_obs_trimmed, mode='lines', name='Angular Speed vs Time'),
                  row=2, col=1)

    # Phase Diagram (Right: subplot(1,2,2) - full height)
    fig.add_trace(go.Scatter(x=theta_obs_trimmed, y=omega_obs_trimmed, mode='lines', name='Phase Diagram'),
                  row=1, col=2)

    # Update Layout for Titles and Axis Labels
    fig.update_layout(
        title=f"<b>Pendulum Analysis: {filename}</b>",
        xaxis_title="Time (s)",
        yaxis_title="Angle (°)",
        xaxis3_title="Time (s)",
        yaxis3_title="Angular Speed (°/s)",
        xaxis2_title="Angle (°)",
        yaxis2_title="Angular Speed (°/s)",
        showlegend=False,
        template="plotly_white"
    )

    # Link the x-axes of the angle and speed plots
    fig.update_xaxes(matches='x', row=2, col=1)

    # # Render the plot
    # pio.renderers.default = 'browser'
    # fig.show()
    # Show the plot in offline mode
    py.iplot(fig)

#%%
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from scipy.integrate import solve_ivp
import os

#%% Phase plot, animated:
def phase_plot_animated(filename, T_start=0.0, T_span=None, Tstep=500, frame_duration=100, slider_duration=300):
    # Load and filter data based on T_start
    t_obs, theta_obs = load_csv_data(filename, T_start)

    # Trim the data after the zero crossing point
    t_obs_trimmed, theta_obs_trimmed = trim_to_first_zero_crossing(t_obs, theta_obs)

    if T_span is not None:
        mask_span = t_obs_trimmed <= T_span
        t_obs_trimmed = t_obs_trimmed[mask_span]
        theta_obs_trimmed = theta_obs_trimmed[mask_span]

    # Compute the angular velocity (derivative of the angle)
    omega_obs_trimmed = np.gradient(theta_obs_trimmed, t_obs_trimmed)

    # Define the number of points to advance for each frame based on the time step
    frame_indices = [0]
    for i in range(1, len(t_obs_trimmed)):
        if t_obs_trimmed[i] - t_obs_trimmed[frame_indices[-1]] >= Tstep / 1000.0:  # Convert Tstep to seconds
            frame_indices.append(i)

    # Ensure the last point is included in the frame indices
    if frame_indices[-1] != len(t_obs_trimmed) - 1:
        frame_indices.append(len(t_obs_trimmed) - 1)

    # Calculate x-lim and y-lim for each plot based on the final frame
    x_lim_angle = [t_obs_trimmed[0], t_obs_trimmed[-1]]
    y_lim_angle = [min(theta_obs_trimmed), max(theta_obs_trimmed)]
    
    x_lim_speed = x_lim_angle  # Same x-lim for speed
    y_lim_speed = [min(omega_obs_trimmed), max(omega_obs_trimmed)]
    
    x_lim_phase = [min(theta_obs_trimmed), max(theta_obs_trimmed)]
    y_lim_phase = y_lim_speed

    # Set up frames for the animation
    frames = []
    for idx in frame_indices:
        frame = go.Frame(
            data=[
                go.Scatter(x=t_obs_trimmed[:idx+1], y=theta_obs_trimmed[:idx+1], mode='lines', name='Angle vs Time'),
                go.Scatter(x=t_obs_trimmed[:idx+1], y=omega_obs_trimmed[:idx+1], mode='lines', name='Angular Speed vs Time'),
                go.Scatter(x=theta_obs_trimmed[:idx+1], y=omega_obs_trimmed[:idx+1], mode='lines', name='Phase Diagram'),
            ],
            name=str(t_obs_trimmed[idx])  # Time-based frame names
        )
        frames.append(frame)

    # Initial plot setup
    fig = make_subplots(
        rows=2, cols=2, subplot_titles=(
            "Angle vs Time", "Phase Diagram (Angle vs Angular Speed)", "Angular Speed vs Time"),
        specs=[[{"colspan": 1}, {"rowspan": 2}], [{"colspan": 1}, None]]
    )

    # Add initial empty traces
    fig.add_trace(go.Scatter(x=[], y=[], mode='lines', name='Angle vs Time'), row=1, col=1)
    fig.add_trace(go.Scatter(x=[], y=[], mode='lines', name='Angular Speed vs Time'), row=2, col=1)
    fig.add_trace(go.Scatter(x=[], y=[], mode='lines', name='Phase Diagram'), row=1, col=2)

    # Set fixed x and y limits based on the final frame
    fig.update_xaxes(range=x_lim_angle, row=1, col=1)
    fig.update_yaxes(range=y_lim_angle, row=1, col=1)
    
    fig.update_xaxes(range=x_lim_speed, row=2, col=1)
    fig.update_yaxes(range=y_lim_speed, row=2, col=1)
    
    fig.update_xaxes(range=x_lim_phase, row=1, col=2)
    fig.update_yaxes(range=y_lim_phase, row=1, col=2)

    # Extract the filename without the directory for the title
    short_filename = os.path.basename(filename)

    # Update Layout for Titles and Axis Labels
    fig.update_layout(
        title={
            'text': f"<b>PENDULUM ANALYSIS - ANGLE, SPEED AND PHASE DIAGRAM</b><br><i>{short_filename}</i>",
            'x': 0.5,
            'y': 0.96,  # Move the title upward
            'xanchor': 'center',
            'yanchor': 'top'
        },
        xaxis_title="Time (s)",
        yaxis_title="Angle (°)",
        xaxis3_title="Time (s)",
        yaxis3_title="Angular Speed (°/s)",
        xaxis2_title="Angle (°)",
        yaxis2_title="Angular Speed (°/s)",
        showlegend=False,
        template="plotly_white",
        updatemenus=[{
            "buttons": [
                {
                    "args": [None, {"frame": {"duration": frame_duration, "redraw": True}, "fromcurrent": True}],
                    "label": "\u25B6",  # Play icon
                    "method": "animate"
                },
                {
                    "args": [[None], {"frame": {"duration": 0, "redraw": True}, "mode": "immediate"}],
                    "label": "\u23F8",  # Pause icon
                    "method": "animate"
                },
                {
                    "args": [[None], {"frame": {"duration": 0, "redraw": True}, "mode": "immediate", "transition": {"duration": 0}}],
                    "label": "\u21BA",  # Restart icon
                    "method": "animate"
                }
            ],
            "direction": "left",
            "pad": {"r": 10, "t": 87},
            "showactive": False,
            "type": "buttons",
            "x": 0.1,
            "xanchor": "right",
            "y": 0,
            "yanchor": "top"
        }],
        sliders=[{
            "active": 0,
            "yanchor": "top",
            "xanchor": "left",
            "currentvalue": {
                "font": {"size": 20},
                "prefix": "Time: ",
                "suffix": " s",  # Use " s" once here
                "visible": True,
                "xanchor": "right"
            },
            "transition": {"duration": slider_duration, "easing": "cubic-in-out"},
            "pad": {"b": 10, "t": 50},
            "len": 0.9,
            "x": 0.1,
            "y": 0,
            "steps": [{
                "args": [
                    [str(t_obs_trimmed[k])],
                    {"frame": {"duration": slider_duration, "redraw": True}, "mode": "immediate", "transition": {"duration": 0}}
                ],
                "label": f"{t_obs_trimmed[k]:.2f}",  # Time without repeating "s"
                "method": "animate"
            } for k in frame_indices]  # Use frame_indices here to cover the full span
        }]
    )

    # Remove the horizontal grid from the angle plot
    fig.update_yaxes(showgrid=False, row=1, col=1)

    # Link the x-axes of the angle and speed plots
    fig.update_xaxes(matches='x', row=2, col=1)

    # Set up the frames and animation
    fig.frames = frames

    # Fix the "Restart" button so that it resets the slider
    fig['layout']['updatemenus'][0]['buttons'][2]['args'] = [
        [str(t_obs_trimmed[0])],
        {"frame": {"duration": frame_duration, "redraw": True}, "mode": "immediate", "transition": {"duration": 0}}
    ]

    # Show the plot in offline mode
    py.iplot(fig)

#%% Phase plot, animated, with vectors:
def phase_plot_animated_with_vectors(filename, T_start=0.0, T_span=None, Tstep=500, frame_duration=100, slider_duration=300):
    # Load and filter data based on T_start
    t_obs, theta_obs = load_csv_data(filename, T_start)

    # Trim the data after the zero crossing point
    t_obs_trimmed, theta_obs_trimmed = trim_to_first_zero_crossing(t_obs, theta_obs)

    if T_span is not None:
        mask_span = t_obs_trimmed <= T_span
        t_obs_trimmed = t_obs_trimmed[mask_span]
        theta_obs_trimmed = theta_obs_trimmed[mask_span]

    # Compute the angular velocity (derivative of the angle)
    omega_obs_trimmed = np.gradient(theta_obs_trimmed, t_obs_trimmed)

    # Compute the derivative of the angular velocity
    omega_derivative = np.gradient(omega_obs_trimmed, t_obs_trimmed)

    # Define the number of points to advance for each frame based on the time step
    frame_indices = [0]
    for i in range(1, len(t_obs_trimmed)):
        if t_obs_trimmed[i] - t_obs_trimmed[frame_indices[-1]] >= Tstep / 1000.0:  # Convert Tstep to seconds
            frame_indices.append(i)

    # Ensure the last point is included in the frame indices
    if frame_indices[-1] != len(t_obs_trimmed) - 1:
        frame_indices.append(len(t_obs_trimmed) - 1)

    # Set up frames for the animation
    frames = []
    for idx in frame_indices:
        # Arrow length scale for visibility
        scale_factor = 0.12

        # Annotations for the vectors (arrows)
        annotations = [
            # Angle vs Time arrow
            dict(
                x=t_obs_trimmed[idx] + scale_factor,
                y=theta_obs_trimmed[idx] + omega_obs_trimmed[idx] * scale_factor,
                ax=t_obs_trimmed[idx],
                ay=theta_obs_trimmed[idx],
                xref="x", yref="y", axref="x", ayref="y",
                showarrow=True,
                arrowhead=3,
                arrowsize=1.5,
                arrowwidth=2,
                arrowcolor="blue"
            ),
            # Angular Speed vs Time arrow
            dict(
                x=t_obs_trimmed[idx] + scale_factor,
                y=omega_obs_trimmed[idx] + omega_derivative[idx] * scale_factor,
                ax=t_obs_trimmed[idx],
                ay=omega_obs_trimmed[idx],
                xref="x3", yref="y3", axref="x3", ayref="y3",
                showarrow=True,
                arrowhead=3,
                arrowsize=1.5,
                arrowwidth=2,
                arrowcolor="red"
            ),
            # Phase Diagram arrow (angle vs angular speed)
            dict(
                x=theta_obs_trimmed[idx] + omega_obs_trimmed[idx] * scale_factor,
                y=omega_obs_trimmed[idx] + omega_derivative[idx] * scale_factor,
                ax=theta_obs_trimmed[idx],
                ay=omega_obs_trimmed[idx],
                xref="x2", yref="y2", axref="x2", ayref="y2",
                showarrow=True,
                arrowhead=3,
                arrowsize=1.5,
                arrowwidth=2,
                arrowcolor="green"
            )
        ]
        
        frame = go.Frame(
            data=[
                go.Scatter(x=t_obs_trimmed[:idx+1], y=theta_obs_trimmed[:idx+1], mode='lines'),
                go.Scatter(x=t_obs_trimmed[:idx+1], y=omega_obs_trimmed[:idx+1], mode='lines'),
                go.Scatter(x=theta_obs_trimmed[:idx+1], y=omega_obs_trimmed[:idx+1], mode='lines')
            ],
            name=str(t_obs_trimmed[idx]),
            traces=[0, 1, 2],  # Referencing the traces to update
            layout=dict(annotations=annotations)  # Only update annotations (arrows)
        )
        frames.append(frame)

    # Initial plot setup (static layout)
    fig = make_subplots(
        rows=2, cols=2, 
        specs=[[{"colspan": 1}, {"rowspan": 2}], [{"colspan": 1}, None]],
    )

    # Add initial empty traces
    fig.add_trace(go.Scatter(x=[], y=[], mode='lines'), row=1, col=1)
    fig.add_trace(go.Scatter(x=[], y=[], mode='lines'), row=2, col=1)
    fig.add_trace(go.Scatter(x=[], y=[], mode='lines'), row=1, col=2)

    # Set fixed x and y limits based on the final frame
    fig.update_xaxes(range=[t_obs_trimmed[0], t_obs_trimmed[-1]], row=1, col=1)
    fig.update_yaxes(range=[min(theta_obs_trimmed), max(theta_obs_trimmed)], row=1, col=1)
    
    fig.update_xaxes(range=[t_obs_trimmed[0], t_obs_trimmed[-1]], row=2, col=1)
    fig.update_yaxes(range=[min(omega_obs_trimmed), max(omega_obs_trimmed)], row=2, col=1)
    
    fig.update_xaxes(range=[min(theta_obs_trimmed), max(theta_obs_trimmed)], row=1, col=2)
    fig.update_yaxes(range=[min(omega_obs_trimmed), max(omega_obs_trimmed)], row=1, col=2)

    # Extract the filename without the directory for the title
    short_filename = os.path.basename(filename)

    # Static Titles and Axis Labels (defined outside the frames)
    fig.update_layout(
        title={
            'text': f"<b>PENDULUM ANALYSIS - ANGLE, SPEED AND PHASE DIAGRAM</b><br><i>{short_filename}</i>",
            'x': 0.5,
            'y': 0.96,  # Move the title upward
            'xanchor': 'center',
            'yanchor': 'top'
        },
        xaxis_title="Time (s)",
        yaxis_title="Angle (°)",
        xaxis3_title="Time (s)",
        yaxis3_title="Angular Speed (°/s)",
        xaxis2_title="Angle (°)",
        yaxis2_title="Angular Speed (°/s)",
        showlegend=False,
        template="plotly_white",
        updatemenus=[{
            "buttons": [
                {
                    "args": [None, {"frame": {"duration": frame_duration, "redraw": True}, "fromcurrent": True}],
                    "label": "\u25B6",  # Play icon
                    "method": "animate"
                },
                {
                    "args": [[None], {"frame": {"duration": 0, "redraw": True}, "mode": "immediate"}],
                    "label": "\u23F8",  # Pause icon
                    "method": "animate"
                },
                {
                    "args": [[None], {"frame": {"duration": 0, "redraw": True}, "mode": "immediate", "transition": {"duration": 0}}],
                    "label": "\u21BA",  # Restart icon
                    "method": "animate"
                }
            ],
            "direction": "left",
            "pad": {"r": 10, "t": 87},
            "showactive": False,
            "type": "buttons",
            "x": 0.1,
            "xanchor": "right",
            "y": 0,
            "yanchor": "top"
        }],
        sliders=[{
            "active": 0,
            "yanchor": "top",
            "xanchor": "left",
            "currentvalue": {
                "font": {"size": 20},
                "prefix": "Time: ",
                "suffix": " s",
                "visible": True,
                "xanchor": "right"
            },
            "transition": {"duration": slider_duration, "easing": "cubic-in-out"},
            "pad": {"b": 10, "t": 50},
            "len": 0.9,
            "x": 0.1,
            "y": 0,
            "steps": [{
                "args": [
                    [str(t_obs_trimmed[k])],
                    {"frame": {"duration": slider_duration, "redraw": True}, "mode": "immediate", "transition": {"duration": 0}}
                ],
                "label": f"{t_obs_trimmed[k]:.2f}",
                "method": "animate"
            } for k in frame_indices]
        }]
    )

    # Set up the frames and animation
    fig.frames = frames

    # Set up default frame duration (Tstep) for initial rendering
    fig['layout']['updatemenus'][0]['buttons'][0]['args'][1]['frame']['duration'] = frame_duration

    # Render the plot
    py.iplot(fig)

#%% Function that returns the expression of a sinusoidal with exponential decay:
def sinusoidal_with_exponential_decay(t, A, omega, theta, phi, B):
    return A * np.exp(-theta * t) * np.sin(omega * t - phi) + B

#%% Fit data, sinusoidal with exponential decay:
def fit_data(time, angle):
    # Initial guess for the parameters
    A_guess = (np.max(angle) - np.min(angle)) / 2
    omega_guess = 2 * np.pi / 1  # Approximate frequency
    theta_guess = 0.05           # Small decay
    phi_guess = 0.0
    B_guess = 0.0

    initial_guess = [A_guess, omega_guess, theta_guess, phi_guess, B_guess]

    # Curve fitting
    popt, pcov = curve_fit(sinusoidal_with_exponential_decay, time, angle, p0=initial_guess)
    
    A, omega, theta, phi, B = popt
    
    return A, omega, theta, phi, B

#%% Calculate R^2 after fitting using 'fit_data()' function:
def calculate_r_squared(angle, angle_fit):
    residuals = angle - angle_fit
    ss_res = np.sum(residuals**2)
    ss_tot = np.sum((angle - np.mean(angle))**2)
    r_squared = 1 - (ss_res / ss_tot)
    return r_squared

#%% Compute period via FFT:
def compute_period_via_fft(time, angle):
    # Number of sample points
    N = len(time)
    
    # Increased number of sample points for higher resolution
    N_high_res = N * 20
    
    # Sample spacing
    T = time[1] - time[0]
    
    # Perform FFT with zero-padding
    yf = scipy.fftpack.fft(angle, N_high_res)
    xf = np.fft.fftfreq(N_high_res, T)
    
    # Only keep the positive frequencies
    xf = xf[:N_high_res//2]
    yf = 2.0/N * np.abs(yf[:N_high_res//2])
    
    # Identify the peak in the FFT amplitude spectrum
    idx_peak = np.argmax(yf)
    freq_peak = xf[idx_peak]
    
    # Compute the period
    period_fft = 1 / freq_peak
    
    return period_fft, xf, yf

#%% Fit curve, compute R^2 and plot results:
def fit_sinusoidal_and_plot(filename, N_periods=10, T_start=0.0):
    time, angle = load_csv_data(filename, T_start)
    
    # Trim the data to the first N periods
    time, angle = trim_to_first_N_periods(time, angle, N_periods)
    
    # Fit the data
    A, omega, theta, phi, B = fit_data(time, angle)
    period_fit = 2 * np.pi / omega
    freq_fit = 1 / period_fit
    phi_deg = phi * 180 / np.pi
    
    # Compute period via FFT
    period_fft, xf, yf = compute_period_via_fft(time, angle)
    freq_fft = 1 / period_fft
    
    # Generate data points for the fitted curve
    t_fit = time
    angle_fit = sinusoidal_with_exponential_decay(t_fit, A, omega, theta, phi, B)
    
    # Calculate R^2
    r_squared = calculate_r_squared(angle, angle_fit)
    
    # Plotting with Plotly
    fig = make_subplots(rows=1, cols=2, subplot_titles=('<b>Time Domain</b>', '<b>Frequency Domain (FFT)</b>'))
    
    # Original data
    fig.add_trace(go.Scatter(x=time, y=angle, mode='lines+markers', name='Original Data'), row=1, col=1)
    
    # Fitted curve
    fig.add_trace(go.Scatter(x=t_fit, y=angle_fit, mode='lines', name='Fitted Curve'), row=1, col=1)
    
    # FFT data
    fig.add_trace(go.Scatter(x=xf, y=yf, mode='lines', name='FFT of original data'), row=1, col=2)
    
    # Constructing the title with fitting function and parameters
    title = f'<b>SINUSOIDAL WITH EXPONENTIAL DECAY FIT</b><br>'
    title += f'Function: A * exp(-theta * t) * sin(2π/T * t - phi) + B<br>'
    title += f'Identified parameters: Period={period_fit:.2f} s, Freq={freq_fit:.2f} Hz, A={A:.2f} °, theta={theta:.3f} s⁻¹, phi={phi_deg:.2f} °, B={B:.3f} °<br>'
    title += f'Goodness of fit R^2: {r_squared:.4f}'
    
    # Add layout information
    fig.update_layout(
        title=dict(
            text=title,
            x=0.5,
            y=0.95,
            xanchor='center',
            yanchor='top'
        ),
        margin=dict(t=140),  # Increase the top margin to provide space for the title
        legend=dict(
            x=1,
            y=1,
            traceorder='normal',
            yanchor='top',
            font=dict(
                family='sans-serif',
                size=12,
                color='black'
            ),
            bgcolor='LightSteelBlue',
            bordercolor='Black',
            borderwidth=0
        )
    )
    
    fig.update_xaxes(title_text='Time (sec)', row=1, col=1)
    fig.update_yaxes(title_text='Angle (°)', row=1, col=1)
    
    fig.update_xaxes(title_text='Frequency (Hz)', range=[0, 2.5], row=1, col=2)
    fig.update_yaxes(title_text='Amplitude', row=1, col=2)
    
    # # Show the plot
    # fig.show()
    # Show the plot in offline mode
    py.iplot(fig)
    
    print(f"Period from fit: {period_fit}")
    print(f"Period from FFT: {period_fft}")
    print(f"Freq. from fit: {freq_fit}")
    print(f"Freq. from FFT: {freq_fft}")
    print(f"A: {A}")
    print(f"Theta: {theta}")
    print(f"Phi: {phi}")
    print(f"B: {B}")
    
    return time, angle_fit

#%%
def find_positive_zero_crossings(time, angle):
    """
    Find positive zero-crossings using four points where the angle crosses from negative to positive.
    
    :param time: Time array.
    :param angle: Angle array.
    :return: Valid crossing times.
    """
    zero_crossings = []
    
    for i in range(3, len(angle)):
        # Check if there are two consecutive negative points followed by two consecutive positive points
        if angle[i-3] < 0 and angle[i-2] < 0 and angle[i-1] >= 0 and angle[i] > 0:
            zero_crossings.append(time[i])
                
    return np.array(zero_crossings)

#%%
def calculate_periods(crossing_times):
    # Calculate the time between consecutive zero-crossings (the periods)
    periods = np.diff(crossing_times)
    return periods, crossing_times[:-1]  # Return periods and the corresponding times for plotting

#%%
def plot_angle_and_period_vs_time(filename,angle_threshold=1.5):
    # Read and process the CSV file
    time, angle = load_csv_data(filename)
    
    # Trim the data to the first positive zero-crossing
    time, angle = trim_to_first_zero_crossing(time, angle)
    
    # Trim tail below the threshold
    time, angle = trim_tail(time, angle, angle_threshold)
    
    # Find the positive zero-crossings
    crossing_times = find_positive_zero_crossings(time, angle)
    
    # Calculate periods
    periods, period_times = calculate_periods(crossing_times)
    
    # Create a subplot with Plotly (2 columns: left for angle vs time, right for period vs time)
    fig = make_subplots(rows=1, cols=2, subplot_titles=('Angle vs Time', 'Period vs Time'))

    # Plot angle vs time on the left
    fig.add_trace(go.Scatter(x=time, y=angle, mode='lines', name='Angle vs Time'), row=1, col=1)

    # Plot period vs time on the right
    fig.add_trace(go.Scatter(x=period_times, y=periods, mode='lines+markers', name='Period vs Time'), row=1, col=2)

    # Add titles and layout
    title =  f'<b>Angle and Period Evolution</b><br>'
    title += f'File name : <i>{os.path.basename(filename)}</i><br>'

    fig.update_layout(
        title=dict(
            text=title,
            x=0.5,
            y=0.96,
            xanchor='center',
            yanchor='top'
        ),
        margin=dict(t=90),
        xaxis_title='Time (sec)',
        legend=dict(
            x=1,
            y=1,
            traceorder='normal',
            yanchor='top',
            font=dict(
                family='sans-serif',
                size=12,
                color='black'
            ),
            bgcolor='LightSteelBlue',
            bordercolor='Black',
            borderwidth=0
        ),
    )

    # Update x and y axis titles for each subplot
    fig.update_xaxes(title_text='Time (sec)', row=1, col=1)
    fig.update_yaxes(title_text='Angle (°)', row=1, col=1)
    fig.update_xaxes(title_text='Time (sec)', row=1, col=2)
    fig.update_yaxes(title_text='Period (sec)', row=1, col=2)

    # Link x-axis if corresponding flag is True:
    i_want_to_fix_x_axis = True
    if i_want_to_fix_x_axis:
        fig.update_xaxes(matches='x')

    # Show the plot in offline mode
    py.iplot(fig)
