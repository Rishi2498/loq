"""
Phase 3 regression tests: the generation contract for React/Vite.

Contract under test:
    1. A React request classifies as React/Vite.
    2. The React manifest declares the required project files.
    3. The Scaffold agent creates the deterministic required files.
    4. Generation produces package.json, src/main.jsx, src/App.jsx and
       src/index.css (NOT Python files containing JSX).
    5. package.json exposes a valid build script and dependencies.
    6. Every generated path stays inside the assigned workspace.
    7. A missing required React file causes validation FAILURE, never
       a false success.
"""

import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from agents.validator_agent import ValidatorAgent
from models.agent_state import AgentState
from models.project_info import ProjectInfo
from services.framework_classifier import FrameworkClassifier
from services.scaffold_templates import get_scaffolding_files

REQUEST = "Build a professional UI for Jarvis in React."

# Files the deterministic scaffold owns (infrastructure).
STRUCTURAL_SCAFFOLD_FILES = (
    "package.json",
    "vite.config.js",
    "index.html",
    "src/main.jsx",
    "src/index.css",
    "src/App.css",
)

# Files the finished project must contain. `src/App.jsx` is the
# application implementation and is produced by the Coder/LLM, so it is
# required by the manifest but NOT deterministic scaffold output.
REQUIRED_REACT_FILES = STRUCTURAL_SCAFFOLD_FILES + ("src/App.jsx",)

APPLICATION_FILE = "src/App.jsx"

# Stands in for whatever the LLM produces for src/App.jsx.
CODER_APP_JSX = (
    "import React, { useState } from 'react';\n"
    "import './App.css';\n\n"
    "export default function App() {\n"
    "  const [count, setCount] = useState(0);\n"
    "  return <div className=\"shell\">{count}</div>;\n"
    "}\n"
)


# -------------------------------------------------------------------------
# 1. React request is classified as React/Vite
# -------------------------------------------------------------------------

def test_react_request_classifies_as_react():
    manifest = FrameworkClassifier.classify(REQUEST)

    assert manifest.framework in ("react", "vite"), (
        f"expected react/vite, got {manifest.framework}"
    )
    assert manifest.build_tool == "vite"
    assert manifest.package_manager == "npm"


# -------------------------------------------------------------------------
# 2. Manifest contains the required files
# -------------------------------------------------------------------------

def test_react_manifest_declares_required_files():
    manifest = FrameworkClassifier.classify(REQUEST)

    missing = [
        f for f in REQUIRED_REACT_FILES if f not in manifest.files
    ]

    assert not missing, (
        f"manifest is missing required React files: {missing}"
    )

    assert "src" in manifest.directories
    assert manifest.build_command[:3] == ["npm", "run", "build"]


def test_manifest_css_path_matches_scaffold_output():
    """
    The manifest must declare the same CSS path the scaffold writes.

    A manifest asking for `src/styles/index.css` while the scaffold
    writes `src/index.css` produces a manifest/scaffold mismatch.
    """
    manifest = FrameworkClassifier.classify(REQUEST)
    scaffolded = set(get_scaffolding_files(manifest.framework, REQUEST))

    css_declared = {
        f for f in manifest.files if f.endswith(".css")
    }

    assert css_declared, "manifest declares no CSS file"
    assert css_declared <= scaffolded, (
        "manifest CSS files are not produced by the scaffold: "
        f"{sorted(css_declared - scaffolded)}"
    )


# -------------------------------------------------------------------------
# 3. Scaffold creates the deterministic required files
# -------------------------------------------------------------------------

def test_scaffold_templates_provide_required_files():
    files = get_scaffolding_files("react", REQUEST)

    missing = [f for f in STRUCTURAL_SCAFFOLD_FILES if f not in files]

    assert not missing, (
        f"scaffold templates are missing: {missing}"
    )

    # The scaffold must NOT pre-generate the application itself.
    assert APPLICATION_FILE not in files, (
        f"{APPLICATION_FILE} is the Coder's job, not scaffold output"
    )


def test_manifest_requires_application_file_the_scaffold_omits():
    """
    The manifest stays authoritative even though the scaffold no longer
    writes the application file: validation must still require it.
    """
    manifest = FrameworkClassifier.classify(REQUEST)
    scaffolded = set(get_scaffolding_files(manifest.framework, REQUEST))

    assert APPLICATION_FILE in manifest.files
    assert APPLICATION_FILE not in scaffolded


def test_scaffold_agent_writes_files_inside_workspace(tmp_path):
    from agents.scaffold_agent import ScaffoldAgent

    workspace = tmp_path / "jarvis"

    services = MagicMock()
    services.llm = MagicMock()
    services.scaffold = MagicMock()
    services.scaffold.create_project.return_value.success = True
    services.scaffold.create_project.return_value.created_files = []
    services.scaffold.create_project.return_value.errors = []

    agent = ScaffoldAgent(services)

    state = AgentState(user_request=REQUEST)
    state.project_info = ProjectInfo(framework="react", root=str(workspace))
    state.metadata = {"workspace": str(workspace)}
    state.project_manifest = FrameworkClassifier.classify(REQUEST)

    result = agent.execute(state)

    base = workspace.resolve()

    for rel in STRUCTURAL_SCAFFOLD_FILES:
        path = (base / rel)
        assert path.exists(), f"{rel} was not created by the scaffold"
        assert path.read_text(encoding="utf-8").strip(), (
            f"{rel} was created empty"
        )
        assert path.resolve().is_relative_to(base), (
            f"{rel} escaped the workspace"
        )

    assert not (base / APPLICATION_FILE).exists(), (
        "the scaffold must not pre-generate the application file"
    )

    assert result.status == "scaffold_completed"


