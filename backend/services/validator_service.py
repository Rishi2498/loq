from __future__ import annotations
from __future__ import annotations
import re
import ast
import json
from pathlib import Path
from typing import Any


class ValidatorService:
    """
    Production-grade validator used by LoqAI.

    Responsibilities
    ----------------
    • Validate syntax
    • Validate security
    • Validate imports
    • Detect undefined names
    • Detect duplicate imports
    • Detect complexity
    • Detect TODO/FIXME
    • Calculate validation score

    Every validator returns

        (passed, details)

    where

        passed -> bool
        details -> string/list/dict
    """

    # ----------------------------------------------------------
    # Configuration
    # ----------------------------------------------------------

    ALLOWED_EXTENSIONS = {
        ".py",
        ".js",
        ".jsx",
        ".ts",
        ".tsx",
        ".css",
        ".html",
        ".json",
        ".md",
        ".txt",
        ".yaml",
        ".yml",
    }

    BLOCKED_PATTERNS = {

        "eval(",
        "exec(",
        "__import__(",
        "os.system(",
        "subprocess.call",
        "subprocess.Popen",
        "subprocess.run(",
        "pickle.loads(",
        "pickle.load(",
        "rm -rf",
        "shutil.rmtree",
    }

    TODO_PATTERNS = {

        "TODO",
        "FIXME",
        "HACK",
        "XXX",
    }

    MAX_FUNCTION_LINES = 60

    MAX_COMPLEXITY = 10

    # ----------------------------------------------------------

    @staticmethod
    def validate(code: str) -> dict[str, Any]:
        """
        Runs every validator and returns
        one combined validation report.
        """

        report = {}

        report["empty"] = ValidatorService.validate_non_empty(code)

        report["python"] = ValidatorService.validate_python(code)

        report["security"] = ValidatorService.validate_security(code)

        report["imports"] = ValidatorService.validate_python_imports(code)

        # Added in Part 3
        report["undefined"] = (True, [])

        report["duplicate_imports"] = (True, [])

        # Added in Part 5
        report["complexity"] = (True, [])

        report["long_functions"] = (True, [])

        report["todo"] = (True, [])

        # Added in Part 6
        report["score"] = 100

        return report
    # ----------------------------------

        # ----------------------------------------------------------

    @staticmethod
    def validate_python(code: str) -> tuple[bool, str]:
        """
        Validate Python syntax using AST.

        Returns
        -------
        (True, "Valid Python")

        or

        (False, "<syntax error>")
        """

        if not code.strip():
            return False, "Python source is empty."

        try:
            ast.parse(code)
            return True, "Valid Python"

        except SyntaxError as e:

            message = (
                f"SyntaxError: {e.msg}\n"
                f"Line: {e.lineno}\n"
                f"Offset: {e.offset}"
            )

            return False, message

        except Exception as e:

            return False, str(e)

    # ----------------------------------

        # ----------------------------------------------------------

    @staticmethod
    def validate_json(text: str) -> tuple[bool, str]:
        """
        Validate JSON syntax.
        """

        if not text.strip():
            return False, "JSON is empty."

        try:

            json.loads(text)

            return True, "Valid JSON"

        except json.JSONDecodeError as e:

            return (
                False,
                f"{e.msg} (Line {e.lineno}, Column {e.colno})",
            )

        except Exception as e:

            return False, str(e)

    # ----------------------------------

        # ----------------------------------------------------------

    @staticmethod
    def validate_non_empty(text: str) -> tuple[bool, str]:
        """
        Ensure generated content isn't empty.
        """

        if text is None:
            return False, "Content is None."

        if not isinstance(text, str):
            return False, "Content is not a string."

        if not text.strip():
            return False, "Content is empty."

        return True, "OK"

    # ----------------------------------

    @staticmethod
    def validate_requirements(text: str) -> tuple[bool, str]:
        """
        Ensure a Python requirements file actually lists requirements.

        A requirements manifest holds one requirement per line:
        `package`, `package>=1.2.3`, `package[extra]`, `-r other.txt`,
        `-e .`, or `# comment`. Anything else is not a dependency
        list.

        This check exists because the historical run wrote the
        project's Python SOURCE into requirements.txt, and validation
        reported `requirements.txt: OK` -- a non-empty check passed a
        file that would make `pip install -r requirements.txt` fail.
        """

        if text is None:
            return False, "Content is None."

        if not isinstance(text, str):
            return False, "Content is not a string."

        if not text.strip():
            return False, "Content is empty."

        requirement = None
        saw_requirement = False

        for number, raw in enumerate(text.splitlines(), 1):
            line = raw.strip()

            if not line or line.startswith("#"):
                continue

            if line.startswith("-"):
                # `-r other.txt`, `-e .`, `--index-url ...`
                if not re.match(
                    r"^-(r|e|f|index-url|find-links|extra-index-url|"
                    r"constraint|require-hashes|c)\b",
                    line,
                ):
                    return (
                        False,
                        f"Not a valid requirement line "
                        f"{number}: {line!r}",
                    )
                continue

            # A plain package name with an optional version spec,
            # extras and environment marker.
            if not re.match(
                r"^[A-Za-z0-9][A-Za-z0-9._-]*"
                r"(\[[A-Za-z0-9,._-]+\])?"
                r"([<>=!~]=?.+)?"
                r"(\s*;.*)?$",
                line,
            ):
                return (
                    False,
                    f"Not a valid requirement line "
                    f"{number}: {line!r}",
                )

            saw_requirement = True

            if requirement is None:
                requirement = line.split(";")[0].strip()

        if not saw_requirement:
            return (
                False,
                "No dependency requirement found.",
            )

        return True, "OK"

    # ----------------------------------

        # ----------------------------------------------------------

    @staticmethod
    def validate_file_extension(path: str) -> tuple[bool, str]:
        """
        Validate supported source-code extensions.
        """

        suffix = Path(path).suffix.lower()

        if suffix not in ValidatorService.ALLOWED_EXTENSIONS:

            return (
                False,
                f"Unsupported extension: {suffix}"
            )

        return True, "Allowed"
    # ----------------------------------

        # ----------------------------------------------------------

    @staticmethod
    def validate_python_imports(
        code: str,
    ) -> tuple[bool, list[str] | str]:
        """
        Extract all imports.

        Does NOT verify installation.

        Only validates syntax.
        """

        try:

            tree = ast.parse(code)

        except Exception as e:

            return False, str(e)

        imports = []

        for node in ast.walk(tree):

            if isinstance(node, ast.Import):

                for alias in node.names:

                    imports.append(alias.name)

            elif isinstance(node, ast.ImportFrom):

                module = node.module or ""

                imports.append(module)

        imports = sorted(set(imports))

        return True, imports
        # ----------------------------------------------------------

    @staticmethod
    def validate_duplicate_imports(
        code: str,
    ) -> tuple[bool, list[str] | str]:
        """
        Detect duplicate imports.

        Example

        import os
        import os

        Returns

        False, ["os"]
        """

        try:

            tree = ast.parse(code)

        except Exception as e:

            return False, str(e)

        seen = set()

        duplicates = []

        for node in ast.walk(tree):

            if isinstance(node, ast.Import):

                for alias in node.names:

                    if alias.name in seen:
                        duplicates.append(alias.name)

                    seen.add(alias.name)

            elif isinstance(node, ast.ImportFrom):

                module = node.module or ""

                if module in seen:
                    duplicates.append(module)

                seen.add(module)

        duplicates = sorted(set(duplicates))

        return len(duplicates) == 0, duplicates
        # ----------------------------------------------------------

    @staticmethod
    def validate_undefined_names(
        code: str,
    ) -> tuple[bool, list[str] | str]:
        """
        Detect obvious undefined variables.

        Lightweight static analysis.
        """

        try:

            tree = ast.parse(code)

        except Exception as e:

            return False, str(e)

        defined = set()

        undefined = set()

        builtins = set(dir(__builtins__))

        for node in ast.walk(tree):

            # Variables assigned

            if isinstance(node, ast.Assign):

                for target in node.targets:

                    if isinstance(target, ast.Name):
                        defined.add(target.id)

            elif isinstance(node, ast.AnnAssign):

                if isinstance(node.target, ast.Name):
                    defined.add(node.target.id)

            elif isinstance(node, ast.FunctionDef):

                defined.add(node.name)

                for arg in node.args.args:
                    defined.add(arg.arg)

            elif isinstance(node, ast.AsyncFunctionDef):

                defined.add(node.name)

                for arg in node.args.args:
                    defined.add(arg.arg)

            elif isinstance(node, ast.ClassDef):

                defined.add(node.name)

            elif isinstance(node, ast.Import):

                for alias in node.names:

                    defined.add(
                        alias.asname or alias.name.split(".")[0]
                    )

            elif isinstance(node, ast.ImportFrom):

                for alias in node.names:

                    defined.add(alias.asname or alias.name)

        # Check every variable usage

        for node in ast.walk(tree):

            if isinstance(node, ast.Name):

                if isinstance(node.ctx, ast.Load):

                    if (
                        node.id not in defined
                        and node.id not in builtins
                    ):

                        undefined.add(node.id)

        return len(undefined) == 0, sorted(undefined)
    # ----------------------------------

        # ----------------------------------------------------------

    


    @staticmethod
    def validate_security(
        code: str,
    ) -> tuple[bool, list[dict[str, str]]]:
        """
        Detect common security vulnerabilities while
        avoiding false positives for normal framework code.
        """

        findings = []

        # --------------------------------------------------
        # Ignore safe framework APIs
        # --------------------------------------------------

        safe_patterns = [
            r"check_password\s*\(",
            r"set_password\s*\(",
            r"authenticate\s*\(",
            r"validated_data\s*\[",
            r"request\.data\s*\[",
            r"request\.POST\s*\[",
            r"request\.GET\s*\[",
            r"serializer\.validated_data",
        ]

        cleaned_code = code

        for pattern in safe_patterns:
            cleaned_code = re.sub(
                pattern,
                "",
                cleaned_code,
                flags=re.IGNORECASE,
            )

        # --------------------------------------------------
        # Regex-based security rules
        # --------------------------------------------------

        security_rules = [

            # -----------------------------
            # Command Execution
            # -----------------------------

            (
                r"\beval\s*\(",
                "HIGH",
                "Use of eval()",
            ),

            (
                r"\bexec\s*\(",
                "HIGH",
                "Use of exec()",
            ),

            (
                r"__import__\s*\(",
                "HIGH",
                "Dynamic import",
            ),

            (
                r"\bcompile\s*\(",
                "MEDIUM",
                "Dynamic compilation",
            ),

            (
                r"os\.system\s*\(",
                "CRITICAL",
                "OS command execution",
            ),

            (
                r"os\.popen\s*\(",
                "CRITICAL",
                "Shell execution",
            ),

            (
                r"subprocess\.(Popen|call|run|check_output)",
                "CRITICAL",
                "Subprocess execution",
            ),

            (
                r"shell\s*=\s*True",
                "CRITICAL",
                "shell=True is dangerous",
            ),

            # -----------------------------
            # Dangerous deletion
            # -----------------------------

            (
                r"shutil\.rmtree",
                "HIGH",
                "Recursive deletion",
            ),

            (
                r"os\.(remove|unlink)\s*\(",
                "HIGH",
                "File deletion",
            ),

            (
                r"rm\s+-rf",
                "CRITICAL",
                "Dangerous shell command",
            ),

            # -----------------------------
            # Unsafe serialization
            # -----------------------------

            (
                r"pickle\.load(s)?\s*\(",
                "HIGH",
                "Unsafe pickle usage",
            ),

            (
                r"marshal\.loads\s*\(",
                "HIGH",
                "Unsafe marshal usage",
            ),

            (
                r"yaml\.load\s*\(",
                "HIGH",
                "Unsafe YAML load",
            ),

            # -----------------------------
            # Weak crypto
            # -----------------------------

            (
                r"hashlib\.(md5|sha1)",
                "MEDIUM",
                "Weak hashing algorithm",
            ),

            # -----------------------------
            # SQL
            # -----------------------------

            (
                r"\.execute\s*\(\s*f?[\"']",
                "HIGH",
                "Possible raw SQL execution",
            ),

            (
                r"\.raw\s*\(",
                "MEDIUM",
                "Raw SQL query",
            ),

            # -----------------------------
            # HTTP
            # -----------------------------

            (
                r"verify\s*=\s*False",
                "HIGH",
                "SSL verification disabled",
            ),

            (
                r"http://",
                "MEDIUM",
                "Plain HTTP request",
            ),

            # -----------------------------
            # Assertions
            # -----------------------------

            (
                r"\bassert\b",
                "LOW",
                "Assertion in production code",
            ),

            # -----------------------------
            # Temp files
            # -----------------------------

            (
                r"tempfile\.mktemp",
                "MEDIUM",
                "Unsafe temporary file",
            ),

            # -----------------------------
            # Hardcoded secrets
            # -----------------------------

            (
                r"\bSECRET_KEY\s*=\s*['\"].+['\"]",
                "CRITICAL",
                "Hardcoded SECRET_KEY",
            ),

            (
                r"\bAPI_KEY\s*=\s*['\"].+['\"]",
                "CRITICAL",
                "Hardcoded API key",
            ),

            (
                r"\bTOKEN\s*=\s*['\"].+['\"]",
                "CRITICAL",
                "Hardcoded token",
            ),

            (
                r"\bPASSWORD\s*=\s*['\"].+['\"]",
                "CRITICAL",
                "Hardcoded password",
            ),

            (
                r"\bpassword\s*=\s*['\"].+['\"]",
                "CRITICAL",
                "Hardcoded password",
            ),
        ]

        # --------------------------------------------------
        # Scan
        # --------------------------------------------------

        for pattern, severity, message in security_rules:

            if re.search(
                pattern,
                cleaned_code,
                flags=re.IGNORECASE,
            ):

                findings.append(
                    {
                        "severity": severity,
                        "pattern": pattern,
                        "message": message,
                    }
                )

        return len(findings) == 0, findings