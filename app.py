"""Interactive web app for the vehicle dynamics simulator.

Run locally:   streamlit run app.py
"""

import glob
import json
import os

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from vehsim import Vehicle, simulate, top_speed, gear_max_speeds, optimal_shift_rpms

ROOT = os.path.dirname(os.path.abspath(__file__))
STOCK_COLOR, MOD_COLOR = "#94a3b8", "#2563eb"
GEAR_COLORS = ["#2563eb", "#dc2626", "#16a34a", "#d97706", "#7c3aed", "#0891b2", "#db2777"]

st.set_page_config(page_title="Vehicle Dynamics Simulator", page_icon="🏎️", layout="wide")


# ---------------------------------------------------------------------------
# data
# ---------------------------------------------------------------------------
@st.cache_data
def load_presets():
    presets = {}
    for path in sorted(glob.glob(os.path.join(ROOT, "cars", "*.json"))):
        with open(path) as f:
            d = json.load(f)
        presets[d["name"]] = path
    return presets


@st.cache_data
def run_sim(params_json: str):
    """Cached simulation; params passed as JSON so Streamlit can hash them."""
    p = json.loads(params_json)
    veh = Vehicle(**p)
    run = simulate(veh, duration=60, dt=0.002)
    vmax, gear, limit = top_speed(veh)
    qm_t, qm_v = run.quarter_mile()
    return {
        "t": run.t[::10], "v": run.v[::10] * 3.6, "rpm": run.rpm[::10],
        "a": run.a[::10] / 9.81, "gear": run.gear[::10], "limited": run.traction_limited[::10],
        "t60": run.time_to_speed(60), "t100": run.time_to_speed(100),
        "t160": run.time_to_speed(160), "t80_120": run.time_between(80, 120),
        "qm_t": qm_t, "qm_v": qm_v, "vmax": vmax, "vmax_gear": gear, "vmax_limit": limit,
    }


def to_params(veh: Vehicle) -> dict:
    d = {k: getattr(veh, k) for k in veh.__dataclass_fields__}
    d["gear_ratios"] = list(d["gear_ratios"])
    d["torque_rpm"] = list(d["torque_rpm"])
    d["torque_nm"] = list(d["torque_nm"])
    return d


def fmt(x, unit="s", digits=2):
    return "—" if x is None else f"{x:.{digits}f} {unit}"


def delta(new, old, digits=2):
    if new is None or old is None:
        return None
    d = new - old
    return f"{d:+.{digits}f}" if abs(d) >= 10 ** -digits else None


# ---------------------------------------------------------------------------
# sidebar: choose a car and modify it
# ---------------------------------------------------------------------------
presets = load_presets()
st.sidebar.title("🏎️ Your car")
names = list(presets)
default = next((i for i, n in enumerate(names) if "GR86" in n), 0)
car_name = st.sidebar.selectbox("Start from", names, index=default)
stock = Vehicle.from_json(presets[car_name])

if st.session_state.get("loaded_car") != car_name:
    # reset widgets when the preset changes
    for key in list(st.session_state.keys()):
        if key.startswith("w_"):
            del st.session_state[key]
    st.session_state["loaded_car"] = car_name

sb = st.sidebar
sb.caption("Change anything below. The stock car is always shown in grey for comparison.")

with sb.expander("⚖️ Mass & aerodynamics", expanded=True):
    mass = st.slider("Curb mass [kg]", 600, 2500, int(stock.mass_kg), 5, key="w_mass")
    cd = st.slider("Drag coefficient Cd", 0.20, 0.60, float(stock.drag_coefficient), 0.01, key="w_cd")
    area = st.slider("Frontal area [m²]", 1.5, 3.5, float(stock.frontal_area_m2), 0.01, key="w_area")

with sb.expander("⚙️ Engine", expanded=True):
    torque_scale = st.slider("Torque multiplier (tune / turbo)", 0.5, 2.0, 1.0, 0.05, key="w_tq",
                             help="Scales the whole torque curve. 1.3 = +30 % torque everywhere.")
    redline = st.slider("Redline [rpm]", 4000, 9500, int(stock.redline_rpm), 100, key="w_redline")
    shift = st.slider("Shift at [rpm]", 3000, int(redline), min(int(stock.shift_rpm), int(redline)),
                      100, key="w_shift")

