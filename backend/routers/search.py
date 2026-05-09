"""
BlackStores AI Platform — RAG Search Router

Endpoints for semantic search, document indexing, and Azure AI Search
health checks using Azure OpenAI embeddings + Azure Cognitive Search.
"""

from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, List, Literal, Optional

from fastapi import APIRouter
from pydantic import BaseModel, Field

from backend.config.settings import get_settings, setup_logger

logger = setup_logger("blackstores.routers.search")
router = APIRouter()


# ---------------------------------------------------------------------------
# Pydantic Models
# ---------------------------------------------------------------------------

class APIResponse(BaseModel):
    success: bool
    data: Any = None
    message: str = ""


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    search_type: Literal["customer", "admin"] = "customer"
    top_k: int = Field(5, ge=1, le=50)


class SearchResult(BaseModel):
    content: str
    source: str
    score: float


class DocumentIn(BaseModel):
    id: str
    content: str = Field(..., min_length=1)
    source: str = ""
    category: str = ""


class IndexRequest(BaseModel):
    documents: List[DocumentIn] = Field(..., min_length=1)


# ---------------------------------------------------------------------------
# Azure Client Helpers
# ---------------------------------------------------------------------------

def _get_embedding_client():
    """Return an Azure OpenAI client configured for embeddings."""
    settings = get_settings()
    try:
        from openai import AzureOpenAI

        client = AzureOpenAI(
            api_key=settings.azure_openai.api_key,
            api_version=settings.azure_openai.api_version,
            azure_endpoint=settings.azure_openai.endpoint,
        )
        return client
    except Exception as exc:
        logger.error("Failed to create Azure OpenAI client: %s", exc)
        raise


def _get_search_client():
    """Return an Azure AI Search client."""
    settings = get_settings()
    try:
        from azure.core.credentials import AzureKeyCredential
        from azure.search.documents import SearchClient

        client = SearchClient(
            endpoint=settings.azure_search.endpoint,
            index_name=settings.azure_search.index_name,
            credential=AzureKeyCredential(settings.azure_search.api_key),
        )
        return client
    except Exception as exc:
        logger.error("Failed to create Azure Search client: %s", exc)
        raise


def _get_search_index_client():
    """Return an Azure AI Search index client for admin operations."""
    settings = get_settings()
    try:
        from azure.core.credentials import AzureKeyCredential
        from azure.search.documents.indexes import SearchIndexClient

        client = SearchIndexClient(
            endpoint=settings.azure_search.endpoint,
            credential=AzureKeyCredential(settings.azure_search.api_key),
        )
        return client
    except Exception as exc:
        logger.error("Failed to create Azure Search index client: %s", exc)
        raise


# ---------------------------------------------------------------------------
# Embedding Helper
# ---------------------------------------------------------------------------

def _generate_embedding(text: str) -> List[float]:
    """Generate a vector embedding using Azure OpenAI text-embedding-3-small."""
    try:
        client = _get_embedding_client()
        response = client.embeddings.create(
            input=text,
            model="text-embedding-3-small",
        )
        embedding = response.data[0].embedding
        logger.debug("Embedding generated — %d dimensions.", len(embedding))
        return embedding
    except Exception as exc:
        logger.error("Embedding generation failed: %s", exc)
        return []


def _chunk_text(text: str, chunk_size: int = 500, overlap: int = 50) -> List[str]:
    """Split text into overlapping chunks for indexing."""
    if len(text) <= chunk_size:
        return [text]

    chunks: List[str] = []
    start = 0
    while start < len(text):
        end = start + chunk_size
        chunks.append(text[start:end])
        start += chunk_size - overlap

    return chunks


# ===================================================================== #
#  POST /query                                                           #
# ===================================================================== #

