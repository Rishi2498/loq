from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import autopep8
import black
import isort


class FormatterService:
    """
    Formats generated code.

    Supported
    ---------
    Python
    JavaScript
    TypeScript
    JSON
    HTML
    CSS
    """

    def format(
        self,
        code: str,
        language: str = "python",
    ) -> str:

        if not code.strip():
            return code

        try:

            if language == "python":
                return self._format_python(code)

            elif language in (
                "javascript",
                "typescript",
            ):
                return self._format_prettier(
                    code,
                    language,
                )

            elif language == "json":
                return self._format_prettier(
                    code,
                    "json",
                )

            elif language == "html":
                return self._format_prettier(
                    code,
                    "html",
                )

            elif language == "css":
                return self._format_prettier(
                    code,
                    "css",
                )

        except Exception:

            return code

        return code

    # --------------------------------------------------

    def _format_python(
        self,
        code: str,
    ) -> str:

        # autopep8

        code = autopep8.fix_code(code)

        # sort imports

        code = isort.code(code)

        # black

        code = black.format_str(
            code,
            mode=black.FileMode(),
        )

        return code

    # --------------------------------------------------

    def _format_prettier(
        self,
        code: str,
        parser: str,
    ) -> str:

        with tempfile.NamedTemporaryFile(
            suffix=".tmp",
            delete=False,
            mode="w",
            encoding="utf-8",
        ) as temp:

            temp.write(code)

            temp.flush()

            subprocess.run(

                [

                    "npx",

                    "prettier",

                    "--write",

                    "--parser",

                    parser,

                    temp.name,

                ],

                capture_output=True,

            )

            return Path(temp.name).read_text(
                encoding="utf-8"
            )