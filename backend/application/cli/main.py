from __future__ import annotations

import sys
import traceback

from application.cli.parser import CLIParser
from application.cli.commands import CommandDispatcher


class CLIApplication:
    """
    Main CLI application.

    Responsibilities
    ----------------
    • Parse command-line arguments
    • Dispatch commands
    • Handle exceptions
    • Return exit codes
    """

    def __init__(self):

        self.parser = CLIParser()

        self.dispatcher = CommandDispatcher()

    # ---------------------------------------------------------

    def run(self) -> int:
        """
        Entry point for CLI execution.

        Returns:
            int: Exit status code
        """

        try:

            args = self.parser.parse(sys.argv[1:])

            if args is None:

                return 1

            return self.dispatcher.dispatch(args)

        except KeyboardInterrupt:

            print("\nInterrupted by user.")

            return 130

        except Exception as e:

            print("\nUnexpected Error")
            print("-" * 50)
            print(str(e))
            print("-" * 50)

            traceback.print_exc()

            return 1


# ---------------------------------------------------------
# Entry Point
# ---------------------------------------------------------

def main():

    app = CLIApplication()

    exit_code = app.run()

    sys.exit(exit_code)


if __name__ == "__main__":

    main()