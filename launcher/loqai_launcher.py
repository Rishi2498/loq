"""LoqAI one-click launcher (local services only).

Starts, in order: Ollama (if needed) -> XTTS voice service (if
needed) -> FastAPI backend -> Vite frontend -> default browser.
No AI-agent logic lives here; this module only orchestrates local
processes using the standard library.

Usage:
    start_loqai.bat            (double-click on Windows)
    python launcher/loqai_launcher.py [--no-browser]

Exit codes:
    0  everything is online (or was already online)
    1  a service failed to start / readiness timed out
    2  configuration or prerequisite problem (venvs, npm, models)
"""
from __future__ import annotations

import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from pathlib import Path


# ------------------------------------------------------------------
# Paths / configuration (derived from this file's location so the
# LoqAI folder can be moved without editing anything).
# ------------------------------------------------------------------

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = PROJECT_ROOT / "backend"
FRONTEND_DIR = PROJECT_ROOT / "frontend"
VOICE_DIR = PROJECT_ROOT / "voice_service"
DOTENV_PATH = BACKEND_DIR / ".env"

# XTTS voice service port. Pinned: the backend proxies TTS to
# http://127.0.0.1:8001/tts (see backend/api/voice.py VOICE_SERVICE).
XTTS_PORT = 8001


def xtts_python():
    """Absolute XTTS venv interpreter; never requires manual activation."""
    if os.name == "nt":
        candidate = VOICE_DIR / "vvenv" / "Scripts" / "python.exe"
    else:
        candidate = VOICE_DIR / "vvenv" / "bin" / "python"
    return candidate


def load_dotenv(path=DOTENV_PATH):
    """Parse a simple KEY=VALUE file (no shell expansion)."""
    values = {}
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return values
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        values[key.strip()] = value.strip().strip("\"'")
    return values


def venv_python(root=PROJECT_ROOT):
    """Absolute venv interpreter; never requires manual activation."""
    if os.name == "nt":
        candidate = root / "backend" / "venv" / "Scripts" / "python.exe"
    else:
        candidate = root / "backend" / "venv" / "bin" / "python"
    return candidate


def required_models(env):
    """Model names LoqAI needs, read from its own configuration."""
    names = []
    for key, value in env.items():
        if key.endswith("_MODEL") and value:
            name = value.split()[0]
            if name not in names:
                names.append(name)
    return names


def setting(env, key, default):
    """Project .env value, overridable via LOQAI_<KEY> environment."""
    override = os.environ.get(f"LOQAI_{key}")
    if override:
        return override
    return env.get(key, default)


# ------------------------------------------------------------------
# Logging
# ------------------------------------------------------------------

def log(message, level="INFO"):
    prefix = {"INFO": "[..]", "OK": "[OK]", "WAIT": "[WAIT]",
              "ERROR": "[ERROR]"}.get(level, "[..]")
    print(f"{prefix} {message}", flush=True)


# ------------------------------------------------------------------
# HTTP helpers (stdlib only)
# ------------------------------------------------------------------

def http_get_json(url, timeout=5):
    """GET JSON or raise. Never returns silently on failure."""
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def wait_for_http(name, url, timeout=120, predicate=None):
    """Poll until predicate(body) is truthy. Returns (ok, body_or_error)."""
    deadline = time.time() + timeout
    last_error = "not attempted"
    while time.time() < deadline:
        try:
            body = http_get_json(url, timeout=5)
        except Exception as exc:  # not ready yet
            last_error = str(exc) or type(exc).__name__
            time.sleep(2)
            continue
        try:
            if predicate is None or predicate(body):
                return True, body
            last_error = f"unexpected response: {body!r}"
        except Exception as exc:
            last_error = str(exc) or type(exc).__name__
        time.sleep(2)
    return False, last_error


def wait_for_http_ok(name, url, timeout=180):
    """Poll a plain HTTP endpoint until it returns 200 (any content)."""
    deadline = time.time() + timeout
    last_error = "not attempted"
    while time.time() < deadline:
        try:
            request = urllib.request.Request(url)
            with urllib.request.urlopen(request, timeout=5) as response:
                if response.status == 200:
                    return True, ""
                last_error = f"HTTP {response.status}"
        except Exception as exc:  # not ready yet
            last_error = str(exc) or type(exc).__name__
        time.sleep(2)
    return False, last_error


