import uuid
from fastembed import SparseTextEmbedding
from langchain_openai import OpenAIEmbeddings
from qdrant_client import QdrantClient, models
from hireflow.app.config import settings

# 1. Connect to Qdrant (local Docker or Qdrant Cloud)
qdrant = QdrantClient(
    url=settings.qdrant_url,
    api_key=settings.qdrant_api_key or None,
)

# 2. Dense Embedding Model (captures semantic meaning: "event streaming" ≈ "Kafka")
embeddings_client = OpenAIEmbeddings(
    model=settings.embedding_model,
    api_key=settings.llm_api_key,
    base_url=settings.llm_base_url,
)

# Extra rubric rules typed into the UI / sent as `rubric_chunks` are stored under this source
# name and scoped to the workflow thread that added them (see build_retrieval_filter).
INLINE_RUBRIC_SOURCE = "inline_rubric.md"
_CHUNK_ID_NAMESPACE = uuid.UUID("6f1c2a8e-2b7d-4c1e-9a55-3d0f6b1e7c42")


def chunk_point_id(job_id: str, source_name: str, text: str, thread_id: str | None = None) -> str:
    """Deterministic Qdrant point ID: re-ingesting the same chunk overwrites it instead of
    creating a duplicate (e.g. a retried /workflows/start with the same extra rules)."""
    key = f"{job_id}|{thread_id or ''}|{source_name}|{text.strip()}"
    return str(uuid.uuid5(_CHUNK_ID_NAMESPACE, key))


def build_retrieval_filter(job_id: str, thread_id: str | None = None) -> models.Filter:
    """Tenant isolation by job_id, plus: inline (per-run) rules are only visible to the
    thread that added them. Shared policy docs stay visible to every run."""
    if thread_id:
        hide_other_runs_rules = models.Filter(
            must=[models.FieldCondition(key="source_name", match=models.MatchValue(value=INLINE_RUBRIC_SOURCE))],
            must_not=[models.FieldCondition(key="thread_id", match=models.MatchValue(value=thread_id))],
        )
    else:
        hide_other_runs_rules = models.FieldCondition(
            key="source_name", match=models.MatchValue(value=INLINE_RUBRIC_SOURCE)
        )
    return models.Filter(
        must=[models.FieldCondition(key="job_id", match=models.MatchValue(value=job_id))],
        must_not=[hide_other_runs_rules],
    )


# 3. Sparse BM25 Model (runs locally via FastEmbed, zero API cost)
# Captures exact keyword/acronym matches like "RUBRIC-BE-004" or "Quarkus"
bm25_model = SparseTextEmbedding(model_name="Qdrant/bm25")


def init_rag_db() -> None:
    """
    Idempotently creates the Qdrant collection with TWO named vector spaces:
    - 'dense': 1536-dim float vectors compared via Cosine Similarity
    - 'sparse': BM25 token-weight vectors with IDF (Inverse Document Frequency) weighting
    Also creates a payload index on 'job_id' so filtering is O(1) fast.
    """
    if not qdrant.collection_exists(settings.qdrant_collection):
        qdrant.create_collection(
            collection_name=settings.qdrant_collection,
            vectors_config={
                "dense": models.VectorParams(
                    size=1536,  # Must match text-embedding-3-small output dimension
                    distance=models.Distance.COSINE,
                )
            },
            sparse_vectors_config={
                "sparse": models.SparseVectorParams(
                    modifier=models.Modifier.IDF  # Enables true BM25 rare-word boosting
                )
            },
        )
    # Keyword payload indexes keep the job_id / per-run-rule filters fast (idempotent)
    for field in ("job_id", "source_name", "thread_id"):
        qdrant.create_payload_index(
            collection_name=settings.qdrant_collection,
            field_name=field,
            field_schema=models.PayloadSchemaType.KEYWORD,
        )


def delete_job_chunks(job_id: str) -> None:
    """Deletes old chunks for a job_id before re-ingesting so we never create duplicates."""
    qdrant.delete(
        collection_name=settings.qdrant_collection,
        points_selector=models.FilterSelector(
            filter=models.Filter(
                must=[models.FieldCondition(key="job_id", match=models.MatchValue(value=job_id))]
            )
        ),
    )


def ingest_rubric(job_id: str, source_name: str, chunks: list[str], thread_id: str | None = None) -> None:
    """
    Converts text chunks into BOTH dense and sparse vectors and upserts them into Qdrant.
    Each chunk gets a deterministic UUID (its verifiable `chunk_id` for citations), so
    re-ingesting the same text updates it in place. `thread_id` scopes per-run rules.
    """
    chunks = list(dict.fromkeys(c.strip() for c in chunks if c.strip()))  # drop blanks/duplicates
    if not chunks:
        return

    # Batch-embed all chunks in one API call (faster and cheaper than a loop)
    dense_vecs = embeddings_client.embed_documents(chunks)
    sparse_vecs = list(bm25_model.embed(chunks))

    points = [
        models.PointStruct(
            id=chunk_point_id(job_id, source_name, text, thread_id),
            vector={
                "dense": d_vec,
                "sparse": models.SparseVector(
                    indices=s_vec.indices.tolist(),
                    values=s_vec.values.tolist(),
                ),
            },
            payload={
                "job_id": job_id,
                "doc_type": "rubric",
                "source_name": source_name,
                "content": text,
                **({"thread_id": thread_id} if thread_id else {}),
            },
        )
        for text, d_vec, s_vec in zip(chunks, dense_vecs, sparse_vecs)
    ]

    qdrant.upsert(collection_name=settings.qdrant_collection, points=points)


def hybrid_retrieve(job_id: str, query: str, top_k: int = 4, thread_id: str | None = None) -> list[dict]:
    """
    Executes Hybrid Search inside Qdrant:
    1. Prefetch top-15 chunks using Dense (semantic) search.
    2. Prefetch top-15 chunks using Sparse (BM25 keyword) search.
    3. Merge both ranked lists using Reciprocal Rank Fusion (RRF):
       RRF_score = 1/(60 + rank_dense) + 1/(60 + rank_sparse)
    4. Return the top_k highest-scoring chunks with their exact chunk_id.
    """
    dense_query = embeddings_client.embed_query(query)
    sparse_raw = next(bm25_model.query_embed(query))
    sparse_query = models.SparseVector(
        indices=sparse_raw.indices.tolist(),
        values=sparse_raw.values.tolist(),
    )

    # Strict tenant/role isolation by job_id; per-run extra rules only for their own thread
    job_filter = build_retrieval_filter(job_id, thread_id)

    response = qdrant.query_points(
        collection_name=settings.qdrant_collection,
        prefetch=[
            models.Prefetch(query=dense_query, using="dense", filter=job_filter, limit=15),
            models.Prefetch(query=sparse_query, using="sparse", filter=job_filter, limit=15),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=top_k,
        with_payload=True,
    )

    return [
        {
            "chunk_id": str(pt.id),
            "source_name": pt.payload["source_name"],
            "content": pt.payload["content"],
            "rrf_score": pt.score,
        }
        for pt in response.points
    ]
