"""gputune: guided undervolting and overclocking for NVIDIA GPUs with MSI Afterburner."""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from . import __version__, apply, bench, curve, monitor, staging
from .afterburner import CfgFile, find_gpu_cfgs, normalize_section


def _cfg_path(args) -> Path:
    if args.cfg:
        return Path(args.cfg)
    found = find_gpu_cfgs()
    if not found:
        sys.exit("No NVIDIA GPU profile found in the Afterburner folder. Use --cfg.")
    if len(found) > 1:
        print("Several GPUs found; using the largest file (use --cfg to choose):", file=sys.stderr)
        for p in found:
            print(f"  {p}", file=sys.stderr)
    return max(found, key=lambda p: p.stat().st_size)


def _stock(cfg: CfgFile):
    section = curve.find_stock_section(cfg)
    if section is None:
        sys.exit("No profile holds the factory curve (all offsets at 0). "
                 "In Afterburner press Reset and save it to a free profile slot.")
    return section, cfg.curve(section)


def cmd_info(args) -> None:
    path = _cfg_path(args)
    version = apply.afterburner_version()
    print(f"Afterburner: {version or 'not found'}"
          + ("" if apply.is_supported(version) else "  (version NOT verified: stay read-only)"))
    print(f"GPU profile file: {path}")
    cfg = CfgFile.load(path)
    stock_section = curve.find_stock_section(cfg)
    stock = cfg.curve(stock_section) if stock_section else None
    print(f"Factory curve taken from: [{stock_section or '-'}]\n")
    print(f"{'profile':<10} {'offset':>8} {'max MHz':>8} {'flat from':>10} {'memory':>8}")
    for section in cfg.profile_sections():
        c = cfg.curve(section)
        mem = cfg.get(section, "MemClkBoost") or ""
        mem_txt = f"{int(mem) // 1000:+d}" if mem.lstrip("-").isdigit() else "-"
        if c is None:
            print(f"{section:<10} {'(empty)':>8}")
            continue
        s = curve.summarize(c, stock)
        off = f"{s.offset_mhz:+.0f}" if s.offset_mhz is not None else "-"
        flat = f"{s.flat_from_mv:.0f} mV" if s.flat_from_mv else "-"
        print(f"{section:<10} {off:>8} {s.max_mhz:>8.0f} {flat:>10} {mem_txt:>8}")


def cmd_show(args) -> None:
    cfg = CfgFile.load(_cfg_path(args))
    section = normalize_section(args.profile)
    c = cfg.curve(section)
    if c is None:
        sys.exit(f"[{section}] has no curve")
    _, stock = _stock(cfg)
    print(f"[{section}]  mV -> MHz (offset over factory)")
    for p, s in zip(c.points, stock.points):
        if args.min_mv <= p.mv <= args.max_mv:
            print(f"  {p.mv:6.0f}  {p.mhz:6.0f}  ({p.mhz - s.base:+.0f})")


def cmd_build(args) -> None:
    path = _cfg_path(args)
    cfg = CfgFile.load(path)
    target = normalize_section(args.to)
    template = normalize_section(args.template) if args.template else None
    if args.cap and curve.find_stock_section(cfg) and \
            curve.detect_flat_base(cfg, cfg.curve(curve.find_stock_section(cfg))) is None:
        print("Warning: no Afterburner-flattened points found in the file; using negative offsets "
              "over the factory base (format NOT verified on RTX 50).", file=sys.stderr)
    try:
        staged = staging.stage(cfg, target, args.offset, args.cap, args.mem, template,
                               args.max_offset, args.max_mhz)
    except staging.StageError as e:
        print("The curve is NOT safe or the slot is not usable; nothing was written:", file=sys.stderr)
        for problem in e.problems[:10]:
            print(f"  - {problem}", file=sys.stderr)
        sys.exit(1)
    new, stock_section = staged.curve, staged.stock_section
    stock = cfg.curve(stock_section)

    s = curve.summarize(new, stock)
    print(f"[{target}] factory base: [{stock_section}]  offset {args.offset:+.0f} MHz"
          + (f", flat at {s.max_mhz:.0f} MHz from {s.flat_from_mv:.0f} mV" if s.flat_from_mv else ""))
    for mv in (850, 875, 900, 925, 950, 975, 1000):
        print(f"  {mv} mV -> {new.point_at(mv).mhz:.0f} MHz")
    if args.mem is not None:
        print(f"  memory {args.mem:+.0f} MHz")

    if args.dry_run:
        print("\n--dry-run: nothing was written.")
        return
    out = Path(args.out) if args.out else apply.staged_path()
    cfg.save(out)
    print(f"\nStaged at {out}\nApply it with: gputune apply --profile {target.removeprefix('Profile')}")


