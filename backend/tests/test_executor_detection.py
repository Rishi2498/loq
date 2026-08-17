from services.executor_service import ExecutorService

workspace = "workspace"

report = ExecutorService.create_report(workspace)

print(report.to_dict())

print(
    ExecutorService.get_default_command(
        report.project_type
    )
)