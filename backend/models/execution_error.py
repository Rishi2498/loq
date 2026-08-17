from dataclasses import dataclass


@dataclass
class ExecutionError:

    type: str = ""

    message: str = ""

    file: str = ""

    line: int = 0

    traceback: str = ""