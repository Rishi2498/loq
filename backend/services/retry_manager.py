from __future__ import annotations

from models.retry_info import RetryInfo
from models.execution_report import ExecutionReport


class RetryManager:
    """
    Controls the self-healing retry pipeline.

    Responsibilities
    ----------------
    • Decide whether another retry is allowed.
    • Record retry history.
    • Track failed/fixed files.
    • Reset retry state.
    """

    def __init__(self):
        pass

    # ---------------------------------------------------------
    # Decide whether execution should be retried
    # ---------------------------------------------------------

    def should_retry(
        self,
        retry: RetryInfo,
        report: ExecutionReport,
    ) -> bool:

        # Execution succeeded
        if report.success:

            retry.retry_required = False

            return False

        # Retry limit reached
        if retry.current_retry >= retry.max_retries:

            retry.retry_required = False

            retry.retry_reason = (
                "Maximum retries reached."
            )

            return False

        # Retry allowed
        retry.current_retry += 1

        retry.retry_required = True

        if report.errors:

            retry.last_error = report.errors[0].message

            retry.retry_reason = report.errors[0].type

        retry.retry_history.append(

            f"Retry {retry.current_retry}: "
            f"{retry.retry_reason}"

        )

        return True

    # ---------------------------------------------------------
    # Register failed files
    # ---------------------------------------------------------

    def register_failed_files(
        self,
        retry: RetryInfo,
        files: list[str],
    ):

        for file in files:

            if file and file not in retry.failed_files:

                retry.failed_files.append(file)

    # ---------------------------------------------------------
    # Register fixed files
    # ---------------------------------------------------------

    def register_fixed_files(
        self,
        retry: RetryInfo,
        files: list[str],
    ):

        for file in files:

            if file and file not in retry.fixed_files:

                retry.fixed_files.append(file)

    # ---------------------------------------------------------
    # Add retry history
    # ---------------------------------------------------------

    def add_history(
        self,
        retry: RetryInfo,
        message: str,
    ):

        retry.retry_history.append(message)

    # ---------------------------------------------------------
    # Reset retry information
    # ---------------------------------------------------------

    def reset(
        self,
        retry: RetryInfo,
    ):

        retry.current_retry = 0

        retry.retry_required = False

        retry.retry_reason = ""

        retry.last_error = ""

        retry.failed_files.clear()

        retry.fixed_files.clear()

        retry.retry_history.clear()