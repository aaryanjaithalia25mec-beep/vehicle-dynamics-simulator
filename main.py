"""Command-line interface.

Examples:
    python main.py run cars/toyota_gr86_mt.json
    python main.py compare cars/toyota_gr86_mt.json cars/generic_hatchback.json
    python main.py sweep cars/toyota_gr86_mt.json --param final_drive --start 3.3 --stop 5.2
    python main.py sweep cars/toyota_gr86_mt.json --param mass_kg --start 1100 --stop 1500
"""

import argparse
import os

import numpy as np

from vehsim import (Vehicle, simulate, top_speed, gear_max_speeds, optimal_shift_rpms,
                    plot_run, plot_tractive_effort, plot_comparison, plot_sweep)


def slug(name: str) -> str:
    s = "".join(c if c.isalnum() else "_" for c in name.lower())
    while "__" in s:
        s = s.replace("__", "_")
    return s.strip("_")


def cmd_run(args):
    veh = Vehicle.from_json(args.car)
    run = simulate(veh)
    print(run.summary())

    vmax, gear, limit = top_speed(veh)
    print(f"Top speed        {vmax:6.1f} km/h in gear {gear} ({limit}-limited)")
    print("\nSpeed at redline per gear:")
    for i, s in enumerate(gear_max_speeds(veh), 1):
        print(f"  gear {i}: {s:6.1f} km/h")
    print("Optimal upshift rpm:", ", ".join(f"{r:.0f}" for r in optimal_shift_rpms(veh)))

    ref = veh.reference or {}
    if "zero_to_100_s" in ref:
        sim = run.time_to_speed(100)
        print(f"\nValidation: 0-100 km/h simulated {sim:.2f} s vs reference {ref['zero_to_100_s']} s "
              f"({(sim / ref['zero_to_100_s'] - 1) * 100:+.1f} %)")

    base = os.path.join(args.out, slug(veh.name))
    plot_run(run, base + "_run.png", show=args.show)
    plot_tractive_effort(veh, base + "_tractive_effort.png", show=args.show)
    print(f"\nSaved plots to {args.out}/")


def cmd_compare(args):
    runs = [simulate(Vehicle.from_json(p)) for p in args.cars]
    for r in runs:
        print(r.summary(), "\n")
    path = os.path.join(args.out, "comparison.png")
    plot_comparison(runs, path, show=args.show)
    print(f"Saved {path}")


def cmd_sweep(args):
    veh = Vehicle.from_json(args.car)
    if not hasattr(veh, args.param):
        raise SystemExit(f"Unknown parameter '{args.param}'")
    baseline = getattr(veh, args.param)
    if not isinstance(baseline, (int, float)):
        raise SystemExit(f"Parameter '{args.param}' is not a number")
    values = np.linspace(args.start, args.stop, args.steps)
    times = []
    for val in values:
        t = simulate(veh.modified(**{args.param: float(val)})).time_to_speed(100)
        times.append(np.nan if t is None else t)
        print(f"{args.param} = {val:8.3f}  ->  0-100 km/h = {times[-1]:.2f} s")
    path = os.path.join(args.out, f"{slug(veh.name)}_sweep_{args.param}.png")
    plot_sweep(values, np.array(times), args.param, baseline,
               title=f"{veh.name}: effect of {args.param} on 0-100 km/h", filename=path, show=args.show)
    print(f"Saved {path}")


def main():
    parser = argparse.ArgumentParser(description="Vehicle longitudinal dynamics simulator")
    parser.add_argument("--out", default="output", help="folder for plots")
    parser.add_argument("--show", action="store_true", help="open plot windows")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("run", help="simulate one car")
    p.add_argument("car", help="path to car JSON file")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("compare", help="compare several cars")
    p.add_argument("cars", nargs="+")
    p.set_defaults(func=cmd_compare)

    p = sub.add_parser("sweep", help="vary one parameter and plot 0-100 time")
    p.add_argument("car")
    p.add_argument("--param", required=True, help="e.g. final_drive, mass_kg, tyre_mu, shift_rpm")
    p.add_argument("--start", type=float, required=True)
    p.add_argument("--stop", type=float, required=True)
    p.add_argument("--steps", type=int, default=20)
    p.set_defaults(func=cmd_sweep)

    args = parser.parse_args()
    os.makedirs(args.out, exist_ok=True)
    args.func(args)


if __name__ == "__main__":
    main()
