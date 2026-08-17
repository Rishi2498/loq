from __future__ import annotations

import json

from pathlib import Path
import ast
from models.project_context import ProjectContext
from services.framework_detector import FrameworkDetector
from services.file_hash_service import FileHashService
from services.project_cache import ProjectCache
from services.incremental_scanner import IncrementalScanner
from services.incremental_parser import IncrementalParser

class ProjectAnalyzer:
    """
    Analyzes an entire project.

    NOTE:
    Only scans once.
    Every other service should use ProjectContext.
    """

    # -----------------------------------------------------
    # Directories never scanned
    # -----------------------------------------------------

    IGNORE_DIRS = {

        "__pycache__",

        ".git",

        ".idea",

        ".vscode",

        ".pytest_cache",

        ".ruff_cache",

        ".mypy_cache",

        "node_modules",

        "venv",

        ".venv",

        "dist",

        "build",

        ".next",

        ".turbo",

    }

    # -----------------------------------------------------

    @staticmethod
    def analyze(
        workspace: str | Path,
    ) -> ProjectContext:

        workspace = Path(workspace)

        # -----------------------------------
        # Try loading cached project
        # -----------------------------------


        cached = ProjectCache.load(workspace)

        if cached is not None:



            changes = IncrementalScanner.compare(
                workspace,
                cached,
            )

            if (
                not changes["changed"]
                and
                not changes["deleted"]
            ):
                print("Using cached ProjectContext")
                return cached

            print(
                f"Updating {len(changes['changed'])} changed files..."
            )

            context = IncrementalParser.update_context(
                workspace,
                cached,
                changes["changed"],
            )

            # Remove deleted files
            for deleted in changes["deleted"]:

                if deleted in context.files:
                    context.files.remove(deleted)

                context.file_hashes.pop(deleted, None)
                context.file_index.pop(deleted, None)
                context.search_index.pop(deleted, None)

            ProjectCache.save(
                workspace,
                context,
            )

            return context
        # -----------------------------------
        # No cache
        # -----------------------------------

        context = ProjectContext()

        project = FrameworkDetector.detect(workspace)
        context.framework = project.framework

        context.root = project.root

        root = Path(project.root)

        context.project_name = root.name

        # -----------------------------------------
        # Detect language
        # -----------------------------------------

        context.language = (
            ProjectAnalyzer._detect_language(
                context.framework
            )
        )

        # -----------------------------------------
        # Scan project
        # -----------------------------------------

        ProjectAnalyzer._scan_project(

            root,

            context,
        
        )
        from services.repository_statistics import RepositoryStatistics

        RepositoryStatistics.build(
        context
    )
        from services.project_graph_builder import ProjectGraphBuilder

        ProjectGraphBuilder.build(
            context,
        )
        from services.search_index_builder import SearchIndexBuilder

        SearchIndexBuilder.build(
            context,
        )

        from services.dependency_graph import DependencyGraph

        DependencyGraph.build(
            context
        )
        # -----------------------------------
        # Statistics
        # -----------------------------------

        context.metadata["total_classes"] = len(

            context.classes

        )

        context.metadata["total_functions"] = len(

            context.functions

        )

        context.metadata["total_dependencies"] = len(

            context.dependencies

        )

        context.metadata["framework"] = (

            context.framework

        )

        context.metadata["language"] = (

            context.language

        )
        # -----------------------------------
        # Build Search Index
        # -----------------------------------

        for file in context.file_index:

            context.search_index[file] = {

                "classes":

                    context.file_index[file]["classes"],

                "functions":

                    context.file_index[file]["functions"],

                "imports":

                    context.file_index[file]["imports"],

            }
        # -----------------------------------
        # Save cache
        # -----------------------------------

        ProjectCache.save(

            root,

            context,

        )

        return context

    # -----------------------------------------------------

    @staticmethod
    def _detect_language(
        framework: str,
    ) -> str:

        if framework in (

            "django",

            "fastapi",

            "flask",

            "python",

        ):

            return "python"

        if framework in (

            "react",

            "vite",

            "node",

        ):

            return "javascript"

        return "unknown"

    # -----------------------------------------------------

    @staticmethod
    def _scan_project(
        root: Path,
        context: ProjectContext,
    ):

        for item in root.rglob("*"):

            # Skip ignored folders
            if any(
                part in ProjectAnalyzer.IGNORE_DIRS
                for part in item.parts
            ):
                continue

            relative = item.relative_to(root)

            if item.is_dir():

                context.directories.append(

                    str(relative)

                )

                context.directories_count += 1
                continue

            context.files.append(
                str(relative)
            )
            context.file_hashes[str(relative)] = (

    FileHashService.hash_file(item)

)
            module = str(relative).replace(

                        "/",

                        ".",

                    ).replace(

                        "\\",

                        ".",

                    )

            module = module.removesuffix(".py")

            context.module_index[module] = str(relative)
            parent = str(relative.parent)

            filename = relative.name

            context.directory_map.setdefault(

                parent,

                [],

            ).append(

                filename

            )
            context.total_files += 1

            suffix = item.suffix.lower()

            if suffix == ".py":

                context.python_files += 1

            elif suffix in (

                ".js",

                ".jsx",

                ".ts",

                ".tsx",

            ):

                context.javascript_files += 1
            ProjectAnalyzer._detect_special_files(
                item,
                relative,
                context,
            )

            if item.suffix == ".py":

                ProjectAnalyzer._analyze_python_file(
                    item,
                    relative,
                    context,
                )                
    # ----------------------------------------------------------

    @staticmethod
    def _detect_special_files(
        file: Path,
        relative: Path,
        context: ProjectContext,
    ):

        name = file.name

        # -------------------------------------------------
        # Python
        # -------------------------------------------------

        if name == "manage.py":

            context.manage_py = str(relative)

        elif name == "settings.py":

            context.settings_file = str(relative)

        elif name == "urls.py":

            context.urls.append(str(relative))

        # -------------------------------------------------
        # Dependencies
        # -------------------------------------------------

        elif name == "requirements.txt":

            context.requirements_file = str(relative)

            for line in file.read_text(
                encoding="utf-8",
                errors="ignore",
            ).splitlines():

                line = line.strip()

                if line and not line.startswith("#"):

                    context.dependencies.append(line)

        # -------------------------------------------------
        # Node
        # -------------------------------------------------

        elif name == "package.json":

            context.package_json = str(relative)

            try:

                package = json.loads(
                    file.read_text(
                        encoding="utf-8",
                    )
                )

                context.dependencies.extend(
                    package.get(
                        "dependencies",
                        {}
                    ).keys()
                )

                context.dependencies.extend(
                    package.get(
                        "devDependencies",
                        {}
                    ).keys()
                )

            except Exception:

                pass

        # -------------------------------------------------
        # Docker
        # -------------------------------------------------

        elif name == "Dockerfile":

            context.dockerfile = str(relative)

        elif name in (

            "docker-compose.yml",

            "docker-compose.yaml",

        ):

            context.docker_compose = str(relative)

        # -------------------------------------------------
        # Environment
        # -------------------------------------------------

        elif name == ".env":

            context.env_file = str(relative)

        # -------------------------------------------------
        # Documentation
        # -------------------------------------------------

        elif name.lower() == "readme.md":

            context.readme = str(relative)

        # -------------------------------------------------
        # Git
        # -------------------------------------------------

        elif name == ".gitignore":

            context.gitignore = str(relative)

        # -------------------------------------------------
        # Django App Detection
        # -------------------------------------------------

        if (

            (file.parent / "__init__.py").exists()

            and file.parent.name not in context.apps

        ):

            context.apps.append(

                file.parent.name

            )
    # ----------------------------------------------------------

    @staticmethod
    def _analyze_python_file(
        file: Path,
        relative: Path,
        context: ProjectContext,
    ):

        try:

            source = file.read_text(
                encoding="utf-8",
                errors="ignore",
            )

            tree = ast.parse(source)

        except Exception:

            return

        imports = []
        classes = []
        functions = []
        variables = []

        for node in ast.walk(tree):

            if isinstance(node, ast.Import):

                for alias in node.names:

                    imports.append(alias.name)

            elif isinstance(node, ast.ImportFrom):

                imports.append(node.module or "")

            elif isinstance(node, ast.ClassDef):

                classes.append(node.name)
                context.classes.append(node.name)

            elif isinstance(node, ast.FunctionDef):

                functions.append(node.name)
                context.functions.append(node.name)

            elif isinstance(node, ast.Assign):

                for target in node.targets:

                    if isinstance(target, ast.Name):

                        variables.append(target.id)

        context.file_index[str(relative)] = {

            "language": "python",

            "imports": imports,

            "classes": classes,

            "functions": functions,

            "variables": variables,

        }
    @staticmethod
    def _detect_git(

        root: Path,

        context: ProjectContext,

    ):

        git = root / ".git"

        if not git.exists():

            return

        context.git_repository = True

        head = git / "HEAD"

        if not head.exists():

            return

        try:

            data = head.read_text().strip()

            if data.startswith("ref:"):

                context.git_branch = (

                    data.split("/")[-1]

                )

        except Exception:

            pass

    @staticmethod
    def _rebuild_indexes(
        context: ProjectContext,
    ):

        context.classes.clear()
        context.functions.clear()

        for data in context.file_index.values():

            context.classes.extend(
                data.get("classes", [])
            )

            context.functions.extend(
                data.get("functions", [])
            )