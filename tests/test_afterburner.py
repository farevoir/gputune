from pathlib import Path

import pytest

from gputune.afterburner import CfgFile, VFCurve, normalize_section

FIXTURE = Path(__file__).parent / "fixtures" / "rtx5070ti_ab466.cfg"


@pytest.fixture
def cfg() -> CfgFile:
    return CfgFile.load(FIXTURE)


def test_roundtrip_byte_identical(cfg, tmp_path):
    out = tmp_path / "out.cfg"
    cfg.save(out)
    assert out.read_bytes() == FIXTURE.read_bytes()


def test_curve_hex_roundtrip(cfg):
    for section in cfg.profile_sections():
        raw = cfg.get(section, "VFCurve")
        if raw:
            assert VFCurve.from_hex(raw).to_hex() == raw.upper()


def test_curve_structure(cfg):
    c = cfg.curve("Profile3")
    assert len(c.points) == 127
    assert c.points[0].mv == 450
    assert all(b == 0 for b in c.tail)


def test_known_profiles(cfg):
    p3 = cfg.curve("Profile3")
    assert p3.point_at(900).mhz == pytest.approx(2860)
    assert p3.flat_from_mv() == 900

    p4 = cfg.curve("Profile4")
    assert p4.point_at(965).mhz == pytest.approx(3045)
    assert p4.point_at(925).mhz < 3045
    assert cfg.get("Profile4", "MemClkBoost") == "3000000"


def test_set_preserves_other_lines(cfg):
    before = list(cfg.lines)
    cfg.set("Profile3", "MemClkBoost", "1500000")
    changed = [i for i, (a, b) in enumerate(zip(before, cfg.lines)) if a != b]
    assert len(changed) == 1
    assert cfg.get("Profile3", "MemClkBoost") == "1500000"
    assert len(cfg.lines) == len(before)


def test_set_new_key_stays_in_section(cfg):
    cfg.set("Profile1", "NewKey", "1")
    assert cfg.get("Profile1", "NewKey") == "1"
    assert cfg.get("Profile2", "NewKey") is None


def test_normalize_section():
    assert normalize_section("4") == "Profile4"
    assert normalize_section("startup") == "Startup"
    with pytest.raises(ValueError):
        normalize_section("perfil-raro")
