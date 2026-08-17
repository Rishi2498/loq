from __future__ import annotations

import subprocess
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

            return [

                ["npm", "run", "build"]

            ]

        return []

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

        elif framework == "react":

            return [

                ["npm", "start"]

            ]

        elif framework == "vite":

            return [

                ["npm", "run", "dev"]

            ]

        elif framework == "fastapi":

            return [

                ["uvicorn", "main:app", "--reload"]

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
    # WORKING DIRECTORY
    # -------------------------------------------------------------

    @staticmethod
    def get_working_directory(project: ProjectInfo):

        return Path(project.root)