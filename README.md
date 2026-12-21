# Vehicle Dynamics Simulator

A Python simulator for a car's **straight-line performance**: 0–100 km/h, quarter mile, in-gear acceleration and top speed. It models the engine torque curve, gearbox, tyre grip with weight transfer, aerodynamic drag, rolling resistance and rotating inertia. Cars are defined in simple JSON files, so you can add any vehicle or run "what-if" design studies.

The main example is the **Toyota GR86 (6-speed manual)**, built from Toyota's published specifications and checked against official and independently measured performance.

## 🌐 Try it in your browser

**Live app: _link coming soon_**: pick a car, change its mass, power, gearing or tyres, and see the result instantly against the stock car.

![Web app](images/web_app.png)

*Above: adding 30 % torque to the GR86 cuts 0–100 km/h by 0.72 s, but 0–60 km/h by only 0.03 s, because the car is already wheelspin-limited in first gear.*

Run it locally with `streamlit run app.py`.

![GR86 acceleration run](images/toyota_gr86_6mt_run.png)

## Features

- Time-stepping simulation of a full-throttle standing start
- Engine torque curve (interpolated), gear ratios, final drive, drivetrain losses
- Clutch-slip launch and gear shifts that take time
- **Tyre traction limit with longitudinal load transfer**, so RWD, FWD and AWD behave differently
- Aerodynamic drag and rolling resistance
- Rotating inertia of the engine and wheels (the "equivalent mass" effect, largest in low gears)
- Results: 0–60, 0–100, 0–160 km/h, 80–120 km/h, quarter mile ET and trap speed, top speed
- Tractive effort diagram, optimal shift points, multi-car comparison
- **Parameter sweeps**: see how final drive, mass, grip, shift rpm etc. change 0–100 time
- **Interactive web app** (Streamlit + Plotly) with stock-vs-modified comparison and live parameter sweeps
- 15 tests, including checks against Newton's second law and force-balance top speed

## Quick start

```bash
git clone https://github.com/aaryanjaithalia25mec-beep/vehicle-dynamics-simulator.git
cd vehicle-dynamics-simulator
pip install -r requirements.txt

python main.py run cars/toyota_gr86_mt.json
python main.py compare cars/toyota_gr86_mt.json cars/generic_hatchback.json
python main.py sweep cars/toyota_gr86_mt.json --param final_drive --start 3.0 --stop 5.5 --steps 26
python main.py sweep cars/toyota_gr86_mt.json --param mass_kg --start 1075 --stop 1475 --steps 9
```

Plots are saved in `output/`.

## Validation: Toyota GR86 6MT

| Metric | Simulated | Real | Source |
|---|---|---|---|
| 0–100 km/h | **6.60 s** | 6.3 s | Toyota UK technical specification |
| Quarter-mile trap speed | **164 km/h** | 163 km/h (101 mph) | Car and Driver test |
| Quarter-mile time | **14.6 s** | 13.9 s* | Car and Driver test |
| Top speed | 272 km/h | 226 km/h | Toyota UK technical specification |

\*Car and Driver times use a 1-foot rollout, which removes roughly 0.3 s compared with a true standing start.

**What this tells us:**
- The trap speed matches almost exactly. At high speed the result depends on engine power, gearing and drag, so those parts of the model are right.
- Acceleration times are about 5% slow. Launch depends on parameters I had to **estimate** (tyre grip, engine rotating inertia, launch technique), and a real driver also gets a little useful wheelspin.
- **Top speed is the model's biggest gap.** With Cd = 0.28 and an estimated 1.97 m² frontal area, the car only needs about 100 kW to hold 226 km/h but makes about 150 kW. Owners on the German autobahn report the car levelling off around 226–229 km/h near 6,000 rpm in 6th. That suggests real high-speed drag is noticeably higher than Cd × A alone predicts (cooling flow, wheels and underbody, an estimated frontal area). An electronic limit is also possible, and I could not confirm either from published data. I've left the drag inputs at their published and estimated values instead of tuning them to hide the gap.

