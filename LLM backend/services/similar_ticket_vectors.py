"""Embedding and Pinecone data-plane client for the approved AMS pilot corpus."""

import math
import os
import re

import httpx

_BATCH_SIZE = 50
_FILTER_BATCH_SIZE = 500


def _required_setting(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value or value.startswith("your_"):
        raise ValueError(f"{name} is required for semantic ticket search.")
    return value


class SimilarTicketVectors:
    def __init__(self, client: httpx.AsyncClient):
        self.client = client
        host = _required_setting("PINECONE_INDEX_HOST").removeprefix("https://").rstrip("/")
        if not re.fullmatch(r"[a-zA-Z0-9.-]+\.pinecone\.io", host):
            raise ValueError("PINECONE_INDEX_HOST must be a Pinecone index host.")
        self.host = f"https://{host}"
        self.namespace = _required_setting("PINECONE_NAMESPACE")
        self.pinecone_headers = {
            "Api-Key": _required_setting("PINECONE_API_KEY"),
            "X-Pinecone-Api-Version": "2025-10",
        }
        self.embedding_headers = {"Authorization": f"Bearer {_required_setting('EMBEDDING_API_KEY')}"}
        self.model = os.getenv("EMBEDDING_MODEL", "nvidia/nemotron-3.5-embed-1b").strip()
        self.dimension = int(os.getenv("EMBEDDING_DIM", "1024"))
        self.min_score = float(os.getenv("AMS_SIMILAR_TICKETS_MIN_SCORE", "0.35"))
        if self.dimension <= 0 or not -1 <= self.min_score <= 1:
            raise ValueError("Invalid embedding dimension or cosine threshold.")

        self.is_nvidia = self.model.startswith("nvidia/")
        if self.is_nvidia and not 128 <= self.dimension <= 2048:
            raise ValueError("Nemotron embeddings require a dimension from 128 through 2048.")

    async def _embed(self, texts: list[str], *, input_type: str) -> list[list[float]]:
        payload = {"model": self.model, "dimensions": self.dimension, "input": texts}
        url = "https://api.openai.com/v1/embeddings"
        if self.is_nvidia:
            url = "https://integrate.api.nvidia.com/v1/embeddings"
            payload.update(input_type=input_type, modality="text", truncate="END")
        response = await self.client.post(
            url,
            headers=self.embedding_headers,
            json=payload,
        )
        response.raise_for_status()
        data = sorted(response.json()["data"], key=lambda row: row["index"])
        if [row["index"] for row in data] != list(range(len(texts))):
            raise ValueError("The embedding provider returned an incomplete batch.")
        vectors = [row["embedding"] for row in data]
        if any(len(vector) != self.dimension or not all(math.isfinite(value) for value in vector) for vector in vectors):
            raise ValueError("The embedding provider returned an invalid vector.")
        return vectors

    async def upsert(self, documents: dict[str, str], *, metadata: dict | None = None) -> int:
        rows = list(documents.items())
        total = 0
        for offset in range(0, len(rows), _BATCH_SIZE):
            batch = rows[offset:offset + _BATCH_SIZE]
            vectors = await self._embed([text for _, text in batch], input_type="passage")
            response = await self.client.post(
                f"{self.host}/vectors/upsert",
                headers=self.pinecone_headers,
                json={
                    "namespace": self.namespace,
                    "vectors": [
                        {
                            "id": key,
                            "values": vector,
                            "metadata": {
                                **(metadata or {}).get(key, {}),
                                "record_key": key,
                                "embedding_model": self.model,
                            },
                        }
                        for (key, _), vector in zip(batch, vectors)
                    ],
                },
            )
            response.raise_for_status()
            if response.json().get("upsertedCount") != len(batch):
                raise ValueError("Pinecone did not acknowledge the full ticket batch.")
            total += len(batch)
        return total

    async def fetch_metadata(self, keys: list[str]) -> dict:
        metadata = {}
        for offset in range(0, len(keys), _BATCH_SIZE):
            batch = keys[offset:offset + _BATCH_SIZE]
            response = await self.client.get(
                f"{self.host}/vectors/fetch",
                headers=self.pinecone_headers,
                params={"namespace": self.namespace, "ids": batch},
            )
            response.raise_for_status()
            metadata.update({
                key: record.get("metadata") or {}
                for key, record in response.json()["vectors"].items()
            })
        return metadata

    async def update_metadata(self, key: str, metadata: dict) -> None:
        response = await self.client.post(
            f"{self.host}/vectors/update", headers=self.pinecone_headers,
            json={"namespace": self.namespace, "id": key, "setMetadata": metadata},
        )
        response.raise_for_status()

    async def search(self, text: str, allowed_keys: list[str], limit: int, *, with_scores: bool = False) -> list[str]:
        if not allowed_keys:
            return []
        vector = (await self._embed([text], input_type="query"))[0]
        ranked = []
        for offset in range(0, len(allowed_keys), _FILTER_BATCH_SIZE):
            batch = allowed_keys[offset:offset + _FILTER_BATCH_SIZE]
            response = await self.client.post(
                f"{self.host}/query",
                headers=self.pinecone_headers,
                json={
                    "namespace": self.namespace,
                    "vector": vector,
                    "topK": min(len(batch), limit),
                    "filter": {
                        "record_key": {"$in": batch},
                        "embedding_model": {"$eq": self.model},
                    },
                    "includeMetadata": False,
                    "includeValues": False,
                },
            )
            response.raise_for_status()
            authorized = set(batch)
            ranked.extend(
                (match["score"], match["id"]) for match in response.json()["matches"]
                if match["id"] in authorized and match["score"] >= self.min_score
            )
        ranked.sort(reverse=True)
        return ranked[:limit] if with_scores else [key for _, key in ranked[:limit]]
