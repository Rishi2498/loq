from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from models.project_info import ProjectInfo
from services.command_runner import CommandRunner


class FrameworkRunner:
    """
    Production Framework Runner

    Responsibilities
    ----------------
    ✔ Install dependencies
    ✔ Build project
    ✔ Run tests
    ✔ Launch VS Code
    ✔ Start application
    ✔ Open browser
    """

    # -------------------------------------------------------------
    # INSTALL
    # -------------------------------------------------------------

    @staticmethod
    def install(project: ProjectInfo):

        commands = FrameworkRunner.get_install_commands(project)

        reports = []

        for command in commands:

            reports.append(

                CommandRunner.run(
                    command=command,
                    cwd=project.root,
                    timeout=600,
                )

            )

        return reports

    # -------------------------------------------------------------
    # BUILD
    # -------------------------------------------------------------

    @staticmethod
    def build(project: ProjectInfo):

        commands = FrameworkRunner.get_build_commands(project)

        reports = []

        for command in commands:

            reports.append(

                CommandRunner.run(
                    command=command,
                    cwd=project.root,
                    timeout=600,
                )

            )

        return reports

    # -------------------------------------------------------------
    # TEST
    # -------------------------------------------------------------

    @staticmethod
    def test(project: ProjectInfo):

        commands = FrameworkRunner.get_test_commands(project)

        reports = []

        for command in commands:

            reports.append(

                CommandRunner.run(
                    command=command,
                    cwd=project.root,
                    timeout=600,
                )

            )

        return reports

    # -------------------------------------------------------------
    # RUN
    # -------------------------------------------------------------

    @staticmethod
    def run(project: ProjectInfo):

        commands = FrameworkRunner.get_run_commands(project)

        if not commands:

            raise RuntimeError(
                "No run command found."
            )

        process = CommandRunner.run_background(

            command=commands[0],

            cwd=project.root,

        )

        return process

    # -------------------------------------------------------------
    # OPEN VS CODE
    # -------------------------------------------------------------

    @staticmethod
    def open_vscode(project: ProjectInfo):

        try:

            subprocess.Popen(

                ["code", project.root]

            )

        except Exception as e:

            print(
                "Unable to open VS Code:",
                e,
            )

    # -------------------------------------------------------------
    # OPEN BROWSER
    # -------------------------------------------------------------

    @staticmethod
    def open_browser(project: ProjectInfo):

        url = None

        if project.framework == "django":

            url = "http://127.0.0.1:8000"

        elif project.framework == "fastapi":

            url = "http://127.0.0.1:8000/docs"

        elif project.framework == "react":

            url = "http://localhost:3000"

        elif project.framework == "vite":

            url = "http://localhost:5173"

        if url:

            time.sleep(5)

            webbrowser.open(url)

    # -------------------------------------------------------------
    # INSTALL COMMANDS
    # -------------------------------------------------------------

    @staticmethod
    def get_install_commands(project: ProjectInfo):

        framework = project.framework

        if framework in ("django", "fastapi", "flask"):

            return [

                ["pip", "install", "-r", "requirements.txt"]

            ]

        elif framework in ("react", "vite", "node"):

            return [

                ["npm", "install"]

            ]

        return []

    # -------------------------------------------------------------
    # BUILD COMMANDS
    # -------------------------------------------------------------

    @staticmethod
    def get_build_commands(project: ProjectInfo):

        framework = project.framework

        if framework == "django":

            return [

                ["python", "manage.py", "check"]

            ]

        elif framework in ("react", "vite"):

            # A project with no declared build script has no build
            # step; `npm run build` would only fail with
            # "Missing script".
            scripts = FrameworkRunner._package_scripts(project)

            if scripts is None:
                return []

            if FrameworkRunner._declared_script(
                scripts,
                ("build",),
            ) is None:
                return []

            return [

                ["npm", "run", "build"]

            ]

        return []

    # -------------------------------------------------------------
    # PACKAGE.JSON SCRIPTS
    # -------------------------------------------------------------

    @staticmethod
    def _package_scripts(
        project: ProjectInfo,
    ) -> dict | None:
        """Return the declared npm scripts, or None when unreadable.

        ``None`` means "no package.json evidence at all" and lets the
        caller keep its previous fallback. An empty dict means
        package.json exists but declares no scripts.
        """

        root = getattr(project, "root", None)

        if not root:
            return None

        pkg = Path(root) / "package.json"

        if not pkg.is_file():
            return None

        try:
            data = json.loads(
                pkg.read_text(encoding="utf-8") or "{}"
            )
        except Exception:
            return None

        if not isinstance(data, dict):
            return {}

        scripts = data.get("scripts")

        return scripts if isinstance(scripts, dict) else {}

    @staticmethod
    def _declared_script(
        scripts: dict,
        candidates: tuple[str, ...],
    ) -> str | None:
        """First candidate script declared as a non-empty string."""

        for name in candidates:
            body = scripts.get(name)
            if isinstance(body, str) and body.strip():
                return name

        return None

    # -------------------------------------------------------------
    # TEST COMMANDS
    # -------------------------------------------------------------

    @staticmethod
    def get_test_commands(project: ProjectInfo):

        framework = project.framework

        if framework == "django":

            return [

                ["python", "manage.py", "test"]

            ]

        elif framework in ("react", "vite", "node"):

            # Never invent `npm test`: a project without a declared
            # test script has no suite, and running the missing
            # script only produces a bogus failure that the
            # Reviewer would try to "repair".
            scripts = FrameworkRunner._package_scripts(project)

            if scripts is None:
                return []

            if FrameworkRunner._declared_script(
                scripts,
                ("test",),
            ) is None:
                return []

            return [

                ["npm", "test"]

            ]

        elif framework in ("fastapi", "flask", "python"):

            return [

                ["pytest"]

            ]

        return []

    # -------------------------------------------------------------
    # RUN COMMANDS
    # -------------------------------------------------------------

    @staticmethod
    def get_run_commands(project: ProjectInfo):

        framework = project.framework

        if framework == "django":

            return [

                ["python", "manage.py", "runserver"]

            ]

        elif framework in ("react", "vite", "node"):

            # Only run a script the project actually declares. The
            # previous `npm start` assumption failed on every Vite
            # scaffold, which ships a `dev` script instead.
            scripts = FrameworkRunner._package_scripts(project)

            if scripts is None:
                return []

            name = FrameworkRunner._declared_script(
                scripts,
                ("start", "dev", "serve", "preview"),
            )

            if name is None:
                return []

            if name == "start":

                return [

                    ["npm", "start"]

                ]

            return [

                ["npm", "run", name]

            ]

        elif framework == "fastapi":

            return [

                [
                    _resolve_env_executable("uvicorn") or "uvicorn",
                    "main:app",
                    "--reload",
                ]

            ]

        elif framework == "flask":

            return [

                ["python", "app.py"]

            ]

        elif framework == "python":

            return [

                ["python", "main.py"]

            ]

        return []

    # -------------------------------------------------------------
    # EXECUTABLE RESOLUTION
    # -------------------------------------------------------------

    @staticmethod
    def default_server_port(framework: str | None):
        """Well-known dev-server port per framework, if any."""

        return {
            "django": 8000,
            "fastapi": 8000,
            "flask": 5000,
            "react": 3000,
            "vite": 5173,
        }.get(framework or "")

    # -------------------------------------------------------------
    # WORKING DIRECTORY
    # -------------------------------------------------------------

    @staticmethod
    def get_working_directory(project: ProjectInfo):

        return Path(project.root)


def _resolve_env_executable(name: str) -> str | None:
    """Resolve ``name`` from the active Python environment.

    Prefers the executable sitting next to ``sys.executable``
    (venv ``Scripts/`` or ``bin/``), then falls back to the global
    ``PATH``. Returns ``None`` when nowhere to be found so callers
    keep their previous fallback behavior. No hard-coded paths.
    """

    suffix = ".exe" if os.name == "nt" else ""

    candidate = Path(sys.executable).parent / f"{name}{suffix}"

    if candidate.is_file():
        return str(candidate)

    found = shutil.which(name)

    return found or None