# -------------------------------------------------------------------------
# 4/5/6. Generated project contents
# -------------------------------------------------------------------------

def _generated_project(tmp_path) -> Path:
    """
    Build a finished project: deterministic infrastructure plus the
    application file the Coder would have generated.
    """
    workspace = tmp_path / "proj"
    files = get_scaffolding_files("react", REQUEST)
    files[APPLICATION_FILE] = CODER_APP_JSX

    for rel, content in files.items():
        path = workspace / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    return workspace


def test_generated_project_contains_required_files(tmp_path):
    workspace = _generated_project(tmp_path)

    assert (workspace / "package.json").is_file()
    assert (workspace / "src" / "main.jsx").is_file()
    assert (workspace / "src" / "App.jsx").is_file()
    assert (workspace / "src" / "index.css").is_file()


def test_generated_project_has_no_python_files(tmp_path):
    """JSX must not be written into .py files."""
    workspace = _generated_project(tmp_path)

    python_files = list(workspace.rglob("*.py"))

    assert not python_files, (
        f"React project contains Python files: {python_files}"
    )

    app = (workspace / "src" / "App.jsx").read_text(encoding="utf-8")
    assert "export default" in app


def test_generated_package_json_is_valid(tmp_path):
    workspace = _generated_project(tmp_path)

    raw = (workspace / "package.json").read_text(encoding="utf-8")
    data = json.loads(raw)

    scripts = data.get("scripts") or {}
    assert scripts.get("build"), "package.json has no build script"
    assert "vite" in scripts["build"]

    deps = data.get("dependencies") or {}
    assert "react" in deps
    assert "react-dom" in deps

    dev = data.get("devDependencies") or {}
    assert "vite" in dev
    assert "@vitejs/plugin-react" in dev


def test_generated_vite_config_is_valid(tmp_path):
    workspace = _generated_project(tmp_path)

    config = (
        workspace / "vite.config.js"
    ).read_text(encoding="utf-8")

    assert "defineConfig" in config
    assert "plugin-react" in config
    assert "export default" in config


def test_generated_main_jsx_mounts_app(tmp_path):
    workspace = _generated_project(tmp_path)

    main = (
        workspace / "src" / "main.jsx"
    ).read_text(encoding="utf-8")

    assert 'import App from "./App"' in main
    assert "createRoot" in main


def test_index_html_references_entrypoint(tmp_path):
    workspace = _generated_project(tmp_path)

    html = (
        workspace / "index.html"
    ).read_text(encoding="utf-8")

    assert 'id="root"' in html
    assert "/src/main.jsx" in html


# -------------------------------------------------------------------------
# 9. paths stay inside the assigned workspace
# -------------------------------------------------------------------------

def test_generated_paths_stay_inside_workspace(tmp_path):
    workspace = _generated_project(tmp_path).resolve()

    for path in workspace.rglob("*"):
        if path.is_file():
            assert path.resolve().is_relative_to(workspace), (
                f"{path} escaped the workspace"
            )


def test_file_writer_rejects_path_escape(tmp_path):
    from services.file_writer import FileWriter

    base = tmp_path / "proj"
    writer = FileWriter(str(base))

    with pytest.raises(ValueError):
        writer.write("../escaped.jsx", "nope")

    assert not (tmp_path / "escaped.jsx").exists()


# -------------------------------------------------------------------------
# 10. missing required file => validation failure, not false success
# -------------------------------------------------------------------------

def test_validator_fails_when_required_react_file_missing(tmp_path):
    workspace = tmp_path / "proj"
    files = get_scaffolding_files("react", REQUEST)

    for rel, content in files.items():
        if rel == "src/index.css":
            continue
        path = workspace / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    state = AgentState(user_request=REQUEST)
    state.generated_files = list(files)
    state.project_manifest = FrameworkClassifier.classify(REQUEST)
    state.metadata = {"workspace": str(workspace)}

    services = MagicMock()
    services.llm = MagicMock()
    services.vector_memory = MagicMock()

    result = ValidatorAgent(services).execute(state)

    assert result.validation_report["passed"] is False, (
        "validation passed despite a missing required React file"
    )
    assert result.validation_report["missing_files"], (
        "validation did not report the missing required file"
    )


def test_validator_passes_for_complete_react_project(tmp_path):
    workspace = _generated_project(tmp_path)
    files = get_scaffolding_files("react", REQUEST)
    files[APPLICATION_FILE] = CODER_APP_JSX

    state = AgentState(user_request=REQUEST)
    state.generated_files = list(files)
    state.project_manifest = FrameworkClassifier.classify(REQUEST)
    state.metadata = {"workspace": str(workspace)}

    services = MagicMock()
    services.llm = MagicMock()
    services.vector_memory = MagicMock()

    result = ValidatorAgent(services).execute(state)

    assert result.validation_report["passed"] is True, (
        f"validation failed for a complete project: "
        f"{result.validation_report}"
    )
    assert not result.validation_report["missing_files"]
