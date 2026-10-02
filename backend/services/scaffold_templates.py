"""Static scaffolding templates for common frameworks.

No LLM needed -- deterministic file content.
"""

from __future__ import annotations

import json


def get_scaffolding_files(
    framework: str,
    user_request: str = "",
) -> dict[str, str]:
    """Return static scaffolding files for the given framework."""
    scaffolding: dict[str, str] = {}

    if framework in ("react", "vite"):
        project_title = _project_title(user_request)
        scaffolding["package.json"] = react_package_json()
        scaffolding["index.html"] = react_index_html(project_title)
        scaffolding["vite.config.js"] = react_vite_config()
        scaffolding["src/main.jsx"] = react_main_jsx()
        scaffolding["src/App.css"] = react_app_css()
        scaffolding["src/index.css"] = react_index_css()
        scaffolding["public/.gitkeep"] = ""
        # NOTE: `src/App.jsx` is intentionally NOT scaffolded here.
        # It is the application implementation and must be produced by
        # the Coder/LLM from the user's request. Emitting a generic
        # placeholder made every generated project identical.

    elif framework == "fastapi":
        scaffolding["requirements.txt"] = (
            "fastapi\nuvicorn[standard]\npydantic\n"
        )

    elif framework == "django":
        scaffolding["requirements.txt"] = "django\n"

    elif framework == "flask":
        scaffolding["requirements.txt"] = "flask\n"

    return scaffolding


def react_package_json() -> str:
    return json.dumps(
        {
            "name": "loqai-react-app",
            "private": True,
            "version": "0.0.0",
            "type": "module",
            "scripts": {
                "dev": "vite",
                "build": "vite build",
                "preview": "vite preview",
            },
            "dependencies": {
                "react": "^18.2.0",
                "react-dom": "^18.2.0",
            },
            "devDependencies": {
                "@vitejs/plugin-react": "^4.2.1",
                "vite": "^5.0.0",
            },
        },
        indent=2,
    ) + "\n"


def _project_title(user_request: str = "") -> str:
    """Derive a clean, displayable project/app name from the user request."""
    text = (user_request or "").strip()
    if not text:
        return "ProfAI Studio"

    lowered = text.lower()
    prefixes = (
        "build a professional ",
        "build a modern ",
        "build a nice ",
        "build an awesome ",
        "build an intelligent ",
        "build a ",
        "build ",
        "create a professional ",
        "create a modern ",
        "create an ",
        "create a ",
        "create ",
        "make a professional ",
        "make a modern ",
        "make a ",
        "make ",
        "professional ui for ",
        "professional ui in ",
        "professional ",
        "ui for ",
        "a professional ",
        "an awesome ",
        "an ",
        "a ",
    )
    cleaned = text
    for prefix in prefixes:
        if lowered.startswith(prefix):
            cleaned = text[len(prefix):].strip()
            break

    if not cleaned:
        return "ProfAI Studio"

    for marker in (
        " in react",
        " using react",
        " with react",
        " in react.",
        " react app",
        " react.",
    ):
        idx = cleaned.lower().find(marker)
        if idx > 0:
            cleaned = cleaned[:idx].strip()
            break

    words = [word for word in " ".join(cleaned.split()).split() if word]
    if not words:
        return "ProfAI Studio"

    stopwords = {
        "a", "an", "the", "of", "for", "and", "in",
        "on", "with", "to", "by", "at",
    }
    title = " ".join(
        word if word.lower() in stopwords else word[:1].upper() + word[1:]
        for word in words
    )
    if len(title) > 48:
        title = title[:48].rstrip() + "..."
    return title


def react_index_html(project_title: str = "ProfAI Studio") -> str:
    return (
        "<!DOCTYPE html>\n"
        '<html lang="en">\n'
        "  <head>\n"
        '    <meta charset="UTF-8" />\n'
        '    <meta name="viewport" content="width=device-width, initial-scale=1.0" />\n'
        f"    <title>{project_title}</title>\n"
        "  </head>\n"
        "  <body>\n"
        '    <div id="root"></div>\n'
        '    <script type="module" src="/src/main.jsx"></script>\n'
        "  </body>\n"
        "</html>\n"
    )


