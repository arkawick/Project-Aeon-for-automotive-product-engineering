import os
import asyncio
from typing import Any


class ChromaStore:
    """Vector memory over historical failure / warranty RCA records.
    No-ops gracefully when ChromaDB is unreachable (mock-fallback rule)."""

    def __init__(self):
        self.host = os.getenv("CHROMA_HOST", "localhost")
        self.port = int(os.getenv("CHROMA_PORT", "8001"))
        self.collection = None
        self._connect()

    def _connect(self):
        try:
            import chromadb

            client = chromadb.HttpClient(host=self.host, port=self.port)
            self.collection = client.get_or_create_collection(
                name="failure_memory",
                metadata={"hnsw:space": "cosine"},
            )
            print(f"[ChromaStore] Connected at {self.host}:{self.port}")
        except Exception as exc:
            print(f"[ChromaStore] Connection failed: {exc}. Running in no-op mode.")
            self.collection = None

    # ------------------------------------------------------------------
    # Sync helpers (run inside asyncio.to_thread)
    # ------------------------------------------------------------------

    def _sync_upsert(self, record_id: str, document: str, metadata: dict) -> bool:
        self.collection.upsert(
            ids=[record_id],
            documents=[document],
            metadatas=[metadata],
        )
        return True

    def _sync_query(self, query_text: str, top_k: int, where: dict | None) -> list[dict[str, Any]]:
        kwargs: dict[str, Any] = {
            "query_texts": [query_text[:2000]],
            "n_results": min(top_k, self.collection.count() or 1),
            "include": ["documents", "metadatas", "distances"],
        }
        if where:
            kwargs["where"] = where
        results = self.collection.query(**kwargs)
        similar = []
        for i, doc_id in enumerate(results["ids"][0]):
            similar.append({
                "id": doc_id,
                "document": results["documents"][0][i],
                "metadata": results["metadatas"][0][i],
                "similarity": round(1 - results["distances"][0][i], 4),
            })
        return similar

    def _sync_get(self, record_id: str) -> dict[str, Any] | None:
        result = self.collection.get(ids=[record_id], include=["documents", "metadatas"])
        if result["ids"]:
            return {
                "id": result["ids"][0],
                "document": result["documents"][0],
                "metadata": result["metadatas"][0],
            }
        return None

    def _sync_list(self, limit: int) -> list[dict[str, Any]]:
        result = self.collection.get(
            limit=limit,
            include=["documents", "metadatas"],
        )
        items = []
        for i, doc_id in enumerate(result["ids"]):
            items.append({
                "id": doc_id,
                "document": result["documents"][i],
                "metadata": result["metadatas"][i],
            })
        return items

    # ------------------------------------------------------------------
    # Public async API
    # ------------------------------------------------------------------

    async def store_failure(
        self,
        record_id: str,
        description: str,
        symptoms: str,
        root_cause: str,
        corrective_action: str,
        extra_metadata: dict | None = None,
    ) -> bool:
        if self.collection is None:
            return False
        try:
            document = (
                f"Description: {description}\n\n"
                f"Root cause: {root_cause}\n\n"
                f"Corrective action: {corrective_action}\n\n"
                f"Symptoms: {symptoms[:500]}"
            )
            metadata: dict[str, Any] = {
                "record_id": record_id,
                "root_cause": root_cause[:500],
                "corrective_action": corrective_action[:500],
                "symptoms": symptoms[:300],
            }
            if extra_metadata:
                metadata.update(extra_metadata)

            return await asyncio.to_thread(self._sync_upsert, record_id, document, metadata)
        except Exception as exc:
            print(f"[ChromaStore] store_failure error: {exc}")
            return False

    async def search_similar(
        self, query_text: str, top_k: int = 3, subsystem: str | None = None
    ) -> list[dict[str, Any]]:
        if self.collection is None:
            return []
        try:
            count = await asyncio.to_thread(lambda: self.collection.count())
            if count == 0:
                return []
            where = {"subsystem": subsystem} if subsystem else None
            return await asyncio.to_thread(self._sync_query, query_text, top_k, where)
        except Exception as exc:
            print(f"[ChromaStore] search_similar error: {exc}")
            return []

    async def get_record(self, record_id: str) -> dict[str, Any] | None:
        if self.collection is None:
            return None
        try:
            return await asyncio.to_thread(self._sync_get, record_id)
        except Exception as exc:
            print(f"[ChromaStore] get_record error: {exc}")
            return None

    async def list_records(self, limit: int = 50) -> list[dict[str, Any]]:
        if self.collection is None:
            return []
        try:
            return await asyncio.to_thread(self._sync_list, limit)
        except Exception as exc:
            print(f"[ChromaStore] list_records error: {exc}")
            return []

    async def count(self) -> int:
        if self.collection is None:
            return 0
        try:
            return await asyncio.to_thread(lambda: self.collection.count())
        except Exception:
            return 0
