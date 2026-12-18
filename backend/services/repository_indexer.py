from pathlib import Path
from models.embedding_vector import EmbeddingVector


class RepositoryIndexer:

    def __init__(
        self,
        embedding_service,
        vector_store,
    ):
        self.embedding_service = embedding_service
        self.vector_store = vector_store

    def index_repository(
        self,
        repository_path: str | Path,
        project_id: str | None = None,
    ):

        repository_path = Path(repository_path)

        # Default the scope to the repository folder name, which for a
        # LoqAI project is its project id (workspace/<project_id>).
        scope = str(project_id).strip() if project_id else repository_path.name

        vectors = []

        SKIP_DIRS = {
    ".git",
    "venv",
    "__pycache__",
    "node_modules",
    ".idea",
    ".vscode",
    ".pytest_cache",
    ".loqai_vector_db",
}

        for file in repository_path.rglob("*"):

            if any(part in SKIP_DIRS for part in file.parts):
                continue

            if not file.is_file():
                continue

            if file.suffix not in {
                ".py",
                ".js",
                ".ts",
                ".tsx",
                ".jsx",
                ".html",
                ".css",
                ".json",
            }:
                continue

            try:

                text = file.read_text(
                    encoding="utf-8",
                    errors="ignore",
                )

            except Exception:
                continue

            vector = EmbeddingVector(

                id=str(file),

                text=text,

                file_path=str(file),

                chunk_id="0",

                summary=f"Repository file {file.name}",

                metadata={
                    "file_path": str(file),
                    "language": file.suffix,
                    "chunk_type": "file",
                    "project_id": scope,
                },

            )

            vectors.append(vector)

        for vector in vectors:

            self.embedding_service.embed_document(vector)

            self.vector_store.upsert_vector(vector)

        print(f"Indexed {len(vectors)} files.")

        print(
            f"Indexed {len(vectors)} files."
        )