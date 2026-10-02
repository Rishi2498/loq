from __future__ import annotations

from pathlib import Path
from typing import Any

from agents.base_agent import BaseAgent
from models.agent_state import AgentState


class WorkspaceAgent(BaseAgent):
    """
    Analyzes the existing project workspace.

    Responsibilities:
    - Detect workspace path
    - Inspect existing files
    - Detect likely framework/language
    - Identify reusable modules
    - Identify existing services/routes/models
    - Never create project files
    - Never modify source code
    """

    def __init__(self, services):
        super().__init__(
            name="Workspace",
            llm=services.llm,
        )

        self.services = services

    def execute(self, state: AgentState) -> AgentState:
        self.logger.info("=" * 80)
        self.logger.info("Workspace Agent Started")
        self.logger.info("=" * 80)

        workspace = (
            state.metadata.get("workspace")
            or state.workspace
            or "workspace"
        )

        workspace = Path(workspace)

        self.logger.info(
            "Analyzing workspace: %s",
            workspace,
        )

        if not workspace.exists():
            workspace.mkdir(
                parents=True,
                exist_ok=True,
            )

        files = []

        for path in workspace.rglob("*"):
            if not path.is_file():
                continue

            # Ignore generated/cache directories
            parts = set(path.parts)

            if {
                ".git",
                "__pycache__",
                ".pytest_cache",
                "node_modules",
                ".venv",
                "venv",
            } & parts:
                continue

            try:
                relative = path.relative_to(workspace)
                files.append(str(relative))
            except ValueError:
                continue

        files.sort()

        framework = self._detect_framework(
            workspace,
            files,
        )

        language = self._detect_language(
            files,
        )

        reusable_modules = self._find_modules(
            files,
        )

        existing_services = [
            file
            for file in files
            if "service" in Path(file).name.lower()
        ]

        existing_routes = [
            file
            for file in files
            if any(
                token in Path(file).name.lower()
                for token in (
                    "route",
                    "router",
                    "api",
                    "urls",
                )
            )
        ]

        existing_models = [
            file
            for file in files
            if "model" in Path(file).name.lower()
        ]

        workspace_info = {
            "workspace": str(workspace),
            "exists": workspace.exists(),
            "file_count": len(files),
            "files": files,
            "framework": framework,
            "language": language,
            "reusable_modules": reusable_modules,
            "existing_services": existing_services,
            "existing_routes": existing_routes,
            "existing_models": existing_models,
        }

        # Keep the workspace available everywhere.
        state.workspace = str(workspace)

        if state.metadata is None:
            state.metadata = {}

        state.metadata["workspace"] = str(workspace)
        state.metadata["workspace_analysis"] = workspace_info

        # Keep a simple project_info-compatible structure when possible.
        if state.project_info is not None:
            if hasattr(state.project_info, "framework"):
                try:
                    if not state.project_info.framework:
                        state.project_info.framework = framework
                except Exception:
                    pass

            if hasattr(state.project_context, "language"):
                try:
                    if not state.project_context.language:
                        state.project_context.language = language
                except Exception:
                    pass

        state.status = "workspace_analyzed"
        state.current_agent = "Workspace"

        self.logger.info(
            "Workspace analysis completed: %d file(s)",
            len(files),
        )

        self.logger.info("=" * 80)
        self.logger.info("Workspace Agent Finished")
        self.logger.info("=" * 80)

        return state

    def _detect_framework(
        self,
        workspace: Path,
        files: list[str],
    ) -> str:
        names = {
            Path(file).name.lower()
            for file in files
        }

        if "manage.py" in names:
            return "Django"

        if "requirements.txt" in names:
            try:
                requirements = (
                    workspace / "requirements.txt"
                ).read_text(
                    encoding="utf-8",
                    errors="ignore",
                ).lower()

                if "fastapi" in requirements:
                    return "FastAPI"

                if "django" in requirements:
                    return "Django"

                if "flask" in requirements:
                    return "Flask"
            except OSError:
                pass

        if "package.json" in names:
            try:
                package_json = (
                    workspace / "package.json"
                ).read_text(
                    encoding="utf-8",
                    errors="ignore",
                ).lower()

                if "react" in package_json:
                    return "React"

                if "next" in package_json:
                    return "Next.js"

                if "vue" in package_json:
                    return "Vue"
            except OSError:
                pass

        if "vite.config.js" in names or "vite.config.ts" in names:
            return "Vite"

        return "Unknown"

    def _detect_language(
        self,
        files: list[str],
    ) -> str:
        extensions: dict[str, int] = {}

        for file in files:
            suffix = Path(file).suffix.lower()

            if suffix:
                extensions[suffix] = (
                    extensions.get(suffix, 0) + 1
                )

        if not extensions:
            return "Unknown"

        language_map = {
            ".py": "Python",
            ".js": "JavaScript",
            ".jsx": "JavaScript",
            ".ts": "TypeScript",
            ".tsx": "TypeScript",
            ".java": "Java",
            ".go": "Go",
            ".rs": "Rust",
            ".cpp": "C++",
            ".c": "C",
        }

        ranked = sorted(
            extensions.items(),
            key=lambda item: item[1],
            reverse=True,
        )

        for extension, _ in ranked:
            if extension in language_map:
                return language_map[extension]

        return "Unknown"

    def _find_modules(
        self,
        files: list[str],
    ) -> list[str]:
        modules = []

        for file in files:
            path = Path(file)

            if (
                path.suffix.lower() in {
                    ".py",
                    ".js",
                    ".jsx",
                    ".ts",
                    ".tsx",
                }
                and len(path.parts) > 1
            ):
                modules.append(str(path))

        return modules