def react_vite_config() -> str:
    return (
        'import { defineConfig } from "vite";\n'
        'import react from "@vitejs/plugin-react";\n'
        "\n"
        "export default defineConfig({\n"
        "  plugins: [react()],\n"
        "});\n"
    )


def react_main_jsx() -> str:
    return (
        'import React from "react";\n'
        'import ReactDOM from "react-dom/client";\n'
        'import App from "./App";\n'
        'import "./index.css";\n'
        "\n"
        'ReactDOM.createRoot(document.getElementById("root")).render(\n'
        "  <React.StrictMode>\n"
        "    <App />\n"
        "  </React.StrictMode>\n"
        ");\n"
    )


def react_app_jsx_placeholder(project_title: str = "ProfAI Studio") -> str:
    template = '''import React from "react";
import "./App.css";

const brand = "%s";
const features = [
  { icon: "⚡", title: "Fast by default", text: "Optimized for instant load and smooth interactions on any screen." },
  { icon: "🎨", title: "Clean design", text: "A modern, accessible interface with a professional finish." },
  { icon: "🔒", title: "Ready to extend", text: "Modular components and a clear structure make it yours to build on." },
];

export default function App() {
  return (
    <div className="shell">
      <header className="topbar">
        <nav className="nav">
          <span className="logo">{brand.slice(0, 1)}</span>
          <span className="wordmark">{brand}</span>
          <span className="spacer" />
          <span className="pill"><i className="dot" />Operational</span>
        </nav>
      </header>

      <main className="main">
        <section className="hero">
          <span className="chip">Professionally scaffolded by LoqAI</span>
          <h1 className="hero-title">{brand}</h1>
          <p className="hero-sub">
            An intelligent, production-ready React application ready for your
            next feature.
          </p>
          <div className="actions">
            <button className="cta" type="button">Get started</button>
            <button className="ghost" type="button">View source</button>
          </div>
        </section>

        <section className="grid">
          {features.map((feature) => (
            <article className="card" key={feature.title}>
              <span className="icon">{feature.icon}</span>
              <h2>{feature.title}</h2>
              <p>{feature.text}</p>
            </article>
          ))}
        </section>
      </main>

      <footer className="footer">
        <span>Built with React + Vite · LoqAI</span>
      </footer>
    </div>
  );
}
'''
    return template.replace("%s", str(project_title))


