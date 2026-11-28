from gputune import rules
from gputune.gpudb import GENERIC, lookup
from gputune.rules import CORE, MEM, Params, Trial, TuneState

GPU = lookup("NVIDIA GeForce RTX 5070 Ti")


def _state(params=Params(), scores=(7000, 7010, 6990), limiter="power", clock=2700) -> TuneState:
    s = TuneState()
    rules.start(s, Trial(params, list(scores), limiter=limiter, clock_mean=clock, power_mean=295))
    return s


def _trial(proposal, scores, limiter="power", crashed=False):
    return Trial(proposal.params, list(scores), limiter=limiter, crashed=crashed, variable=proposal.variable)


def test_lookup_known_and_generic():
    assert GPU.name == "RTX 5070 Ti"
    assert lookup("NVIDIA GeForce RTX 3060") is GENERIC


def test_first_step_from_stock_is_an_undervolt():
    p = rules.propose(_state(), GPU)
    assert p.variable == CORE
    assert p.params.cap == GPU.start_cap and p.params.offset == GPU.start_offset
    assert "undervolt" in p.why.lower()


def test_generic_gpu_caps_at_baseline_clock():
    p = rules.propose(_state(clock=2712), GENERIC)
    assert p.params.cap == 2700  # floored to 15 MHz


def test_power_limited_raises_offset_keeping_cap():
    s = _state(Params(300, 2800, 0), limiter="power")
    p = rules.propose(s, GPU)
    assert p.params == Params(330, 2800, 0)
    assert "power limit" in p.why


def test_curve_limited_raises_cap():
    s = _state(Params(300, 2800, 0), limiter="curve")
    p = rules.propose(s, GPU)
    assert p.params == Params(300, 2830, 0)


def test_temperature_limited_skips_to_memory_with_advice():
    s = _state(Params(300, 2800, 0), limiter="temperature")
    p = rules.propose(s, GPU)
    assert p.variable == MEM and p.params.mem == GPU.start_mem
    assert "airflow" in p.why


def test_real_improvement_is_adopted():
    s = _state(Params(300, 2800, 0))
    p = rules.propose(s, GPU)
    rules.evaluate(s, _trial(p, (7300, 7310, 7290)))
    assert s.best.params == p.params and s.best.verdict == "better"


def test_two_noise_results_finish_the_variable_and_keep_best():
    s = _state(Params(300, 2800, 0))
    best = s.best
    for _ in range(2):
        p = rules.propose(s, GPU)
        assert p.variable == CORE
        rules.evaluate(s, _trial(p, (7005, 6995, 7012)))
    assert CORE in s.done_vars
    assert s.best is best and s.frontier is best
    assert rules.propose(s, GPU).variable == MEM


def test_noise_steps_from_the_noisy_trial():
    s = _state(Params(300, 2800, 0))
    p1 = rules.propose(s, GPU)
    rules.evaluate(s, _trial(p1, (7005, 6995, 7012)))
    p2 = rules.propose(s, GPU)
    assert p2.params.offset == p1.params.offset + GPU.step_core


def test_crash_finishes_variable_and_returns_to_best():
    s = _state(Params(300, 2800, 0))
    p = rules.propose(s, GPU)
    rules.evaluate(s, _trial(p, (), crashed=True))
    assert s.trials[-1].verdict == "crash"
    assert CORE in s.done_vars and s.frontier is s.best


def test_core_limit_is_respected():
    s = _state(Params(GPU.max_offset, 2800, 0), limiter="power")
    p = rules.propose(s, GPU)
    assert p.variable == MEM
    assert "limit" in p.why


def test_finished_when_all_variables_done():
    s = _state(Params(300, 2800, 1000))
    s.done_vars = [CORE, MEM]
    assert rules.propose(s, GPU) is None


def test_memory_respects_max():
    s = _state(Params(300, 2800, GPU.max_mem))
    s.done_vars = [CORE]
    assert rules.propose(s, GPU) is None


def test_step_back():
    p = Params(437, 3045, 3000)
    assert rules.step_back(p, "vram", GPU) == Params(437, 3045, 2500)
    assert rules.step_back(p, "game", GPU) == Params(437, 3015, 3000)


def test_state_roundtrip():
    s = _state(Params(300, 2800, 0))
    p = rules.propose(s, GPU)
    rules.evaluate(s, _trial(p, (7300, 7310, 7290)))
    again = TuneState.from_dict(s.to_dict())
    assert again.to_dict() == s.to_dict()
    assert isinstance(again.best.params, Params)