with sb.expander("🔩 Gearing"):
    final_drive = st.slider("Final drive ratio", 2.5, 6.0, float(stock.final_drive), 0.05, key="w_fd")
    gear_df = st.data_editor(
        pd.DataFrame({"Gear": [f"{i + 1}" for i in range(stock.num_gears)],
                      "Ratio": stock.gear_ratios}),
        key="w_gears", hide_index=True, disabled=["Gear"], width="stretch")
    shift_time = st.slider("Shift time [s]", 0.05, 1.0, float(stock.shift_time_s), 0.05, key="w_st")

with sb.expander("🛞 Tyres & drivetrain"):
    mu = st.slider("Tyre grip μ", 0.5, 1.6, float(stock.tyre_mu), 0.05, key="w_mu",
                   help="~0.7 wet road, ~0.9 economy tyre, ~1.1 sports tyre, ~1.4 semi-slick")
    drivetrain = st.radio("Driven wheels", ["RWD", "FWD", "AWD"],
                          index=["RWD", "FWD", "AWD"].index(stock.drivetrain),
                          horizontal=True, key="w_dt")
    launch = st.slider("Launch rpm", 1500, int(redline), min(int(stock.launch_rpm), int(redline)),
                       100, key="w_launch")

# build the modified vehicle
try:
    ratios = [float(r) for r in gear_df["Ratio"]]
    if any(r <= 0 for r in ratios):
        raise ValueError
except (ValueError, TypeError):
    st.sidebar.error("Gear ratios must be positive numbers. Using stock ratios.")
    ratios = list(stock.gear_ratios)

mod_params = to_params(stock)
mod_params.update(
    mass_kg=float(mass), drag_coefficient=cd, frontal_area_m2=area,
    torque_nm=[t * torque_scale for t in stock.torque_nm], redline_rpm=float(redline),
    shift_rpm=float(shift), final_drive=final_drive, gear_ratios=ratios, shift_time_s=shift_time,
    tyre_mu=mu, drivetrain=drivetrain, launch_rpm=float(launch),
)
modified = Vehicle(**mod_params)
is_modified = to_params(modified) != to_params(stock)

S = run_sim(json.dumps(to_params(stock)))
M = run_sim(json.dumps(mod_params))

# ---------------------------------------------------------------------------
# header + key metrics
# ---------------------------------------------------------------------------
st.title("Vehicle Dynamics Simulator")
st.markdown(
    f"Full-throttle performance of **{car_name}**"
    + (" vs your **modified** version." if is_modified else
       ". Use the sidebar to change the car and see what happens.")
)

cols = st.columns(5)
cols[0].metric("0–100 km/h", fmt(M["t100"]), delta(M["t100"], S["t100"]), delta_color="inverse")
cols[1].metric("0–60 km/h", fmt(M["t60"]), delta(M["t60"], S["t60"]), delta_color="inverse")
cols[2].metric("80–120 km/h", fmt(M["t80_120"]), delta(M["t80_120"], S["t80_120"]),
               delta_color="inverse")
cols[3].metric("Quarter mile", fmt(M["qm_t"]), delta(M["qm_t"], S["qm_t"]), delta_color="inverse")
cols[4].metric("Top speed", fmt(M["vmax"], "km/h", 0), delta(M["vmax"], S["vmax"], 0))

ref = stock.reference or {}
if ref.get("zero_to_100_s") and not is_modified:
    err = (S["t100"] / ref["zero_to_100_s"] - 1) * 100
    st.caption(f"✅ Validation: manufacturer quotes 0–100 km/h in {ref['zero_to_100_s']} s; "
               f"the simulation gives {S['t100']:.2f} s ({err:+.1f} %).")

# ---------------------------------------------------------------------------
# tabs
# ---------------------------------------------------------------------------
tab_run, tab_force, tab_engine, tab_sweep, tab_about = st.tabs(
    ["📈 Acceleration run", "⚡ Tractive effort", "🔧 Engine & gears", "🔬 Parameter sweep", "📘 How it works"])

