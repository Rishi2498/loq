from models.execution_plan import Task


def test_task_starts_pending():

    task = Task(
        id="TASK-001",
        title="Create project",
        description="Create project structure",
        objective="Create initial structure",
        agent="Scaffold",
        priority="high",
        complexity="low",
        estimated_duration="5m",
        validation="Directory exists",
        expected_output="Project structure",
        failure_recovery="Retry",
        success_criteria="Project created",
    )

    assert task.status == "pending"


def test_task_status_can_change():

    task = Task(
        id="TASK-001",
        title="Create project",
        description="Create project structure",
        objective="Create initial structure",
        agent="Scaffold",
        priority="high",
        complexity="low",
        estimated_duration="5m",
        validation="Directory exists",
        expected_output="Project structure",
        failure_recovery="Retry",
        success_criteria="Project created",
    )

    task.status = "running"

    assert task.status == "running"

    task.status = "completed"

    assert task.status == "completed"