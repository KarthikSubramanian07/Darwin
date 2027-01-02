"""Pipeline tests: an industry decomposes into runnable tasks that climb offline."""

import json
from types import SimpleNamespace

import pytest

import pipeline.build as build_mod
from darwin.config import load_config
from darwin.core.engine import EvolutionEngine
from darwin.core.mutate import Mutator
from darwin.eval.fitness import Fitness
from darwin.eval.task import Task
from darwin.safety.guards import Guards
from darwin.sandbox.local import LocalSandboxPool
from darwin.server.events import EventChannel
from pipeline.build import build_industry_task, write_task
from pipeline.decompose import industry_to_tasks
from pipeline.synth import synth_cases


@pytest.fixture
def offline(monkeypatch):
    for var in ("FEATURE_DAYTONA", "FEATURE_BRAINTRUST", "FEATURE_FIREWORKS"):
        monkeypatch.setenv(var, "0")
    monkeypatch.delenv("FIREWORKS_API_KEY", raising=False)


def test_decompose_known_industry(offline):
    specs = industry_to_tasks("legal", load_config())
    assert len(specs) == 3
    assert {s.case_id for s in specs} == {"redact_emails", "extract_amounts", "count_sections"}


def test_synth_returns_cases_for_a_spec(offline):
    specs = industry_to_tasks("support", load_config())
    cases = synth_cases(specs[0], load_config())
    assert len(cases) >= 2
    assert all("args" in c and "expected" in c for c in cases)


def test_unknown_industry_still_produces_a_valid_task(offline):
    task = build_industry_task("underwater basket weaving", load_config())
    assert task.problems  # never empty
    assert task.total_cases == 0  # offline there is nothing to score it with


def _build_cli(monkeypatch, tmp_path, *argv):
    monkeypatch.setattr(build_mod, "DATA_DIR", tmp_path)
    monkeypatch.setattr("sys.argv", ["build", *argv])
    build_mod.main()


def test_a_task_without_cases_is_not_written(offline, tmp_path, monkeypatch):
    with pytest.raises(SystemExit, match="no evaluation cases"):
        _build_cli(monkeypatch, tmp_path, "real estate")
    assert list(tmp_path.iterdir()) == []


def test_build_does_not_replace_a_different_task(offline, tmp_path, monkeypatch):
    benchmark = tmp_path / "legal.json"
    benchmark.write_text(json.dumps({"task_id": "legal", "problems": []}))
    before = benchmark.read_text()
    with pytest.raises(SystemExit, match="different task"):
        _build_cli(monkeypatch, tmp_path, "legal")
    assert benchmark.read_text() == before

    _build_cli(monkeypatch, tmp_path, "legal", "--force")
    _build_cli(monkeypatch, tmp_path, "legal")  # rebuilding its own file needs no flag
    assert json.loads(benchmark.read_text())["industry"] == "legal"


def test_messy_model_replies_build_a_usable_task(monkeypatch):
    monkeypatch.setenv("FEATURE_FIREWORKS", "1")
    monkeypatch.setenv("FIREWORKS_API_KEY", "fw_test_key")
    good = {"entrypoint": "extract_codes", "prompt": "p", "task_type": "structured"}
    replies = {
        "decomposing": {
            "tasks": [
                {**good, "case_id": "Extract-Codes"},
                {**good, "case_id": "extract_codes"},
                {**good, "case_id": "evil", "entrypoint": "f(x):\n    import os\ndef g"},
                "not a task",
            ]
        },
        "evaluation cases": {
            "cases": [
                {"args": ["a"], "expected": 1},
                {"args": "x", "expected": 1},
                "not a case",
            ]
        },
    }

    def create(*, messages, **_):
        text = messages[0]["content"]
        reply = next(body for marker, body in replies.items() if marker in text)
        message = SimpleNamespace(content=json.dumps(reply))
        return SimpleNamespace(choices=[SimpleNamespace(message=message)])

    client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(
        "darwin.llm.make_model_client",
        lambda _config: SimpleNamespace(client=client, resolve_model=lambda m: m),
    )
    task = build_industry_task("warehousing", load_config())
    assert [p.case_id for p in task.problems] == ["extract_codes", "extract_codes_2"]
    assert all([c.args for c in p.cases] == [["a"]] for p in task.problems)


def test_build_and_load_roundtrip(offline, tmp_path, monkeypatch):
    monkeypatch.setattr(build_mod, "DATA_DIR", tmp_path)
    # also point Task.load at the same dir
    monkeypatch.setattr("darwin.eval.task.DATA_DIR", tmp_path)
    task = build_industry_task("legal", load_config())
    path = write_task(task)
    assert path.exists()
    loaded = Task.load("legal")
    assert loaded.industry == "legal"
    assert loaded.total_cases == 6


def test_industry_task_climbs_offline(offline):
    config = load_config()
    task = build_industry_task("legal", config)
    events = EventChannel()
    sandboxes = LocalSandboxPool()
    engine = EvolutionEngine(
        config,
        fitness=Fitness(config, task),
        sandboxes=sandboxes,
        mutator=Mutator(config, task),
        guards=Guards(config, sandboxes=sandboxes, events=events),
        events=events,
    )
    try:
        record = engine.run(task)
    finally:
        sandboxes.close()
    curve = record.fitness_curve
    assert all(b >= a for a, b in zip(curve, curve[1:], strict=False)), curve
    assert curve[-1] >= 0.9, curve  # climbs to near-solved
