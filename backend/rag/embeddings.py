"""
BlackStores AI Platform — Embedding Client

Generates vector embeddings using Azure OpenAI text-embedding-3-small.
Handles batching, document chunking, and full document preparation
for Azure AI Search indexing.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from openai import AzureOpenAI

from backend.config.settings import get_settings, setup_logger

logger = setup_logger("blackstores.rag.embeddings")

EMBEDDING_MODEL = "text-embedding-3-small"
BATCH_SIZE = 16  # Azure OpenAI rate-limit-safe batch size


class EmbeddingClient:
    """
    Generates embeddings via Azure OpenAI and prepares documents
    for vector search indexing.
    """

    def __init__(self, settings=None) -> None:
        self._settings = settings or get_settings()
        self._client: Optional[AzureOpenAI] = None
        self._initialise()

    def _initialise(self) -> None:
        """Create the Azure OpenAI client."""
        try:
            self._client = AzureOpenAI(
                api_key=self._settings.azure_openai.api_key,
                api_version=self._settings.azure_openai.api_version,
                azure_endpoint=self._settings.azure_openai.endpoint,
            )
            logger.info("EmbeddingClient initialised.")
        except Exception as exc:
            logger.error("EmbeddingClient init failed: %s", exc)
            self._client = None

    # ------------------------------------------------------------------ #
    #  Single Embedding                                                    #
    # ------------------------------------------------------------------ #

    def embed_text(self, text: str) -> List[float]:
        """
        Generate an embedding vector for a single text string.

        Returns:
            List of floats (1 536 dimensions for text-embedding-3-small).
        """
        if not self._client:
            logger.error("OpenAI client not initialised.")
            return []

        try:
            response = self._client.embeddings.create(
                input=text,
                model=EMBEDDING_MODEL,
            )
            embedding = response.data[0].embedding
            logger.debug("Embedding generated — %d dims.", len(embedding))
            return embedding

        except Exception as exc:
            logger.error("embed_text failed: %s", exc)
            return []

    # ------------------------------------------------------------------ #
    #  Batch Embedding                                                     #
    # ------------------------------------------------------------------ #

    def embed_batch(self, texts: List[str]) -> List[List[float]]:
        """
        Generate embeddings for a list of texts.

        Batches requests in groups of BATCH_SIZE (16) to stay within
        Azure OpenAI rate limits.

        Returns:
            List of embedding vectors (same order as input).
        """
        if not self._client:
            logger.error("OpenAI client not initialised.")
            return [[] for _ in texts]

        all_embeddings: List[List[float]] = []

        for i in range(0, len(texts), BATCH_SIZE):
            batch = texts[i : i + BATCH_SIZE]

            try:
                response = self._client.embeddings.create(
                    input=batch,
                    model=EMBEDDING_MODEL,
                )
                batch_embeddings = [item.embedding for item in response.data]
                all_embeddings.extend(batch_embeddings)

                logger.debug(
                    "Batch %d–%d embedded (%d texts).",
                    i, i + len(batch), len(batch),
                )

                # Brief pause between batches to respect rate limits
                if i + BATCH_SIZE < len(texts):
                    time.sleep(0.5)

            except Exception as exc:
                logger.error("embed_batch failed on batch %d–%d: %s", i, i + len(batch), exc)
                all_embeddings.extend([[] for _ in batch])

        logger.info("Batch embedding complete — %d / %d succeeded.", 
                     sum(1 for e in all_embeddings if e), len(texts))
        return all_embeddings

    # ------------------------------------------------------------------ #
    #  Document Chunking                                                   #
    # ------------------------------------------------------------------ #

    @staticmethod
    def chunk_document(
        text: str,
        chunk_size: int = 500,
        overlap: int = 50,
    ) -> List[str]:
        """
        Split a long text into overlapping chunks.

        Args:
            text:       Source text.
            chunk_size: Maximum characters per chunk.
            overlap:    Character overlap between consecutive chunks.

        Returns:
            List of chunk strings.
        """
        if not text:
            return []

        text = text.strip()
        if len(text) <= chunk_size:
            return [text]

        chunks: List[str] = []
        start = 0

        while start < len(text):
            end = start + chunk_size

            # Try to break at a sentence boundary
            if end < len(text):
                last_period = text.rfind(".", start, end)
                last_newline = text.rfind("\n", start, end)
                break_at = max(last_period, last_newline)
                if break_at > start:
                    end = break_at + 1

            chunk = text[start:end].strip()
            if chunk:
                chunks.append(chunk)

            start = end - overlap

        logger.debug("Chunked %d chars into %d chunks.", len(text), len(chunks))
        return chunks

    # ------------------------------------------------------------------ #
    #  Full Document Preparation                                           #
    # ------------------------------------------------------------------ #

    def prepare_documents(
        self,
        raw_docs: List[Dict[str, Any]],
        chunk_size: int = 500,
        overlap: int = 50,
    ) -> List[Dict[str, Any]]:
        """
        Chunk and embed a list of raw documents for indexing.

        Args:
            raw_docs: List of dicts with keys: id, content, source, category.

        Returns:
            List of dicts ready for Azure AI Search upsert, each with:
            id, content, embedding, source, category, chunk_id.
        """
        start = time.perf_counter()
        prepared: List[Dict[str, Any]] = []
        all_chunks: List[str] = []
        chunk_metadata: List[Dict[str, Any]] = []

        # Phase 1: Chunk all documents
        for doc in raw_docs:
            doc_id = doc.get("id", "unknown")
            content = doc.get("content", "")
            source = doc.get("source", "")
            category = doc.get("category", "")

            chunks = self.chunk_document(content, chunk_size, overlap)

            for i, chunk in enumerate(chunks):
                chunk_id = f"{doc_id}_chunk_{i}" if len(chunks) > 1 else doc_id
                all_chunks.append(chunk)
                chunk_metadata.append({
                    "id": chunk_id,
                    "source": source,
                    "category": category,
                    "chunk_id": str(i),
                })

        # Phase 2: Batch embed all chunks
        embeddings = self.embed_batch(all_chunks)

        # Phase 3: Combine
        for chunk_text, embedding, metadata in zip(all_chunks, embeddings, chunk_metadata):
            prepared.append({
                "id": metadata["id"],
                "content": chunk_text,
                "embedding": embedding,
                "source": metadata["source"],
                "category": metadata["category"],
                "chunk_id": metadata["chunk_id"],
            })

        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "Prepared %d document(s) → %d chunk(s) in %.2f ms.",
            len(raw_docs), len(prepared), elapsed,
        )

        return prepared
