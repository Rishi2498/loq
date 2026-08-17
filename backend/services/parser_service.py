from __future__ import annotations

import ast
import json
import re
from typing import Any


class ParserService:
    """
    Robust parser for LoqAI.

    Supports:
    - JSON
    - Markdown JSON
    - Single code blocks
    - Multi-file responses
    - Whole-response markdown fences
    - Missing trailing explanations
    - Python validation
    """

    # ---------------------------------------------------------

    @staticmethod
    def normalize(text):

        if hasattr(text, "message"):
            text = text.message.content

        return str(text).replace("\r\n", "\n").strip()

    # ---------------------------------------------------------

    @staticmethod
    def remove_outer_code_fence(text):

        if hasattr(text, "message"):
            text = text.message.content

        text = str(text).strip()

        if text.startswith("```"):
            text = re.sub(r"^```[a-zA-Z0-9_-]*\n?", "", text)

            if text.endswith("```"):
                text = text[:-3]

        return text.strip()

    # ---------------------------------------------------------

    @staticmethod
    def detect_language(text: str) -> str:
        match = re.search(r"```(\w+)", text)
        return match.group(1) if match else "text"

    # ---------------------------------------------------------

    @staticmethod
    def extract_json(text: str) -> dict[str, Any]:

        text = ParserService.remove_outer_code_fence(text)
        text = text.strip()     # <-- expects str
        match = re.search(r"\{.*\}", text, re.DOTALL)

        if not match:
            raise ValueError("No JSON found.")

        raw = match.group(0)

        try:
            return json.loads(raw)

        except json.JSONDecodeError:
            return ast.literal_eval(raw)

    # ---------------------------------------------------------

    @staticmethod
    def extract_code(text: str) -> str:

        text = ParserService.remove_outer_code_fence(text)
        text.strip()
        match = re.search(
            r"```(?:\w+)?\n(.*?)```",
            text,
            re.DOTALL,
        )

        if match:
            return match.group(1).strip()

        return text.strip()

    # ---------------------------------------------------------
    @staticmethod
    def extract_multiple_files(text: str) -> list[dict]:
        """
        Extract multiple files from LLM output.

        Supports:

        ===== path =====

        ```python
        ...
        ```

        or

        ===== path =====

        plain code

        Automatically removes markdown fences and ignores
        any explanation after the code block.
        """

        text = ParserService.remove_outer_code_fence(text)
        text.strip()
        pattern = re.compile(
            r"""
            ^=====+\s*(?P<path>.*?)\s*=====+\s*
            (?P<content>.*?)
            (?=
                ^=====+\s*.*?\s*=====+
                |
                \Z
            )
            """,
            re.MULTILINE | re.DOTALL | re.VERBOSE,
        )

        files = []

        for match in pattern.finditer(text):

            path = match.group("path").strip()
            content = match.group("content").strip()

            # ----------------------------------------
            # Case 1 : Markdown code block
            # ----------------------------------------

            code_block = re.search(

                r"```(?:[a-zA-Z0-9_+\-]*)\n(.*?)```",

                content,

                re.DOTALL,

            )

            if code_block:

                content = code_block.group(1).strip()

            else:

                # ----------------------------------------
                # Case 2 : Plain code
                # ----------------------------------------

                content = re.sub(

                    r"^```[a-zA-Z0-9_+\-]*",

                    "",

                    content,

                )

                content = re.sub(

                    r"```",

                    "",

                    content,

                )

                content = content.strip()

            # ----------------------------------------
            # Remove accidental trailing markdown
            # ----------------------------------------

            content = re.sub(

                r"\n?```.*$",

                "",

                content,

                flags=re.DOTALL,

            ).strip()

            if path and content:

                files.append({

                    "path": path,

                    "content": content,

                })

        return files
    # ---------------------------------------------------------

    @staticmethod
    def validate_python(code: str):

        try:
            ast.parse(code)
            return True, None

        except SyntaxError as e:

            print("\n" + "=" * 80)
            print("PYTHON VALIDATION FAILED")
            print("=" * 80)
            print(code)
            print("=" * 80)

            return (
                False,
                f"{e.msg} (line {e.lineno}, column {e.offset})",
            )

    # ---------------------------------------------------------

    @staticmethod
    def parse(text: str) -> dict[str, Any]:

        text = ParserService.normalize(text)

        text = ParserService.remove_outer_code_fence(text)
        text.strip()
        # ---------------- JSON ----------------

        if text.startswith("{") or '"overall_score"' in text:

            return {
                "type": "json",
                "content": ParserService.extract_json(text),
            }

        # ---------------- MULTI FILE ----------------

        if "=====" in text:

            files = ParserService.extract_multiple_files(text)

            if files:

                print("\nDetected Files\n")

                for f in files:
                    print(f["path"])

                return {
                    "type": "files",
                    "files": files,
                }

        # ---------------- SINGLE FILE ----------------

        if "```" in text:

            code = ParserService.extract_code(text)

            return {
                "type": "code",
                "language": ParserService.detect_language(text),
                "content": code,
            }

        # ---------------- RAW PYTHON ----------------

        ok, _ = ParserService.validate_python(text)

        if ok:

            return {
                "type": "code",
                "language": "python",
                "content": text,
            }

        # ---------------- TEXT ----------------

        return {
            "type": "text",
            "content": text,
        }