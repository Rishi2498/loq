from pathlib import Path
import json
import sys

from models.project_info import ProjectInfo


class FrameworkDetector:

    @staticmethod
    def detect(workspace: str | Path) -> ProjectInfo:
        """
        Detect the first runnable project inside the workspace.

        Search order:
        1. Workspace itself
        2. Common source folders
        3. Remaining directories (excluding ignored folders)
        """

        workspace = Path(workspace).resolve()

        ignored_dirs = {
            "__pycache__",
            ".git",
            ".venv",
            "venv",
            "env",
            "node_modules",
            "backups",
            "logs",
            "plans",
            "reviews",
            "outputs",
            "deployments",
            "fixes",
            ".pytest_cache",
        }

        # --------------------------------------------------
        # 1. Check workspace root
        # --------------------------------------------------
        info = FrameworkDetector.detect_directory(workspace)
        if info.framework != "unknown":
            return info

        # --------------------------------------------------
        # 2. Check common project folders first
        # --------------------------------------------------
        priority_dirs = [
            workspace / "backend",
            workspace / "frontend",
            workspace / "server",
            workspace / "client",
            workspace / "src",
            workspace / "api",
        ]

        for directory in priority_dirs:
            if directory.exists() and directory.is_dir():
                info = FrameworkDetector.detect_directory(directory)
                if info.framework != "unknown":
                    return info

        # --------------------------------------------------
        # 3. Recursive search (skip ignored folders)
        # --------------------------------------------------
        for directory in workspace.rglob("*"):

            if not directory.is_dir():
                continue

            if directory.name in ignored_dirs:
                continue

            info = FrameworkDetector.detect_directory(directory)

            if info.framework != "unknown":
                return info

        return ProjectInfo()
    
    @staticmethod
    def detect_directory(path: Path) -> ProjectInfo:

            info = ProjectInfo()

            info.root = str(path)

            info.python = f"{sys.version_info.major}.{sys.version_info.minor}"
            # -----------------------------
            # Django
            # -----------------------------

            if (path / "manage.py").exists():

                info.framework = "django"

                info.entry_file = "manage.py"

                info.install_command = [
                    "pip",
                    "install",
                    "-r",
                    "requirements.txt",
                ]

                info.run_command = [
                    "python",
                    "manage.py",
                    "runserver",
                ]

                info.build_command = [
                    "python",
                    "manage.py",
                    "check",
                ]

                info.test_command = [
                    "python",
                    "manage.py",
                    "test",
                ]

                info.confidence = 1.0

                return info
#
            package = path / "package.json"

            if package.exists():

                try:

                    data = json.loads(
                        package.read_text(encoding="utf-8")
                    )

                except Exception:

                    return info

                deps = {
                    **data.get("dependencies", {}),
                    **data.get("devDependencies", {}),
                }

                scripts = data.get("scripts") or {}

                if "vite" in deps:

                    info.framework = "vite"

                elif "react" in deps:

                    info.framework = "react"

                else:

                    info.framework = "node"

                # Only report commands the project actually declares.
                # Assuming `npm run dev` / `npm test` produced
                # commands that fail with "Missing script" and were
                # then offered to the user as run commands.
                info.install_command = ["npm", "install"]

                def _declared(name: str) -> bool:

                    body = scripts.get(name)

                    return (
                        isinstance(body, str)
                        and body.strip()
                    )

                info.run_command = []

                for script in ("start", "dev", "serve", "preview"):

                    if _declared(script):

                        info.run_command = (
                            ["npm", "start"]
                            if script == "start"
                            else ["npm", "run", script]
                        )

                        break

                info.build_command = (
                    ["npm", "run", "build"]
                    if _declared("build")
                    else []
                )

                info.test_command = (
                    ["npm", "test"]
                    if _declared("test")
                    else []
                )

                info.confidence = 1.0

                return info
            
#
            if (path / "main.py").exists():

                text = (path / "main.py").read_text(
                    encoding="utf-8",
                    errors="ignore",
                )

                if "FastAPI" in text:

                    info.framework = "fastapi"

                    info.entry_file = "main.py"

                    info.run_command = [
                        "uvicorn",
                        "main:app",
                        "--reload",
                    ]

                    info.install_command = [
                        "pip",
                        "install",
                        "-r",
                        "requirements.txt",
                    ]

                    info.test_command = [
                        "pytest",
                    ]

                    info.confidence = 0.95

                    return info
                

            if (path / "app.py").exists():

                text = (path / "app.py").read_text(
                    encoding="utf-8",
                    errors="ignore",
                )

                if "Flask(" in text:

                    info.framework = "flask"

                    info.entry_file = "app.py"

                    info.run_command = [
                        "python",
                        "app.py",
                    ]

                    info.confidence = 0.95

                    return info
                

            if (path / "main.py").exists():

                info.framework = "python"

                info.entry_file = "main.py"

                info.run_command = [
                    "python",
                    "main.py",
                ]

                info.confidence = 0.8

                return info

            return info