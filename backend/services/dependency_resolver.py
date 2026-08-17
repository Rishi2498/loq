from __future__ import annotations

import ast
import json
from pathlib import Path


class DependencyResolver:
    """
    Detects missing dependencies required by generated code.
    """

    def __init__(self):

        self.python_packages = {

            # Django
            "django": "django",
            "rest_framework": "djangorestframework",
            "corsheaders": "django-cors-headers",

            # Database
            "psycopg2": "psycopg2-binary",
            "mysql": "mysqlclient",

            # APIs
            "requests": "requests",
            "httpx": "httpx",

            # AI
            "openai": "openai",
            "langchain": "langchain",
            "transformers": "transformers",

            # Data
            "numpy": "numpy",
            "pandas": "pandas",
            "matplotlib": "matplotlib",

            # Images
            "PIL": "Pillow",

            # FastAPI
            "fastapi": "fastapi",
            "uvicorn": "uvicorn",

            # Flask
            "flask": "Flask",

            # Testing
            "pytest": "pytest",
        }

    # -----------------------------------------------------

    def find_missing(
    self,
    code,
    generated_files,
    workspace,
) -> list[str]:

        imports = self._extract_imports(code)

        installed = self._installed_packages(workspace)

        missing = []

        for module in imports:

            package = self.python_packages.get(module)

            if package is None:
                continue

            if package not in installed:

                missing.append(package)

        return sorted(set(missing))

    # -----------------------------------------------------

    def _extract_imports(

        self,

        code: str,

    ) -> set[str]:

        modules = set()

        try:

            tree = ast.parse(code)

        except Exception:

            return modules

        for node in ast.walk(tree):

            if isinstance(node, ast.Import):

                for alias in node.names:

                    modules.add(alias.name.split(".")[0])

            elif isinstance(node, ast.ImportFrom):

                if node.module:

                    modules.add(
                        node.module.split(".")[0]
                    )

        return modules

    # -----------------------------------------------------

    def _installed_packages(

        self,

        workspace: str,

    ) -> set[str]:

        packages = set()

        workspace = Path(workspace)

        requirements = list(
            workspace.rglob("requirements.txt")
        )

        if requirements:

            for line in requirements[0].read_text(
                encoding="utf-8",
                errors="ignore",
            ).splitlines():

                line = line.strip()

                if not line:

                    continue

                package = (
                    line.split("==")[0]
                    .split(">=")[0]
                    .split("<=")[0]
                    .strip()
                )

                packages.add(package)

        package_json = list(
            workspace.rglob("package.json")
        )

        if package_json:

            try:

                data = json.loads(
                    package_json[0].read_text(
                        encoding="utf-8"
                    )
                )

                packages.update(
                    data.get(
                        "dependencies",
                        {}
                    ).keys()
                )

                packages.update(
                    data.get(
                        "devDependencies",
                        {}
                    ).keys()
                )

            except Exception:

                pass

        return packages