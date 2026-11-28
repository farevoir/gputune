"""Build and validate undervolt/overclock curves."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

from .afterburner import CfgFile, VFCurve, VFPoint

# Conservative default safety limits for RTX 40/50.
DEFAULT_MAX_OFFSET_MHZ = 600
DEFAULT_MAX_MHZ = 3300


def find_stock_section(cfg: CfgFile) -> str | None:
    """First section whose curve has every offset at 0 (the factory curve)."""
    for section in cfg.profile_sections():
        curve = cfg.curve(section)
        if curve and all(p.offset == 0 for p in curve.points):
            return section
    return None


def detect_flat_base(cfg: CfgFile, stock: VFCurve) -> float | None:
    """The "fake" base Afterburner stores in flattened points (RTX 50: ~4800 MHz).

    On the RTX 5070 Ti, Afterburner saves flattened points with a base far above the
    factory curve and a large negative offset. The value is learned from the file itself
    instead of being made up.
    """
    ceiling = max(p.base for p in stock.points) + 100
    seen: Counter[float] = Counter()
    for section in cfg.profile_sections():
        curve = cfg.curve(section)
        if curve:
            seen.update(p.base for p in curve.points if p.base > ceiling)
    return seen.most_common(1)[0][0] if seen else None


def build_curve(
    stock: VFCurve,
    offset_mhz: float,
    cap_mhz: float | None = None,
    flat_base: float | None = None,
) -> VFCurve:
    """Curve = factory + offset, flattened at `cap_mhz` when given."""
    points = []
    for p in stock.points:
        target = p.base + offset_mhz
        if cap_mhz is not None and target >= cap_mhz:
            base = flat_base if flat_base is not None else p.base
            points.append(VFPoint(p.mv, base, cap_mhz - base))
        else:
            points.append(VFPoint(p.mv, p.base, offset_mhz))
    return VFCurve(stock.header, points, stock.tail)


@dataclass
class CurveSummary:
    offset_mhz: float | None
    max_mhz: float
    flat_from_mv: float | None


def summarize(curve: VFCurve, stock: VFCurve | None, ref_mv: float = 850) -> CurveSummary:
    """Offset as Afterburner stores it at `ref_mv`. Each profile stores its own factory base,
    which drifts a few MHz with temperature, so another profile's base is not subtracted.
    For a flattened point (fake base) it is computed against the factory curve."""
    p = curve.point_at(ref_mv)
    offset: float | None = p.offset
    if stock is not None and abs(p.base - stock.point_at(ref_mv).base) > 100:
        offset = p.mhz - stock.point_at(ref_mv).base
    return CurveSummary(offset, curve.max_mhz, curve.flat_from_mv())


def validate(
    curve: VFCurve,
    stock: VFCurve,
    max_offset_mhz: float = DEFAULT_MAX_OFFSET_MHZ,
    max_mhz: float = DEFAULT_MAX_MHZ,
) -> list[str]:
    """List of problems; empty when the curve is safe to write."""
    errors = []
    if len(curve.points) != len(stock.points):
        return [f"different point count ({len(curve.points)} vs {len(stock.points)})"]
    prev = float("-inf")
    for p, s in zip(curve.points, stock.points):
        if p.mv != s.mv:
            errors.append(f"voltage changed at a point ({s.mv} -> {p.mv} mV)")
        if p.mhz < prev - 0.5:
            errors.append(f"curve is not monotonic at {p.mv:.0f} mV ({p.mhz:.0f} < {prev:.0f} MHz)")
        if p.mhz > max_mhz:
            errors.append(f"{p.mhz:.0f} MHz at {p.mv:.0f} mV exceeds the maximum of {max_mhz:.0f}")
        if p.mhz - s.base > max_offset_mhz:
            errors.append(
                f"offset of +{p.mhz - s.base:.0f} MHz at {p.mv:.0f} mV exceeds the maximum of +{max_offset_mhz:.0f}"
            )
        prev = max(prev, p.mhz)
    return errors


def core_clk_boost(cfg: CfgFile, offset_mhz: float, cap_mhz: float | None) -> int:
    """CoreClkBoost value (kHz) consistent with what Afterburner writes.

    Without a cap it is the offset. With a cap, on the RTX 5070 Ti it equals (cap - K) with a
    per-card constant K (~3404 MHz), learned from the file's own flattened profiles. If there
    are none, the offset is used (the value only seems to drive the GUI slider).
    """
    if cap_mhz is None:
        return round(offset_mhz * 1000)
    ks = []
    for section in cfg.profile_sections():
        curve = cfg.curve(section)
        boost = cfg.get(section, "CoreClkBoost")
        if curve and boost and boost.lstrip("-").isdigit() and curve.flat_from_mv() is not None:
            ks.append(round(curve.max_mhz - int(boost) / 1000, 3))
    if not ks:
        return round(offset_mhz * 1000)
    k = Counter(round(x) for x in ks).most_common(1)[0][0]
    return round((cap_mhz - k) * 1000)
