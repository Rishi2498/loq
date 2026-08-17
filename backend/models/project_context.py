from __future__ import annotations

from dataclasses import dataclass, field
from models.cache_metadata import CacheMetadata


@dataclass
class ProjectContext:
    """
    Stores all information discovered about the project.

    This object is created once by ProjectAnalyzer and reused by
    every agent and service.
    """

    # ---------------------------------------------------------
    # Project Information
    # ---------------------------------------------------------

    framework: str = "unknown"

    language: str = "unknown"

    root: str = ""

    project_name: str = ""

    # ---------------------------------------------------------
    # Project Structure
    # ---------------------------------------------------------

    apps: list[str] = field(default_factory=list)

    files: list[str] = field(default_factory=list)

    directories: list[str] = field(default_factory=list)

    # ---------------------------------------------------------
    # Source Code Information
    # ---------------------------------------------------------

    classes: list[str] = field(default_factory=list)

    functions: list[str] = field(default_factory=list)

    urls: list[str] = field(default_factory=list)

    # ---------------------------------------------------------
    # Dependency Information
    # ---------------------------------------------------------

    dependencies: list[str] = field(default_factory=list)

    requirements_file: str = ""

    package_json: str = ""

    # ---------------------------------------------------------
    # Framework Files
    # ---------------------------------------------------------

    settings_file: str = ""

    manage_py: str = ""

    dockerfile: str = ""

    docker_compose: str = ""

    # ---------------------------------------------------------
    # File Metadata
    #
    # Example:
    #
    # {
    #     "accounts/views.py": {
    #         "language": "python",
    #         "imports": [],
    #         "classes": [],
    #         "functions": [],
    #     }
    # }
    # ---------------------------------------------------------

    file_index: dict = field(default_factory=dict)

    # ---------------------------------------------------------
    # Additional Metadata
    # ---------------------------------------------------------

    metadata: dict = field(default_factory=dict)

    env_file: str = ""

    readme: str = ""

    gitignore: str = ""

        # ---------------------------------------------------------
    # Statistics
    # ---------------------------------------------------------

    total_files: int = 0

    python_files: int = 0

    javascript_files: int = 0

    directories_count: int = 0

    # ---------------------------------------------------------
    # Repository Metadata
    # ---------------------------------------------------------

    git_repository: bool = False

    git_branch: str = ""

    # ---------------------------------------------------------
    # Project Map
    # ---------------------------------------------------------

    directory_map: dict = field(default_factory=dict)

    module_index: dict = field(default_factory=dict)

    file_hashes: dict = field(default_factory=dict)

    last_scan_time: float = 0.0

    cache_version: int = 1

    search_index: dict = field(default_factory=dict)

    project_graph: dict = field(default_factory=dict)

    symbol_index: dict = field(default_factory=dict)

    dependency_graph: dict = field(default_factory=dict)

     
    cache_metadata: CacheMetadata = field(
    default_factory=CacheMetadata
)