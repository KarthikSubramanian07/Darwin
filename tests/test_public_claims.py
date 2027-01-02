"""The README and the site make promises about what a run does. These tests hold the code to them."""

from __future__ import annotations

import pytest

from darwin.config import load_config
from darwin.core.engine import EvolutionEngine
from darwin.core.genome import Genome
from darwin.core.mutate import Mutator
from darwin.core.population import Variant
from darwin.eval.fitness import Fitness
from darwin.eval.task import Task
from darwin.main import RunRefusedError, build_engine, main
from darwin.safety.guards import Guards
from darwin.sandbox.local import LocalSandboxPool
from darwin.server.events import EventChannel


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for var in ("FEATURE_DAYTONA", "FEATURE_BRAINTRUST", "FEATURE_FIREWORKS"):
        monkeypatch.setenv(var, "0")
    for var in ("DAYTONA_API_KEY", "FIREWORKS_API_KEY", "DARWIN_ALLOW_LOCAL_EXEC", "AUTO_APPROVE"):
        monkeypatch.delenv(var, raising=False)


@pytest.fixture
def live_model(monkeypatch):
    """A Fireworks key is set; no request leaves the process."""
    monkeypatch.setenv("FEATURE_FIREWORKS", "1")
    monkeypatch.setenv("FIREWORKS_API_KEY", "fw_test_key")
    monkeypatch.setattr("darwin.core.fw_client.FireworksClient.catalog", lambda self: ["m/a"])


# -- model-written code only runs in real isolation ------------------------------------------ #


@pytest.mark.parametrize("daytona_flag", ["0", "1"])  # off, and on without a key
def test_model_written_code_needs_daytona(live_model, monkeypatch, daytona_flag):
    monkeypatch.setenv("FEATURE_DAYTONA", daytona_flag)
    with pytest.raises(RunRefusedError, match="DARWIN_ALLOW_LOCAL_EXEC=1"):
        build_engine(load_config(), Task.load())


@pytest.mark.parametrize("value", ["", "0", "no", "off"])
def test_only_an_explicit_yes_opts_in(live_model, monkeypatch, value):
    monkeypatch.setenv("DARWIN_ALLOW_LOCAL_EXEC", value)
    with pytest.raises(RunRefusedError):
        build_engine(load_config(), Task.load())


def test_local_opt_in_is_honoured(live_model, monkeypatch):
    monkeypatch.setenv("DARWIN_ALLOW_LOCAL_EXEC", "1")
    _, pool, _ = build_engine(load_config(), Task.load())
    pool.close()
    assert isinstance(pool, LocalSandboxPool)


def test_offline_runs_need_no_opt_in(monkeypatch):
    monkeypatch.setenv("FEATURE_DAYTONA", "1")  # wanted, but there is no key
    _, pool, _ = build_engine(load_config(), Task.load())
    pool.close()
    assert isinstance(pool, LocalSandboxPool)


def test_cli_refuses_with_a_message(live_model, monkeypatch):
    monkeypatch.setattr("sys.argv", ["darwin"])
    with pytest.raises(SystemExit, match="refusing to run model-written code"):
        main()


# -- there is no approval step, so nobody may be led to believe there is one ------------------- #


def test_asking_for_human_approval_is_refused(monkeypatch):
    monkeypatch.setenv("AUTO_APPROVE", "0")
    with pytest.raises(RunRefusedError, match="does not have yet"):
        build_engine(load_config(), Task.load())


# -- the mutator never sees an expected answer ------------------------------------------------ #


def test_no_expected_answer_reaches_the_model(live_model):
    marker = "ANSWER-MARKER"
    task = Task.load()
    for problem in task.problems:
        for case in problem.cases:
            case.expected = marker
    wrong = {p.case_id: [{"got": "nope", "error": None} for _ in p.cases] for p in task.problems}
    genome = Genome.seed(task)
    config = load_config()
    fitness, per_case = Fitness(config, task).score(wrong)

    prompts = []

    class _FW:
        enabled = True

        def catalog(self):
            return ["m/a"]

        def chat(self, **kwargs):
            prompts.append(str(kwargs))
            raise RuntimeError("stop here")

    parent = Variant(genome=genome, fitness=fitness, per_case=per_case)
    Mutator(config, task, fw=_FW()).mutate_offspring([parent], [], 1)
    assert "nope" in prompts[0]  # it does see what its own code returned
    assert marker not in prompts[0]


# -- a model only gets credit for what it wrote ------------------------------------------------ #


def _run(config, fw=None):
    task, channel, pool = Task.load(), EventChannel(), LocalSandboxPool()
    engine = EvolutionEngine(
        config,
        fitness=Fitness(config, task),
        sandboxes=pool,
        mutator=Mutator(config, task, fw=fw),
        guards=Guards(config, sandboxes=pool, events=channel),
        events=channel,
    )
    try:
        return engine.run(task), channel
    finally:
        pool.close()


def test_failed_model_calls_do_not_raise_the_score():
    class _DeadFW:
        enabled = True

        def catalog(self):
            return ["m/a", "m/b"]

        def chat(self, **_):
            raise RuntimeError("service down")

    record, channel = _run(load_config(), _DeadFW())
    assert set(record.fitness_curve) == {0.375}
    assert next(e for e in channel.events if e["type"] == "run_started")["payload"]["model_calls"]
    assert all(e["payload"]["rewrite"] is None for e in channel.events if e["type"] == "mutation")


def test_offline_runs_say_that_no_model_was_called():
    record, channel = _run(load_config())
    assert record.fitness_curve == [0.375, 0.5, 0.625, 0.75, 0.875, 1.0]
    started = next(e for e in channel.events if e["type"] == "run_started")
    assert started["payload"]["model_calls"] is False