## Engineering insights

### Tractive effort diagram
![Tractive effort](images/toyota_gr86_6mt_tractive_effort.png)

Each coloured curve is the force at the wheels in one gear; the dashed line is road resistance. Where 1st gear sits above the orange line, the engine can make more force than the tyres can use, so the launch is **grip-limited**, not power-limited. The curves never cross before redline, so the fastest strategy is to **shift at redline** in every gear, which the simulator calculates in `optimal_shift_rpms()`.

### Final drive ratio vs 0–100 time
![Final drive sweep](images/toyota_gr86_6mt_sweep_final_drive.png)

The curve is **not smooth**, and that is the interesting part. With the stock 4.10 final drive, 2nd gear runs out at about 98 km/h, so the car must shift into 3rd just before 100. A slightly taller final drive (about 3.9) lets 2nd gear reach 100 km/h, saves a whole shift and cuts about 0.3 s. Much taller gearing gets slower again because there's less force in each gear. Real manufacturers balance this against noise, fuel economy and drivability, not just a 0–100 number.

### Mass vs 0–100 time
![Mass sweep](images/toyota_gr86_6mt_sweep_mass_kg.png)

Every 50 kg adds about 0.09 s to 0–100 km/h for this car.

### Sports car vs hatchback
![Comparison](images/comparison.png)

## The physics

**Drive force at the wheels** in gear $n$:

$$F_{drive} = \frac{T_{engine}(\omega) \cdot i_n \cdot i_{fd} \cdot \eta}{r_{wheel}}$$

**Road resistance:**

$$F_{res} = \tfrac{1}{2}\rho C_d A v^2 + C_{rr} m g$$

**Equivalent mass** (rotating parts must also be accelerated):

$$m_{eff} = m + \frac{I_{engine}(i_n i_{fd})^2 \eta + 4 I_{wheel}}{r_{wheel}^2}$$

**Traction limit with load transfer** (RWD). Under acceleration $a$ the rear axle load rises by $m a h / L$:

$$F_{max} = \mu \left( W_{rear} + \frac{m h}{L} a \right), \qquad a = \frac{F_{max} - F_{res}}{m_{eff}}$$

Both equations are solved together in closed form. FWD gets the opposite sign, so it loses grip under acceleration.

**Equation of motion**, integrated with semi-implicit Euler ($\Delta t$ = 2 ms):

$$m_{eff} \frac{dv}{dt} = \min(F_{drive}, F_{max}) - F_{res}$$

## Adding your own car

Copy `cars/toyota_gr86_mt.json`, change the numbers, and run it. The key fields are mass, drag coefficient, frontal area, wheel radius, gear ratios, final drive and the torque curve (rpm vs Nm).

## Project structure

```
vehicle-dynamics-simulator/
├── vehsim/
│   ├── vehicle.py      # vehicle model: engine, drivetrain, loads, traction
│   ├── simulate.py     # time-stepping acceleration run
│   ├── performance.py  # top speed, gear speeds, optimal shift points
│   └── plotting.py     # all plots
├── cars/               # vehicle definition files (JSON)
├── tests/
├── images/             # plots used in this README
├── app.py              # Streamlit web app
└── main.py             # command-line interface
```

## Limitations and next steps

- Straight line only: no cornering, braking or suspension
- No tyre slip model (grip is a simple friction limit) and no thermal effects
- Torque curve shape is approximated from published peak values, not a dyno sheet
- Planned: braking simulation, fuel consumption over a drive cycle, EV/hybrid powertrain, a Pacejka tyre model

## Data sources

- Toyota UK, GR86 technical specification: gear ratios, final drive, power, torque, 0–100, top speed
- Toyota USA GR86 specifications: curb weight
- Car and Driver instrumented test of the 2022 GR86/BRZ: 0–60 mph, quarter mile

## Author

**Aaryan Jaithalia**, Mechanical Engineering, BML Munjal University

## License

MIT, see [LICENSE](LICENSE).
