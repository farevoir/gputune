"""`gputune guide`: an interactive, step-by-step tuning assistant that needs no AI.

The user runs the benchmark and the stability tests; the guide measures, decides with
`rules`, explains why, applies with a backup, and remembers progress between sessions.
"""

from __future__ import annotations

import json
import subprocess
from datetime import datetime
from pathlib import Path
from typing import Protocol

from . import apply, curve, rules
from .afterburner import CfgFile, find_gpu_cfgs, normalize_section
from .gpudb import GpuProfile, lookup
from .monitor import LoadSummary
from .rules import Params, Trial, TuneState
from .staging import StageError, stage

FUNDAMENTALS = "https://github.com/farevoir/gputune/blob/main/docs/fundamentals.md"


class Console:
    def say(self, text: str = "") -> None:
        print(text)

    def ask(self, prompt: str) -> str:
        # strip a UTF-8 BOM too: PowerShell adds one when piping answers in
        return input(prompt).replace("﻿", "").strip()

    def ask_yes(self, prompt: str, default: bool = True) -> bool:
        hint = "[Y/n]" if default else "[y/N]"
        while True:
            answer = self.ask(f"{prompt} {hint} ").lower()
            if not answer:
                return default
            if answer in ("y", "yes", "s", "si", "sí"):
                return True
            if answer in ("n", "no"):
                return False

    def ask_scores(self, prompt: str, count: int = 3) -> list[float]:
        while True:
            raw = self.ask(prompt).replace(",", " ").split()
            try:
                scores = [float(x) for x in raw]
            except ValueError:
                scores = []
            if len(scores) >= count:
                return scores
            self.say(f"  Please type {count} numbers separated by spaces, e.g. 7213 7233 7220")


class Backend(Protocol):
    def gpu_name(self) -> str: ...
    def afterburner_version(self) -> str | None: ...
    def cfg_path(self) -> Path | None: ...
    def apply(self, cfg: CfgFile, profile_number: int) -> str: ...
    def measure(self, seconds: float) -> tuple[LoadSummary | None, int]: ...


class RealBackend:
    def gpu_name(self) -> str:
        try:
            return subprocess.run(["nvidia-smi", "--query-gpu=name", "--format=csv,noheader"],
                                  capture_output=True, text=True, check=True).stdout.splitlines()[0].strip()
        except (OSError, subprocess.CalledProcessError, IndexError):
            return ""

    def afterburner_version(self) -> str | None:
        return apply.afterburner_version()

    def cfg_path(self) -> Path | None:
        found = find_gpu_cfgs()
        return max(found, key=lambda p: p.stat().st_size) if found else None

    def apply(self, cfg: CfgFile, profile_number: int) -> str:
        target = self.cfg_path()
        staged = apply.staged_path()
        cfg.save(staged)
        apply.backup(target)
        return apply.apply_elevated(staged, target, profile=profile_number)

    def measure(self, seconds: float) -> tuple[LoadSummary | None, int]:
        from . import monitor

        start = datetime.now()
        summary = monitor.summarize(monitor.record(seconds, 2.0))
        return summary, len(monitor.driver_resets(start))


def session_path() -> Path:
    return apply.data_dir() / "guide_session.json"


