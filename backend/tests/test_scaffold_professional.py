from services.scaffold_templates import (
    _project_title,
    get_scaffolding_files,
)


def test_react_scaffold_has_professional_ui_title():
    """
    The deterministic scaffold carries the project title in index.html.

    `src/App.jsx` is no longer scaffolded: it is the application
    implementation and is produced by the Coder/LLM.
    """
    files = get_scaffolding_files(
        "react",
        "Build a professional UI for Jarvis in React.",
    )
    assert "Jarvis" in files["index.html"]
    assert "src/App.jsx" not in files
    assert "React App" not in files["index.html"]


def test_react_scaffold_provides_structure_only():
    """The scaffold owns infrastructure, not the application."""
    files = get_scaffolding_files("react", "Analytics Dashboard")

    for structural in (
        "package.json",
        "index.html",
        "vite.config.js",
        "src/main.jsx",
        "src/App.css",
        "src/index.css",
    ):
        assert structural in files, structural

    assert "src/App.jsx" not in files


def test_react_scaffold_is_valid_project_infrastructure():
    files = get_scaffolding_files("react", "Analytics Dashboard")

    assert "<title>Analytics Dashboard</title>" in files["index.html"]
    assert "defineConfig" in files["vite.config.js"]
    assert ".shell" in files["src/App.css"]
    assert "createRoot" in files["src/main.jsx"]


def test_project_title_strips_request_wrappers():
    assert _project_title("Build a professional UI for Jarvis in React.") == "UI for Jarvis"
    assert _project_title("create a modern analytics dashboard in react") == "Analytics Dashboard"
    assert _project_title("   ") == "ProfAI Studio"
    assert _project_title("") == "ProfAI Studio"