with tab_run:
    t_end = min(max(S["t160"] or 25, M["t160"] or 25) * 1.25, 60)
    fig = make_subplots(rows=2, cols=2, subplot_titles=(
        "Speed", "Engine rpm", "Acceleration", "Gear"), vertical_spacing=0.14)
    if is_modified:
        traces = [(S, "Stock", STOCK_COLOR, "dash"), (M, "Modified", MOD_COLOR, None)]
    else:
        traces = [(S, car_name, MOD_COLOR, None)]
    for res, name, color, dash in traces:
        m = res["t"] <= t_end
        show = True
        for (r, c), y in zip([(1, 1), (1, 2), (2, 1), (2, 2)], ["v", "rpm", "a", "gear"]):
            fig.add_trace(go.Scatter(x=res["t"][m], y=res[y][m], name=name, legendgroup=name,
                                     showlegend=show, line=dict(color=color, dash=dash, width=2.2),
                                     line_shape="hv" if y == "gear" else "linear"), row=r, col=c)
            show = False
    fig.add_hline(y=100, line_dash="dot", line_color="gray", row=1, col=1)
    fig.update_yaxes(title_text="km/h", row=1, col=1)
    fig.update_yaxes(title_text="rpm", row=1, col=2)
    fig.update_yaxes(title_text="g", row=2, col=1)
    fig.update_yaxes(title_text="gear", dtick=1, row=2, col=2)
    fig.update_xaxes(title_text="time [s]")
    fig.update_layout(height=620, margin=dict(t=40, b=10), legend=dict(orientation="h", y=1.08))
    st.plotly_chart(fig, width="stretch")

    limited_time = M["t"][M["limited"]]
    if len(limited_time):
        st.info(f"🛞 Wheelspin: the tyres limit acceleration for the first "
                f"{limited_time.max():.1f} s. More power won't help there, but more grip "
                f"(μ), more weight on the driven wheels, or AWD will.")

with tab_force:
    v_top = max(M["vmax"], S["vmax"])
    fig = go.Figure()
    for g in range(modified.num_gears):
        v = np.linspace(modified.speed_from_rpm(modified.idle_rpm, g),
                        modified.speed_from_rpm(modified.redline_rpm, g), 200)
        fig.add_trace(go.Scatter(x=v * 3.6, y=modified.tractive_force(v, g) / 1000,
                                 name=f"Gear {g + 1}", line=dict(width=2.5,
                                 color=GEAR_COLORS[g % len(GEAR_COLORS)])))
    va = np.linspace(0, v_top * 1.15, 300) / 3.6
    fig.add_trace(go.Scatter(x=va * 3.6, y=modified.resistance(va) / 1000, name="Road resistance",
                             line=dict(color="black", dash="dash", width=2)))
    fig.add_hline(y=modified.traction_limit(0, 0) / 1000, line_dash="dashdot", line_color="#d97706",
                  annotation_text="tyre grip limit", annotation_position="top right")
    fig.add_vline(x=M["vmax"], line_dash="dot", line_color="gray",
                  annotation_text=f"top speed {M['vmax']:.0f} km/h")
    fig.update_layout(height=520, xaxis_title="speed [km/h]", yaxis_title="force at wheels [kN]",
                      margin=dict(t=30))
    st.plotly_chart(fig, width="stretch")
    st.markdown(
        "Each curve is the force the engine can push through the wheels in that gear. "
        "Where a gear curve sits **above the orange line**, the engine is stronger than the tyres "
        "can use, so the car is grip-limited. Top speed is where the last curve meets the dashed "
        f"resistance line. **Top speed is {M['vmax_limit']}-limited in gear {M['vmax_gear']}.**")

with tab_engine:
    c1, c2 = st.columns([3, 2])
    rpm = np.linspace(modified.torque_rpm[0], modified.redline_rpm, 300)
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    fig.add_trace(go.Scatter(x=rpm, y=modified.engine_torque(rpm), name="Torque [Nm]",
                             line=dict(color="#2563eb", width=3)), secondary_y=False)
    fig.add_trace(go.Scatter(x=rpm, y=modified.engine_power_kw(rpm), name="Power [kW]",
                             line=dict(color="#dc2626", width=3)), secondary_y=True)
    fig.update_yaxes(title_text="Torque [Nm]", secondary_y=False)
    fig.update_yaxes(title_text="Power [kW]", secondary_y=True)
    fig.update_layout(height=420, xaxis_title="rpm", title="Engine curves",
                      legend=dict(orientation="h", y=-0.2))
    c1.plotly_chart(fig, width="stretch")

    peak_kw = float(np.max(modified.engine_power_kw(rpm)))
    c2.metric("Peak power", f"{peak_kw:.0f} kW ({peak_kw * 1.341:.0f} hp)")
    c2.metric("Power-to-weight", f"{peak_kw / (modified.mass_kg / 1000):.0f} kW/tonne")
    shifts = optimal_shift_rpms(modified)
    c2.dataframe(pd.DataFrame({
        "Gear": range(1, modified.num_gears + 1),
        "Ratio": modified.gear_ratios,
        "Speed at redline [km/h]": [round(s) for s in gear_max_speeds(modified)],
        "Best upshift [rpm]": [f"{s:.0f}" for s in shifts] + ["top gear"],
    }), hide_index=True, width="stretch")

