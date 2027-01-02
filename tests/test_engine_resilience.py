"""The loop must survive a bad generation: sandboxes fail, champions do not get lost."""

from __future__ import annotations

import pytest

from darwin.config import load_config
from darwin.core.engine import EvolutionEngine
from darwin.core.mutate import Mutator
from darwin.eval.fitness import Fitness
from darwin.eval.task import Task
from darwin.safety.guards import Guards
from darwin.sandbox.local import LocalSandboxPool


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    for var in ("FEATURE_DAYTONA", "FEATURE_BRAINTRUST", "FEATURE_FIREWORKS"):
        monkeypatch.setenv(var, "0")


class _BlipPool(LocalSandboxPool):
    """Loses the sandboxes of one generation (1-based), either as error outputs or by raising."""

    def __init__(self, generation: int, *, raises: bool, before_generation: int = 99):
        super().__init__()
        self.sizes: list[int] = []
        self._blip = generation
        self._raises = raises
        self._before = before_generation  # only genomes born before this one are hit

    def acquire(self, n):
        self.sizes.append(n)
        return super().acquire(n)

    def run_genome(self, handle, genome, inputs_spec):
        if len(self.sizes) == self._blip and genome.generation < self._before:
            if self._raises:
                raise RuntimeError("sandbox lost")
            return {
                pid: [{"got": None, "error": "sandbox exec failed: 502"} for _ in info["cases"]]
                for pid, info in inputs_spec.items()
            }
        return super().run_genome(handle, genome, inputs_spec)


class _PlateauMutator(Mutator):
    """Improves once, then every later child breaks something it had right."""

    def _canned_child(self, parent, k, generation):
        child = super()._canned_child(parent, k, generation)
        if generation > 1:
            child.tools = {**parent.genome.tools, "fizzbuzz": "def fizzbuzz(n):\n    return []\n"}
        return child


def _run(pool, mutator_cls=Mutator):
    config, task = load_config(), Task.load("coding_bench")
    engine = EvolutionEngine(
        config,
        fitness=Fitness(config, task),
        sandboxes=pool,
        mutator=mutator_cls(config, task),
        guards=Guards(config, sandboxes=pool),
    )
    try:
        return engine.run(task)
    finally:
        pool.close()


def test_champion_is_carried_when_the_surviving_elite_is_worse():
    record = _run(_BlipPool(4, raises=False, before_generation=3), _PlateauMutator)
    assert record.fitness_curve == [0.375, 0.5, 0.5, 0.5, 0.5, 0.5]
    assert record.final_champion is not None


def test_evolution_resumes_after_a_generation_with_no_survivors():
    pool = _BlipPool(2, raises=True)
    record = _run(pool)
    assert pool.sizes == [8] * 6
    assert record.fitness_curve == [0.375, 0.375, 0.5, 0.625, 0.75, 0.875]


def test_generation_zero_is_retried_when_every_sandbox_fails():
    pool = _BlipPool(1, raises=True)
    record = _run(pool)
    assert pool.sizes == [8] * 6
    assert record.fitness_curve[:3] == [0.0, 0.375, 0.5]
