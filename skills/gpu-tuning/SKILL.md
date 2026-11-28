---
name: gpu-tuning
description: Guided NVIDIA GPU undervolting and overclocking with gputune and MSI Afterburner. Use when the user wants to undervolt or overclock a GPU, tune its voltage-frequency curve, or know whether a benchmark score change is real.
---

# GPU tuning with gputune

The user runs benchmarks and stability tests; you prepare, apply, measure and decide. The user is
usually not an expert: explain each change in one or two plain sentences and ground every
recommendation in a measurement from their card or a source in `docs/fundamentals.md`.

The same steps run without an agent as `gputune guide` (rules in `src/gputune/rules.py`); point users
there when they want to continue on their own, and keep your decisions consistent with those rules.

Three words guide the whole process:

- **Baseline**: scores and a log of the current state before anything changes.
- **Noise**: run-to-run variation of one profile (±1–1.5 % in Steel Nomad). A difference counts only
  when `gputune compare` calls it real.
- **Limiter**: what holds the clock back under load (power, voltage curve or temperature). It decides
  the direction of the next change.

## Steps

1. **Survey.** `gputune info` and `nvidia-smi --query-gpu=name,power.limit,power.max_limit --format=csv`.
   Done when you know: model, Afterburner version (verified or not), factory profile, power limit
   and whether it can be raised.

2. **Baseline.** Ask for 3 runs of one benchmark on the current profile; during one of them run
   `gputune monitor --seconds 120`. Done when you have 3 scores and the limiter.

3. **One change.** Pick a single variable from the limiter:
   - power → more offset where the card actually runs (efficiency), or less voltage at the cap;
   - voltage curve → raise the cap (`--cap`) or the voltage where it flattens;
   - memory → steps of +250 to +500 MHz (~1.4 % per +1000 in Steel Nomad; with few runs, noise hides it).
   Run `gputune build --to N --offset X [--cap Y] [--mem Z] --dry-run`, show the curve to the user,
   and after they confirm, `gputune build …` + `gputune apply --profile N` (UAC). Done when
   `gputune show N` shows the expected values.

4. **Measure.** 3 runs + `gputune monitor`; then `gputune compare --a <baseline> --b <new>`.
   Done when the verdict (real or noise) and the new limiter are told to the user.
   Repeat 3–4 until the user is satisfied or the verdict is noise twice in a row.

5. **Stability.** Ask for: OCCT VRAM test at 90 % for 15–20 min (0 errors), a 3D load for 15–20 min
   and a demanding game for 30 min. Run `gputune monitor` during one of them to catch driver resets.
   Done when all three pass with no errors or resets; on a failure, step back the last variable
   changed (core −30 MHz, memory −500).

6. **Close.** Summarize profiles and scores. Suggest saving the profile as `[Startup]` only after step 5.

## Safety

- Every change goes through `build` (validates: monotonic curve, offset ≤ +600, ≤ 3300 MHz, voltages
  untouched) and `apply` (automatic backup in `Documents\gputune-backups`). To roll back:
  `gputune restore <backup>`.
- Keep the `validate` limits; widen them (`--max-offset`) only on the user's explicit request.
- The UAC prompt can open behind other windows: tell the user to look for it.
- With an unverified Afterburner version, stay on `info`/`show`/`--dry-run` and ask for their `.cfg`
  as a fixture. Format: `docs/afterburner-cfg.md`.
