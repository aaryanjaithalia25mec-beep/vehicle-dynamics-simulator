"""Plots: acceleration run, tractive-effort diagram, comparisons and sweeps."""

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .vehicle import Vehicle
from .simulate import RunResult
from .performance import top_speed

PALETTE = ["#2563eb", "#dc2626", "#16a34a", "#d97706", "#7c3aed", "#0891b2", "#db2777"]


def _finish(fig, filename, show):
    fig.tight_layout()
    if filename:
        fig.savefig(filename, dpi=130)
    if show:
        plt.show()
    plt.close(fig)


def plot_run(run: RunResult, filename=None, show=False, t_max=None):
    """Speed, rpm, acceleration and gear vs time for one run."""
    t_max = t_max or min(run.t[-1], (run.time_to_speed(160) or 20) * 1.3)
    m = run.t <= t_max
    fig, axes = plt.subplots(2, 2, figsize=(12, 8))
    ax_v, ax_rpm, ax_a, ax_x = axes.flat

    ax_v.plot(run.t[m], run.v[m] * 3.6, color=PALETTE[0], lw=2)
    t100 = run.time_to_speed(100)
    if t100:
        ax_v.axhline(100, color="gray", ls=":", lw=1)
        ax_v.axvline(t100, color="gray", ls=":", lw=1)
        ax_v.annotate(f"0-100 km/h: {t100:.2f} s", (t100, 100), xytext=(10, -25),
                      textcoords="offset points", fontsize=10, weight="bold")
    ax_v.set_ylabel("Speed [km/h]"); ax_v.set_title("Speed")

    ax_rpm.plot(run.t[m], run.rpm[m], color=PALETTE[1], lw=1.5)
    ax_rpm.axhline(run.vehicle.redline_rpm, color="black", ls="--", lw=1, label="redline")
    ax_rpm.set_ylabel("Engine speed [rpm]"); ax_rpm.set_title("Engine rpm (sawtooth = gear shifts)")
    ax_rpm.legend(loc="lower right")

    ax_a.plot(run.t[m], run.a[m] / 9.81, color=PALETTE[2], lw=1.5)
    lim = m & run.traction_limited
    if lim.any():
        ax_a.fill_between(run.t[m], 0, run.a[m] / 9.81, where=run.traction_limited[m],
                          color=PALETTE[3], alpha=0.3, label="traction-limited (wheelspin)")
        ax_a.legend(loc="upper right")
    ax_a.set_ylabel("Acceleration [g]"); ax_a.set_title("Longitudinal acceleration")

    ax_x.plot(run.t[m], run.gear[m], color=PALETTE[4], lw=2, drawstyle="steps-post")
    ax_x.set_ylabel("Gear"); ax_x.set_title("Gear selected")
    ax_x.set_yticks(range(1, run.vehicle.num_gears + 1))

    for ax in axes.flat:
        ax.set_xlabel("Time [s]")
        ax.grid(alpha=0.3)
    fig.suptitle(f"{run.vehicle.name}: full-throttle acceleration run", fontsize=14)
    _finish(fig, filename, show)


def plot_tractive_effort(vehicle: Vehicle, filename=None, show=False):
    """Classic tractive effort diagram: wheel force per gear vs road resistance."""
    fig, ax = plt.subplots(figsize=(11, 6))
    v_top, gear_top, _ = top_speed(vehicle)
    v_axis = np.linspace(0, max(v_top * 1.15, 50), 500) / 3.6

    for g in range(vehicle.num_gears):
        v = np.linspace(vehicle.speed_from_rpm(vehicle.idle_rpm, g),
                        vehicle.speed_from_rpm(vehicle.redline_rpm, g), 300)
        ax.plot(v * 3.6, vehicle.tractive_force(v, g) / 1000, lw=2.2,
                color=PALETTE[g % len(PALETTE)], label=f"Gear {g + 1}")

    ax.plot(v_axis * 3.6, vehicle.resistance(v_axis) / 1000, "k--", lw=2,
            label="Road resistance (drag + rolling)")
    ax.axvline(v_top, color="gray", ls=":", lw=1)
    ax.annotate(f"Top speed\n{v_top:.0f} km/h", (v_top, 0.3), xytext=(6, 0),
                textcoords="offset points", fontsize=10)

    traction = vehicle.traction_limit(0, 0) / 1000
    ax.axhline(traction, color=PALETTE[3], ls="-.", lw=1.2, label="Tyre grip limit (static)")

    ax.set_xlabel("Vehicle speed [km/h]")
    ax.set_ylabel("Force at wheels [kN]")
    ax.set_title(f"{vehicle.name}: tractive effort diagram")
    ax.grid(alpha=0.3)
    ax.legend()
    ax.set_ylim(0, None)
    _finish(fig, filename, show)


def plot_comparison(runs, filename=None, show=False):
    """Speed vs time for several vehicles."""
    fig, ax = plt.subplots(figsize=(10, 6))
    t_end = max((r.time_to_speed(140) or 30) for r in runs) * 1.15
    for i, r in enumerate(runs):
        m = r.t <= t_end
        t100 = r.time_to_speed(100)
        label = r.vehicle.name + (f"  (0-100: {t100:.1f} s)" if t100 else "")
        ax.plot(r.t[m], r.v[m] * 3.6, lw=2.2, color=PALETTE[i % len(PALETTE)], label=label)
    ax.axhline(100, color="gray", ls=":", lw=1)
    ax.set_xlabel("Time [s]"); ax.set_ylabel("Speed [km/h]")
    ax.set_title("Acceleration comparison")
    ax.grid(alpha=0.3); ax.legend()
    _finish(fig, filename, show)


def plot_sweep(values, times, param_label, baseline=None, title=None, filename=None, show=False):
    """0-100 time vs one design parameter."""
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.plot(values, times, "o-", color=PALETTE[0], lw=2, ms=5)
    if baseline is not None:
        ax.axvline(baseline, color=PALETTE[1], ls="--", lw=1.3, label=f"stock value ({baseline:g})")
        ax.legend()
    best = int(np.nanargmin(times))
    ax.plot(values[best], times[best], "*", color=PALETTE[3], ms=16)
    ax.annotate(f"fastest: {times[best]:.2f} s @ {values[best]:.2f}", (values[best], times[best]),
                xytext=(10, 12), textcoords="offset points", fontsize=10)
    ax.set_xlabel(param_label); ax.set_ylabel("0-100 km/h time [s]")
    ax.set_title(title or f"0-100 km/h time vs {param_label}")
    ax.grid(alpha=0.3)
    _finish(fig, filename, show)
