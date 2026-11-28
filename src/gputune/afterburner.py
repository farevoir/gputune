"""Read and write MSI Afterburner .cfg profile files.

Format verified with Afterburner 4.6.6 and an RTX 5070 Ti. See docs/afterburner-cfg.md.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

HEADER_SIZE = 12
POINT_SIZE = 12
PROFILE_SECTIONS = ("Startup", "Profile1", "Profile2", "Profile3", "Profile4", "Profile5", "Defaults")
DEFAULT_PROFILES_DIR = Path(r"C:\Program Files (x86)\MSI Afterburner\Profiles")


@dataclass
class VFPoint:
    mv: float
    base: float
    offset: float

    @property
    def mhz(self) -> float:
        return self.base + self.offset


@dataclass
class VFCurve:
    """Voltage-frequency curve: 12-byte header + N points (mV, base, offset) + tail."""

    header: bytes
    points: list[VFPoint]
    tail: bytes

    @classmethod
    def from_hex(cls, hexstr: str) -> "VFCurve":
        raw = bytes.fromhex(hexstr)
        if len(raw) < HEADER_SIZE:
            raise ValueError("VFCurve too short")
        count = struct.unpack_from("<I", raw, 4)[0]
        end = HEADER_SIZE + count * POINT_SIZE
        if count == 0 or end > len(raw):
            raise ValueError(f"VFCurve has an invalid point count: {count}")
        points = [
            VFPoint(*struct.unpack_from("<fff", raw, HEADER_SIZE + i * POINT_SIZE)) for i in range(count)
        ]
        return cls(raw[:HEADER_SIZE], points, raw[end:])

    def to_hex(self) -> str:
        if struct.unpack_from("<I", self.header, 4)[0] != len(self.points):
            raise ValueError("point count does not match the header")
        body = b"".join(struct.pack("<fff", p.mv, p.base, p.offset) for p in self.points)
        return (self.header + body + self.tail).hex().upper()

    def point_at(self, mv: float) -> VFPoint:
        """Point with the voltage closest to `mv`."""
        return min(self.points, key=lambda p: abs(p.mv - mv))

    @property
    def max_mhz(self) -> float:
        return max(p.mhz for p in self.points)

    def flat_from_mv(self, tolerance: float = 0.5) -> float | None:
        """Voltage from which the curve stays flat at its maximum, or None if it is not flat."""
        top = self.max_mhz
        flat = [p for p in self.points if abs(p.mhz - top) <= tolerance]
        if len(flat) < 2 or flat[-1] is not self.points[-1]:
            return None
        return flat[0].mv


class CfgFile:
    """INI-style .cfg file that preserves the original order, lines and line endings."""

    def __init__(self, text: str):
        self.newline = "\r\n" if "\r\n" in text else "\n"
        self.lines = text.split(self.newline)

    @classmethod
    def load(cls, path: Path | str) -> "CfgFile":
        return cls(Path(path).read_bytes().decode("latin-1"))

    def dumps(self) -> str:
        return self.newline.join(self.lines)

    def save(self, path: Path | str) -> None:
        Path(path).write_bytes(self.dumps().encode("latin-1"))

    def sections(self) -> list[str]:
        return [l[1:-1] for l in self.lines if l.startswith("[") and l.endswith("]")]

    def _range(self, section: str) -> tuple[int, int]:
        try:
            start = self.lines.index(f"[{section}]")
        except ValueError:
            raise KeyError(f"section [{section}] not found") from None
        end = start + 1
        while end < len(self.lines) and not self.lines[end].startswith("["):
            end += 1
        # trailing blank lines do not belong to the section
        while end > start + 1 and self.lines[end - 1] == "":
            end -= 1
        return start, end

    def items(self, section: str) -> list[tuple[str, str]]:
        start, end = self._range(section)
        out = []
        for line in self.lines[start + 1 : end]:
            key, sep, value = line.partition("=")
            if sep:
                out.append((key, value))
        return out

    def get(self, section: str, key: str) -> str | None:
        return dict(self.items(section)).get(key)

    def set(self, section: str, key: str, value: str) -> None:
        start, end = self._range(section)
        for i in range(start + 1, end):
            if self.lines[i].partition("=")[0] == key:
                self.lines[i] = f"{key}={value}"
                return
        self.lines.insert(end, f"{key}={value}")

    def replace_items(self, section: str, items: list[tuple[str, str]]) -> None:
        start, end = self._range(section)
        self.lines[start + 1 : end] = [f"{k}={v}" for k, v in items]

    def curve(self, section: str) -> VFCurve | None:
        value = self.get(section, "VFCurve")
        if not value:
            return None
        return VFCurve.from_hex(value)

    def set_curve(self, section: str, curve: VFCurve) -> None:
        self.set(section, "VFCurve", curve.to_hex())

    def profile_sections(self) -> list[str]:
        present = set(self.sections())
        return [s for s in PROFILE_SECTIONS if s in present]


def find_gpu_cfgs(profiles_dir: Path | str = DEFAULT_PROFILES_DIR) -> list[Path]:
    """Profile files of NVIDIA GPUs (VEN_10DE) that contain a VFCurve."""
    found = []
    for path in sorted(Path(profiles_dir).glob("VEN_10DE*.cfg")):
        if "VFCurve=" in path.read_bytes().decode("latin-1"):
            found.append(path)
    return found


def normalize_section(name: str) -> str:
    """'4' -> 'Profile4', 'startup' -> 'Startup'."""
    if name.isdigit():
        return f"Profile{name}"
    for s in PROFILE_SECTIONS:
        if s.lower() == name.lower():
            return s
    raise ValueError(f"unknown profile: {name}")
