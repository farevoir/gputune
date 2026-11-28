from pathlib import Path

from gputune import bench, monitor
from gputune.apply import render_apply_script


def test_compare_real_session_noise():
    # Same profile, two runs: 7377 and 7263 -> must not be declared a real difference vs 7324
    c = bench.compare([7377, 7263], [7324, 7332])
    assert not c.real


def test_compare_real_improvement():
    # Profile 3 (~7220) vs final profile 4 (7448, 7469, 7500)
    c = bench.compare([7213, 7233, 7220], [7448, 7469, 7500])
    assert c.real and c.diff > 0
    assert c.warnings == []


def test_compare_warns_with_few_runs():
    c = bench.compare([7213], [7233])
    assert len(c.warnings) == 2
    assert not c.real


def _s(util, clk, power, limit="300.00"):
    return {
        "timestamp": "t", "utilization.gpu": util, "clocks.gr": clk, "clocks.mem": "17001",
        "power.draw": power, "power.limit": limit, "temperature.gpu": "68", "fan.speed": "50",
    }


def test_summarize_power_limited():
    s = monitor.summarize([_s("98", "2767", "293"), _s("98", "2767", "294"), _s("2", "600", "30")])
    assert s.samples_under_load == 2
    assert s.power_limited_pct == 100
    assert "power" in s.limiter


def test_summarize_not_power_limited():
    s = monitor.summarize([_s("100", "2955", "275"), _s("100", "2947", "270")])
    assert s.power_limited_pct == 0
    assert "curve" in s.limiter


def _r(sample, power="Not Active", thermal="Not Active"):
    sample = dict(sample)
    sample[monitor.POWER_REASON] = power
    sample["clocks_event_reasons.sw_thermal_slowdown"] = thermal
    sample["clocks_event_reasons.hw_slowdown"] = "Not Active"
    return sample


def test_summarize_driver_power_cap_overrides_heuristic():
    # Draw below 97 % of the limit, but the driver says SW Power Cap is active
    s = monitor.summarize([_r(_s("99", "2767", "280"), power="Active")] * 3)
    assert s.from_driver
    assert s.power_limited_pct == 100
    assert "power" in s.limiter


def test_summarize_driver_thermal():
    s = monitor.summarize([_r(_s("99", "2900", "250"), thermal="Active")] * 2 + [_r(_s("99", "2900", "250"))])
    assert s.thermal_limited_pct > 60
    assert "temperature" in s.limiter


def test_summarize_driver_curve_limited():
    s = monitor.summarize([_r(_s("100", "2955", "275"))] * 3)
    assert s.from_driver and s.power_limited_pct == 0
    assert "curve" in s.limiter


def test_summarize_no_load():
    assert monitor.summarize([_s("3", "800", "40")]) is None


def test_cli_without_arguments_prints_usage(capsys):
    from gputune import cli

    cli.main([])
    out = capsys.readouterr().out
    assert "usage: gputune" in out and "info" in out


def test_apply_script_rendering():
    script = render_apply_script(
        Path(r"C:\tmp\staged.cfg"), Path(r"C:\AB\Profiles\x.cfg"), Path(r"C:\AB\MSIAfterburner.exe"), 4, Path(r"C:\tmp\l.log")
    )
    assert "-Profile4" in script
    assert "__" not in script
    assert r"C:\AB\MSIAfterburner.exe" in script
