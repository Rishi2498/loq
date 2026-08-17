from __future__ import annotations

import ast
import hashlib
from pathlib import Path

from models.code_chunk import CodeChunk
from models.project_context import ProjectContext
from models.repository_memory import RepositoryMemory


class CodeChunker:
    """
    Creates semantic chunks from an entire repository.

    Responsibilities

    - Iterate every source file
    - Dispatch to language parsers
    - Produce CodeChunk objects
    """

    SUPPORTED_LANGUAGES = {

        ".py": "python",

        ".js": "javascript",

        ".jsx": "react",

        ".ts": "typescript",

        ".tsx": "react",

    }

    MAX_LINES = 250

    # -----------------------------------------------------

    @classmethod
    def build(

        cls,

        context: ProjectContext,

    ) -> RepositoryMemory:

        memory = RepositoryMemory(

            project_name=context.project_name,

            framework=context.framework,

            language=context.language,

        )

        root = Path(context.root)

        for relative in context.files:

            file = root / relative

            if not file.exists():

                continue

            language = cls.SUPPORTED_LANGUAGES.get(

                file.suffix

            )

            if language is None:

                continue

            chunks = cls.chunk_file(

                file,

                relative,

                language,

            )

            for chunk in chunks:

                memory.add_chunk(

                    chunk

                )

        memory.metadata["total_chunks"] = (

            memory.total_chunks()

        )

        return memory

    # -----------------------------------------------------

    @classmethod
    def chunk_file(
        cls,
        file: Path,
        relative_path: str,
        language: str,
    ) -> list[CodeChunk]:

        if language == "python":

            chunks = cls._chunk_python(
                file,
                relative_path,
            )

        else:

            chunks = cls._chunk_javascript(
                file,
                relative_path,
                language,
            )

        # -------------------------------
        # Optimization Layer
        # -------------------------------

        chunks = cls.optimize_chunks(chunks)

        chunks = cls.prioritize_chunks(chunks)

        return chunks

    # -----------------------------------------------------

    @staticmethod
    def _chunk_python(

        file: Path,

        relative_path: str,

    ) -> list[CodeChunk]:

        """
        Implemented in Part 2.2
        """

        return []

    # -----------------------------------------------------

    @classmethod
    def _chunk_javascript(

        cls,

        file: Path,

        relative_path: str,

        language: str,

    ) -> list[CodeChunk]:

        chunks = []

        try:

            source = file.read_text(

                encoding="utf-8",

                errors="ignore",

            )

        except Exception:

            return chunks

        lines = source.splitlines()

        # ---------------------------------------
        # React Component Detection
        # ---------------------------------------

        chunks.extend(

            cls._extract_react_components(

                relative_path,

                lines,

                language,

            )

        )

        # ---------------------------------------
        # Function Detection
        # ---------------------------------------

        chunks.extend(

            cls._extract_js_functions(

                relative_path,

                lines,

                language,

            )

        )

        # ---------------------------------------
        # Fallback file chunk
        # ---------------------------------------

        if not chunks:

            chunks.append(

                cls._build_file_chunk(

                    relative_path,

                    lines,

                )

            )

        return chunks

    # -----------------------------------------------------

    @staticmethod
    def generate_chunk_id(

        file_path: str,

        name: str,

        start: int,

        end: int,

    ) -> str:

        value = (

            f"{file_path}:{name}:{start}:{end}"

        )

        return hashlib.sha256(

            value.encode()

        ).hexdigest()
