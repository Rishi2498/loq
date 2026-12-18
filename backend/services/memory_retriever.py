from __future__ import annotations

from typing import List


class MemoryRetriever:
    """
    Retrieves repository memory using SemanticSearch and
    prepares it for LLM agents.
    """

    def __init__(self, semantic_search):
        self.semantic_search = semantic_search

    # --------------------------------------------------
    # Main Retrieval
    # --------------------------------------------------

    def retrieve(
        self,
        query: str,
        top_k: int = 10,
        max_tokens: int = 5000,
        project_id: str | None = None,
    ) -> list[dict]:

        results = self.semantic_search.search(
            query=query,
            top_k=top_k,
            project_id=project_id,
        )

        results = self._remove_duplicates(results)

        results = self._rank_results(results)

        files = self._group_by_file(results)

        files = self._prioritize_files(files)

        files = self._trim(files, max_tokens)

        return files

    # --------------------------------------------------

    def build_memory_package(
        self,
        query: str,
        top_k: int = 10,
        max_tokens: int = 5000,
        project_id: str | None = None,
    ) -> dict:
        print("\nSearching repository...")
        files = self.retrieve(
            query=query,
            top_k=top_k,
            max_tokens=max_tokens,
            project_id=project_id,
        )
        print("Retrieved results:", len(files))

        for r in files:
            print(r)
        return {
            "query": query,
            "repository_summary": self._repository_summary(files),
            "relevant_files": [f["file_path"] for f in files],
            "relevant_chunks": self._chunks(files),
            "statistics": {
                "files": len(files),
                "chunks": sum(len(f["chunks"]) for f in files),
            },
        }

    # --------------------------------------------------

    @staticmethod
    def _remove_duplicates(results):

        seen = set()
        unique = []

        for item in results:

            doc = item.get("document", "")

            if doc in seen:
                continue

            seen.add(doc)
            unique.append(item)

        return unique

    # --------------------------------------------------

    @staticmethod
    def _rank_results(results):

        return sorted(
            results,
            key=lambda x: x.get("distance", 999),
        )

    # --------------------------------------------------

    @staticmethod
    def _group_by_file(results):

        grouped = {}

        for result in results:

            metadata = result.get("metadata", {})

            path = metadata.get(
                "file_path",
                "Unknown",
            )

            grouped.setdefault(
                path,
                {
                    "file_path": path,
                    "summary": [],
                    "chunks": [],
                },
            )

            summary = metadata.get("summary")

            if summary:
                grouped[path]["summary"].append(summary)

            grouped[path]["chunks"].append(result)

        return list(grouped.values())

    # --------------------------------------------------

    @staticmethod
    def _prioritize_files(files):

        def score(item):

            return len(item["chunks"])

        return sorted(
            files,
            key=score,
            reverse=True,
        )

    # --------------------------------------------------

    @staticmethod
    def _estimate_tokens(text):

        return max(1, len(text) // 4)

    # --------------------------------------------------

    def _trim(
        self,
        files,
        max_tokens,
    ):

        selected = []

        used = 0

        for file in files:

            tokens = 0

            for chunk in file["chunks"]:

                tokens += self._estimate_tokens(
                    chunk.get("document", "")
                )

            if used + tokens > max_tokens:
                break

            selected.append(file)

            used += tokens

        return selected

    # --------------------------------------------------

    @staticmethod
    def _repository_summary(files):

        summaries = []

        for file in files:

            if file["summary"]:

                summaries.append(
                    f'{file["file_path"]}\n'
                    + "\n".join(file["summary"])
                )

        return "\n\n".join(summaries)

    # --------------------------------------------------

    @staticmethod
    def _chunks(files):

        chunks = []

        for file in files:

            chunks.extend(file["chunks"])

        return chunks

    # --------------------------------------------------

    @staticmethod
    def find_file(
        files,
        file_path,
    ):

        for file in files:

            if file["file_path"] == file_path:
                return file

        return None

    # --------------------------------------------------

    @staticmethod
    def find_chunks(
        files,
        file_path,
    ):

        file = MemoryRetriever.find_file(
            files,
            file_path,
        )

        if file is None:
            return []

        return file["chunks"]