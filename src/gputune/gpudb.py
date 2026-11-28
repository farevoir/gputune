"""Starting points and limits per GPU model, each with its sources.

Values are deliberately conservative: the guide climbs from here in small steps and stops on its
own when measurements stop improving. Add a model only with a source or measured data.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class GpuProfile:
    name: str
    start_offset: float          # first undervolt: offset over the factory curve (MHz)
    start_cap: float | None      # first undervolt: flat cap (MHz); None = baseline clock
    start_mem: float             # first memory offset tried (MHz)
    step_core: float             # core step (MHz)
    step_mem: float              # memory step (MHz)
    max_offset: float            # never propose more core offset than this
    max_cap: float | None        # never propose a higher cap; None = baseline clock + 300
    max_mem: float               # never propose more memory offset than this
    sources: tuple[str, ...]


KNOWN: tuple[GpuProfile, ...] = (
    GpuProfile(
        name="RTX 5070 Ti",
        start_offset=300,
        start_cap=2800,
        start_mem=1000,
        step_core=30,
        step_mem=500,
        max_offset=500,
        max_cap=3100,
        max_mem=3000,
        sources=(
            "measured: +437 offset / 2860-3045 MHz flat, mem +2000-3000 on a 300 W card (docs/fundamentals.md §7)",
            "https://esportstales.com/tech-tips/how-to-undervolt-the-5070-ti-with-msi-afterburner",
        ),
    ),
)

GENERIC = GpuProfile(
    name="generic NVIDIA",
    start_offset=150,
    start_cap=None,
    start_mem=500,
    step_core=30,
    step_mem=500,
    max_offset=400,
    max_cap=None,
    max_mem=2000,
    sources=("docs/fundamentals.md: conservative defaults, no model-specific data yet",),
)


def lookup(gpu_name: str) -> GpuProfile:
    """Most specific known profile whose name appears in `gpu_name` (longest match wins)."""
    name = gpu_name.lower()
    matches = [g for g in KNOWN if g.name.lower() in name]
    return max(matches, key=lambda g: len(g.name)) if matches else GENERIC
