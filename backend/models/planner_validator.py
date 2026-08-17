from models.execution_plan import ExecutionPlan


class PlannerValidator:

    @staticmethod
    def validate(plan: ExecutionPlan):

        task_ids = set()

        for phase in plan.phases:

            for task in phase.tasks:

                if task.id in task_ids:

                    raise ValueError(
                        f"Duplicate task id: {task.id}"
                    )

                task_ids.add(task.id)

        for phase in plan.phases:

            for task in phase.tasks:

                for dep in task.depends_on:

                    if dep not in task_ids:

                        raise ValueError(
                            f"Unknown dependency {dep}"
                        )

        return True