def tcp_reachable(host, port, timeout=2.0):
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def describe_port_owner(port):
    """Best-effort occupant report for a TCP port.

    Returns a dict with keys: reachable (bool), pid (str|None),
    process (str|None). Never raises; unknown fields stay None so
    callers always get an answer.
    """
    info = {"reachable": False, "pid": None, "process": None}
    try:
        info["reachable"] = tcp_reachable("127.0.0.1", port)
    except Exception:
        return info
    if not info["reachable"] or os.name != "nt":
        return info
    try:
        netstat = subprocess.run(
            ["netstat", "-ano"], capture_output=True, text=True,
            timeout=10,
        )
    except Exception:
        return info
    pid = None
    for line in (netstat.stdout or "").splitlines():
        if "LISTENING" not in line:
            continue
        parts = line.split()
        if len(parts) < 5:
            continue
        local = parts[1]
        if local.endswith(f":{port}"):
            pid = parts[-1]
            break
    if not pid or not pid.isdigit():
        return info
    info["pid"] = pid
    try:
        tasklist = subprocess.run(
            ["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV"],
            capture_output=True, text=True, timeout=10,
        )
        for row in (tasklist.stdout or "").splitlines()[1:]:
            cells = [c.strip().strip('"') for c in row.split('","')]
            if cells and cells[0]:
                info["process"] = cells[0]
                break
    except Exception:
        pass
    return info


# ------------------------------------------------------------------
# Process tracking (only processes WE started are ever stopped)
# ------------------------------------------------------------------

class ProcessTracker:
    def __init__(self):
        self._entries = []  # (name, Popen, owned: bool)
        self._lock = threading.Lock()

    def add(self, name, process, owned=True):
        with self._lock:
            self._entries.append((name, process, owned))

    def cleanup(self):
        with self._lock:
            entries = list(reversed(self._entries))
            self._entries.clear()
        for name, process, owned in entries:
            if not owned or process is None:
                continue
            if process.poll() is not None:
                continue
            log(f"Stopping {name} (PID {process.pid})...")
            try:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=10)
                log(f"{name} stopped.", "OK")
            except Exception as exc:
                log(f"Could not stop {name}: {exc}", "ERROR")


# ------------------------------------------------------------------
# Ollama
# ------------------------------------------------------------------

def ollama_api_tags(host):
    return http_get_json(host.rstrip("/") + "/api/tags", timeout=5)


def ollama_running(host):
    try:
        ollama_api_tags(host)
        return True
    except Exception:
        return False