with tab_sweep:
    st.markdown("Pick one design parameter and see how it changes 0–100 km/h time. "
                "All other settings stay as in the sidebar.")
    options = {
        "Final drive ratio": ("final_drive", 2.8, 5.5),
        "Mass [kg]": ("mass_kg", max(500, mass - 400), mass + 400),
        "Tyre grip μ": ("tyre_mu", 0.6, 1.6),
        "Shift rpm": ("shift_rpm", max(3000, redline - 2500), redline),
        "Drag coefficient": ("drag_coefficient", 0.2, 0.5),
    }
    c1, c2 = st.columns([2, 1])
    choice = c1.selectbox("Parameter", list(options))
    steps = c2.slider("Points", 10, 40, 25)
    key, lo, hi = options[choice]
    sweep_id = json.dumps([choice, steps, mod_params])
    if st.button("▶ Run sweep", type="primary"):
        values = np.linspace(lo, hi, steps)
        times = []
        progress = st.progress(0.0)
        for i, val in enumerate(values):
            p = dict(mod_params)
            p[key] = float(val)
            times.append(run_sim(json.dumps(p))["t100"])
            progress.progress((i + 1) / steps)
        progress.empty()
        st.session_state["sweep"] = (sweep_id, values,
                                     np.array([np.nan if t is None else t for t in times]))
    saved = st.session_state.get("sweep")
    if not saved or saved[0] != sweep_id:
        st.info("Press **Run sweep** to simulate the car across the whole range.")
    else:
        _, values, times = saved
        fig = go.Figure(go.Scatter(x=values, y=times, mode="lines+markers",
                                   line=dict(color=MOD_COLOR, width=2.5)))
        fig.add_vline(x=mod_params[key], line_dash="dash", line_color="#dc2626",
                      annotation_text="current")
        if np.isfinite(times).any():
            best = int(np.nanargmin(times))
            fig.add_trace(go.Scatter(x=[values[best]], y=[times[best]], mode="markers",
                                     marker=dict(symbol="star", size=18, color="#d97706"),
                                     name=f"fastest: {times[best]:.2f} s"))
        fig.update_layout(height=450, xaxis_title=choice, yaxis_title="0–100 km/h [s]",
                          showlegend=True, margin=dict(t=30))
        st.plotly_chart(fig, width="stretch")
        if key == "final_drive":
            st.caption("Notice the jumps: they happen when a gear starts or stops reaching 100 km/h, "
                       "which adds or removes a gear change.")

with tab_about:
    st.markdown(r"""
### The model
A time-stepping simulation of a full-throttle standing start (semi-implicit Euler, Δt = 2 ms).

**Drive force at the wheels** in gear $n$:
$$F_{drive} = \frac{T_{engine}(\omega)\, i_n\, i_{fd}\, \eta}{r_{wheel}}$$

**Road resistance:**
$$F_{res} = \tfrac{1}{2}\rho C_d A v^2 + C_{rr} m g$$

**Equivalent mass**, because the engine and wheels must also spin up:
$$m_{eff} = m + \frac{I_{engine}(i_n i_{fd})^2\eta + 4 I_{wheel}}{r^2}$$

**Traction limit with weight transfer**: under acceleration, load moves to the rear axle
(helping RWD, hurting FWD):
$$F_{max} = \mu\left(W_{driven} \pm \frac{m h}{L}a\right)$$

**Equation of motion:**
$$m_{eff}\frac{dv}{dt} = \min(F_{drive}, F_{max}) - F_{res}$$

### Limitations
Straight line only. No tyre slip curve, no clutch-slip energy, a torque curve approximated from
published peak values, and constant air density. Top speed is usually over-predicted because
real high-speed drag is higher than $C_d A$ alone suggests. See the GitHub README for the
full validation against Toyota and Car and Driver data.

---
Built by **Aaryan Jaithalia**, Mechanical Engineering, BML Munjal University ·
[Source code on GitHub](https://github.com/aaryanjaithalia25mec-beep/vehicle-dynamics-simulator)
""")