class Guide:
    def __init__(self, console: Console, backend: Backend, session_file: Path, seconds: float = 120):
        self.c = console
        self.b = backend
        self.session_file = session_file
        self.seconds = seconds
        self.data: dict = {}
        self.state = TuneState()
        self.gpu: GpuProfile | None = None

    # ---------- persistence ----------
    def load(self) -> bool:
        if not self.session_file.exists():
            return False
        self.data = json.loads(self.session_file.read_text(encoding="utf-8"))
        self.state = TuneState.from_dict(self.data.get("state", {}))
        return True

    def save(self) -> None:
        self.data["state"] = self.state.to_dict()
        self.data["updated"] = datetime.now().isoformat(timespec="seconds")
        self.session_file.parent.mkdir(parents=True, exist_ok=True)
        self.session_file.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    # ---------- flow ----------
    def run(self, restart: bool = False) -> None:
        c = self.c
        c.say("=== gputune guide ===")
        c.say("Step by step: you run the benchmark and the tests, I measure, decide and explain why.")
        c.say(f"New to this? Read the 10-minute basics first: {FUNDAMENTALS}\n")

        if not restart and self.load() and self.data.get("phase") not in (None, "done"):
            if c.ask_yes(f"Continue the session from {self.data.get('updated', '?')} "
                         f"(phase: {self.data['phase']})?"):
                return self._dispatch()
        self.data, self.state = {"phase": "survey"}, TuneState()
        self._dispatch()

    def _dispatch(self) -> None:
        phases = {"survey": self.survey, "baseline": self.baseline, "tune": self.tune,
                  "stability": self.stability}
        while self.data.get("phase") in phases:
            if not phases[self.data["phase"]]():
                self.save()
                self.c.say("\nProgress saved. Run 'gputune guide' again to continue.")
                return
            self.save()
        if self.data.get("phase") == "done":
            self.finish()

    def _gpu(self) -> GpuProfile:
        if self.gpu is None:
            self.gpu = lookup(self.data.get("gpu_name", ""))
        return self.gpu

    def survey(self) -> bool:
        c = self.c
        name = self.b.gpu_name()
        if not name:
            c.say("I could not find an NVIDIA GPU (nvidia-smi did not answer). gputune needs an NVIDIA card.")
            return False
        self.data["gpu_name"] = name
        gpu = self._gpu()
        c.say(f"GPU: {name}")
        c.say(f"Starting points: {gpu.name}" + (" (no model-specific data yet: conservative defaults)"
                                                if gpu.name.startswith("generic") else ""))
        version = self.b.afterburner_version()
        if not apply.is_supported(version):
            c.say(f"MSI Afterburner {version or 'was not found'}: gputune is verified with 4.6.6 only. "
                  "Install Afterburner 4.6.6 and run the guide again.")
            return False
        path = self.b.cfg_path()
        if path is None:
            c.say("Afterburner has no profile file for this GPU yet. Open Afterburner, press the save icon and "
                  "pick slot 1, then run the guide again.")
            return False
        cfg = CfgFile.load(path)
        if curve.find_stock_section(cfg) is None:
            c.say("I need one Afterburner profile with factory settings to start from. In Afterburner press "
                  "Reset (the circular arrow), then the save icon, and pick a free slot. Then run the guide again.")
            return False

        c.say("\nYour Afterburner profiles:")
        stock = cfg.curve(curve.find_stock_section(cfg))
        for section in cfg.profile_sections():
            if not section.startswith("Profile"):
                continue
            cur = cfg.curve(section)
            text = "empty" if cur is None else (
                "factory" if all(p.offset == 0 for p in cur.points) else
                f"tuned, up to {curve.summarize(cur, stock).max_mhz:.0f} MHz")
            c.say(f"  {section.removeprefix('Profile')}: {text}")
        slot = ""
        while slot not in [s.removeprefix("Profile") for s in cfg.profile_sections() if s.startswith("Profile")]:
            slot = c.ask("Which profile slot may I use for the new settings? (it will be overwritten; "
                         "a backup is made first) ")
        self.data["slot"] = int(slot)
        self.data["phase"] = "baseline"
        return True

    def _current_params(self) -> Params:
        c = self.c
        if c.ask_yes("Is the card running at factory settings right now (no Afterburner profile applied)?"):
            return Params()
        cfg = CfgFile.load(self.b.cfg_path())
        while True:
            number = c.ask("Which Afterburner profile number is applied now? ")
            try:
                section = normalize_section(number)
                cur = cfg.curve(section)
            except (ValueError, KeyError):
                cur = None
            if cur is not None:
                stock = cfg.curve(curve.find_stock_section(cfg))
                s = curve.summarize(cur, stock)
                mem = int(cfg.get(section, "MemClkBoost") or 0) / 1000
                return Params(s.offset_mhz or 0, s.max_mhz if s.flat_from_mv else None, mem)
            c.say("  That profile has no curve. Type a number between 1 and 5.")

    def _measure_round(self, label: str) -> Trial | None:
        c = self.c
        c.say(f"\n--- Measure: {label} ---")
        c.say("Use the same benchmark every time (3DMark Steel Nomad is a good choice), close other apps, "
              "and let the PC idle a few minutes first.")
        if not c.ask_yes("Ready? I will log the GPU while you run the benchmark once.", default=True):
            return None
        c.say(f"Start the benchmark now. Logging for {self.seconds:.0f} s...")
        summary, resets = self.b.measure(self.seconds)
        if summary is None:
            c.say("I saw no full GPU load. Make sure the benchmark runs while I log.")
            if not c.ask_yes("Try the logging again?"):
                return None
            return self._measure_round(label)
        c.say(f"  clock {summary.clock_mean:.0f} MHz, {summary.power_mean:.0f} W of {summary.power_limit:.0f} W, "
              f"max {summary.temp_max:.0f} C -> limiter: {summary.limiter}")
        crashed = resets > 0
        if crashed:
            c.say(f"  The graphics driver reset {resets} time(s) while logging: this setting is unstable.")
        elif c.ask_yes("Did the benchmark crash, freeze or show artifacts (colored dots, flicker)?", default=False):
            crashed = True
        scores = [] if crashed else c.ask_scores(
            "Run it 2 more times. Type the 3 scores (this one first), separated by spaces: ")
        return Trial(Params(), scores, limiter=summary.limiter_kind, clock_mean=summary.clock_mean,
                     power_mean=summary.power_mean, crashed=crashed)

    def baseline(self) -> bool:
        params = self._current_params()
        trial = self._measure_round("baseline (current settings)")
        if trial is None:
            return False
        if trial.crashed:
            self.c.say("Your current settings are already unstable. Reset Afterburner to factory settings and "
                       "start the guide again.")
            return False
        trial.params = params
        rules.start(self.state, trial)
        self.data["phase"] = "tune"
        return True

    def _apply(self, params: Params) -> bool:
        c = self.c
        path = self.b.cfg_path()
        cfg = CfgFile.load(path)
        target = f"Profile{self.data['slot']}"
        gpu = self._gpu()
        try:
            stage(cfg, target, params.offset, params.cap, params.mem,
                  max_offset_mhz=max(curve.DEFAULT_MAX_OFFSET_MHZ, gpu.max_offset))
        except StageError as e:
            c.say("I will not apply this, the curve failed the safety checks:")
            for problem in e.problems[:5]:
                c.say(f"  - {problem}")
            return False
        c.say("Applying (a backup is made first). Accept the Windows UAC prompt; it may open behind other windows.")
        result = self.b.apply(cfg, self.data["slot"])
        if result != "OK":
            c.say(f"Could not apply: {result}")
            return False
        c.say(f"Applied to Afterburner profile {self.data['slot']}: {params.describe()}.")
        return True

    def tune(self) -> bool:
        c = self.c
        gpu = self._gpu()
        proposal = rules.propose(self.state, gpu)
        if proposal is None:
            c.say("\nNo further change is worth testing: the last steps stopped giving measurable gains.")
            self.data["phase"] = "stability"
            return True
        best = self.state.best
        c.say(f"\nBest so far: {best.params.describe()} -> mean score "
              f"{sum(best.scores) / len(best.scores):.0f}")
        c.say(f"Next change ({proposal.variable}): {proposal.params.describe()}")
        c.say(f"Why: {proposal.why}")
        if not c.ask_yes("Apply this change?"):
            if c.ask_yes("Stop tuning and go to the stability tests with the best settings?", default=False):
                self.data["phase"] = "stability"
                return True
            return False
        if not self._apply(proposal.params):
            return False
        trial = self._measure_round(proposal.params.describe())
        if trial is None:
            return False
        trial.params, trial.variable = proposal.params, proposal.variable
        comparison = rules.evaluate(self.state, trial)
        if trial.verdict == "crash":
            c.say("Unstable: back to the best settings, and this variable is done.")
        else:
            c.say(f"Result: {comparison.diff:+.0f} points ({comparison.diff_pct:+.1f} %) vs the best so far.")
            c.say({
                "better": "  A real improvement: adopted as the new best.",
                "worse": "  A real loss: back to the best settings, and this variable is done.",
                "noise": "  Not adopted yet: a difference this small cannot be told apart from run-to-run noise.",
            }[trial.verdict])
        return True

    def stability(self) -> bool:
        c = self.c
        gpu = self._gpu()
        best = self.state.best.params
        c.say(f"\n--- Stability check: {best.describe()} ---")
        c.say("A benchmark proves little; daily use needs these to pass (fundamentals §6).")
        if self.data.get("applied") != best.describe():
            if not self._apply(best):
                return False
            self.data["applied"] = best.describe()
            self.save()
        for key, text in rules.STABILITY_TESTS:
            c.say(f"\n  Test: {text}")
            if not c.ask_yes("  Did it pass?", default=False):
                self.state.stability_failures += 1
                safer = rules.step_back(best, key, gpu)
                if self.state.stability_failures > 3 or safer == best:
                    c.say("Several stability failures. Use factory settings (Reset in Afterburner) or your "
                          "previous profile, and please report your card's results in a GitHub issue.")
                    self.data["phase"] = "done"
                    self.data["result"] = "unstable"
                    return True
                c.say(f"  Stepping back to safer settings: {safer.describe()}. Then repeat the tests.")
                self.state.best = Trial(safer, self.state.best.scores, limiter=self.state.best.limiter,
                                        clock_mean=self.state.best.clock_mean, variable=None, verdict="stepped back")
                return True
        self.data["phase"] = "done"
        self.data["result"] = "stable"
        return True

    def finish(self) -> None:
        c = self.c
        c.say("\n=== Done ===")
        base, best = self.state.baseline, self.state.best
        if base and best and base.scores and best.scores:
            mb, mt = sum(base.scores) / len(base.scores), sum(best.scores) / len(best.scores)
            c.say(f"Baseline: {base.params.describe()} -> {mb:.0f}")
            c.say(f"Final:    {best.params.describe()} -> {mt:.0f} ({100 * (mt - mb) / mb:+.1f} %)")
        if self.data.get("result") == "stable":
            c.say(f"\nThe settings are in Afterburner profile {self.data.get('slot')}. To apply them at every "
                  "Windows start: load that profile in Afterburner and click the Windows logo button.")
        c.say(f"Backups of every change: {apply.backup_dir()}")
