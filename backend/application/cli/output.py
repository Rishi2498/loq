from __future__ import annotations

from datetime import datetime


class ConsoleOutput:
    """
    Pretty console printer.
    """

    WIDTH = 70

    # -----------------------------------------------------

    def banner(self):

        print()

        print("═" * self.WIDTH)

        print("        LOQAI AUTONOMOUS SOFTWARE ENGINE")

        print("═" * self.WIDTH)

        print()

    # -----------------------------------------------------

    def line(self):

        print("-" * self.WIDTH)

    # -----------------------------------------------------

    def title(self, title: str):

        self.line()

        print(title)

        self.line()

    # -----------------------------------------------------

    def info(self, message: str):

        print(f"[INFO] {message}")

    # -----------------------------------------------------

    def success(self, message: str):

        print(f"[SUCCESS] {message}")

    # -----------------------------------------------------

    def warning(self, message: str):

        print(f"[WARNING] {message}")

    # -----------------------------------------------------

    def error(self, message: str):

        print(f"[ERROR] {message}")

    # -----------------------------------------------------

    def print_summary(self, state):

        self.title("Execution Summary")

        print(f"Status : {state.status}")

        print()

        print("Generated Files")

        print()

        for file in state.generated_files:

            print(f"  • {file}")

        print()

        if state.dependencies:

            print("Dependencies")

            print()

            for dep in state.dependencies:

                print(f"  • {dep}")

        print()

        print("Finished")

        print(datetime.now())

        print()

    # -----------------------------------------------------

    def print_metrics(self, metrics):

        self.title("Pipeline Metrics")

        for key, value in metrics.items():

            print(f"{key} : {value}")

        print()

    # -----------------------------------------------------

    def print_status(self, summary):

        self.title("Pipeline Status")

        print(summary)

        print()