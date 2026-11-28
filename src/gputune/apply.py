"""Backups and elevated (UAC) application of the Afterburner .cfg file."""

from __future__ import annotations

import os
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path

DEFAULT_AB_EXE = Path(r"C:\Program Files (x86)\MSI Afterburner\MSIAfterburner.exe")
SUPPORTED_VERSIONS = ("4.6.6",)


def data_dir() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "gputune"
    base.mkdir(parents=True, exist_ok=True)
    return base


def backup_dir() -> Path:
    d = Path.home() / "Documents" / "gputune-backups"
    d.mkdir(parents=True, exist_ok=True)
    return d


def staged_path() -> Path:
    return data_dir() / "staged.cfg"


def afterburner_version(exe: Path = DEFAULT_AB_EXE) -> str | None:
    if not exe.exists():
        return None
    out = _powershell(f"(Get-Item -LiteralPath '{exe}').VersionInfo.ProductVersion")
    return out.strip() or None


def is_supported(version: str | None) -> bool:
    return version is not None and version.startswith(SUPPORTED_VERSIONS)


def backup(cfg_path: Path) -> Path:
    dest = backup_dir() / f"{cfg_path.stem[:40]}_{datetime.now():%Y%m%d_%H%M%S}.cfg"
    shutil.copy2(cfg_path, dest)
    return dest


_APPLY_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
try {
  Get-Process MSIAfterburner -ErrorAction SilentlyContinue | Stop-Process -Force
  Start-Sleep -Seconds 2
  Copy-Item -LiteralPath '__STAGED__' -Destination '__TARGET__' -Force
  if ('__ARGS__') { Start-Process -FilePath '__EXE__' -ArgumentList '__ARGS__' -WorkingDirectory '__WORKDIR__' }
  else { Start-Process -FilePath '__EXE__' -WorkingDirectory '__WORKDIR__' }
  'OK' | Out-File -LiteralPath '__LOG__' -Encoding ascii
} catch {
  "ERROR: $_" | Out-File -LiteralPath '__LOG__' -Encoding ascii
}
"""


def render_apply_script(staged: Path, target: Path, exe: Path, profile: int | None, log: Path) -> str:
    values = {
        "__STAGED__": str(staged),
        "__TARGET__": str(target),
        "__EXE__": str(exe),
        "__ARGS__": f"-Profile{profile}" if profile else "",
        "__WORKDIR__": str(exe.parent),
        "__LOG__": str(log),
    }
    script = _APPLY_SCRIPT
    for token, value in values.items():
        if "'" in value:
            raise ValueError(f"paths containing a single quote are not supported: {value}")
        script = script.replace(token, value)
    return script


def apply_elevated(staged: Path, target: Path, exe: Path = DEFAULT_AB_EXE, profile: int | None = None) -> str:
    """Close Afterburner, copy `staged` over `target` and relaunch it (optionally with -ProfileN).

    Shows a UAC prompt. Returns 'OK' or the error message of the elevated script.
    """
    workdir = Path(tempfile.mkdtemp(prefix="gputune_"))
    log = workdir / "apply.log"
    script = workdir / "apply.ps1"
    script.write_text(render_apply_script(staged, target, exe, profile, log), encoding="utf-8-sig")
    _powershell(
        "Start-Process powershell -Verb RunAs -Wait -ArgumentList "
        f"'-NoProfile -ExecutionPolicy Bypass -File \"{script}\"'"
    )
    return log.read_text(encoding="ascii").strip() if log.exists() else "ERROR: UAC was cancelled or the script did not run"


def _powershell(command: str) -> str:
    result = subprocess.run(
        ["powershell", "-NoProfile", "-Command", command],
        capture_output=True,
        text=True,
    )
    return result.stdout
