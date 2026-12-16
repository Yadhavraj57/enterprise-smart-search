import re
from typing import Any, Optional
import chromadb
from chromadb.utils import embedding_functions
 
from app.config import CHROMA_DIR, CHROMA_COLLECTION
 
_client = chromadb.PersistentClient(path=str(CHROMA_DIR))
_embed_fn = embedding_functions.DefaultEmbeddingFunction()
 
_collection = _client.get_or_create_collection(
    name=CHROMA_COLLECTION,
    embedding_function=_embed_fn,
    metadata={"hnsw:space": "cosine"},
)
 
 
def _tokenize(text: str) -> set[str]:
    return {
        w for w in re.findall(r"[a-z0-9]+", (text or "").lower())
        if len(w) >= 2 and w not in {"the", "and", "for", "with", "that", "this", "are", "from", "all", "any", "shall"}
    }
 
 
def index_contract_in_chroma(contract: dict[str, Any]) -> int:
    """
    Index all clauses of a contract into ChromaDB with strict RBAC & search filter metadata
    (`access_level`, `contract_type`, `counterparty`, `effective_year`, `doc_id`, `page`).
    """
    doc_id = (contract.get("doc_id") or "").strip().upper()
    clauses = contract.get("parsed_clauses") or []
    if not doc_id or not clauses:
        return 0
 
    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict[str, Any]] = []
 
    for cl in clauses:
        sec_num = str(cl.get("section_number") or "0").strip()
        sec_title = str(cl.get("section_title") or "Clause").strip()
        clause_text = str(cl.get("text") or "").strip()
        if not clause_text:
            continue
 
        chunk_id = f"{doc_id}::sec_{sec_num}"
        searchable_text = f"[{doc_id} | {contract.get('counterparty', '')}] Section {sec_num} ({sec_title}): {clause_text}"
 
        ids.append(chunk_id)
        documents.append(searchable_text)
        metadatas.append({
            "doc_id": doc_id,
            "title": str(contract.get("title") or doc_id),
            "file_name": str(contract.get("file_name") or f"{doc_id}.docx"),
            "contract_type": str(contract.get("contract_type") or "MSA").upper(),
            "counterparty": str(contract.get("counterparty") or "Unknown"),
            "effective_year": int(contract.get("effective_year") or 2025),
            "access_level": str(contract.get("access_level") or "Standard"),
            "section_number": sec_num,
            "section_title": sec_title,
            "page": int(cl.get("page") or 1),
            "raw_text": clause_text,
        })
 
    if not ids:
        return 0
 
    _collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
    return len(ids)
 
 
def sync_repository_index(contracts: list[dict[str, Any]]) -> int:
    """Ensure all contracts in Supabase are indexed in ChromaDB."""
    total_chunks = 0
    for contract in contracts:
        total_chunks += index_contract_in_chroma(contract)
    return total_chunks
 
 
def _build_where_filter(
    allowed_access_levels: list[str],
    contract_type: Optional[str] = None,
    counterparty: Optional[str] = None,
    effective_year: Optional[int] = None,
    security_tier: Optional[str] = None,
) -> dict[str, Any]:
    """
    Build a strict ChromaDB pre-retrieval metadata `where` clause so unauthorized documents
    are mathematically excluded BEFORE vector similarity search runs.
    """
    effective_tiers = list(allowed_access_levels or ["Standard"])
    if security_tier and security_tier.upper() != "ALL":
        requested = security_tier.strip()
        # Intersect requested tier with user's allowed clearance
        effective_tiers = [t for t in effective_tiers if t.lower() == requested.lower()]
        if not effective_tiers:
            # User filtered to a tier they lack permission for -> force empty result set
            effective_tiers = ["__FORBIDDEN_TIER__"]
 
    clauses: list[dict[str, Any]] = [
        {"access_level": {"$in": effective_tiers}}
    ]
 
    if contract_type and contract_type.upper() != "ALL":
        clauses.append({"contract_type": {"$eq": contract_type.strip().upper()}})
 
    if counterparty and counterparty.upper() != "ALL":
        clauses.append({"counterparty": {"$eq": counterparty.strip()}})
 
    if effective_year and int(effective_year) > 0:
        clauses.append({"effective_year": {"$eq": int(effective_year)}})
 
    if len(clauses) == 1:
        return clauses[0]
    return {"$and": clauses}
 
 
def hybrid_permission_search(
    query: str,
    allowed_access_levels: list[str],
    contract_type: Optional[str] = None,
    counterparty: Optional[str] = None,
    effective_year: Optional[int] = None,
    security_tier: Optional[str] = None,
    top_k: int = 6,
) -> list[dict[str, Any]]:
    """
    Execute permission-aware Hybrid Search (Semantic Vector + Lexical Keyword Overlap)
    across permitted contract clauses in ChromaDB.
    """
    total_indexed = _collection.count()
    if total_indexed == 0:
        return []
 
    where_filter = _build_where_filter(
        allowed_access_levels=allowed_access_levels,
        contract_type=contract_type,
        counterparty=counterparty,
        effective_year=effective_year,
        security_tier=security_tier,
    )
 
    n_results = min(max(top_k * 2, 8), total_indexed)
    try:
        res = _collection.query(
            query_texts=[query],
            n_results=n_results,
            where=where_filter,
            include=["metadatas", "distances", "documents"],
        )
    except Exception as e:
        print(f"[WARN] ChromaDB query notice ({e})")
        return []
 
    metadatas = (res.get("metadatas") or [[]])[0]
    distances = (res.get("distances") or [[]])[0]
    if not metadatas:
        return []
 
    query_tokens = _tokenize(query)
    scored_hits: list[dict[str, Any]] = []
 
    for idx, meta in enumerate(metadatas):
        # Defense-in-depth RBAC check
        if meta.get("access_level") not in allowed_access_levels:
            continue
 
        dist = float(distances[idx]) if idx < len(distances) else 0.5
        vector_sim = max(0.0, min(1.0, 1.0 - (dist / 2.0)))
 
        clause_blob = f"{meta.get('section_title', '')} {meta.get('raw_text', '')} {meta.get('counterparty', '')}"
        doc_tokens = _tokenize(clause_blob)
        overlap = len(query_tokens & doc_tokens)
        keyword_score = (overlap / max(len(query_tokens), 1)) if query_tokens else 0.0
 
        # Hybrid score: 70% semantic vector similarity + 30% exact keyword overlap
        hybrid_score = round((0.70 * vector_sim) + (0.30 * keyword_score), 4)
 
        scored_hits.append({
            "doc_id": meta.get("doc_id"),
            "title": meta.get("title"),
            "file_name": meta.get("file_name"),
            "contract_type": meta.get("contract_type"),
            "counterparty": meta.get("counterparty"),
            "effective_year": meta.get("effective_year"),
            "access_level": meta.get("access_level"),
            "section_number": meta.get("section_number"),
            "section_title": meta.get("section_title"),
            "page": meta.get("page", 1),
            "text": meta.get("raw_text", ""),
            "vector_score": round(vector_sim, 4),
            "keyword_score": round(keyword_score, 4),
            "hybrid_score": hybrid_score,
        })
 
    scored_hits.sort(key=lambda x: x["hybrid_score"], reverse=True)
    return scored_hits[:top_k]
