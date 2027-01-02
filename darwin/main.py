"""Entry point + CLI: start an evolution run.

    python -m darwin.main [--task coding_bench] [--offline] [--echo]

With ALL feature flags off (local sandbox + local scorer + canned mutations) the loop still
runs and still CLIMBS on the canned task. That is the demo floor.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from darwin.config import Config, load_config
from darwin.core.engine import EvolutionEngine
from darwin.core.mutate import Mutator
from darwin.eval.fitness import Fitness
from darwin.eval.task import Task
from darwin.paths import data_root
from darwin.safety.guards import Guards
from darwin.server.events import EventChannel

RUNS_DIR = data_root() / "runs"


class RunRefusedError(RuntimeError):
    """The settings ask for a guarantee this run could not keep."""


def _make_sandbox_pool(config: Config):
    """Return a sandbox pool: Daytona when enabled and importable, else the local fallback.

    The local pool is not a security boundary, so it only takes code a model writes when the
    user has opted in. Offline runs execute the built-in solutions and need no opt-in."""
    reason = "FEATURE_DAYTONA is off"
    if config.features.daytona:
        try:
            from darwin.sandbox.daytona import DaytonaSandboxPool

            return DaytonaSandboxPool(config)
        except Exception as e:  # noqa: BLE001 - never let a missing SDK block the demo floor
            reason = f"Daytona is unavailable: {e}"
            print(f"[darwin] {reason}")
    if config.model_calls_enabled and not config.allow_local_exec:
        raise RunRefusedError(
            f"refusing to run model-written code on this machine ({reason}). Set up Daytona, "
            "use --offline, or set DARWIN_ALLOW_LOCAL_EXEC=1 to run it here without isolation."
        )
    from darwin.sandbox.local import LocalSandboxPool

    return LocalSandboxPool()


def build_engine(config: Config, task: Task, *, echo: bool = False, events: EventChannel | None = None):
    if not config.auto_approve:
        raise RunRefusedError(
            "AUTO_APPROVE=0 asks for a human approval step, which Darwin does not have yet. "
            "Remove the setting; the champion is only saved to the run record for you to review."
        )
    # an injected channel lets the WS server (darwin/server/app.py) stream a run it started
    events = events if events is not None else EventChannel(echo=echo)
    sandboxes = _make_sandbox_pool(config)
    fitness = Fitness(config, task)
    mutator = Mutator(config, task)
    guards = Guards(config, sandboxes=sandboxes, events=events)
    engine = EvolutionEngine(
        config, fitness=fitness, sandboxes=sandboxes, mutator=mutator, guards=guards, events=events
    )
    return engine, sandboxes, events


def persist(record) -> Path:  # noqa: ANN001
    RUNS_DIR.mkdir(parents=True, exist_ok=True)
    path = RUNS_DIR / f"{record.run_id}.json"
    path.write_text(record.model_dump_json(indent=2))
    return path


def main() -> None:
    parser = argparse.ArgumentParser(description="Darwin: evolve the best whole agent, safely.")
    parser.add_argument("--task", default="coding_bench", help="task id: built-in (coding_bench, legal, support, ...) or a JSON file in the data dir")
    parser.add_argument("--offline", action="store_true", help="force all feature flags off")
    parser.add_argument("--echo", action="store_true", help="print each event to stdout")
    args = parser.parse_args()

    if args.offline:
        for var in ("FEATURE_DAYTONA", "FEATURE_BRAINTRUST", "FEATURE_FIREWORKS"):
            os.environ[var] = "0"

    config = load_config()
    task = Task.load(args.task)
    print(
        f"[darwin] task={task.task_id} cases={task.total_cases} "
        f"pop={config.population_size} gens={config.generations} features={config.features}"
    )

    try:
        engine, sandboxes, events = build_engine(config, task, echo=args.echo)
    except RunRefusedError as e:
        raise SystemExit(f"[darwin] {e}") from None
    try:
        record = engine.run(task)
    finally:
        sandboxes.close()

    path = persist(record)
    print("\n[darwin] fitness curve:", record.fitness_curve)
    report = record.config.get("offline_report")
    if report:
        print("[darwin] before/after:", json.dumps(report))
    print(f"[darwin] champion: {record.final_champion.genome_id if record.final_champion else None}")
    print(f"[darwin] run saved -> {path}")


if __name__ == "__main__":
    main()
