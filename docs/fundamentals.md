# GPU tuning fundamentals

What you need to know before changing anything, in plain words. Every claim is tagged:
**[measured]** means it was observed on a real card with `gputune`, **[source]** links to where it
comes from. If you find a claim here that is wrong for your card, open an issue with your data.

## 1. The voltage-frequency curve

An NVIDIA GPU does not run at a fixed clock. GPU Boost picks, many times per second, a point on a
**voltage-frequency (V/F) curve**: "at 0.900 V run at 2430 MHz, at 0.950 V run at 2580 MHz…",
and then backs off when it hits a limit (power, temperature or voltage).
MSI Afterburner lets you edit that curve (Ctrl+F). [source: [MSI guide](https://www.msi.com/blog/rtx-5070-5060ti-overclocking-undervolting-guide-with-msi-afterburner-part-2)]

Two basic edits:

- **Overclock (offset):** shift the whole curve up by N MHz. Same voltage, higher clock.
- **Undervolt (flatten):** shift the curve up and **cap** it from some voltage onwards, so the GPU
  never asks for more voltage than that. Less voltage means less power and heat; on a card that hits
  its power limit, the saved watts often turn into *higher* sustained clocks.
  Example: an RTX 5070 Ti at 0.935 V / 2955 MHz ran ~4 % faster while drawing 50–70 W less.
  [source: [Esports Tales](https://esportstales.com/tech-tips/how-to-undervolt-the-5070-ti-with-msi-afterburner)]

**Memory offset** is separate from the curve: it raises the VRAM clock.

## 2. Is it safe?

- Afterburner cannot push the voltage above what NVIDIA allows for the card. Inside those limits,
  undervolting and overclocking do not damage hardware; the failure mode of an unstable setting is
  a game crash, artifacts or a driver reset (the screen goes black for a second). [source: MSI guide]
- Everything is reversible: **Reset** in Afterburner, or `gputune restore <backup>`.
- Out of scope for this project: flashing a different BIOS to raise the power limit. It can void
  the warranty and brick the card.

## 3. What limits your clock

Under load, one of these holds the clock back. Knowing which one decides what to change next,
which is why `gputune monitor` reports it instead of guessing.

| Limiter | How it looks | What helps |
|---|---|---|
| **Power** | power draw sits at the limit (e.g. 293 W of 300 W) | undervolt: more MHz per watt |
| **Voltage / curve** | power below the limit, clock flat at the curve's cap | raise the cap or the voltage where it flattens |
| **Temperature** | clock steps down as the card heats up | better airflow, fan curve |

- **The limiter depends on the workload.** On the same RTX 5070 Ti, OCCT hit the 300 W limit while
  3DMark Steel Nomad drew only ~255–280 W and was curve-limited. [measured]
- **Temperature bins:** the clock drops ~15 MHz per temperature step; at ~69 °C a 3000 MHz curve ran
  at ~2950 MHz. [measured]
- **Clock stretching:** with too little voltage for a clock, the GPU can report the clock while
  doing less work. Symptom: more MHz, same or lower score. `nvidia-smi` cannot see it; HWiNFO's
  *GPU Effective Clock* can. [measured: a 3000 MHz profile scored no better than a 2902 MHz one]

## 4. Measuring: noise first

A benchmark score is not a fixed number. **The same profile scored 7377 and 7263** in Steel Nomad,
a 1.5 % swing, with nothing changed. [measured] Many tuning changes are smaller than that.

Rules that follow from it:

1. Run **at least 3 passes** per profile, in the same conditions (GPU cooled down, same apps closed,
   same room temperature).
2. Change **one variable at a time** (core *or* memory *or* voltage).
3. Let `gputune compare` decide whether a difference is real or noise.

## 5. Memory: errors cost speed before they crash

Modern GDDR memory detects and retries transmission errors. Past its limit, VRAM often does not
crash: it gets *slower*, because it keeps retrying. So the right memory offset is the last one that
still raises the score, not the highest one that does not crash.
Expected gain is small: about +1 FPS per +1000 MHz memory offset.
[source: [r/overclocking via Wccftech](https://wccftech.com/overclocker-pushes-rtx-5070-ti-gddr7-memory-to-39-gbps-with-a-5500-mhz-oc/)]
On our card, +2000 → +2500 was within the noise. [measured]

## 6. Stability: a benchmark pass is not enough

A one-minute benchmark proves little. Before using a profile daily:

1. **OCCT VRAM test** at ~90 % of the memory for 15–20 min: 0 errors. (100 % can fail because Windows
   already uses some VRAM.)
2. **A 3D load** (OCCT 3D or a benchmark loop) for 15–20 min.
3. **A demanding game** for 30+ min, without crashes or artifacts.

If one fails, step back the last variable you changed (core −30 MHz, memory −500 MHz).

## 7. Reference data: RTX 5070 Ti (300 W limit)

| Setting | Steel Nomad | Note |
|---|---|---|
| Stock | ~6350–6970 | depends on model [source: [igor'sLAB](https://www.igorslab.de/worlds-first-34-ghz-5070ti-15-mehrleistung-auf-einer-nvidia-gpu-mit-oc-wenn-schweine-fliegen-lernen/), [FPS Review](https://www.thefpsreview.com/2025/10/29/overclocking-nvidia-geforce-rtx-5070-ti/)] |
| 2860 MHz flat @ 0.900 V, mem +2000 | 7213–7233 | efficient daily profile, ~255 W [measured] |
| 3000 MHz flat @ 0.945 V, mem +2000 | 7324–7332 | ~275 W [measured] |
| +437 offset, 3045 MHz flat @ 0.965 V, mem +3000 | 7448–7500 | best; stability still to be confirmed [measured] |
| 0.900 V / 2900 MHz, mem +3000, **400 W** BIOS | 7331 | [source: [TechPowerUp forum](https://www.techpowerup.com/forums/goto/post?id=5525091)] |

Every chip is different ("silicon lottery"): use these as starting points, not targets.
