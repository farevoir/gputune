# MSI Afterburner `.cfg` profile format

Reverse-engineered with **Afterburner 4.6.6.16757** and an **RTX 5070 Ti** (GB203).
Reference tests: `tests/fixtures/rtx5070ti_ab466.cfg`. If your card or version differs, contribute
your `.cfg` as a fixture before writing with the tool.

## File

- Path: `C:\Program Files (x86)\MSI Afterburner\Profiles\VEN_10DE&DEV_xxxx&SUBSYS_xxxxxxxx&...cfg`
  (one per GPU; writing it needs administrator rights).
- ASCII, INI-style, `\r\n` line endings. Sections: `[Startup]` (applied at boot),
  `[Profile1]`…`[Profile5]`, `[Defaults]`, `[Settings]`.
- **Afterburner rewrites the file when it exits**: kill the process before copying the new file
  in, then relaunch it with `-ProfileN` to apply a profile.

## Profile keys

| Key | Unit | Notes |
|---|---|---|
| `CoreClkBoost` | kHz | With a flat curve it equals `(cap − K)·1000`, K ≈ 3404 MHz on the 5070 Ti; without a cap, the offset. It seems to drive only the GUI slider: the `VFCurve` is what applies. |
| `MemClkBoost` | kHz | Memory offset (`2000000` = +2000 MHz). |
| `PowerLimit` | % | |
| `CoreVoltageBoost` | % | Irrelevant with a flat curve. |
| `FanMode` / `FanSpeed` | — / % | `FanMode=1` behaves as automatic. |
| `VFCurve` | hex | See below. Empty = the profile does not set a curve. |

## `VFCurve`

Hex-encoded bytes, little-endian:

```
offset 0   : 4 bytes  version/flags (00 00 02 00)
offset 4   : uint32   number of points N (127 on RTX 50)
offset 8   : 4 bytes  reserved (0)
offset 12  : N × 12 bytes  points: float32 mV, float32 base MHz, float32 offset MHz
rest       : zero padding (kept as is)
```

- Point clock = `base + offset`.
- In a factory profile every offset is 0 and `base` is the factory curve (it drifts a few MHz
  between profiles depending on the temperature when each was saved).
- **Flattened points (RTX 50):** Afterburner does not store `base = factory` with a negative offset,
  but a **fake base** (~4826–4844 MHz) with a large negative offset (`4844 + (−1799) = 3045`).
  `gputune` learns that value from the file's own profiles.
- Below ~0.735 V the factory base is 180 MHz (points the GPU does not use under load).
