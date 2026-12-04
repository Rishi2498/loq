"""Measure real Ollama latency for LoqAI's configured models.

Run on the machine that hosts Ollama (uses only the `ollama` package that
LoqAI already depends on; downloads nothing, the models must already exist):

    python tools/bench_ollama.py                 # models from backend/.env
    python tools/bench_ollama.py qwen3:8b        # or name them

Reports, per model: first call (may include model load), warm call with
thinking on, and warm call with think=False (what chat now uses).
"""

from __future__ import annotations

import os
import sys
import time

import ollama

HOST = os.environ.get("OLLAMA_HOST", "http://localhost:11434")
PROMPT = "In two sentences, explain what a reminder app does."


def run(client, model, think):
    kwargs = {"keep_alive": "30m"}
    if think is not None:
        kwargs["think"] = think

    start = time.perf_counter()
    first = None
    final = None

    for chunk in client.chat(
        model=model,
        messages=[{"role": "user", "content": PROMPT}],
        stream=True,
        **kwargs,
    ):
        msg = chunk.get("message", {})
        if first is None and (msg.get("content") or msg.get("thinking")):
            first = time.perf_counter() - start
        if chunk.get("done"):
            final = chunk

    total = time.perf_counter() - start
    tokens = (final or {}).get("eval_count") or 0
    load = ((final or {}).get("load_duration") or 0) / 1e9

    return first or total, total, tokens, load


def main():
    client = ollama.Client(host=HOST)
    models = sys.argv[1:] or [
        os.environ.get("PLANNER_MODEL", "qwen3:8b"),
        os.environ.get("CODER_MODEL", "qwen2.5-coder:7b"),
    ]

    print(f"Ollama: {HOST}")
    print(f"{'model':24}{'case':20}{'TTFT s':>8}{'total s':>9}{'tokens':>8}{'load s':>8}")

    for model in models:
        for label, think in (
            ("first call", None),
            ("warm, think default", None),
            ("warm, think=False", False),
        ):
            try:
                ttft, total, tokens, load = run(client, model, think)
            except Exception as exc:
                print(f"{model:24}{label:20}  skipped: {str(exc)[:60]}")
                continue
            print(f"{model:24}{label:20}{ttft:8.2f}{total:9.2f}{tokens:8d}{load:8.2f}")


if __name__ == "__main__":
    main()
