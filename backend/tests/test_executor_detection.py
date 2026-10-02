from services.executor_service import ExecutorService


def test_executor_detection_report():
    workspace = "workspace"

    report = ExecutorService.create_report(workspace)

    print(report.to_dict())

    print(
        ExecutorService.get_default_command(
            report.project_type
        )
    )
    assert report is not None