def react_app_css() -> str:
    return (
        ":root {\n"
        "  --bg: #070810;\n"
        "  --panel: #0d1020;\n"
        "  --border: #1c2033;\n"
        "  --text: #eef1ff;\n"
        "  --muted: #98a0c2;\n"
        "  --accent: #7c5cff;\n"
        "}\n"
        "\n"
        ".shell {\n"
        "  min-height: 100vh;\n"
        "  display: flex;\n"
        "  flex-direction: column;\n"
        "  max-width: 1080px;\n"
        "  margin: 0 auto;\n"
        "  width: 100%;\n"
        "  padding: 0 24px;\n"
        "}\n"
        "\n"
        ".topbar {\n"
        "  position: sticky;\n"
        "  top: 0;\n"
        "  padding: 18px 0;\n"
        "  background: rgba(7, 8, 16, 0.75);\n"
        "  backdrop-filter: blur(8px);\n"
        "}\n"
        "\n"
        ".nav {\n"
        "  display: flex;\n"
        "  align-items: center;\n"
        "  gap: 12px;\n"
        "}\n"
        "\n"
        ".logo {\n"
        "  width: 34px;\n"
        "  height: 34px;\n"
        "  border-radius: 9px;\n"
        "  display: grid;\n"
        "  place-items: center;\n"
        "  font-weight: 800;\n"
        "  color: #fff;\n"
        "  background: linear-gradient(135deg, var(--accent), #3d8bff);\n"
        "}\n"
        "\n"
        ".wordmark {\n"
        "  font-weight: 700;\n"
        "  letter-spacing: 0.3px;\n"
        "}\n"
        "\n"
        ".spacer {\n"
        "  flex: 1;\n"
        "}\n"
        "\n"
        ".pill {\n"
        "  display: inline-flex;\n"
        "  align-items: center;\n"
        "  gap: 8px;\n"
        "  border: 1px solid var(--border);\n"
        "  border-radius: 999px;\n"
        "  padding: 6px 14px;\n"
        "  font-size: 13px;\n"
        "  color: var(--muted);\n"
        "}\n"
        "\n"
        ".dot {\n"
        "  width: 8px;\n"
        "  height: 8px;\n"
        "  border-radius: 50%;\n"
        "  background: #34d399;\n"
        "  box-shadow: 0 0 10px #34d399;\n"
        "}\n"
        "\n"
        ".main {\n"
        "  flex: 1;\n"
        "  padding: 48px 0 24px;\n"
        "}\n"
        "\n"
        ".hero {\n"
        "  text-align: center;\n"
        "  padding: 36px 0 56px;\n"
        "}\n"
        "\n"
        ".chip {\n"
        "  display: inline-block;\n"
        "  border: 1px solid var(--border);\n"
        "  border-radius: 999px;\n"
        "  padding: 6px 14px;\n"
        "  font-size: 13px;\n"
        "  color: var(--muted);\n"
        "  margin-bottom: 20px;\n"
        "}\n"
        "\n"
        ".hero-title {\n"
        "  font-size: clamp(40px, 8vw, 72px);\n"
        "  line-height: 1.05;\n"
        "  margin: 0 0 16px;\n"
        "  background: linear-gradient(120deg, #fff, #a8b3ff 45%, var(--accent));\n"
        "  -webkit-background-clip: text;\n"
        "  background-clip: text;\n"
        "  color: transparent;\n"
        "}\n"
        "\n"
        ".hero-sub {\n"
        "  font-size: clamp(16px, 2vw, 20px);\n"
        "  color: var(--muted);\n"
        "  max-width: 560px;\n"
        "  margin: 0 auto 28px;\n"
        "}\n"
        "\n"
        ".actions {\n"
        "  display: flex;\n"
        "  gap: 12px;\n"
        "  justify-content: center;\n"
        "}\n"
        "\n"
        ".cta,\n"
        ".ghost {\n"
        "  border: 0;\n"
        "  border-radius: 10px;\n"
        "  padding: 12px 22px;\n"
        "  font-size: 15px;\n"
        "  cursor: pointer;\n"
        "}\n"
        "\n"
        ".cta {\n"
        "  background: linear-gradient(135deg, var(--accent), #3d8bff);\n"
        "  color: #fff;\n"
        "  font-weight: 600;\n"
        "}\n"
        "\n"
        ".ghost {\n"
        "  background: var(--panel);\n"
        "  color: var(--text);\n"
        "  border: 1px solid var(--border);\n"
        "}\n"
        "\n"
        ".grid {\n"
        "  display: grid;\n"
        "  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));\n"
        "  gap: 18px;\n"
        "}\n"
        "\n"
        ".card {\n"
        "  border: 1px solid var(--border);\n"
        "  border-radius: 16px;\n"
        "  padding: 22px;\n"
        "  background: var(--panel);\n"
        "}\n"
        "\n"
        ".card .icon {\n"
        "  font-size: 26px;\n"
        "}\n"
        "\n"
        ".card h2 {\n"
        "  font-size: 18px;\n"
        "  margin: 12px 0 6px;\n"
        "}\n"
        "\n"
        ".card p {\n"
        "  color: var(--muted);\n"
        "  font-size: 14px;\n"
        "  line-height: 1.55;\n"
        "}\n"
        "\n"
        ".footer {\n"
        "  text-align: center;\n"
        "  color: var(--muted);\n"
        "  font-size: 13px;\n"
        "  padding: 24px 0;\n"
        "}\n"
    )


def react_index_css() -> str:
    return (
        "* {\n"
        "  margin: 0;\n"
        "  padding: 0;\n"
        "  box-sizing: border-box;\n"
        "}\n"
        "\n"
        "body {\n"
        "  font-family: system-ui, sans-serif;\n"
        "  background: #0a0a0a;\n"
        "  color: #e0e0e0;\n"
        "}\n"
    )
