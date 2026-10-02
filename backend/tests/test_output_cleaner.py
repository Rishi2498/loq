"""Unit tests for deterministic LLM-output cleaning."""
from utils.output_cleaner import (
    clean_generated_content,
    extract_file_section,
    strip_code_fences,
)


def test_plain_source_unchanged():
    code = 'from fastapi import FastAPI\n\napp = FastAPI()\n'
    assert clean_generated_content(code, "main.py") == code.strip()


def test_python_fenced_source():
    raw = '```python\nfrom fastapi import FastAPI\n\napp = FastAPI()\n```'
    assert (
        clean_generated_content(raw, "main.py")
        == 'from fastapi import FastAPI\n\napp = FastAPI()'
    )


def test_json_fenced_content():
    raw = '```json\n{"message": "Hello from LoqAI"}\n```'
    assert (
        clean_generated_content(raw, "data.json")
        == '{"message": "Hello from LoqAI"}'
    )


def test_text_fenced_content():
    raw = "```text\nfastapi\nuvicorn\n```"
    assert clean_generated_content(raw, "requirements.txt") == "fastapi\nuvicorn"


def test_leading_trailing_whitespace():
    raw = '  \n\nprint("hi")\n\n  '
    assert clean_generated_content(raw, "main.py") == 'print("hi")'


def test_unclosed_fence_drops_marker():
    raw = '```python\nprint("hi")\n'
    assert clean_generated_content(raw, "main.py") == 'print("hi")'


def test_requirements_keeps_own_section_only():
    raw = (
        "# requirements.txt\n"
        "fastapi\n"
        "uvicorn\n"
        "\n"
        "# main.py\n"
        "from fastapi import FastAPI\n"
        "\n"
        "# test_app.py\n"
        "def test_read_root():\n"
        "    pass\n"
    )
    cleaned = clean_generated_content(
        raw, "requirements.txt", ["main.py", "test_app.py"]
    )
    assert cleaned == "fastapi\nuvicorn"
    assert "FastAPI" not in cleaned
    assert "test_read_root" not in cleaned


def test_section_without_siblings_preserved():
    raw = "fastapi\nuvicorn\n"
    assert clean_generated_content(raw, "requirements.txt") == "fastapi\nuvicorn"


def test_extract_file_section_no_headers():
    raw = "print(1)\n"
    assert extract_file_section(raw, "main.py", ["other.py"]) == "print(1)\n"
