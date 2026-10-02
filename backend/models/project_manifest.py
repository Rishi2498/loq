from __future__ import annotations

from typing import Optional
from pydantic import BaseModel, Field


class ProjectManifest(BaseModel):
    """
    Authoritative description of the intended project.

    The Planner produces this from the user request.
    All downstream agents consume it.

    The LLM suggests the manifest.
    The deterministic layer validates and executes it.
    """

    project_type: str = "unknown"
    framework: str = "unknown"
    language: str = "unknown"
    build_tool: str = ""
    package_manager: str = ""

    entrypoint: str = ""

    directories: list[str] = Field(default_factory=list)

    files: list[str] = Field(default_factory=list)

    install_command: list[str] = Field(default_factory=list)
    build_command: list[str] = Field(default_factory=list)
    test_command: list[str] = Field(default_factory=list)
    run_command: list[str] = Field(default_factory=list)

    description: str = ""

    metadata: dict = Field(default_factory=dict)


# =========================================================
# FRAMEWORK PRESETS
# =========================================================

FRAMEWORK_PRESETS: dict[str, ProjectManifest] = {
    "react": ProjectManifest(
        project_type="web_app",
        framework="react",
        language="javascript",
        build_tool="vite",
        package_manager="npm",
        entrypoint="src/main.jsx",
        directories=[
            "src",
            "src/components",
        ],
        files=[
            "package.json",
            "index.html",
            "vite.config.js",
            "src/main.jsx",
            "src/App.jsx",
            "src/App.css",
            "src/index.css",
        ],
        install_command=["npm", "install"],
        build_command=["npm", "run", "build"],
        test_command=["npm", "test"],
        run_command=["npm", "run", "dev"],
    ),
    "vite": ProjectManifest(
        project_type="web_app",
        framework="vite",
        language="javascript",
        build_tool="vite",
        package_manager="npm",
        entrypoint="src/main.jsx",
        directories=[
            "src",
            "src/components",
        ],
        files=[
            "package.json",
            "index.html",
            "vite.config.js",
            "src/main.jsx",
            "src/App.jsx",
            "src/App.css",
            "src/index.css",
        ],
        install_command=["npm", "install"],
        build_command=["npm", "run", "build"],
        test_command=["npm", "test"],
        run_command=["npm", "run", "dev"],
    ),
    "fastapi": ProjectManifest(
        project_type="api",
        framework="fastapi",
        language="python",
        build_tool="",
        package_manager="pip",
        entrypoint="main.py",
        directories=[
            "app",
            "app/routes",
            "app/models",
            "app/services",
        ],
        files=[
            "main.py",
            "requirements.txt",
            "app/__init__.py",
        ],
        install_command=["pip", "install", "-r", "requirements.txt"],
        build_command=["python", "-m", "py_compile", "main.py"],
        test_command=["pytest"],
        run_command=["uvicorn", "main:app", "--reload"],
    ),
    "django": ProjectManifest(
        project_type="web_app",
        framework="django",
        language="python",
        build_tool="",
        package_manager="pip",
        entrypoint="manage.py",
        directories=[
            "app",
            "app/migrations",
            "templates",
            "static",
        ],
        files=[
            "manage.py",
            "requirements.txt",
            "app/__init__.py",
            "app/settings.py",
            "app/urls.py",
            "app/views.py",
        ],
        install_command=["pip", "install", "-r", "requirements.txt"],
        build_command=["python", "manage.py", "check"],
        test_command=["python", "manage.py", "test"],
        run_command=["python", "manage.py", "runserver"],
    ),
    "flask": ProjectManifest(
        project_type="web_app",
        framework="flask",
        language="python",
        build_tool="",
        package_manager="pip",
        entrypoint="app.py",
        directories=[
            "app",
            "templates",
            "static",
        ],
        files=[
            "app.py",
            "requirements.txt",
        ],
        install_command=["pip", "install", "-r", "requirements.txt"],
        build_command=["python", "-m", "py_compile", "app.py"],
        test_command=["pytest"],
        run_command=["python", "app.py"],
    ),
    "python": ProjectManifest(
        project_type="script",
        framework="python",
        language="python",
        build_tool="",
        package_manager="pip",
        entrypoint="main.py",
        directories=[],
        files=[
            "main.py",
            "requirements.txt",
        ],
        install_command=["pip", "install", "-r", "requirements.txt"],
        build_command=["python", "-m", "py_compile", "main.py"],
        test_command=["pytest"],
        run_command=["python", "main.py"],
    ),
}
