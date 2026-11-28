"""Deterministic tuning rules: what to try next and how to judge a result.

Pure functions over plain data, so every decision the guide makes can be tested and explained.
The rules encode docs/fundamentals.md:

- one variable at a time (core first, then memory);
- the measured limiter picks the core move (power -> more offset, curve -> higher cap,
  temperature -> stop raising the core);
- a change is adopted only when `bench.compare` calls it a real improvement;
- a variable is done after a crash, a real regression, two noise results in a row, or its limit.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field, replace

from . import bench
from .gpudb import GpuProfile

CORE, MEM = "core", "mem"
POWER, CURVE, TEMPERATURE = "power", "curve", "temperature"
STABILITY_TESTS = (
    ("vram", "OCCT VRAM test at 90 % of memory for 15-20 min: 0 errors"),
    ("3d", "A 3D load (OCCT 3D or a benchmark loop) for 15-20 min: no crash or artifacts"),
    ("game", "A demanding game for 30+ min: no crash, freeze or artifacts"),
)


@dataclass(frozen=True)
class Params:
    offset: float = 0
    cap: float | None = None
    mem: float = 0

    def describe(self) -> str:
        core = f"core {self.offset:+.0f} MHz" + (f", flat at {self.cap:.0f} MHz" if self.cap else "")
        return f"{core}, memory {self.mem:+.0f} MHz"


@dataclass
class Trial:
    params: Params
    scores: list[float]
    limiter: str | None = None          # POWER | CURVE | TEMPERATURE | None (no load seen)
    clock_mean: float | None = None
    power_mean: float | None = None
    crashed: bool = False
    variable: str | None = None         # CORE | MEM | None for the baseline
    verdict: str | None = None          # better | noise | worse | crash


@dataclass
class TuneState:
    baseline: Trial | None = None
    best: Trial | None = None
    frontier: Trial | None = None       # where the next step starts from
    trials: list[Trial] = field(default_factory=list)
    done_vars: list[str] = field(default_factory=list)
    noise_streak: int = 0
    stability_failures: int = 0

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "TuneState":
        def trial(t):
            return None if t is None else Trial(**{**t, "params": Params(**t["params"])})

        return cls(
            baseline=trial(d.get("baseline")),
            best=trial(d.get("best")),
            frontier=trial(d.get("frontier")),
            trials=[trial(t) for t in d.get("trials", [])],
            done_vars=list(d.get("done_vars", [])),
            noise_streak=d.get("noise_streak", 0),
            stability_failures=d.get("stability_failures", 0),
        )


@dataclass(frozen=True)
class Proposal:
    variable: str
    params: Params
    why: str


def _floor_to(value: float, step: float) -> float:
    return math.floor(value / step) * step


def max_cap(gpu: GpuProfile, state: TuneState) -> float:
    if gpu.max_cap is not None:
        return gpu.max_cap
    clock = state.baseline.clock_mean if state.baseline and state.baseline.clock_mean else 2500
    return _floor_to(clock, 15) + 300


def start(state: TuneState, baseline: Trial) -> None:
    state.baseline = state.best = state.frontier = baseline
    state.trials.append(baseline)


def propose(state: TuneState, gpu: GpuProfile) -> Proposal | None:
    """Next single change to try, or None when tuning is finished."""
    base = state.frontier or state.best
    p = base.params
    notes = []

    if CORE not in state.done_vars:
        if p.cap is None:
            cap = gpu.start_cap or _floor_to(state.baseline.clock_mean or 0, 15)
            if cap:
                return Proposal(CORE, replace(p, offset=gpu.start_offset, cap=cap), (
                    f"First undervolt: run at about {cap:.0f} MHz but stop the curve from climbing to higher "
                    f"voltages (flat at {cap:.0f} MHz, offset {gpu.start_offset:+.0f}). Less voltage means less "
                    "power and heat, and on a power-limited card often a higher sustained clock "
                    "(docs/fundamentals.md §1)."))
        elif base.limiter == TEMPERATURE:
            notes.append("The driver reports thermal slowdown, so a higher core clock would be lost to heat: "
                         "improve airflow or the fan curve before raising the core (fundamentals §3).")
        elif base.limiter == POWER and p.offset + gpu.step_core <= gpu.max_offset:
            new = p.offset + gpu.step_core
            power = f" at {base.power_mean:.0f} W" if base.power_mean else ""
            return Proposal(CORE, replace(p, offset=new), (
                f"The card hits its power limit{power}, so more voltage cannot help; more MHz at the same "
                f"voltage can: core offset {p.offset:+.0f} -> {new:+.0f} MHz, same {p.cap:.0f} MHz cap "
                "(fundamentals §3)."))
        elif base.limiter != POWER and p.cap + gpu.step_core <= max_cap(gpu, state):
            new = p.cap + gpu.step_core
            return Proposal(CORE, replace(p, cap=new), (
                f"The card stays below its power limit and sits at the curve's cap, so there is headroom: "
                f"raise the flat cap {p.cap:.0f} -> {new:.0f} MHz (fundamentals §3)."))
        else:
            notes.append("The core reached the limit set for this GPU model.")

    if MEM not in state.done_vars:
        new = gpu.start_mem if p.mem < gpu.start_mem else p.mem + gpu.step_mem
        if new <= gpu.max_mem:
            first_mem_step = p.mem < gpu.start_mem
            if first_mem_step and CORE in state.done_vars:
                notes.append("Core tuning is done. Next: memory.")
            prefix = " ".join(notes) + " " if notes else ""
            return Proposal(MEM, replace(p, mem=new), prefix + (
                f"Memory offset {p.mem:+.0f} -> {new:+.0f} MHz. Gains are small (~1 FPS per +1000 MHz), and past "
                "its limit memory gets slower before it crashes, so only a measured gain counts "
                "(fundamentals §5)."))
    return None


def evaluate(state: TuneState, trial: Trial, noise_pct: float = bench.DEFAULT_NOISE_PCT) -> bench.Comparison | None:
    """Judge `trial` against the best so far and update the state. Returns the comparison."""
    state.trials.append(trial)
    var = trial.variable
    comparison = None
    if trial.crashed:
        trial.verdict = "crash"
    else:
        comparison = bench.compare(state.best.scores, trial.scores, noise_pct)
        if comparison.real and comparison.diff > 0:
            trial.verdict = "better"
        elif comparison.real:
            trial.verdict = "worse"
        else:
            trial.verdict = "noise"

    if trial.verdict == "better":
        state.best = state.frontier = trial
        state.noise_streak = 0
    elif trial.verdict == "noise":
        # Not adopted, but the next step starts from here: a bigger change may show a real effect.
        state.frontier = trial
        state.noise_streak += 1
        if state.noise_streak >= 2:
            _finish(state, var)
    else:  # crash or worse: this direction is exhausted, go back to the best
        _finish(state, var)
    return comparison


def _finish(state: TuneState, var: str | None) -> None:
    if var and var not in state.done_vars:
        state.done_vars.append(var)
    state.frontier = state.best
    state.noise_streak = 0


def step_back(params: Params, failed_test: str, gpu: GpuProfile) -> Params:
    """Safer parameters after a failed stability test (memory for VRAM, core otherwise)."""
    if failed_test == "vram":
        return replace(params, mem=max(0, params.mem - gpu.step_mem))
    if params.cap is not None:
        return replace(params, cap=params.cap - gpu.step_core)
    return replace(params, offset=max(0, params.offset - gpu.step_core))
