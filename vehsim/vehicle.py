"""Vehicle model: parameters, engine map, drivetrain and road loads."""

from dataclasses import dataclass, field, replace
from typing import List
import json
import math

import numpy as np

G = 9.81          # m/s^2
RHO_AIR = 1.2     # kg/m^3 at ~20 C, sea level


@dataclass
class Vehicle:
    name: str
    mass_kg: float
    drag_coefficient: float
    frontal_area_m2: float
    rolling_resistance: float
    wheel_radius_m: float
    gear_ratios: List[float]
    final_drive: float
    torque_rpm: List[float]
    torque_nm: List[float]
    redline_rpm: float
    shift_rpm: float
    drivetrain: str = "RWD"            # RWD, FWD or AWD
    front_weight_fraction: float = 0.55
    wheelbase_m: float = 2.6
    cg_height_m: float = 0.5
    tyre_mu: float = 1.0
    drivetrain_efficiency: float = 0.9
    engine_inertia_kgm2: float = 0.1
    wheel_inertia_kgm2: float = 1.0    # per wheel
    idle_rpm: float = 800
    launch_rpm: float = 3000
    shift_time_s: float = 0.3
    driver_kg: float = 75
    reference: dict = field(default_factory=dict)
    notes: str = ""

    def __post_init__(self):
        self.drivetrain = self.drivetrain.upper()
        if self.drivetrain not in ("RWD", "FWD", "AWD"):
            raise ValueError("drivetrain must be RWD, FWD or AWD")
        if len(self.torque_rpm) != len(self.torque_nm):
            raise ValueError("torque curve rpm and torque lists must be the same length")
        if list(self.torque_rpm) != sorted(self.torque_rpm):
            raise ValueError("torque curve rpm values must be increasing")

    # ---------- loading ----------
    @classmethod
    def from_json(cls, path: str) -> "Vehicle":
        with open(path) as f:
            d = json.load(f)
        curve = d.pop("torque_curve")
        d["torque_rpm"] = curve["rpm"]
        d["torque_nm"] = curve["torque"]
        return cls(**d)

    def modified(self, **changes) -> "Vehicle":
        """Copy of the vehicle with some parameters changed (for what-if studies)."""
        return replace(self, **changes)

    # ---------- basic properties ----------
    @property
    def total_mass(self) -> float:
        return self.mass_kg + self.driver_kg

    @property
    def num_gears(self) -> int:
        return len(self.gear_ratios)

    def overall_ratio(self, gear: int) -> float:
        """Gear ratio x final drive for gear index 0..n-1."""
        return self.gear_ratios[gear] * self.final_drive

    # ---------- engine ----------
    def engine_torque(self, rpm):
        """Full-throttle torque [Nm], linear interpolation; zero above redline."""
        rpm = np.asarray(rpm, dtype=float)
        torque = np.interp(rpm, self.torque_rpm, self.torque_nm)
        return np.where(rpm > self.redline_rpm + 1e-6, 0.0, torque)

    def engine_power_kw(self, rpm):
        return self.engine_torque(rpm) * np.asarray(rpm) * 2 * math.pi / 60 / 1000

    # ---------- drivetrain kinematics ----------
    def rpm_from_speed(self, v, gear: int):
        """Engine rpm for road speed v [m/s] in a gear (no clutch slip)."""
        return np.asarray(v) / self.wheel_radius_m * self.overall_ratio(gear) * 60 / (2 * math.pi)

    def speed_from_rpm(self, rpm, gear: int):
        return np.asarray(rpm) * 2 * math.pi / 60 * self.wheel_radius_m / self.overall_ratio(gear)

    def tractive_force(self, v, gear: int):
        """Wheel force at full throttle [N] in a gear (not traction-limited)."""
        rpm = np.maximum(self.rpm_from_speed(v, gear), self.idle_rpm)
        return (self.engine_torque(rpm) * self.overall_ratio(gear)
                * self.drivetrain_efficiency / self.wheel_radius_m)

    def effective_mass(self, gear: int) -> float:
        """Mass plus equivalent mass of rotating parts (engine and wheels)."""
        r2 = self.wheel_radius_m ** 2
        engine = self.engine_inertia_kgm2 * self.overall_ratio(gear) ** 2 * self.drivetrain_efficiency
        wheels = 4 * self.wheel_inertia_kgm2
        return self.total_mass + (engine + wheels) / r2

    # ---------- road loads ----------
    def aero_drag(self, v):
        return 0.5 * RHO_AIR * self.drag_coefficient * self.frontal_area_m2 * np.asarray(v) ** 2

    def rolling_force(self, v=None):
        return self.rolling_resistance * self.total_mass * G

    def resistance(self, v):
        return self.aero_drag(v) + self.rolling_force()

    # ---------- traction limit ----------
    def traction_limit(self, resistance: float, gear: int) -> float:
        """Largest drive force the driven tyres can transmit [N].

        Includes longitudinal load transfer: under acceleration, load moves to
        the rear axle (helping RWD, hurting FWD). Because load transfer depends
        on the acceleration, which depends on the drive force, the limit is
        solved in closed form:
            F = mu * (W_axle +/- m*h/L * a),   a = (F - R) / m_eff
        """
        m, me = self.total_mass, self.effective_mass(gear)
        mu, h, L = self.tyre_mu, self.cg_height_m, self.wheelbase_m
        if self.drivetrain == "AWD":
            return mu * m * G
        if self.drivetrain == "RWD":
            static, sign = m * G * (1 - self.front_weight_fraction), +1
        else:
            static, sign = m * G * self.front_weight_fraction, -1
        k = sign * m * h / (L * me)
        denominator = 1 - mu * k
        if denominator <= 0:
            # so much grip that all weight would move to the driven (rear) axle
            return mu * m * G
        force = mu * (static - k * resistance) / denominator
        return float(min(max(force, 0.0), mu * m * G))
