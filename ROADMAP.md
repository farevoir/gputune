# Roadmap

Guiding goal: a regular user can tune their GPU safely, and every recommendation is grounded in a
measurement or a source.

## v0.1 (current)

`.cfg` read/write, curve building and validation, UAC apply with backups, `nvidia-smi` logging,
driver-reset detection, statistical comparison, Claude Code skill, fundamentals guide.

## v0.2: measure better

- **Effective clock.** `nvidia-smi` reports the requested clock, not the real one; with too little
  voltage the GPU clock-stretches and does less work than it shows. Read *GPU Effective Clock* from
  HWiNFO's shared memory (`Global\HWiNFO_SENS_SM2`; in the free version it expires every 12 h).
  References: [reimplemented header](https://gist.github.com/namazso/0c37be5a53863954c8c8279f66cfb1cc),
  [Go reader](https://beta.pkg.go.dev/github.com/MatthiasKunnen/hwinfo-go/pkg/hwinfoshmem).
- ~~**Driver throttle reasons** in the `monitor` summary~~ ✅ `clocks_event_reasons.*` (SW Power Cap,
  thermal slowdown) now decide the limiter; the power-draw heuristic is the fallback.
- **Run history** (CSV/JSON per profile) so `compare` uses every saved run.

## v0.3: safer

- **Watchdog with rollback**: during a test, if a driver reset (TDR) appears, automatically apply
  the factory profile.
- ✅ v0.3.0: **`gputune guide`**, a deterministic step-by-step assistant (no AI needed) with a tested
  rules engine (`rules.py`) and per-model starting points (`gpudb.py`, RTX 5070 Ti + generic defaults).
- **More models in `gpudb.py`**, each with a source or contributed measurements.
- Atomic write and post-apply check: re-read the `.cfg` after Afterburner relaunches.

## v0.4: Afterburner-free backend (NVML)

NVML (drivers 555+) can set core and memory offsets (`nvmlDeviceSetClockOffsets`) and lock the max
clock (`nvmlDeviceSetGpuLockedClocks`): **offset + cap ≈ flat curve**, without closing and relaunching
Afterburner. It cannot edit single points; NVIDIA restricted V/F curve access through NVAPI on newer
cards. References: [PenguinBurner](https://github.com/jpietek/PenguinBurner) (Python + NVML, imports
Afterburner profiles), [open-gpu-kernel-modules discussion](https://github.com/NVIDIA/open-gpu-kernel-modules/discussions/236).

## Later

- ~~Single executable (PyInstaller) for users without Python~~ ✅ v0.2.1: `gputune.exe` on every release.
- Code-sign the executable to avoid SmartScreen warnings.
- Localized CLI messages (Spanish first).
- Automatic curve sweep for best FPS per watt, like PenguinBurner.

## Related projects

- [NV-UV](https://nv-uv.gitbook.io/nv-uv-guide/tester_guide_en): undervolt assistant for RTX 50/40 on
  top of Afterburner (closed source). gputune bets on open source, statistical measurement and
  agent-guided use.
- [nvoclock](https://docs.rs/crate/nvoclock/0.0.3), [NvAPIWrapper](https://www.github.com/falahati/NvAPIWrapper/releases):
  V/F curve access through NVAPI on older generations.
