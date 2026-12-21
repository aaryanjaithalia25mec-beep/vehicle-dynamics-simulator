"""Steady-state performance: top speed, gear speeds and optimal shift points."""

import numpy as np

from .vehicle import Vehicle


def top_speed(vehicle: Vehicle, v_max: float = 150.0, step: float = 0.01):
    """Highest speed [km/h] where available drive force still exceeds resistance.

    Returns (speed_kmh, limiting_gear, limit_type) where limit_type is
    "drag" (power-limited) or "rev" (hit the rev limiter in top gear).
    """
    v = np.arange(0.5, v_max, step)
    best_force = np.full_like(v, -np.inf)
    best_gear = np.zeros_like(v, dtype=int)
    for g in range(vehicle.num_gears):
        f = vehicle.tractive_force(v, g)
        better = f > best_force
        best_force[better] = f[better]
        best_gear[better] = g + 1
    surplus = best_force - vehicle.resistance(v)
    negative = np.where(surplus < 0)[0]
    idx = negative[0] - 1 if len(negative) else len(v) - 1
    gear = int(best_gear[idx])
    rev_limited_speed = vehicle.speed_from_rpm(vehicle.redline_rpm, gear - 1)
    limit_type = "rev" if abs(v[idx] - rev_limited_speed) < 0.5 else "drag"
    return float(v[idx] * 3.6), gear, limit_type


def gear_max_speeds(vehicle: Vehicle):
    """Speed [km/h] at redline in each gear."""
    return [float(vehicle.speed_from_rpm(vehicle.redline_rpm, g) * 3.6)
            for g in range(vehicle.num_gears)]


def optimal_shift_rpms(vehicle: Vehicle):
    """Best upshift rpm for each gear (except top gear).

    The fastest acceleration comes from always being in the gear with the
    highest wheel force. So the ideal upshift happens where the tractive force
    curves of gear n and gear n+1 cross. If they never cross before redline,
    the best choice is to rev to the limiter.
    """
    result = []
    for g in range(vehicle.num_gears - 1):
        v = np.linspace(vehicle.speed_from_rpm(vehicle.idle_rpm, g),
                        vehicle.speed_from_rpm(vehicle.redline_rpm, g), 2000)
        rpm_next = vehicle.rpm_from_speed(v, g + 1)
        valid = rpm_next >= vehicle.idle_rpm
        diff = vehicle.tractive_force(v, g) - vehicle.tractive_force(v, g + 1)
        crossing = np.where(valid & (diff < 0))[0]
        if len(crossing):
            result.append(round(float(vehicle.rpm_from_speed(v[crossing[0]], g))))
        else:
            result.append(float(vehicle.redline_rpm))
    return result