@router.post("/query", response_model=APIResponse)
def search_query(request: SearchRequest):
    """Semantic search over the knowledge base."""
    start = time.perf_counter()

    try:
        # Generate embedding for the query
        query_embedding = _generate_embedding(request.query)

        if not query_embedding:
            return APIResponse(
                success=False,
                message="Failed to generate query embedding.",
            )

        # Search Azure AI Search with vector query
        search_client = _get_search_client()

        from azure.search.documents.models import VectorizedQuery

        vector_query = VectorizedQuery(
            vector=query_embedding,
            k_nearest_neighbors=request.top_k,
            fields="embedding",
        )

        # Apply search type filter
        filter_expr = None
        if request.search_type == "customer":
            filter_expr = "category ne 'internal'"

        results = search_client.search(
            search_text=request.query,
            vector_queries=[vector_query],
            filter=filter_expr,
            top=request.top_k,
            select=["content", "source", "category"],
        )

        search_results: List[dict] = []
        for result in results:
            search_results.append({
                "content": result.get("content", ""),
                "source": result.get("source", ""),
                "score": round(result.get("@search.score", 0.0), 4),
            })

        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "Search completed — query='%s' type=%s results=%d (%.2f ms)",
            request.query[:50], request.search_type, len(search_results), elapsed,
        )

        return APIResponse(
            success=True,
            data={"results": search_results, "query": request.query},
            message=f"{len(search_results)} result(s) found.",
        )

    except Exception as exc:
        logger.error("Search query failed: %s", exc)
        return APIResponse(
            success=False,
            message="Search failed. Please try again later.",
        )


# ===================================================================== #
#  POST /index-documents                                                 #
# ===================================================================== #

@router.post("/index-documents", response_model=APIResponse)
def index_documents(request: IndexRequest):
    """Chunk documents, generate embeddings, and upsert to Azure AI Search."""
    start = time.perf_counter()

    try:
        search_client = _get_search_client()
        indexed_count = 0

        documents_to_upload: List[dict] = []

        for doc in request.documents:
            try:
                chunks = _chunk_text(doc.content)

                for i, chunk in enumerate(chunks):
                    embedding = _generate_embedding(chunk)
                    if not embedding:
                        logger.warning(
                            "Skipping chunk %d of doc '%s' — embedding failed.",
                            i, doc.id,
                        )
                        continue

                    chunk_id = f"{doc.id}_chunk_{i}" if len(chunks) > 1 else doc.id

                    documents_to_upload.append({
                        "id": chunk_id,
                        "content": chunk,
                        "embedding": embedding,
                        "source": doc.source,
                        "category": doc.category,
                        "indexed_at": datetime.now(timezone.utc).isoformat(),
                    })

            except Exception as exc:
                logger.error("Failed to process document '%s': %s", doc.id, exc)

        # Batch upload
        if documents_to_upload:
            try:
                result = search_client.upload_documents(documents=documents_to_upload)
                indexed_count = sum(1 for r in result if r.succeeded)
                logger.info("Batch upload — %d document(s) indexed.", indexed_count)
            except Exception as exc:
                logger.error("Batch upload to Azure Search failed: %s", exc)
                return APIResponse(
                    success=False,
                    message="Document indexing failed during upload.",
                )

        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "Indexing complete — docs=%d chunks=%d indexed=%d (%.2f ms)",
            len(request.documents), len(documents_to_upload), indexed_count, elapsed,
        )

        return APIResponse(
            success=True,
            data={
                "documents_submitted": len(request.documents),
                "chunks_created": len(documents_to_upload),
                "indexed": indexed_count,
            },
            message=f"{indexed_count} chunk(s) indexed successfully.",
        )

    except Exception as exc:
        logger.error("Index documents failed: %s", exc)
        return APIResponse(
            success=False,
            message="Document indexing failed. Please try again.",
        )


# ===================================================================== #
#  POST /answer  — RAG + LLM answer synthesis                            #
# ===================================================================== #

class AnswerRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    search_type: Literal["customer", "admin"] = "customer"