# rishi
        # -----------------------------------------------------

    @classmethod
    def _chunk_python(

        cls,

        file: Path,

        relative_path: str,

    ) -> list[CodeChunk]:

        chunks = []

        try:

            source = file.read_text(

                encoding="utf-8",

                errors="ignore",

            )

            tree = ast.parse(source)

        except Exception:

            return chunks

        lines = source.splitlines()

        # ----------------------------------------
        # Walk AST
        # ----------------------------------------

        for node in ast.walk(tree):

            # ------------------------------------
            # Class
            # ------------------------------------

            if isinstance(node, ast.ClassDef):

                chunks.append(

                    cls._build_class_chunk(

                        node,

                        relative_path,

                        lines,

                    )

                )

            # ------------------------------------
            # Function
            # ------------------------------------

            elif isinstance(node, ast.FunctionDef):

                chunks.append(

                    cls._build_function_chunk(

                        node,

                        relative_path,

                        lines,

                    )

                )

            # ------------------------------------
            # Async Function
            # ------------------------------------

            elif isinstance(

                node,

                ast.AsyncFunctionDef,

            ):

                chunks.append(

                    cls._build_async_chunk(

                        node,

                        relative_path,

                        lines,

                    )

                )

        # ----------------------------------------
        # Large file fallback
        # ----------------------------------------

        if not chunks:

            chunks.append(

                cls._build_file_chunk(

                    relative_path,

                    lines,

                )

            )

        return chunks
        # -----------------------------------------------------

    @classmethod
    def _build_class_chunk(

        cls,

        node,

        relative_path,

        lines,

    ) -> CodeChunk:

        start = node.lineno

        end = getattr(

            node,

            "end_lineno",

            start,

        )

        source = "\n".join(

            lines[start - 1:end]

        )

        return CodeChunk(

            id=cls.generate_chunk_id(

                relative_path,

                node.name,

                start,

                end,

            ),

            file_path=relative_path,

            language="python",

            chunk_type="class",

            name=node.name,

            start_line=start,

            end_line=end,

            source_code=source,

            metadata={

                "method_count": len(

                    [

                        n

                        for n in node.body

                        if isinstance(

                            n,

                            ast.FunctionDef,

                        )

                    ]

                ),

            },

        )
        # -----------------------------------------------------

    @classmethod
    def _build_function_chunk(

        cls,

        node,

        relative_path,

        lines,

    ) -> CodeChunk:

        start = node.lineno

        end = getattr(

            node,

            "end_lineno",

            start,

        )

        source = "\n".join(

            lines[start - 1:end]

        )

        args = [

            arg.arg

            for arg in node.args.args

        ]

        return CodeChunk(

            id=cls.generate_chunk_id(

                relative_path,

                node.name,

                start,

                end,

            ),

            file_path=relative_path,

            language="python",

            chunk_type="function",

            name=node.name,

            start_line=start,

            end_line=end,

            source_code=source,

            metadata={

                "arguments": args,

            },

        )
        # -----------------------------------------------------

    @classmethod
    def _build_async_chunk(

        cls,

        node,

        relative_path,

        lines,

    ) -> CodeChunk:

        start = node.lineno

        end = getattr(

            node,

            "end_lineno",

            start,

        )

        source = "\n".join(

            lines[start - 1:end]

        )

        return CodeChunk(

            id=cls.generate_chunk_id(

                relative_path,

                node.name,

                start,

                end,

            ),

            file_path=relative_path,

            language="python",

            chunk_type="async",

            name=node.name,

            start_line=start,

            end_line=end,

            source_code=source,

        )
        # -----------------------------------------------------

    @classmethod
    def _build_file_chunk(

        cls,

        relative_path,

        lines,

    ) -> CodeChunk:

        return CodeChunk(

            id=cls.generate_chunk_id(

                relative_path,

                "file",

                1,

                len(lines),

            ),

            file_path=relative_path,

            language="python",

            chunk_type="file",

            name=Path(

                relative_path

            ).stem,

            start_line=1,

            end_line=len(lines),

            source_code="\n".join(

                lines

            ),

        )
    
    @classmethod
    def _extract_react_components(
        cls,
        relative_path: str,
        lines: list[str],
        language: str,
    ) -> list[CodeChunk]:

        chunks = []

        for i, line in enumerate(lines):

            line_stripped = line.strip()

            # -----------------------------------
            # Functional Component (function)
            # -----------------------------------

            if line_stripped.startswith(
                "function "
            ) and (
                "return (" in line_stripped
                or "return(" in line_stripped
            ):

                name = line_stripped.split(
                    "function"
                )[1].split("(")[0].strip()

                chunks.append(

                    cls._create_js_chunk(

                        relative_path,

                        lines,

                        i,

                        name,

                        "react_function_component",

                    )

                )

            # -----------------------------------
            # Arrow Component
            # -----------------------------------

            if (
                "const " in line_stripped
                and "=>" in line_stripped
            ):

                try:

                    name = line_stripped.split(
                        "const"
                    )[1].split("=")[0].strip()

                    chunks.append(

                        cls._create_js_chunk(

                            relative_path,

                            lines,

                            i,

                            name,

                            "react_arrow_component",

                        )

                    )

                except Exception:

                    continue

        return chunks
    @classmethod
    def _extract_js_functions(
        cls,
        relative_path: str,
        lines: list[str],
        language: str,
    ) -> list[CodeChunk]:

        chunks = []

        for i, line in enumerate(lines):

            line_stripped = line.strip()

            # -----------------------------------
            # Standard Function
            # -----------------------------------

            if line_stripped.startswith(
                "function "
            ):

                try:

                    name = line_stripped.split(
                        "function"
                    )[1].split("(")[0].strip()

                    chunks.append(

                        cls._create_js_chunk(

                            relative_path,

                            lines,

                            i,

                            name,

                            "function",

                        )

                    )

                except Exception:

                    continue

            # -----------------------------------
            # Arrow Function
            # -----------------------------------

            if "=>" in line_stripped:

                if "=" in line_stripped:

                    try:

                        name = line_stripped.split(
                            "="
                        )[0].replace(
                            "const",
                            "",
                        ).strip()

                        chunks.append(

                            cls._create_js_chunk(

                                relative_path,

                                lines,

                                i,

                                name,

                                "arrow_function",

                            )

                        )

                    except Exception:

                        continue

        return chunks
    @classmethod
    def _create_js_chunk(
        cls,
        relative_path: str,
        lines: list[str],
        index: int,
        name: str,
        chunk_type: str,
    ) -> CodeChunk:

        start = index + 1

        # Estimate end (simple heuristic)
        end = min(
            len(lines),
            start + 60,
        )

        source = "\n".join(
            lines[start - 1:end]
        )

        return CodeChunk(

            id=cls.generate_chunk_id(

                relative_path,

                name,

                start,

                end,

            ),

            file_path=relative_path,

            language="javascript",

            chunk_type=chunk_type,

            name=name,

            start_line=start,

            end_line=end,

            source_code=source,

        )
    @classmethod
    def optimize_chunks(
        cls,
        chunks: list[CodeChunk],
    ) -> list[CodeChunk]:

        """
        Removes duplicates and keeps only
        highest quality chunks.
        """

        seen = set()

        optimized = []

        for chunk in chunks:

            key = (

                chunk.file_path,

                chunk.name,

                chunk.start_line,

                chunk.end_line,

            )

            if key in seen:

                continue

            seen.add(key)

            # Filter tiny meaningless chunks
            if len(chunk.source_code.strip()) < 20:

                continue

            optimized.append(chunk)

        return optimized
    @classmethod
    def prioritize_chunks(
        cls,
        chunks: list[CodeChunk],
    ) -> list[CodeChunk]:

        """
        Orders chunks by importance.
        """

        def score(chunk: CodeChunk):

            score = 0

            if chunk.chunk_type in (
                "class",
                "react_function_component",
            ):

                score += 10

            if chunk.chunk_type == "function":

                score += 5

            if chunk.chunk_type == "async":

                score += 6

            if "api" in chunk.name.lower():

                score += 3

            return score

        return sorted(
            chunks,
            key=score,
            reverse=True,
        )

    @classmethod
    def attach_summaries(
        cls,
        chunks: list[CodeChunk],
        summarizer,
    ) -> list[CodeChunk]:

        """
        Adds AI-generated summaries to chunks.

        (Summarizer will be implemented in next file)
        """

        for chunk in chunks:

            try:

                chunk.summary = summarizer.summarize(

                    chunk.source_code

                )

            except Exception:

                chunk.summary = ""

        return chunks                