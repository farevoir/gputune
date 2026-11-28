"""Turn tuning parameters into a validated, ready-to-apply .cfg (shared by `build` and `guide`)."""

from __future__ import annotations

from dataclasses import dataclass

from . import curve
from .afterburner import CfgFile, VFCurve


class StageError(Exception):
    def __init__(self, problems: list[str]):
        super().__init__("; ".join(problems))
        self.problems = problems


@dataclass
class Staged:
    cfg: CfgFile
    curve: VFCurve
    stock_section: str


def needs_template(cfg: CfgFile, target: str) -> bool:
    """True when the slot has never been saved in Afterburner (power/fan keys are empty)."""
    return any(v == "" for k, v in cfg.items(target) if k in ("PowerLimit", "FanMode", "Format"))


def default_template(cfg: CfgFile, target: str) -> str | None:
    """First other profile with real power/fan settings to copy into an empty slot."""
    for section in cfg.profile_sections():
        if section not in (target, "Defaults") and not needs_template(cfg, section) and cfg.items(section):
            return section
    return None


def stage(
    cfg: CfgFile,
    target: str,
    offset_mhz: float,
    cap_mhz: float | None = None,
    mem_mhz: float | None = None,
    template: str | None = None,
    max_offset_mhz: float = curve.DEFAULT_MAX_OFFSET_MHZ,
    max_mhz: float = curve.DEFAULT_MAX_MHZ,
) -> Staged:
    """Write a factory+offset curve (flattened at `cap_mhz`) into `target`. Raises StageError."""
    stock_section = curve.find_stock_section(cfg)
    if stock_section is None:
        raise StageError(["no profile holds the factory curve: in Afterburner press Reset and save it to a free slot"])
    stock = cfg.curve(stock_section)
    if target not in cfg.sections():
        raise StageError([f"[{target}] does not exist in the file: save that profile slot once in Afterburner"])

    flat_base = curve.detect_flat_base(cfg, stock) if cap_mhz else None
    new = curve.build_curve(stock, offset_mhz, cap_mhz, flat_base)
    problems = curve.validate(new, stock, max_offset_mhz, max_mhz)
    if problems:
        raise StageError(problems)

    if template is None and needs_template(cfg, target):
        template = default_template(cfg, target)
        if template is None:
            raise StageError([f"[{target}] is empty and no other profile has power/fan settings to copy"])
    if template:
        cfg.replace_items(target, cfg.items(template))
    cfg.set_curve(target, new)
    cfg.set(target, "CoreClkBoost", str(curve.core_clk_boost(cfg, offset_mhz, cap_mhz)))
    if mem_mhz is not None:
        cfg.set(target, "MemClkBoost", str(round(mem_mhz * 1000)))
    return Staged(cfg, new, stock_section)
