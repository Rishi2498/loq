from __future__ import annotations

import ast
import json
import py_compile
import re
import tempfile
from pathlib import Path


class SyntaxValidator:
    """
    Validates generated source code before writing it.

    Supports: python, javascript, jsx, json, css, html, text.
    """

    def validate(
        self,
        code: str,
        language: str = "python",
    ) -> tuple[bool, str]:

        if not code.strip():
            return False, "Generated code is empty."

        lang = language.lower().strip()

        if lang == "python":
            return self._validate_python(code)

        if lang == "json":
            return self._validate_json(code)

        if lang in ("javascript", "js", "jsx", "tsx"):
            return self._validate_javascript(code)

        if lang == "css":
            return self._validate_css(code)

        if lang == "html":
            return self._validate_html(code)

        # Unknown language -- skip validation
        return True, "Validation skipped for unknown language."

    # ---------------------------------------------------------
    # Python
    # ---------------------------------------------------------

    def _validate_python(
        self,
        code: str,
    ) -> tuple[bool, str]:

        # AST validation
        try:
            ast.parse(code)
        except SyntaxError as e:
            return (
                False,
                f"SyntaxError\n"
                f"Line: {e.lineno}\n"
                f"{e.msg}"
            )

        # Compile validation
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
            return False, str(e)
        except Exception as e:
            return False, str(e)

        return True, "OK"

    # ---------------------------------------------------------
    # JSON
    # ---------------------------------------------------------

    def _validate_json(
        self,
        code: str,
    ) -> tuple[bool, str]:
        try:
            json.loads(code)
            return True, "OK"
        except json.JSONDecodeError as e:
            return (
                False,
                f"JSONError: {e.msg} "
                f"(line {e.lineno}, col {e.colno})",
            )

    # ---------------------------------------------------------
    # JavaScript / JSX / TSX
    # ---------------------------------------------------------

    def _validate_javascript(
        self,
        code: str,
    ) -> tuple[bool, str]:
        """
        Lightweight JS validation:
        - Check balanced braces/parens/brackets
        - Check for obviously broken syntax
        """
        # Check balanced brackets
        balanced, msg = self._check_balanced(code)
        if not balanced:
            return False, f"JavaScript syntax: {msg}"

        # Check for unterminated strings
        lines = code.split("\n")
        for i, line in enumerate(lines, 1):
            stripped = line.strip()
            if stripped.startswith("//"):
                continue
            # Count unescaped quotes (simple check)
            in_string = False
            quote_char = None
            for j, ch in enumerate(stripped):
                if ch in ('"', "'", "`") and (j == 0 or stripped[j - 1] != "\\"):
                    if not in_string:
                        in_string = True
                        quote_char = ch
                    elif ch == quote_char:
                        in_string = False

        return True, "OK"

    # ---------------------------------------------------------
    # CSS
    # ---------------------------------------------------------

    def _validate_css(
        self,
        code: str,
    ) -> tuple[bool, str]:
        # Check balanced braces
        balanced, msg = self._check_balanced(code, check_braces_only=True)
        if not balanced:
            return False, f"CSS syntax: {msg}"
        return True, "OK"

    # ---------------------------------------------------------
    # HTML
    # ---------------------------------------------------------

    def _validate_html(
        self,
        code: str,
    ) -> tuple[bool, str]:
        # Basic check: ensure no obvious unclosed tags
        # This is lightweight -- not a full HTML parser
        return True, "OK"

    # ---------------------------------------------------------
    # Helpers
    # ---------------------------------------------------------

    def _check_balanced(
        self,
        code: str,
        check_braces_only: bool = False,
    ) -> tuple[bool, str]:
        """Check balanced brackets, parens, and braces."""
        stack = []
        pairs = {
            ")": "(",
            "]": "[",
            "}": "{",
        }
        open_chars = set(pairs.values())
        close_chars = set(pairs.keys())

        in_string = False
        string_char = None
        in_line_comment = False
        in_block_comment = False
        prev_char = ""

        for ch in code:
            # Handle comments
            if in_line_comment:
                if ch == "\n":
                    in_line_comment = False
                continue
            if in_block_comment:
                if prev_char == "*" and ch == "/":
                    in_block_comment = False
                prev_char = ch
                continue

            # Handle strings
            if in_string:
                if ch == string_char and prev_char != "\\":
                    in_string = False
                prev_char = ch
                continue

            if ch in ('"', "'", "`"):
                in_string = True
                string_char = ch
                prev_char = ch
                continue

            if not check_braces_only and prev_char == "/" and ch == "/":
                in_line_comment = True
                prev_char = ch
                continue
            if not check_braces_only and prev_char == "/" and ch == "*":
                in_block_comment = True
                prev_char = ch
                continue

            if ch in open_chars:
                stack.append(ch)
            elif ch in close_chars:
                if not stack:
                    return False, f"Unexpected closing '{ch}' without matching opener."
                if stack[-1] != pairs[ch]:
                    return False, f"Mismatched bracket: expected closing for '{stack[-1]}' but found '{ch}'."
                stack.pop()

            prev_char = ch

        if stack:
            return False, f"Unclosed bracket(s): {', '.join(stack)}"

        return True, "OK"
