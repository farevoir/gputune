# gputune

[![tests](https://github.com/farevoir/gputune/actions/workflows/tests.yml/badge.svg)](https://github.com/farevoir/gputune/actions/workflows/tests.yml)

**Guided, evidence-based undervolting and overclocking for NVIDIA GPUs on Windows**, on top of MSI Afterburner.

*[Leer en español](README.es.md)*

gputune is for regular users who want a cooler, quieter or faster graphics card without becoming
overclocking experts. It takes care of the error-prone parts (editing the curve, backups, applying,
measuring) and backs every decision with a measurement on **your** card or a cited source.
Use it on its own or together with [Claude Code](https://claude.com/claude-code), which can walk you
through the whole process with the included skill.

> **Status: alpha (v0.1).** The `.cfg` format was verified with **Afterburner 4.6.6** and an
> **RTX 5070 Ti**. On other cards start with `info`, `show` and `--dry-run`, and please contribute
> your `.cfg` as a fixture (see *Contributing*).

## New to this? Start here

Read [`docs/fundamentals.md`](docs/fundamentals.md) (10 minutes): what the voltage-frequency curve
is, why undervolting can make a card *faster*, what is safe, and how to tell a real improvement
from noise.

## Why gputune

Tuning a curve by hand is easy to get wrong and hard to measure well:

- **Noise misleads.** The same profile scored 7377 and 7263 in 3DMark Steel Nomad. `gputune compare`
  tells you whether a difference is real or noise.
- **The limiter depends on the workload.** In OCCT the card hit its 300 W limit; in Steel Nomad it drew
  275 W and the curve was the limit. `gputune monitor` measures it instead of assuming it.
- **Writing the `.cfg` has traps**: Afterburner rewrites it on exit, flattened points use a fake base,
  it needs admin rights. gputune wraps all of it with validation and automatic backups.

Result on the reference card (RTX 5070 Ti, 300 W): Steel Nomad from ~7200 to **7500**, and an
efficient daily profile at ~255 W. Details in [`docs/fundamentals.md`](docs/fundamentals.md#7-reference-data-rtx-5070-ti-300-w-limit).

## Install

Requirements: Windows, an NVIDIA GPU and MSI Afterburner 4.6.6.

### Download (recommended)

1. Download `gputune.exe` from the [latest release](https://github.com/farevoir/gputune/releases/latest).
   No Python needed.
2. **Double-click it.** The step-by-step guide opens (see below) and remembers where you left off.

For the other commands, open a terminal in that folder (click the Explorer address bar, type
`powershell`, press Enter) and run `.\gputune.exe --help`.

The executable is not code-signed, so Windows SmartScreen may warn the first time
(*More info → Run anyway*). Each release ships a `gputune.exe.sha256` checksum so you can verify
the download: `Get-FileHash .\gputune.exe`.

### From source (Python 3.10+)

```powershell
git clone https://github.com/farevoir/gputune
cd gputune
python -m venv .venv
.\.venv\Scripts\pip install -e ".[dev]"
.\.venv\Scripts\gputune --help
```

## The guide: tuning without being an expert (and without AI)

```powershell
gputune guide        # or just double-click gputune.exe
```

You run the benchmark and the stability tests; the guide does the rest, one step at a time:

1. **Survey**: finds your GPU, Afterburner and profiles, and picks the starting points for your model.
2. **Baseline**: logs the GPU while you run a benchmark and asks for 3 scores.
3. **One change at a time**: proposes a single change and tells you *why*, based on what it measured
   ("your card hits its power limit at 293 W, so more MHz at the same voltage can help").
   You confirm, it applies it with a backup.
4. **Measure**: 3 more scores; the change is kept only if it is a **real** improvement, not noise.
   A crash or driver reset rolls back automatically.
5. **Stops on its own** when the last steps stop giving measurable gains.
6. **Stability checklist** (VRAM, 3D load, game); a failure steps back to safer settings.

Every rule is deterministic and tested (`src/gputune/rules.py`), and every explanation points to
[`docs/fundamentals.md`](docs/fundamentals.md). Close it any time: progress is saved.

## All commands

```powershell
gputune info                                   # summary of every profile
gputune show 3                                 # curve of profile 3 (mV -> MHz, offset)
gputune build --to 4 --offset 437 --cap 3045 --mem 3000 --dry-run   # preview
gputune build --to 4 --offset 437 --cap 3045 --mem 3000             # stage
gputune apply --profile 4                      # backup + UAC + relaunch Afterburner
gputune monitor --seconds 120                  # log during a benchmark
gputune compare --a 7213 7233 7220 --b 7448 7469 7500               # real or noise?
gputune restore <backup.cfg>                   # roll back
```

`build` starts from the factory curve (the first profile with every offset at 0), adds the offset
and, with `--cap`, flattens it at that clock (undervolt). It never writes a curve that fails
validation: monotonic, offset ≤ +600 MHz, ≤ 3300 MHz, original voltages.

### With Claude Code

Copy `skills/gpu-tuning` to `%USERPROFILE%\.claude\skills\` and ask Claude, for example,
*"help me undervolt my GPU"*. The skill follows baseline → one change → measure → stability,
using gputune for every step and explaining each change in plain words.

## Safety

Within NVIDIA's limits, undervolting and overclocking do not damage the card, but an unstable setting
can crash games or reset the driver. gputune backs up before every change
(`Documents\gputune-backups`) and validates every curve. Use at your own risk.

## Contributing

Most valuable right now: **fixtures from other cards**. In Afterburner, save a factory profile
(Reset + save) and one with a flattened curve, then contribute the `.cfg` from `Profiles\VEN_10DE…`
in `tests/fixtures/`. Format: [`docs/afterburner-cfg.md`](docs/afterburner-cfg.md).
Next steps: [`ROADMAP.md`](ROADMAP.md).

```powershell
.\.venv\Scripts\python -m pytest
.\.venv\Scripts\pip install -e ".[build]"; .\packaging\build_exe.ps1   # builds dist\gputune.exe
```

Releases: bump the version in `pyproject.toml` and `src/gputune/__init__.py`, then push a tag
`vX.Y.Z`; the `release` workflow builds the executable and publishes it.

## License

MIT