def cmd_apply(args) -> None:
    target = _cfg_path(args)
    staged = Path(args.staged) if args.staged else apply.staged_path()
    if not staged.exists():
        sys.exit(f"Nothing staged at {staged}. Run 'gputune build' first.")
    version = apply.afterburner_version()
    if not apply.is_supported(version) and not args.force:
        sys.exit(f"Afterburner {version} is not verified. Use --force only if you know what you are doing.")
    CfgFile.load(staged)  # fails if the staged file is not valid
    b = apply.backup(target)
    print(f"Backup: {b}")
    print("Accept the UAC prompt to continue (it may open behind other windows)...")
    result = apply.apply_elevated(staged, target, profile=args.profile)
    print(result)
    if result != "OK":
        sys.exit(1)


def cmd_backup(args) -> None:
    print(apply.backup(_cfg_path(args)))


def cmd_restore(args) -> None:
    src = Path(args.file)
    CfgFile.load(src)
    target = _cfg_path(args)
    print(f"Backup of the current state: {apply.backup(target)}")
    print("Accept the UAC prompt to continue (it may open behind other windows)...")
    print(apply.apply_elevated(src, target, profile=args.profile))


def cmd_monitor(args) -> None:
    start = datetime.now()
    print(f"Logging for {args.seconds:.0f} s... (start the benchmark now)")
    samples = monitor.record(
        args.seconds, args.interval,
        on_sample=(lambda s: print(f"  {s['clocks.gr']:>5} MHz  {s['clocks.mem']:>5} MHz mem  "
                                   f"{s['power.draw']:>6} W  {s['temperature.gpu']:>3} C  {s['utilization.gpu']:>3} %"))
        if args.verbose else None,
    )
    if args.csv:
        monitor.save_csv(samples, Path(args.csv))
        print(f"CSV: {args.csv}")
    summary = monitor.summarize(samples)
    if summary is None:
        print("No load detected (GPU usage < 90 %). Did the benchmark run?")
    else:
        print(f"\nUnder load ({summary.samples_under_load} samples):")
        print(f"  mean clock {summary.clock_mean:.0f} MHz (min {summary.clock_min:.0f})")
        print(f"  memory {summary.mem_clock:.0f} MHz")
        print(f"  mean power {summary.power_mean:.0f} W of {summary.power_limit:.0f} W "
              f"({summary.power_limited_pct:.0f} % of the time at the limit)")
        print(f"  max temperature {summary.temp_max:.0f} C"
              + (f" ({summary.thermal_limited_pct:.0f} % of the time in thermal slowdown)" if summary.from_driver else ""))
        print(f"  limiter: {summary.limiter}"
              + ("  [from driver clock event reasons]" if summary.from_driver else "  [estimated from power draw]"))
    resets = monitor.driver_resets(start)
    print(f"\nDriver resets while logging: {len(resets) or 'none'}")
    for r in resets:
        print(f"  {r}")


def cmd_guide(args) -> None:
    from .guide import Console, Guide, RealBackend, session_path

    try:
        Guide(Console(), RealBackend(), session_path(), seconds=args.seconds).run(restart=args.restart)
    except (KeyboardInterrupt, EOFError):
        print("\nStopped. Progress is saved; run 'gputune guide' to continue.")


def cmd_compare(args) -> None:
    c = bench.compare(args.a, args.b, args.noise)
    print(f"A: mean {c.mean_a:.0f} ({len(args.a)} runs)   B: mean {c.mean_b:.0f} ({len(args.b)} runs)")
    print(c.verdict + f"  [threshold +/-{c.threshold:.0f}]")
    for w in c.warnings:
        print(f"Warning: {w}")


DOUBLE_CLICK_GUIDE = """
Double-clicking gputune.exe always opens the guide, and it remembers where you left off.
For the other commands (info, show, monitor, compare...), open a terminal in this folder:
click the File Explorer address bar, type  powershell , press Enter, then run  .\\gputune.exe --help

Basics: https://github.com/farevoir/gputune/blob/main/docs/fundamentals.md
"""


