from dataclasses import replace
from pathlib import Path

import pytest

from gputune import curve
from gputune.afterburner import CfgFile, VFCurve

FIXTURE = Path(__file__).parent / "fixtures" / "rtx5070ti_ab466.cfg"


@pytest.fixture
def cfg() -> CfgFile:
    return CfgFile.load(FIXTURE)


@pytest.fixture
def stock(cfg) -> VFCurve:
    return cfg.curve(curve.find_stock_section(cfg))


def test_find_stock_section(cfg):
    assert curve.find_stock_section(cfg) == "Profile1"


def test_detect_flat_base(cfg, stock):
    # Afterburner 4.6.6 on an RTX 5070 Ti: fake base ~4826-4844 in flattened points
    assert 4700 < curve.detect_flat_base(cfg, stock) < 5000


def test_build_undervolt(cfg, stock):
    flat_base = curve.detect_flat_base(cfg, stock)
    new = curve.build_curve(stock, 437, 3045, flat_base)
    assert curve.validate(new, stock) == []
    assert new.max_mhz == pytest.approx(3045)
    assert new.point_at(850).mhz == pytest.approx(stock.point_at(850).base + 437)
    assert new.flat_from_mv() is not None
    assert 950 <= new.flat_from_mv() <= 975


def test_build_plain_offset(stock):
    new = curve.build_curve(stock, 200)
    assert all(p.offset == 200 for p in new.points)
    assert new.flat_from_mv() is None


def test_build_keeps_voltages_and_header(stock):
    new = curve.build_curve(stock, 300, 2900)
    assert [p.mv for p in new.points] == [p.mv for p in stock.points]
    assert new.header == stock.header and new.tail == stock.tail


def test_validate_rejects_excessive_offset(stock):
    errors = curve.validate(curve.build_curve(stock, 700), stock)
    assert any("offset" in e for e in errors)


def test_validate_rejects_non_monotonic(stock):
    new = curve.build_curve(stock, 300, 2900)
    i = len(new.points) // 2
    new.points[i] = replace(new.points[i], offset=new.points[i].offset - 500)
    errors = curve.validate(new, stock)
    assert any("monotonic" in e for e in errors)


def test_validate_rejects_changed_voltage(stock):
    new = curve.build_curve(stock, 100)
    new.points[10] = replace(new.points[10], mv=new.points[10].mv + 5)
    assert any("voltage" in e for e in curve.validate(new, stock))


def test_core_clk_boost_learned(cfg):
    # Real profiles: 2860 -> -544296, 3045 -> -359000. K ~ 3404 MHz.
    assert curve.core_clk_boost(cfg, 437, 3045) == pytest.approx(-359000, abs=500)
    assert curve.core_clk_boost(cfg, 400, None) == 400000


def test_summarize(cfg, stock):
    s = curve.summarize(cfg.curve("Profile3"), stock)
    assert s.max_mhz == pytest.approx(2860)
    assert s.flat_from_mv == 900
    assert s.offset_mhz == pytest.approx(437)
    assert curve.summarize(cfg.curve("Profile2"), stock).offset_mhz == 0
