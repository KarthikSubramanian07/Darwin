"""Every task file shipped with the package must be usable."""

import pytest

from darwin.eval.task import DATA_DIR, Task


@pytest.mark.parametrize("task_id", sorted(p.stem for p in DATA_DIR.glob("*.json")))
def test_bundled_task_loads_with_cases(task_id):
    task = Task.load(task_id)
    assert task.problems
    assert all(p.cases for p in task.problems)