def launched_by_double_click() -> bool:
    """True when the console belongs only to this program (opened from Explorer).

    A terminal adds its own process to the console; a PyInstaller one-file build adds a
    bootloader process, so it is allowed one more.
    """
    try:
        import ctypes

        buf = (ctypes.c_uint * 4)()
        count = ctypes.windll.kernel32.GetConsoleProcessList(buf, 4)
    except (AttributeError, OSError):
        return False
    own = 2 if getattr(sys, "frozen", False) else 1
    return 0 < count <= own


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="gputune", description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    p.add_argument("--cfg", help="path to the GPU .cfg file (auto-detected by default)")
    sub = p.add_subparsers(dest="cmd", required=True)

    sub.add_parser("info", help="summary of every profile").set_defaults(func=cmd_info)

    s = sub.add_parser("show", help="curve of one profile")
    s.add_argument("profile", help="1-5, startup or defaults")
    s.add_argument("--min-mv", type=float, default=800)
    s.add_argument("--max-mv", type=float, default=1050)
    s.set_defaults(func=cmd_show)

    b = sub.add_parser("build", help="stage a new curve (does not touch Afterburner)")
    b.add_argument("--to", required=True, help="target profile (1-5)")
    b.add_argument("--offset", type=float, required=True, help="offset over the factory curve (MHz)")
    b.add_argument("--cap", type=float, help="flatten the curve at this clock (undervolt)")
    b.add_argument("--mem", type=float, help="memory offset (MHz)")
    b.add_argument("--template", help="profile to copy fan/power settings from (default: the target)")
    b.add_argument("--max-offset", type=float, default=curve.DEFAULT_MAX_OFFSET_MHZ)
    b.add_argument("--max-mhz", type=float, default=curve.DEFAULT_MAX_MHZ)
    b.add_argument("--out", help="where to save the staged .cfg")
    b.add_argument("--dry-run", action="store_true")
    b.set_defaults(func=cmd_build)

    a = sub.add_parser("apply", help="apply the staged .cfg (UAC)")
    a.add_argument("--profile", type=int, help="profile to load when relaunching Afterburner")
    a.add_argument("--staged", help="staged file (default: the one from 'build')")
    a.add_argument("--force", action="store_true", help="allow unverified Afterburner versions")
    a.set_defaults(func=cmd_apply)

    sub.add_parser("backup", help="back up the .cfg").set_defaults(func=cmd_backup)

    r = sub.add_parser("restore", help="restore a backup (UAC)")
    r.add_argument("file")
    r.add_argument("--profile", type=int)
    r.set_defaults(func=cmd_restore)

    m = sub.add_parser("monitor", help="log the GPU during a benchmark")
    m.add_argument("--seconds", type=float, default=90)
    m.add_argument("--interval", type=float, default=2)
    m.add_argument("--csv")
    m.add_argument("-v", "--verbose", action="store_true")
    m.set_defaults(func=cmd_monitor)

    g = sub.add_parser("guide", help="step-by-step tuning assistant (start here)")
    g.add_argument("--seconds", type=float, default=120, help="how long to log each benchmark run")
    g.add_argument("--restart", action="store_true", help="ignore the saved session and start over")
    g.set_defaults(func=cmd_guide)

    c = sub.add_parser("compare", help="is the difference between two profiles real or noise?")
    c.add_argument("--a", type=float, nargs="+", required=True, help="scores of profile A")
    c.add_argument("--b", type=float, nargs="+", required=True, help="scores of profile B")
    c.add_argument("--noise", type=float, default=bench.DEFAULT_NOISE_PCT, help="assumed run-to-run noise (%%)")
    c.set_defaults(func=cmd_compare)

    if (sys.argv[1:] if argv is None else argv) == []:
        if launched_by_double_click():
            # Regular users double-click the .exe: take them straight into the guide.
            cmd_guide(argparse.Namespace(seconds=120, restart=False))
            print(DOUBLE_CLICK_GUIDE)
            input("Press Enter to close...")
        else:
            p.print_usage()
            print("New here? Run 'gputune guide'. All commands: 'gputune --help'.")
        return

    args = p.parse_args(argv)
    args.func(args)


if __name__ == "__main__":
    main()
