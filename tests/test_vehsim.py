import os
import sys

import numpy as np
import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from vehsim import Vehicle, simulate, top_speed, gear_max_speeds, optimal_shift_rpms

GR86 = os.path.join(ROOT, "cars", "toyota_gr86_mt.json")
HATCH = os.path.join(ROOT, "cars", "generic_hatchback.json")


def simple_car(**kw):
    """Idealised car: flat torque, one gear, no losses, unlimited grip."""
    params = dict(name="test", mass_kg=1000, driver_kg=0, drag_coefficient=0.0,
                  frontal_area_m2=2.0, rolling_resistance=0.0, wheel_radius_m=0.3,
                  gear_ratios=[1.0], final_drive=3.0,
                  torque_rpm=[0, 20000], torque_nm=[200, 200],
                  redline_rpm=20000, shift_rpm=19000, tyre_mu=100,
                  drivetrain_efficiency=1.0, engine_inertia_kgm2=0.0,
                  wheel_inertia_kgm2=0.0, launch_rpm=0, idle_rpm=0, shift_time_s=0)
    params.update(kw)
    return Vehicle(**params)


def test_constant_force_matches_newtons_second_law():
    car = simple_car()
    run = simulate(car, duration=5, dt=0.001)
    force = 200 * 3.0 / 0.3          # 2000 N
    expected_v = force / 1000 * 5     # v = (F/m) t
    assert run.v[-1] == pytest.approx(expected_v, rel=1e-3)


def test_drag_only_top_speed_from_force_balance():
    car = simple_car(drag_coefficient=0.3)
    vmax_kmh, _, limit = top_speed(car)
    force = 200 * 3.0 / 0.3
    expected = np.sqrt(force / (0.5 * 1.2 * 0.3 * 2.0)) * 3.6
    assert vmax_kmh == pytest.approx(expected, rel=1e-3)
    assert limit == "drag"


def test_traction_limit_caps_acceleration():
    # 2000 N of drive force but only 0.1 * m * g = 981 N of grip
    car = simple_car(tyre_mu=0.1, drivetrain="AWD")
    run = simulate(car, duration=2)
    assert run.a.max() <= 0.1 * 9.81 + 1e-9
    assert run.traction_limited.any()


def test_rear_wheel_drive_gains_grip_under_acceleration():
    rwd = simple_car(tyre_mu=1.0, drivetrain="RWD", front_weight_fraction=0.5, cg_height_m=0.5)
    fwd = simple_car(tyre_mu=1.0, drivetrain="FWD", front_weight_fraction=0.5, cg_height_m=0.5)
    assert rwd.traction_limit(0, 0) > fwd.traction_limit(0, 0)


def test_rpm_never_exceeds_redline():
    run = simulate(Vehicle.from_json(GR86), duration=30)
    veh = run.vehicle
    assert run.rpm.max() <= veh.redline_rpm + 50


def test_gears_only_go_up_and_all_are_used():
    run = simulate(Vehicle.from_json(GR86), duration=60)
    assert np.all(np.diff(run.gear) >= 0)
    assert run.gear.max() == run.vehicle.num_gears


def test_heavier_car_is_slower():
    car = Vehicle.from_json(GR86)
    t_light = simulate(car).time_to_speed(100)
    t_heavy = simulate(car.modified(mass_kg=car.mass_kg + 200)).time_to_speed(100)
    assert t_heavy > t_light


def test_gr86_within_ten_percent_of_toyota_figure():
    car = Vehicle.from_json(GR86)
    t = simulate(car).time_to_speed(100)
    assert t == pytest.approx(car.reference["zero_to_100_s"], rel=0.10)


def test_gear_speeds_increase():
    speeds = gear_max_speeds(Vehicle.from_json(HATCH))
    assert speeds == sorted(speeds)


def test_shift_points_within_rev_range():
    car = Vehicle.from_json(GR86)
    for rpm in optimal_shift_rpms(car):
        assert car.idle_rpm <= rpm <= car.redline_rpm


def test_bad_drivetrain_rejected():
    with pytest.raises(ValueError):
        simple_car(drivetrain="4WD-ish")
