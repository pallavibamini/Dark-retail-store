"""
BlackStores AI Platform — Azure AI Search Client

Manages index creation, document upsert, hybrid search (vector + keyword),
and document deletion against Azure Cognitive Search.
"""

from __future__ import annotations

import time
from typing import Any, Dict, List, Optional

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.search.documents.indexes import SearchIndexClient
from azure.search.documents.indexes.models import (
    HnswAlgorithmConfiguration,
    SearchableField,
    SearchField,
    SearchFieldDataType,
    SearchIndex,
    SimpleField,
    VectorSearch,
    VectorSearchProfile,
)
from azure.search.documents.models import VectorizedQuery

from backend.config.settings import get_settings, setup_logger
from backend.rag.embeddings import EmbeddingClient

logger = setup_logger("blackstores.rag.search_client")

VECTOR_DIMS = 1536  # text-embedding-3-small


class AzureSearchClient:
    """
    Client for Azure AI Search operations: index management,
    document upsert, hybrid search, and deletion.
    """

    def __init__(self, settings=None, embedding_client: Optional[EmbeddingClient] = None) -> None:
        self._settings = settings or get_settings()
        self._embedding_client = embedding_client or EmbeddingClient(self._settings)
        self._index_name = self._settings.azure_search.index_name
        self._credential = AzureKeyCredential(self._settings.azure_search.api_key)
        self._endpoint = self._settings.azure_search.endpoint

        self._index_client: Optional[SearchIndexClient] = None
        self._search_client: Optional[SearchClient] = None
        self._initialise()

    def _initialise(self) -> None:
        """Create Azure Search SDK clients."""
        try:
            self._index_client = SearchIndexClient(
                endpoint=self._endpoint,
                credential=self._credential,
            )
            self._search_client = SearchClient(
                endpoint=self._endpoint,
                index_name=self._index_name,
                credential=self._credential,
            )
            logger.info("AzureSearchClient initialised (index: %s).", self._index_name)
        except Exception as exc:
            logger.error("AzureSearchClient init failed: %s", exc)

    # ------------------------------------------------------------------ #
    #  Index Management                                                    #
    # ------------------------------------------------------------------ #

    def create_index_if_not_exists(self) -> bool:
        """
        Create the search index if it does not already exist.

        Fields:
          - id         (key)
          - content    (searchable, full-text)
          - embedding  (vector, 1536 dims, HNSW)
          - source     (filterable)
          - category   (filterable)
          - chunk_id   (filterable)
        """
        if not self._index_client:
            logger.error("Index client not available.")
            return False

        try:
            existing = [idx.name for idx in self._index_client.list_indexes()]
            if self._index_name in existing:
                logger.info("Index '%s' already exists.", self._index_name)
                return True

            fields = [
                SimpleField(
                    name="id",
                    type=SearchFieldDataType.String,
                    key=True,
                    filterable=True,
                ),
                SearchableField(
                    name="content",
                    type=SearchFieldDataType.String,
                    analyzer_name="en.microsoft",
                ),
                SearchField(
                    name="embedding",
                    type=SearchFieldDataType.Collection(SearchFieldDataType.Single),
                    searchable=True,
                    vector_search_dimensions=VECTOR_DIMS,
                    vector_search_profile_name="default-profile",
                ),
                SimpleField(
                    name="source",
                    type=SearchFieldDataType.String,
                    filterable=True,
                    facetable=True,
                ),
                SimpleField(
                    name="category",
                    type=SearchFieldDataType.String,
                    filterable=True,
                    facetable=True,
                ),
                SimpleField(
                    name="chunk_id",
                    type=SearchFieldDataType.String,
                    filterable=True,
                ),
            ]

            vector_search = VectorSearch(
                algorithms=[
                    HnswAlgorithmConfiguration(name="default-hnsw"),
                ],
                profiles=[
                    VectorSearchProfile(
                        name="default-profile",
                        algorithm_configuration_name="default-hnsw",
                    ),
                ],
            )

            index = SearchIndex(
                name=self._index_name,
                fields=fields,
                vector_search=vector_search,
            )

            self._index_client.create_index(index)
            logger.info("Index '%s' created successfully.", self._index_name)
            return True

        except Exception as exc:
            logger.error("Index creation failed: %s", exc)
            return False

    # ------------------------------------------------------------------ #
    #  Document Upsert                                                     #
    # ------------------------------------------------------------------ #

    def upsert_documents(self, prepared_docs: List[Dict[str, Any]]) -> int:
        """
        Batch upsert documents to the search index.

        Args:
            prepared_docs: Dicts with id, content, embedding, source,
                           category, chunk_id.

        Returns:
            Number of documents successfully upserted.
        """
        if not self._search_client:
            logger.error("Search client not available.")
            return 0

        start = time.perf_counter()
        success_count = 0
        batch_size = 100

        for i in range(0, len(prepared_docs), batch_size):
            batch = prepared_docs[i : i + batch_size]

            try:
                result = self._search_client.upload_documents(documents=batch)
                batch_ok = sum(1 for r in result if r.succeeded)
                success_count += batch_ok

                logger.debug(
                    "Upsert batch %d–%d: %d/%d succeeded.",
                    i, i + len(batch), batch_ok, len(batch),
                )

            except Exception as exc:
                logger.error("Upsert batch %d–%d failed: %s", i, i + len(batch), exc)

        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "Upserted %d / %d documents in %.2f ms.",
            success_count, len(prepared_docs), elapsed,
        )
        return success_count

    # ------------------------------------------------------------------ #
    #  Hybrid Search                                                       #
    # ------------------------------------------------------------------ #

    def search(
        self,
        query: str,
        top_k: int = 5,
        category_filter: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        """
        Run a hybrid search (vector + keyword) against the index.

        Args:
            query:           Natural language search query.
            top_k:           Number of results to return.
            category_filter: Optional category to filter on.

        Returns:
            List of {content, source, category, score}.
        """
        if not self._search_client:
            logger.error("Search client not available.")
            return []

        start = time.perf_counter()

        try:
            # Embed the query
            query_embedding = self._embedding_client.embed_text(query)
            if not query_embedding:
                logger.warning("Query embedding failed — falling back to keyword only.")
                vector_queries = []
            else:
                vector_queries = [
                    VectorizedQuery(
                        vector=query_embedding,
                        k_nearest_neighbors=top_k,
                        fields="embedding",
                    )
                ]

            # Build filter
            filter_expr = None
            if category_filter:
                filter_expr = f"category eq '{category_filter}'"

            results = self._search_client.search(
                search_text=query,
                vector_queries=vector_queries if vector_queries else None,
                filter=filter_expr,
                top=top_k,
                select=["content", "source", "category"],
            )

            hits: List[Dict[str, Any]] = []
            for result in results:
                hits.append({
                    "content": result.get("content", ""),
                    "source": result.get("source", ""),
                    "category": result.get("category", ""),
                    "score": round(result.get("@search.score", 0.0), 4),
                })

            elapsed = round((time.perf_counter() - start) * 1000, 2)
            logger.info(
                "Search complete — query='%s' results=%d filter=%s (%.2f ms)",
                query[:50], len(hits), category_filter, elapsed,
            )
            return hits

        except Exception as exc:
            logger.error("Search failed: %s", exc)
            return []

    # ------------------------------------------------------------------ #
    #  Document Deletion                                                   #
    # ------------------------------------------------------------------ #

    def delete_document(self, doc_id: str) -> bool:
        """Delete a document from the index by its ID."""
        if not self._search_client:
            logger.error("Search client not available.")
            return False

        try:
            result = self._search_client.delete_documents(
                documents=[{"id": doc_id}]
            )
            ok = all(r.succeeded for r in result)
            if ok:
                logger.info("Document '%s' deleted.", doc_id)
            else:
                logger.warning("Document '%s' deletion may have failed.", doc_id)
            return ok

        except Exception as exc:
            logger.error("Delete failed for '%s': %s", doc_id, exc)
            return False
