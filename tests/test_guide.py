"""End-to-end run of the guide against a simulated GPU and a scripted user."""

import shutil
from pathlib import Path

from gputune import curve
from gputune.afterburner import CfgFile
from gputune.guide import Console, Guide
from gputune.monitor import LoadSummary
from gputune.rules import Params

FIXTURE = Path(__file__).parent / "fixtures" / "rtx5070ti_ab466.cfg"
CRASH_CLOCK = 2870      # the simulated chip is unstable above this sustained clock
ARTIFACT_MEM = 2500     # and shows artifacts above this memory offset


class SimGpu:
    """Toy model: undervolting frees power; offset helps until the chip becomes unstable."""

    def __init__(self, cfg_path: Path):
        self.path = cfg_path
        self.params = Params()
        self.applied = []

    def gpu_name(self):
        return "NVIDIA GeForce RTX 5070 Ti"

    def afterburner_version(self):
        return "4.6.6.16757"

    def cfg_path(self):
        return self.path

    def apply(self, cfg: CfgFile, profile_number: int) -> str:
        cfg.save(self.path)
        section = f"Profile{profile_number}"
        stock = cfg.curve(curve.find_stock_section(cfg))
        s = curve.summarize(cfg.curve(section), stock)
        mem = int(cfg.get(section, "MemClkBoost")) / 1000
        self.params = Params(s.offset_mhz, s.max_mhz if s.flat_from_mv else None, mem)
        self.applied.append(self.params)
        return "OK"

    def clock(self) -> float:
        p = self.params
        return 2700.0 if p.cap is None else min(p.cap, 2600 + p.offset) - 15

    def limiter_pct(self) -> float:
        p = self.params
        return 100.0 if p.cap is None or 2600 + p.offset < p.cap else 0.0

    def measure(self, seconds):
        p = self.params
        summary = LoadSummary(30, self.clock(), self.clock(), 14001 + p.mem, 280, 300,
                              self.limiter_pct(), 68, 0.0, True)
        resets = 1 if self.clock() > CRASH_CLOCK else 0
        return summary, resets

    def score(self) -> float:
        return 6900 + 1.2 * (self.clock() - 2600) + 0.05 * self.params.mem


class ScriptedUser(Console):
    def __init__(self, sim: SimGpu, slot: str = "4"):
        self.sim, self.slot, self.log = sim, slot, []

    def say(self, text=""):
        self.log.append(text)

    def ask(self, prompt):
        self.log.append(prompt)
        if "slot" in prompt:
            return self.slot
        if "Continue the session" in prompt:
            return "n"
        if "factory settings right now" in prompt:
            return "y"
        if "crash, freeze or show artifacts" in prompt:
            return "y" if self.sim.params.mem > ARTIFACT_MEM else "n"
        if "Type the 3 scores" in prompt:
            s = self.sim.score()
            return f"{s - 12:.0f} {s:.0f} {s + 12:.0f}"
        return "y"


def test_full_session(tmp_path):
    cfg_path = tmp_path / "gpu.cfg"
    shutil.copy(FIXTURE, cfg_path)
    sim = SimGpu(cfg_path)
    user = ScriptedUser(sim)
    session = tmp_path / "session.json"

    guide = Guide(user, sim, session, seconds=1)
    guide.run()

    state = guide.state
    assert guide.data["phase"] == "done" and guide.data["result"] == "stable"
    assert state.baseline.params == Params()
    best = state.best.params
    # undervolted, below the simulated crash point, memory below the artifact point
    assert best.cap is not None and best.mem <= ARTIFACT_MEM
    assert min(best.cap, 2600 + best.offset) - 15 <= CRASH_CLOCK
    assert sum(state.best.scores) > sum(state.baseline.scores)
    verdicts = {t.verdict for t in state.trials[1:]}
    assert "crash" in verdicts and "better" in verdicts
    assert len(state.trials) < 40
    # what Afterburner holds at the end is exactly the reported best
    assert sim.params == best
    assert "Done" in " ".join(user.log)
    assert session.exists()


def test_resume_after_stopping(tmp_path):
    cfg_path = tmp_path / "gpu.cfg"
    shutil.copy(FIXTURE, cfg_path)
    sim = SimGpu(cfg_path)

    class StopsAtFirstChange(ScriptedUser):
        def ask(self, prompt):
            if "Apply this change?" in prompt or "Stop tuning" in prompt:
                return "n"
            return super().ask(prompt)

    session = tmp_path / "session.json"
    first = Guide(StopsAtFirstChange(sim), sim, session, seconds=1)
    first.run()
    assert first.data["phase"] == "tune"

    class Resumes(ScriptedUser):
        def ask(self, prompt):
            return "y" if "Continue the session" in prompt else super().ask(prompt)

    second = Guide(Resumes(sim), sim, session, seconds=1)
    second.run()
    assert second.data["phase"] == "done"
    assert second.state.baseline.params == Params()


def test_unsupported_afterburner_stops_early(tmp_path):
    cfg_path = tmp_path / "gpu.cfg"
    shutil.copy(FIXTURE, cfg_path)
    sim = SimGpu(cfg_path)
    sim.afterburner_version = lambda: "4.6.4"
    user = ScriptedUser(sim)
    Guide(user, sim, tmp_path / "s.json", seconds=1).run()
    assert any("verified with 4.6.6" in line for line in user.log)
    assert sim.applied == []
