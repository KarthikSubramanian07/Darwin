"""Safety pillar #2: the agent cannot reach its own grader.

Everything that is shipped into a sandbox is checked here for answers, for every bundled task:
each expected value and each reference solution is swapped for a marker that must not show up.
Guards.screen, the check on the code itself, is covered by test_guards.py.
"""

import gzip

import pytest

from darwin.core.genome import Genome
from darwin.eval.task import DATA_DIR, Task
from darwin.sandbox.daytona import DaytonaSandboxPool

MARKER = "ANSWER-MARKER"


@pytest.mark.parametrize("task_id", sorted(p.stem for p in DATA_DIR.glob("*.json")))
def test_no_answer_enters_the_sandbox(task_id):
    task = Task.load(task_id)
    for problem in task.problems:
        problem.ladder[1:] = [MARKER] * len(problem.ladder[1:])
        for case in problem.cases:
            case.expected = MARKER
    package = DaytonaSandboxPool._build_package(Genome.seed(task), task.inputs_only())
    contents = gzip.decompress(package)
    assert b"inputs.json" in contents and b"harness.py" in contents
    assert MARKER.encode() not in contents
