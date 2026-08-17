from types import SimpleNamespace

from collaboration.task_scheduler import TaskScheduler


def make_task(
    task_id,
    status="pending",
    depends_on=None,
):
    return SimpleNamespace(
        id=task_id,
        status=status,
        depends_on=depends_on or [],
    )


def make_plan(tasks):
    phase = SimpleNamespace(
        phase="foundation",
        tasks=tasks,
    )

    return SimpleNamespace(
        phases=[phase]
    )


def make_state(plan):
    return SimpleNamespace(
        execution_plan=plan
    )


def test_scheduler_returns_first_pending_task():

    task1 = make_task("TASK-001")
    task2 = make_task("TASK-002")

    plan = make_plan([
        task1,
        task2,
    ])

    state = make_state(plan)

    scheduler = TaskScheduler()

    task = scheduler.next_task(state)

    assert task.id == "TASK-001"


def test_scheduler_skips_completed_task():

    task1 = make_task(
        "TASK-001",
        status="completed",
    )

    task2 = make_task(
        "TASK-002",
    )

    plan = make_plan([
        task1,
        task2,
    ])

    state = make_state(plan)

    scheduler = TaskScheduler()

    task = scheduler.next_task(state)

    assert task.id == "TASK-002"


def test_scheduler_respects_dependencies():

    task1 = make_task("TASK-001")

    task2 = make_task(
        "TASK-002",
        depends_on=["TASK-001"],
    )

    plan = make_plan([
        task2,
        task1,
    ])

    state = make_state(plan)

    scheduler = TaskScheduler()

    task = scheduler.next_task(state)

    assert task.id == "TASK-001"


def test_scheduler_allows_dependent_task_after_completion():

    task1 = make_task(
        "TASK-001",
        status="completed",
    )

    task2 = make_task(
        "TASK-002",
        depends_on=["TASK-001"],
    )

    plan = make_plan([
        task1,
        task2,
    ])

    state = make_state(plan)

    scheduler = TaskScheduler()

    task = scheduler.next_task(state)

    assert task.id == "TASK-002"


def test_scheduler_returns_none_when_finished():

    task1 = make_task(
        "TASK-001",
        status="completed",
    )

    plan = make_plan([
        task1,
    ])

    state = make_state(plan)

    scheduler = TaskScheduler()

    task = scheduler.next_task(state)

    assert task is None