def start_ollama_process(log_path):
    """Start `ollama serve`, reusing an existing server if present."""
    binary = shutil.which("ollama")
    if not binary:
        raise FileNotFoundError(
            "The 'ollama' command was not found on PATH. "
            "Install Ollama from https://ollama.com and retry."
        )
    log_file = open(log_path, "a", encoding="utf-8")
    try:
        return subprocess.Popen(
            [binary, "serve"],
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
    except Exception:
        log_file.close()
        raise


def installed_model_names(host):
    data = ollama_api_tags(host)
    names = []
    for model in data.get("models", []) or []:
        name = str(model.get("name", ""))
        names.append(name)
        if ":" in name:
            names.append(name.split(":")[0])
    return names


def ensure_ollama(env, tracker, logs_dir):
    host = env.get("OLLAMA_HOST", "http://localhost:11434")
    if ollama_running(host):
        log("Ollama is already running; reusing it.", "OK")
        return host
    log("Ollama is not running; starting it...", "WAIT")
    try:
        process = start_ollama_process(str(logs_dir / "ollama.log"))
    except FileNotFoundError as exc:
        log(str(exc), "ERROR")
        raise SystemExit(2)
    tracker.add("ollama", process, owned=True)
    ok, _ = wait_for_http("Ollama", host.rstrip("/") + "/api/tags",
                          timeout=90)
    if not ok:
        log("Ollama did not become responsive.", "ERROR")
        raise SystemExit(1)
    log("Ollama is running.", "OK")
    return host


def ensure_models(host, env):
    required = required_models(env)
    if not required:
        log("No models configured; skipping model check.", "OK")
        return
    try:
        installed = installed_model_names(host)
    except Exception as exc:
        log(f"Could not list Ollama models: {exc}", "ERROR")
        raise SystemExit(1)
    missing = [m for m in required if m not in installed]
    for model in required:
        if model not in missing:
            log(model, "OK")
    if missing:
        for model in missing:
            log(f"Missing required model: {model}. "
                f"Install it with: ollama pull {model}", "ERROR")
        raise SystemExit(2)


# ------------------------------------------------------------------
# XTTS voice service (managed exactly like backend/frontend)
# ------------------------------------------------------------------

def xtts_docs_url():
    return f"http://127.0.0.1:{XTTS_PORT}/docs"


def xtts_ready_url():
    return f"http://127.0.0.1:{XTTS_PORT}/readyz"


def xtts_healthy():
    # Model readiness, not just process liveness: /docs answers while
    # weights are still loading, which caused first-request 502s.
    try:
        body = http_get_json(xtts_ready_url(), timeout=5)
    except Exception:
        return False
    return body.get("status") == "ready" and body.get(
        "model_loaded") is True


def start_xtts_process(logs_dir):
    python_exe = xtts_python()
    if not python_exe.is_file():
        raise FileNotFoundError(
            f"XTTS venv Python not found at {python_exe}. "
            "Cannot start the voice service without it."
        )
    if not (VOICE_DIR / "app.py").is_file():
        raise FileNotFoundError(
            f"XTTS application not found at {VOICE_DIR / 'app.py'}."
        )
    cmd = [
        str(python_exe),
        "-m", "uvicorn",
        "app:app",
        "--host", "127.0.0.1",
        "--port", str(XTTS_PORT),
    ]
    log_file = open(logs_dir / "xtts.log", "a", encoding="utf-8")
    # PYTHONUTF8: coqui TTS print()s the sentence being synthesized.
    # On Windows consoles (cp1252) any emoji in the text (e.g. from a
    # chat reply) crashed synthesis with UnicodeEncodeError, surfacing
    # as XTTS 500 -> backend 502. UTF-8 stdio removes the crash class.
    child_env = {
        **os.environ,
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
    }
    try:
        return subprocess.Popen(
            cmd,
            cwd=str(VOICE_DIR),
            stdout=log_file,
            stderr=subprocess.STDOUT,
            env=child_env,
        )
    except Exception:
        log_file.close()
        raise


def ensure_xtts(env, tracker, logs_dir):
    _ = env
    if xtts_healthy():
        log(f"XTTS already serving on port {XTTS_PORT}; reusing it.",
            "OK")
        return XTTS_PORT
    owner = describe_port_owner(XTTS_PORT)
    if owner["reachable"]:
        # Something answers here but it is not a healthy XTTS
        # service. Never kill processes we did not start; fail fast
        # with an actionable message instead.
        pid = owner["pid"] or "unknown"
        proc = owner["process"] or "could not be resolved"
        log(f"Port {XTTS_PORT} is already in use (PID {pid}, process "
            f"'{proc}'). Healthy XTTS service: no.", "ERROR")
        log("Recovery: inspect it with "
            f"`netstat -ano | findstr :{XTTS_PORT}` and "
            f"`taskkill /PID {pid} /F` (only if it is safe to stop), "
            "then retry.", "ERROR")
        raise SystemExit(1)
    log("Starting XTTS voice service (project venv, no activation "
        "needed)...", "WAIT")
    try:
        process = start_xtts_process(logs_dir)
    except FileNotFoundError as exc:
        log(str(exc), "ERROR")
        raise SystemExit(2)
    except Exception as exc:
        log(f"Could not start XTTS: {exc}", "ERROR")
        raise SystemExit(1)
    tracker.add("xtts", process, owned=True)
    # /docs only proves the HTTP server is up. Gate on /readyz so the
    # model itself is loaded before anything downstream starts.
    ok, last = wait_for_http(
        "xtts", xtts_ready_url(), timeout=300,
        predicate=lambda body: body.get("status") == "ready"
        and body.get("model_loaded") is True,
    )
    if not ok:
        log(f"XTTS did not become ready: {last}", "ERROR")
        log("Check the XTTS command/process information in "
            f"{logs_dir / 'xtts.log'}.", "ERROR")
        raise SystemExit(1)
    log(f"XTTS ready: http://127.0.0.1:{XTTS_PORT}", "OK")
    return XTTS_PORT

def backend_health_url(port):
    return f"http://127.0.0.1:{port}/health"


def backend_healthy(port):
    try:
        body = http_get_json(backend_health_url(port), timeout=5)
    except Exception:
        return False
    return body.get("status") in ("running", "healthy")


def start_backend_process(python_exe, port, logs_dir):
    cmd = [
        str(python_exe),
        "-m", "uvicorn",
        "api.server:app",
        "--host", "127.0.0.1",
        "--port", str(port),
    ]
    log_file = open(logs_dir / "backend.log", "a", encoding="utf-8")
    try:
        return subprocess.Popen(
            cmd,
            cwd=str(BACKEND_DIR),
            stdout=log_file,
            stderr=subprocess.STDOUT,
        )
    except Exception:
        log_file.close()
        raise


def ensure_backend(env, tracker, logs_dir):
    port = int(setting(env, "FASTAPI_PORT", "8000"))
    python_exe = venv_python()
    if not python_exe.is_file():
        log(f"Backend venv Python not found at {python_exe}. "
            "Cannot start the backend without it.", "ERROR")
        raise SystemExit(2)
    if backend_healthy(port):
        log(f"Backend already healthy on port {port}; reusing it.", "OK")
        return port
    owner = describe_port_owner(port)
    if owner["reachable"]:
        # Something answers here but it is not a healthy LoqAI
        # backend. Spawning ours would crash on bind (and we never
        # kill processes we did not start), so fail fast with an
        # actionable message instead.
        pid = owner["pid"] or "unknown"
        proc = owner["process"] or "could not be resolved"
        healthy = "yes" if backend_healthy(port) else "no"
        log(f"Port {port} is already in use (PID {pid}, process "
            f"'{proc}'). Healthy LoqAI backend: {healthy}.", "ERROR")
        log("Recovery: inspect it with "
            f"`netstat -ano | findstr :{port}` and "
            f"`taskkill /PID {pid} /F` (only if it is safe to stop), "
            "or set LOQAI_FASTAPI_PORT to a free port, then retry.",
            "ERROR")
        raise SystemExit(1)
    log("Starting LoqAI backend (project venv, no activation needed)...",
        "WAIT")
    try:
        process = start_backend_process(python_exe, port, logs_dir)
    except Exception as exc:
        log(f"Could not start backend: {exc}", "ERROR")
        raise SystemExit(1)
    tracker.add("backend", process, owned=True)
    ok, last = wait_for_http(
        "backend", backend_health_url(port), timeout=120,
        predicate=lambda body: body.get("status") in ("running", "healthy"),
    )
    if not ok:
        log(f"Backend did not become healthy: {last}", "ERROR")
        raise SystemExit(1)
    log(f"Backend ready: http://127.0.0.1:{port}", "OK")
    return port


# ------------------------------------------------------------------
# Frontend
# ------------------------------------------------------------------

def frontend_url(port):
    return f"http://localhost:{port}"


def frontend_healthy(port):
    try:
        request = urllib.request.Request(frontend_url(port) + "/")
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status == 200
    except Exception:
        return False


def start_frontend_process(port, logs_dir, backend_port=None):
    npm = shutil.which("npm")
    if not npm:
        raise FileNotFoundError(
            "npm was not found on PATH. Install Node.js and retry."
        )
    package_json = FRONTEND_DIR / "package.json"
    if not package_json.is_file():
        raise FileNotFoundError(
            f"Frontend not found at {FRONTEND_DIR}."
        )
    log_file = open(logs_dir / "frontend.log", "a", encoding="utf-8")
    # The Vite dev server reads VITE_* variables from its environment,
    # so the UI talks to this launcher's backend port even when it is
    # overridden via LOQAI_FASTAPI_PORT. No file is modified.
    if backend_port is None:
        # Fall back to the configured *backend* port. Defaulting to
        # `port` (the frontend port) made the UI talk to
        # 127.0.0.1:<frontend port> whenever no backend port was given.
        backend_port = int(
            setting(load_dotenv(), "FASTAPI_PORT", "8000")
        )
    child_env = {
        **os.environ,
        "VITE_BACKEND_URL": f"http://127.0.0.1:{backend_port}",
    }
    try:
        return subprocess.Popen(
            [npm, "run", "dev", "--",
             "--port", str(port), "--strictPort"],
            cwd=str(FRONTEND_DIR),
            stdout=log_file,
            stderr=subprocess.STDOUT,
            shell=(os.name == "nt"),
            env=child_env,
        )
    except Exception:
        log_file.close()
        raise


def ensure_frontend(env, tracker, logs_dir, backend_port=None):
    port = int(setting(env, "FRONTEND_PORT", "5173"))
    if frontend_healthy(port):
        log(f"Frontend already reachable on port {port}; reusing it.", "OK")
        return port
    log("Starting Jarvis frontend...", "WAIT")
    try:
        process = start_frontend_process(port, logs_dir, backend_port)
    except FileNotFoundError as exc:
        log(str(exc), "ERROR")
        raise SystemExit(2)
    except Exception as exc:
        log(f"Could not start frontend: {exc}", "ERROR")
        raise SystemExit(1)
    tracker.add("frontend", process, owned=True)
    ok, last = wait_for_http_ok(
        "frontend", frontend_url(port) + "/", timeout=180,
    )
    if not ok:
        log(f"Frontend did not become reachable: {last}", "ERROR")
        raise SystemExit(1)
    log(f"Frontend ready: {frontend_url(port)}", "OK")
    return port


# ------------------------------------------------------------------
# Browser
# ------------------------------------------------------------------

def open_browser(url, enabled=True):
    if not enabled:
        log("Browser launch skipped (--no-browser).")
        return
    log(f"Opening Jarvis: {url}")
    try:
        opened = webbrowser.open(url)
    except Exception as exc:
        log(f"Could not open the browser automatically: {exc}", "ERROR")
        log(f"Open this URL manually: {url}")
        return
    if not opened:
        log(f"Open this URL manually: {url}")


# ------------------------------------------------------------------
# Main
# ------------------------------------------------------------------

BANNER = """================================================
              LOQAI JARVIS
================================================"""


def main(argv=None):
    args = list(argv) if argv is not None else sys.argv[1:]
    open_browser_enabled = "--no-browser" not in args

    print(BANNER, flush=True)

    env = load_dotenv()
    logs_dir = PROJECT_ROOT / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)

    tracker = ProcessTracker()
    stop_event = threading.Event()

    def handle_signal(signum, frame):
        stop_event.set()

    previous_sigint = None
    try:
        previous_sigint = signal.signal(signal.SIGINT, handle_signal)
    except (ValueError, OSError):
        pass

    exit_code = 0
    try:
        print("\n[1/6] Checking Ollama...")
        host = ensure_ollama(env, tracker, logs_dir)

        print("\n[2/6] Checking AI models...")
        ensure_models(host, env)

        print("\n[3/6] Starting XTTS voice service...")
        ensure_xtts(env, tracker, logs_dir)

        print("\n[4/6] Starting LoqAI backend...")
        backend_port = ensure_backend(env, tracker, logs_dir)

        print("\n[5/6] Starting Jarvis frontend...")
        frontend_port = ensure_frontend(env, tracker, logs_dir,
                                        backend_port=backend_port)

        print("\n[6/6] Opening Jarvis...")
        open_browser(frontend_url(frontend_port), open_browser_enabled)

        print("\n------------------------------------------------")
        print("  Jarvis is online.")
        print("  Tell LoqAI what you want to build.")
        print("  Press Ctrl+C here to shut down LoqAI services.")
        print("------------------------------------------------")

        while not stop_event.wait(timeout=1.0):
            pass
    except SystemExit as exc:
        exit_code = exc.code if isinstance(exc.code, int) else 1
    except KeyboardInterrupt:
        log("Shutdown requested.")
    finally:
        if previous_sigint is not None:
            try:
                signal.signal(signal.SIGINT, previous_sigint)
            except (ValueError, OSError):
                pass
        tracker.cleanup()

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
