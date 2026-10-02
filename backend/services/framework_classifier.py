from __future__ import annotations

import re
from models.project_manifest import ProjectManifest, FRAMEWORK_PRESETS


# =========================================================
# KEYWORD PATTERNS
# =========================================================

FRAMEWORK_KEYWORDS: dict[str, list[str]] = {
    "react": [
        "react", "reactjs", "react.js", "jsx", "tsx",
        "react dashboard", "react app", "react project",
        "react ui", "react interface",
    ],
    "vite": [
        "vite", "vitejs", "vite.js", "vite project",
    ],
    "fastapi": [
        "fastapi", "fast api", "fast api backend",
        "fastapi project", "rest api", "api server",
    ],
    "django": [
        "django", "django project", "django app",
        "django application",
    ],
    "flask": [
        "flask", "flask app", "flask project",
        "flask application",
    ],
    "nextjs": [
        "next.js", "nextjs", "next project",
    ],
    "vue": [
        "vue", "vuejs", "vue.js", "vue project",
        "vue app", "vue dashboard",
    ],
    "node": [
        "node api", "node.js api", "node backend",
        "express", "expressjs",
    ],
}

LANGUAGE_KEYWORDS: dict[str, list[str]] = {
    "python": ["python", "py", ".py"],
    "javascript": ["javascript", "js", ".js", "node"],
    "typescript": ["typescript", "ts", ".ts"],
    "jsx": ["jsx", "tsx", "react"],
}


class FrameworkClassifier:
    """
    Determines the intended project framework from the user request.

    Uses keyword matching + workspace context.
    The LLM can override via the Planner's output.
    """

    @staticmethod
    def classify(
        user_request: str,
        workspace_files: list[str] | None = None,
    ) -> ProjectManifest:
        """
        Classify the user request into a ProjectManifest.
        """

        request_lower = user_request.lower()

        # --------------------------------------------------
        # 1. Try keyword matching
        # --------------------------------------------------
        best_match = None
        best_score = 0

        for framework, keywords in FRAMEWORK_KEYWORDS.items():
            score = 0
            for keyword in keywords:
                if keyword in request_lower:
                    score += 1
            if score > best_score:
                best_score = score
                best_match = framework

        # --------------------------------------------------
        # 2. Check workspace context
        # --------------------------------------------------
        if workspace_files:
            has_package_json = "package.json" in workspace_files
            has_manage_py = "manage.py" in workspace_files
            has_main_py = "main.py" in workspace_files
            has_requirements = "requirements.txt" in workspace_files

            if has_package_json and not best_match:
                # Existing Node project
                best_match = "react"

            if has_manage_py and not best_match:
                best_match = "django"

            if has_main_py and has_requirements and not best_match:
                best_match = "fastapi"

        # --------------------------------------------------
        # 3. Default to python if nothing matches
        # --------------------------------------------------
        if not best_match:
            best_match = "python"

        # --------------------------------------------------
        # 4. Merge with preset
        # --------------------------------------------------
        if best_match in FRAMEWORK_PRESETS:
            manifest = FRAMEWORK_PRESETS[best_match].model_copy()
        else:
            manifest = FRAMEWORK_PRESETS["python"].model_copy()
            manifest.framework = best_match

        # --------------------------------------------------
        # 5. Extract project name from request
        # --------------------------------------------------
        name = FrameworkClassifier._extract_project_name(
            user_request
        )
        if name:
            manifest.metadata["project_name"] = name

        return manifest

    @staticmethod
    def _extract_project_name(request: str) -> str:
        """
        Try to extract a project name from the request.
        """
        patterns = [
            r"build\s+(?:a\s+)?(.+?)(?:\s+in\s+|\s+with\s+|\s+using\s+|$)",
            r"create\s+(?:a\s+)?(.+?)(?:\s+in\s+|\s+with\s+|\s+using\s+|$)",
            r"make\s+(?:a\s+)?(.+?)(?:\s+in\s+|\s+with\s+|\s+using\s+|$)",
        ]

        for pattern in patterns:
            match = re.search(pattern, request, re.IGNORECASE)
            if match:
                name = match.group(1).strip()
                # Clean up common words
                name = re.sub(r"\s*(project|app|application|ui|interface|dashboard|frontend|backend)\s*", " ", name, flags=re.IGNORECASE)
                name = name.strip()
                if name:
                    return name

        return ""

    @staticmethod
    def get_file_language(file_path: str) -> str:
        """
        Determine the language of a file based on its extension.
        """
        ext_map = {
            ".py": "python",
            ".js": "javascript",
            ".jsx": "jsx",
            ".ts": "typescript",
            ".tsx": "tsx",
            ".css": "css",
            ".scss": "scss",
            ".html": "html",
            ".json": "json",
            ".yaml": "yaml",
            ".yml": "yaml",
            ".md": "markdown",
            ".txt": "text",
            ".toml": "toml",
            ".cfg": "ini",
            ".ini": "ini",
        }

        for ext, lang in ext_map.items():
            if file_path.endswith(ext):
                return lang

        return "unknown"

    @staticmethod
    def validate_file_for_framework(
        file_path: str,
        content: str,
        manifest: ProjectManifest,
    ) -> tuple[bool, str]:
        """
        Validate that a file's content matches its extension
        and the target framework.
        """
        language = FrameworkClassifier.get_file_language(file_path)

        # --------------------------------------------------
        # JSON files must parse
        # --------------------------------------------------
        if language == "json":
            import json
            try:
                json.loads(content)
                return True, ""
            except json.JSONDecodeError as e:
                return False, f"Invalid JSON in {file_path}: {e}"

        # --------------------------------------------------
        # Python files should not contain JSX
        # --------------------------------------------------
        if language == "python":
            jsx_indicators = [
                "import React",
                "from 'react'",
                "from \"react\"",
                "className=",
                "<div",
                "<App",
                "export default",
                "jsx",
                "tsx",
            ]
            for indicator in jsx_indicators:
                if indicator in content:
                    return False, (
                        f"File {file_path} has .py extension but contains "
                        f"React/JSX content. Use .jsx or .tsx extension."
                    )

        # --------------------------------------------------
        # JSX/TSX files should not contain Python
        # --------------------------------------------------
        if language in ("jsx", "tsx"):
            python_indicators = [
                "def ",
                "import ",
                "from ",
                "class ",
                "if __name__",
                "print(",
                "self.",
            ]
            for indicator in python_indicators:
                if indicator in content:
                    # Only flag if it looks like actual Python
                    if "def " in content and "self" in content:
                        return False, (
                            f"File {file_path} has .{language} extension "
                            f"but contains Python code."
                        )

        # --------------------------------------------------
        # CSS files should not contain JSX
        # --------------------------------------------------
        if language == "css":
            if "import React" in content or "export default" in content:
                return False, (
                    f"File {file_path} has .css extension but contains "
                    f"JavaScript/JSX content."
                )

        return True, ""
