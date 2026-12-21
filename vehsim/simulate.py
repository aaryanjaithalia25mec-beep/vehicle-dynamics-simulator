"""Straight-line full-throttle acceleration simulation."""

from dataclasses import dataclass
import math

import numpy as np

from .vehicle import Vehicle

QUARTER_MILE_M = 402.336


@dataclass
class RunResult:
    vehicle: Vehicle
    t: np.ndarray        # s
    x: np.ndarray        # m
    v: np.ndarray        # m/s
    a: np.ndarray        # m/s^2
    rpm: np.ndarray
    gear: np.ndarray     # 1-based gear number
    traction_limited: np.ndarray
    shift_times: list

    # ---------- derived metrics ----------
    def time_to_speed(self, kmh: float):
        v_target = kmh / 3.6
        if self.v.max() < v_target:
            return None
        i = np.argmax(self.v >= v_target)
        # linear interpolation between samples
        return float(np.interp(v_target, self.v[i - 1:i + 1], self.t[i - 1:i + 1]))

    def time_between(self, kmh_from: float, kmh_to: float):
        a, b = self.time_to_speed(kmh_from), self.time_to_speed(kmh_to)
        return None if a is None or b is None else b - a

    def quarter_mile(self):
        if self.x.max() < QUARTER_MILE_M:
            return None, None
        i = np.argmax(self.x >= QUARTER_MILE_M)
        t = float(np.interp(QUARTER_MILE_M, self.x[i - 1:i + 1], self.t[i - 1:i + 1]))
        v = float(np.interp(QUARTER_MILE_M, self.x[i - 1:i + 1], self.v[i - 1:i + 1]))
        return t, v * 3.6

    def summary(self) -> str:
        def fmt(val, unit="s"):
            return "  n/a" if val is None else f"{val:5.2f} {unit}"
        qm_t, qm_v = self.quarter_mile()
        lines = [f"=== {self.vehicle.name} ===",
                 f"0-60 km/h        {fmt(self.time_to_speed(60))}",
                 f"0-100 km/h       {fmt(self.time_to_speed(100))}",
                 f"0-160 km/h       {fmt(self.time_to_speed(160))}",
                 f"80-120 km/h      {fmt(self.time_between(80, 120))}",
                 f"Quarter mile     {fmt(qm_t)}" + (f" @ {qm_v:.0f} km/h" if qm_v else ""),
                 f"Max speed in run {self.v.max() * 3.6:6.1f} km/h"]
        return "\n".join(lines)


def simulate(vehicle: Vehicle, duration: float = 40.0, dt: float = 0.002) -> RunResult:
    """Full-throttle standing-start run.

    Model:
      - launch: clutch slips, engine held at launch_rpm until wheels catch up
      - drive force = engine torque x overall ratio x efficiency / wheel radius,
        capped by the tyre traction limit (with load transfer)
      - shifts at shift_rpm with zero drive force for shift_time_s
      - resistance = aerodynamic drag + rolling resistance
      - rotating inertia of engine and wheels added as equivalent mass
      - semi-implicit Euler integration
    """
    veh = vehicle
    n = int(duration / dt) + 1
    t = np.zeros(n); x = np.zeros(n); v = np.zeros(n); a = np.zeros(n)
    rpm = np.zeros(n); gear_log = np.zeros(n, dtype=int); limited = np.zeros(n, dtype=bool)

    gear = 0
    shift_timer = 0.0
    shift_times = []
    two_pi_60 = 2 * math.pi / 60

    for i in range(n):
        speed = v[i - 1] if i else 0.0
        pos = x[i - 1] if i else 0.0

        wheel_rpm = speed / veh.wheel_radius_m * veh.overall_ratio(gear) / two_pi_60

        # upshift when reaching shift rpm
        if (shift_timer <= 0 and gear < veh.num_gears - 1 and wheel_rpm >= veh.shift_rpm):
            gear += 1
            shift_timer = veh.shift_time_s
            shift_times.append(i * dt)
            wheel_rpm = speed / veh.wheel_radius_m * veh.overall_ratio(gear) / two_pi_60

        if gear == 0 and wheel_rpm < veh.launch_rpm:
            engine_rpm = veh.launch_rpm          # clutch slipping
        else:
            engine_rpm = max(wheel_rpm, veh.idle_rpm)

        resistance = float(veh.resistance(speed)) if speed > 0 else 0.0
        if shift_timer > 0:
            drive = 0.0
            shift_timer -= dt
        else:
            drive = float(veh.engine_torque(engine_rpm)) * veh.overall_ratio(gear) \
                * veh.drivetrain_efficiency / veh.wheel_radius_m
        cap = veh.traction_limit(resistance, gear)
        is_limited = drive > cap
        drive = min(drive, cap)

        accel = (drive - resistance) / veh.effective_mass(gear)
        if speed <= 0 and accel < 0:
            accel = 0.0

        new_v = max(speed + accel * dt, 0.0)
        t[i] = i * dt
        v[i] = new_v
        x[i] = pos + new_v * dt
        a[i] = accel
        rpm[i] = engine_rpm
        gear_log[i] = gear + 1
        limited[i] = is_limited

    return RunResult(veh, t, x, v, a, rpm, gear_log, limited, shift_times)
