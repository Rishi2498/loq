from __future__ import annotations

import uuid
from pathlib import Path
from typing import List

import chromadb
from sentence_transformers import SentenceTransformer
from services.sentence_transformer_provider import SentenceTransformerProvider
from services.embedding_provider import EmbeddingProvider

class VectorMemory:
    """
    Persistent vector memory for LoqAI.

    Stores:
        • Execution plans
        • Repository summaries
        • Runtime errors
        • Fixes
        • Reviewer reports
        • Conversations
    """

    COLLECTION = "project_memory"

    def __init__(self, workspace: str | Path):

        workspace = Path(workspace).resolve()

        db_path = workspace / ".loq" / "vector_db"

        db_path.mkdir(parents=True, exist_ok=True)

        self.client = chromadb.PersistentClient(
            path=str(db_path)
        )

        self.collection = self.client.get_or_create_collection(
            name=self.COLLECTION
        )

        self.embedding_provider = SentenceTransformerProvider()

    # ---------------------------------------------------------

    def add(
        self,
        text: str,
        metadata: dict | None = None,
    ) -> str:

        if not isinstance(text, str) or not text.strip():
            return ""

        embedding = self.embedding_provider.embed(text)

        if not embedding:
            return ""

        document_id = str(uuid.uuid4())

        self.collection.add(

            ids=[document_id],

            documents=[text],

            embeddings=[embedding],

            metadatas=[
                metadata or {}
            ],

        )

        return document_id

    # ---------------------------------------------------------

    def search(
        self,
        query: str,
        top_k: int = 5,
    ) -> List[dict]:

        embedding = self.embedding_provider.embed(query)

        results = self.collection.query(

            query_embeddings=[embedding],

            n_results=top_k,

        )

        output = []

        ids = results.get("ids", [[]])[0]
        docs = results.get("documents", [[]])[0]
        metas = results.get("metadatas", [[]])[0]
        distances = results.get("distances", [[]])[0]

        for i in range(len(ids)):

            output.append(

                {
                    "id": ids[i],
                    "document": docs[i],
                    "metadata": metas[i],
                    "distance": distances[i],
                }

            )

        return output

    # ---------------------------------------------------------

    def search_text(
        self,
        query: str,
        top_k: int = 5,
    ) -> str:

        matches = self.search(query, top_k)

        return "\n\n".join(

            item["document"]

            for item in matches

        )

    # ---------------------------------------------------------

    def delete(
        self,
        document_id: str,
    ):

        self.collection.delete(
            ids=[document_id]
        )

    # ---------------------------------------------------------

    def clear(self):

        self.client.delete_collection(
            self.COLLECTION
        )

        self.collection = self.client.get_or_create_collection(
            name=self.COLLECTION
        )

    # ---------------------------------------------------------

    def count(self) -> int:

        return self.collection.count()

    # ---------------------------------------------------------

    def remember_execution_plan(
        self,
        plan: str,
    ):

        self.add(

            plan,

            {

                "type": "execution_plan",

            },

        )

    # ---------------------------------------------------------

    def remember_runtime_error(
        self,
        error: str,
    ):

        self.add(

            error,

            {

                "type": "runtime_error",

            },

        )

    # ---------------------------------------------------------

    def remember_fix(
        self,
        fix: str,
    ):

        self.add(

            fix,

            {

                "type": "fix",

            },

        )

    # ---------------------------------------------------------

    def remember_review(
        self,
        review: str,
    ):

        self.add(

            review,

            {

                "type": "review",

            },

        )

    # ---------------------------------------------------------

    def remember_conversation(
        self,
        message: str,
    ):

        self.add(

            message,

            {

                "type": "conversation",

            },

        )