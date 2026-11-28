"""Log the GPU with nvidia-smi and detect driver resets (TDR)."""

from __future__ import annotations

import csv
import io
import json
import statistics
import subprocess
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

FIELDS = (
    "timestamp",
    "utilization.gpu",
    "clocks.gr",
    "clocks.mem",
    "power.draw",
    "power.limit",
    "temperature.gpu",
    "fan.speed",
)


def sample_once() -> dict[str, str]:
    out = subprocess.run(
        ["nvidia-smi", f"--query-gpu={','.join(FIELDS)}", "--format=csv,noheader,nounits"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    row = next(csv.reader(io.StringIO(out.splitlines()[0])))
    return dict(zip(FIELDS, (v.strip() for v in row)))


def record(seconds: float, interval: float = 2.0, on_sample=None) -> list[dict[str, str]]:
    samples = []
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        s = sample_once()
        samples.append(s)
        if on_sample:
            on_sample(s)
        time.sleep(interval)
    return samples


def save_csv(samples: list[dict[str, str]], path: Path) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(samples)


def _num(v: str) -> float | None:
    try:
        return float(v)
    except ValueError:
        return None


@dataclass
class LoadSummary:
    samples_under_load: int
    clock_mean: float
    clock_min: float
    mem_clock: float
    power_mean: float
    power_limit: float
    power_limited_pct: float
    temp_max: float

    @property
    def limiter(self) -> str:
        """What holds the clock back under load, in plain words."""
        if self.power_limited_pct >= 30:
            return "power (it reaches the power limit)"
        return "voltage curve or temperature (it stays below the power limit)"


def summarize(samples: list[dict[str, str]], load_threshold: float = 90) -> LoadSummary | None:
    """Summary of the samples taken with the GPU fully loaded; None if there was no load."""
    load = [s for s in samples if (_num(s["utilization.gpu"]) or 0) >= load_threshold]
    if not load:
        return None
    clocks = [_num(s["clocks.gr"]) or 0 for s in load]
    power = [_num(s["power.draw"]) or 0 for s in load]
    limit = _num(load[0]["power.limit"]) or 0
    near = sum(1 for p in power if limit and p >= 0.97 * limit)
    return LoadSummary(
        samples_under_load=len(load),
        clock_mean=statistics.fmean(clocks),
        clock_min=min(clocks),
        mem_clock=statistics.median(_num(s["clocks.mem"]) or 0 for s in load),
        power_mean=statistics.fmean(power),
        power_limit=limit,
        power_limited_pct=100 * near / len(load),
        temp_max=max(_num(s["temperature.gpu"]) or 0 for s in load),
    )


def driver_resets(since: datetime) -> list[dict]:
    """NVIDIA driver (nvlddmkm) and TDR (Display 4101) events since `since`."""
    ps = (
        "Get-WinEvent -FilterHashtable @{LogName='System'; StartTime=[datetime]'"
        + since.strftime("%Y-%m-%dT%H:%M:%S")
        + "'} -ErrorAction SilentlyContinue | Where-Object { $_.ProviderName -match 'nvlddmkm' -or $_.Id -eq 4101 }"
        + " | Select-Object @{n='time';e={$_.TimeCreated.ToString('s')}}, ProviderName, Id | ConvertTo-Json -Compress"
    )
    out = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True).stdout.strip()
    if not out:
        return []
    data = json.loads(out)
    return data if isinstance(data, list) else [data]
