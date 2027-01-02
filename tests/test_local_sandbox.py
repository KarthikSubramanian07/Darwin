"""Hostile or odd tool code must cost its own variant some points, never the host or the run."""

from __future__ import annotations

import sys
import tracemalloc

import pytest

from darwin.core.genome import Genome
from darwin.core.population import Variant
from darwin.sandbox.local import LocalSandboxPool


@pytest.fixture
def run_tools():
    pool = LocalSandboxPool()
    handle = pool.acquire(1)[0]

    def run(**tools):
        spec = {name: {"entrypoint": name, "cases": [[]]} for name in tools}
        return pool.run_genome(handle, Genome(genome_id="g", tools=tools), spec)

    yield run
    pool.close()


@pytest.mark.skipif(sys.platform == "win32", reason="file-size limits are POSIX-only")
def test_a_tool_that_floods_stdout_does_not_fill_host_memory(run_tools):
    flood = "def t():\n    for _ in range(64):\n        print('x' * 1_000_000)\n    return 1\n"
    tracemalloc.start()
    try:
        out = run_tools(t=flood)
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    assert peak < 24 * 1024 * 1024, f"{peak / 1e6:.0f} MB buffered"
    assert out["t"][0]["error"]
