"""The compute cap is a budget that is checked before it is spent, not after."""

from __future__ import annotations

import pytest

from darwin.config import load_config
from darwin.core.engine import EvolutionEngine
from darwin.core.mutate import Mutator
from darwin.eval.fitness import Fitness
from darwin.eval.task import Task
from darwin.safety.guards import Guards
from darwin.sandbox.local import LocalSandboxPool
from darwin.server.events import EventChannel


class _CountingMutator(Mutator):
    generations_bred = 0

    def mutate_offspring(self, *args, **kwargs):
        self.generations_bred += 1
        return super().mutate_offspring(*args, **kwargs)


def _run(monkeypatch, **env):
    for var in ("FEATURE_DAYTONA", "FEATURE_BRAINTRUST", "FEATURE_FIREWORKS"):
        monkeypatch.setenv(var, "0")
    for key, value in env.items():
        monkeypatch.setenv(key, str(value))
    config, task, channel = load_config(), Task.load("coding_bench"), EventChannel()
    pool = LocalSandboxPool()
    mutator = _CountingMutator(config, task)
    engine = EvolutionEngine(
        config,
        fitness=Fitness(config, task),
        sandboxes=pool,
        mutator=mutator,
        guards=Guards(config, sandboxes=pool, events=channel),
        events=channel,
    )
    try:
        record = engine.run(task)
    finally:
        pool.close()
    evaluated = sum(e["type"] == "variant_evaluated" for e in channel.events)
    capped = any(e["payload"].get("guard") == "cap_reached" for e in channel.events)
    return record, evaluated, capped, mutator


@pytest.mark.parametrize(("cap", "population", "expected"), [(10, 60, 10), (10, 4, 8), (8, 4, 8)])
def test_evaluations_never_exceed_the_cap(monkeypatch, cap, population, expected):
    _, evaluated, capped, _ = _run(
        monkeypatch, MAX_TOTAL_SANDBOXES=cap, POPULATION_SIZE=population
    )
    assert evaluated == expected
    assert capped


def test_default_run_fits_the_default_cap(monkeypatch):
    record, evaluated, capped, _ = _run(monkeypatch)
    assert record.fitness_curve == [0.375, 0.5, 0.625, 0.75, 0.875, 1.0]
    assert evaluated == 48
    assert not capped


def test_last_generation_is_not_bred_from(monkeypatch):
    _, _, _, mutator = _run(monkeypatch, GENERATIONS=2, POPULATION_SIZE=4)
    assert mutator.generations_bred == 1
