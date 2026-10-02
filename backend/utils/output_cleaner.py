"""Deterministic cleanup for LLM-generated file content.

The Coder LLM is instructed to return raw source code, but models
sometimes wrap the response in Markdown code fences or concatenate
multiple requested files into one response. This module strips
presentation formatting BEFORE files are persisted, without
rewriting valid code.
"""
from __future__ import annotations

import os
import re

_FENCE_OPEN = re.compile(r"^```\s*([A-Za-z0-9_+-]+)?\s*$")
_HEADER_HASH = re.compile(r"^#{1,3}\s+([\w.\-/]+\.\w+)\s*$")
_HEADER_EQUALS = re.compile(r"^=+\s*([\w.\-/]+)\s*=+\s*$")


def strip_code_fences(text: str) -> str:
    """Remove Markdown code fences, preserving the code exactly."""
    if text is None:
        return ""
    s = str(text).strip()
    if not s:
        return ""
    lines = s.splitlines()
    # Whole response is one fenced block.
    if _FENCE_OPEN.match(lines[0].strip()):
        if lines[-1].strip() == "```" and len(lines) > 1:
            return "\n".join(lines[1:-1]).strip()
        # Unclosed fence: drop the opening marker line.
        return "\n".join(lines[1:]).strip()
    # Fenced block embedded in prose: extract the first complete block.
    start = None
    for i, line in enumerate(lines):
        if _FENCE_OPEN.match(line.strip()):
            start = i
            break
    if start is not None:
        for j in range(len(lines) - 1, start, -1):
            if lines[j].strip() == "```":
                return "\n".join(lines[start + 1:j]).strip()
    return s


def _section_header(line: str) -> str | None:
    s = line.strip()
    m = _HEADER_HASH.match(s) or _HEADER_EQUALS.match(s)
    if m:
        return os.path.basename(m.group(1))
    return None


def extract_file_section(
    text: str,
    filename: str,
    sibling_names: tuple[str, ...] | list[str] = (),
) -> str:
    """Keep only the section belonging to ``filename``.

    - If a section header names ``filename``, return that section body.
    - Otherwise drop sections headed by any of ``sibling_names``.
    - If no headers exist, return ``text`` unchanged.
    """
    if text is None:
        return ""
    wanted = os.path.basename(filename or "")
    siblings = {os.path.basename(s) for s in (sibling_names or [])}
    lines = str(text).splitlines()
    # Split into (header_or_None, body_lines) chunks.
    chunks: list[tuple[str | None, list[str]]] = []
    cur_header: str | None = None
    cur_body: list[str] = []
    seen_header = False
    for line in lines:
        name = _section_header(line)
        if name is not None:
            seen_header = True
            chunks.append((cur_header, cur_body))
            cur_header = name
            cur_body = []
        else:
            cur_body.append(line)
    chunks.append((cur_header, cur_body))
    if not seen_header:
        return str(text)
    for header, body in chunks:
        if header == wanted:
            return "\n".join(body).strip()
    kept: list[str] = []
    for header, body in chunks:
        if header is None or header not in siblings:
            kept.extend(body)
    return "\n".join(kept).strip()


def clean_generated_content(
    text: str,
    filename: str,
    sibling_names: tuple[str, ...] | list[str] = (),
) -> str:
    """Fence removal + file-section isolation for one generated file."""
    return extract_file_section(
        strip_code_fences(text),
        filename,
        sibling_names,
    ).strip()
