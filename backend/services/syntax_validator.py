from __future__ import annotations

import ast
import py_compile
import tempfile
from pathlib import Path


class SyntaxValidator:
    """
    Validates generated source code before writing it.

    Checks:
    --------
    ✔ Python syntax
    ✔ Compilation
    ✔ Empty file
    ✔ Balanced brackets
    ✔ Encoding
    """

    def validate(
        self,
        code: str,
        language: str = "python",
    ) -> tuple[bool, str]:
        
        if not code.strip():
            return False, "Generated code is empty."

        if language == "python":
            return self._validate_python(code)

        return True, "Validation skipped."

    # ---------------------------------------------------------

    def _validate_python(
        self,
        code: str,
    ) -> tuple[bool, str]:

        # ------------------------------
        # AST Validation
        # ------------------------------

        try:
            ast.parse(code)
        except SyntaxError as e:

            return (
                False,
                f"SyntaxError\n"
                f"Line: {e.lineno}\n"
                f"{e.msg}"
            )

        # ------------------------------
        # Compile Validation
        # ------------------------------

        try:

            with tempfile.NamedTemporaryFile(
                suffix=".py",
                delete=False,
                mode="w",
                encoding="utf-8",
            ) as temp:

                temp.write(code)

                temp.flush()

                py_compile.compile(
                    temp.name,
                    doraise=True,
                )

        except py_compile.PyCompileError as e:

            return (
                False,
                str(e)
            )

        except Exception as e:

            return (
                False,
                str(e)
            )

        return True, "OK"