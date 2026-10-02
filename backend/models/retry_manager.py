from __future__ import annotations

from models.retry_info import RetryInfo


class RetryManager:
    """
    Controls the self-healing retry loop.

    Executor
        ↓
    ErrorAnalyzer
        ↓
    RetryManager
        ↓
    FixerAgent
        ↓
    Executor
    """

    def should_retry(
        self,
        retry: RetryInfo,
        execution_report,
    ) -> bool:

        if execution_report.success:

            retry.stop()

            return False

        if not retry.can_retry():

            retry.stop()

            return False

        retry.retry_required = True

        if execution_report.errors:
            first_error = execution_report.errors[0]
            retry.last_error = (
                first_error.message if hasattr(first_error, "message") else str(first_error)
            )

            retry.retry_reason = (
                first_error.type if hasattr(first_error, "type") else "RuntimeError"
            )

        retry.next_retry()

        retry.add_history(
            retry.last_error
        )

        return True

    def register_fixed_files(
        self,
        retry: RetryInfo,
        files: list[str],
    ):

        for file in files:

            if file not in retry.fixed_files:

                retry.fixed_files.append(file)

    def register_failed_files(
        self,
        retry: RetryInfo,
        files: list[str],
    ):

        for file in files:

            if file not in retry.failed_files:

                retry.failed_files.append(file)

    def reset(
        self,
        retry: RetryInfo,
    ):

        retry.current_retry = 0

        retry.retry_required = False

        retry.retry_reason = ""

        retry.failed_files.clear()

        retry.fixed_files.clear()

        retry.retry_history.clear()

        retry.last_error = ""