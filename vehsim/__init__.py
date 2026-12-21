"""Vehicle longitudinal dynamics simulator."""

from .vehicle import Vehicle
from .simulate import simulate, RunResult
from .performance import top_speed, gear_max_speeds, optimal_shift_rpms
from .plotting import plot_run, plot_tractive_effort, plot_comparison, plot_sweep

__all__ = ["Vehicle", "simulate", "RunResult", "top_speed", "gear_max_speeds",
           "optimal_shift_rpms", "plot_run", "plot_tractive_effort",
           "plot_comparison", "plot_sweep"]
__version__ = "1.0.0"
