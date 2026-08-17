from __future__ import annotations

from typing import Optional

from models.code_chunk import CodeChunk


class FileSummarizer:
    """
    Converts raw code chunks into
    human-readable summaries.

    This is a core AI preprocessing step
    before embeddings.
    """

    def __init__(self, llm=None):

        """
        LLM can be:

        - Ollama
        - OpenAI
        - Local model (Qwen, etc.)
        """

        self.llm = llm

    # -----------------------------------------------------

    def summarize(self, chunk: CodeChunk) -> str:

        """
        Generate summary for a code chunk.
        """

        if not chunk.source_code:

            return ""

        # If no LLM available → fallback
        if not self.llm:

            return self._fallback_summary(chunk)

        prompt = self._build_prompt(chunk)

        try:

            response = self.llm.generate(

                prompt=prompt

            )

            return response.strip()

        except Exception:

            return self._fallback_summary(chunk)

    # -----------------------------------------------------

    def _build_prompt(
        self,
        chunk: CodeChunk,
    ) -> str:

        return f"""
You are an expert software engineer.

Summarize the following code in 1-2 lines.

Focus on:
- What the code does
- Its purpose in the system
- Ignore syntax details

---

FILE: {chunk.file_path}
TYPE: {chunk.chunk_type}
NAME: {chunk.name}

CODE:
{chunk.source_code}

---

Return only the summary.
"""

    # -----------------------------------------------------

    def _fallback_summary(
        self,
        chunk: CodeChunk,
    ) -> str:

        """
        Used when LLM is not available.
        """

        ct = chunk.chunk_type

        name = chunk.name

        if ct == "class":

            return f"Class {name} handling core logic."

        if ct == "function":

            return f"Function {name} performing operations."

        if ct == "async":

            return f"Async function {name} handling async task."

        if ct.startswith("react"):

            return f"React component {name} rendering UI."

        return f"Code block {name} in {chunk.file_path}"