@router.post("/answer", response_model=APIResponse)
def search_answer(request: AnswerRequest):
    """
    Full RAG pipeline: search knowledge base → synthesise grounded answer.

    Returns {answer, sources, context_used} so the frontend can show a
    coherent reply instead of raw document excerpts.
    """
    start = time.perf_counter()

    try:
        # 1. Run vector + keyword search for top-3 results
        query_embedding = _generate_embedding(request.query)
        if not query_embedding:
            return APIResponse(
                success=False,
                message="Failed to generate query embedding.",
            )

        search_client = _get_search_client()

        from azure.search.documents.models import VectorizedQuery

        vector_query = VectorizedQuery(
            vector=query_embedding,
            k_nearest_neighbors=3,
            fields="embedding",
        )

        filter_expr = None
        if request.search_type == "customer":
            filter_expr = "category ne 'internal'"

        results = search_client.search(
            search_text=request.query,
            vector_queries=[vector_query],
            filter=filter_expr,
            top=3,
            select=["content", "source", "category"],
        )

        contexts = []
        sources = []
        for result in results:
            content = result.get("content", "").strip()
            source = result.get("source", "")
            if content:
                contexts.append(content)
            if source and source not in sources:
                sources.append(source)

        # If no results, return a friendly message
        if not contexts:
            return APIResponse(
                success=True,
                data={
                    "answer": (
                        "I couldn't find specific information about that in our "
                        "knowledge base. Could you rephrase your question, or "
                        "would you like me to connect you with a human agent?"
                    ),
                    "sources": [],
                    "context_used": 0,
                },
                message="No matching documents found.",
            )

        # 2. Concatenate contexts and call Azure OpenAI for synthesis
        combined_context = "\n\n---\n\n".join(contexts)

        synthesis_prompt = (
            "You are the BlackStores customer assistant. BlackStores is a "
            "dark store retail platform in Hyderabad offering 10-minute delivery.\n\n"
            "Using ONLY the information provided below, answer the customer's "
            "question in a warm, helpful and detailed way. Do NOT invent "
            "information not present in the context. If the context partially "
            "answers the question, provide what you can and note what is missing.\n\n"
            "CONTEXT:\n"
            f"{combined_context}\n\n"
            "CUSTOMER QUESTION: {query}\n\n"
            "Provide a clear, well-structured answer. Use bullet points for "
            "lists. Cite source document names naturally when relevant."
        ).format(query=request.query)

        try:
            oai_client = _get_embedding_client()
            settings = get_settings()

            completion = oai_client.chat.completions.create(
                model=settings.azure_openai.deployment,
                messages=[
                    {"role": "system", "content": "You are a helpful BlackStores customer assistant."},
                    {"role": "user", "content": synthesis_prompt},
                ],
                temperature=0.4,
                max_tokens=1024,
            )
            answer = completion.choices[0].message.content.strip()

        except Exception as synth_exc:
            logger.warning("LLM synthesis failed (%s) — returning raw context.", synth_exc)
            # Graceful fallback: return cleaned-up concatenated context
            answer = combined_context

        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info(
            "Answer synthesised — query='%s' sources=%d (%.2f ms)",
            request.query[:50], len(sources), elapsed,
        )

        return APIResponse(
            success=True,
            data={
                "answer": answer,
                "sources": sources,
                "context_used": len(contexts),
            },
            message="Answer generated.",
        )

    except Exception as exc:
        logger.error("Answer endpoint failed: %s", exc)
        return APIResponse(
            success=False,
            message="Answer generation failed.",
        )


# ===================================================================== #
#  GET /health                                                           #
# ===================================================================== #

@router.get("/health", response_model=APIResponse)
def search_health():
    """Check Azure AI Search connectivity."""
    start = time.perf_counter()

    try:
        settings = get_settings()

        if not settings.azure_search.endpoint:
            return APIResponse(
                success=True,
                data={
                    "status": "not_configured",
                    "detail": "Azure Search endpoint not set. Running in offline mode.",
                },
                message="Azure Search is not configured.",
            )

        index_client = _get_search_index_client()
        indexes = list(index_client.list_index_names())

        elapsed = round((time.perf_counter() - start) * 1000, 2)
        logger.info("Search health check passed — %d index(es) (%.2f ms)", len(indexes), elapsed)

        return APIResponse(
            success=True,
            data={
                "status": "connected",
                "endpoint": settings.azure_search.endpoint,
                "indexes_available": len(indexes),
                "target_index": settings.azure_search.index_name,
            },
            message="Azure AI Search is healthy.",
        )

    except Exception as exc:
        logger.error("Search health check failed: %s", exc)
        return APIResponse(
            success=False,
            data={"status": "error"},
            message="Azure AI Search health check failed.",
        )
