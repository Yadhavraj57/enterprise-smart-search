import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import re
import uuid
import tempfile
from typing import Optional, Any
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel

from app.rbac import (
    verify_user_credentials,
    register_user_account,
    issue_session_token,
    get_current_user,
    check_contract_access,
    require_super_admin,
    list_all_users_with_roles,
    promote_user_to_admin,
    add_new_admin_user,
    demote_admin_to_common,
)
from app.storage_audit import (
    list_all_smart_contracts,
    get_smart_contract,
    upsert_smart_contract,
    upload_contract_to_bucket,
    save_search_audit_log,
    list_search_audit_logs,
    normalize_access_level,
)
from app.parser import extract_contract_clauses
from app.brief_export import build_research_brief_docx
from agents.search_index import (
    index_contract_in_chroma,
    sync_repository_index,
    hybrid_permission_search,
)
from agents.rag_agent import synthesize_grounded_answer

SERVER_BOOT_ID = uuid.uuid4().hex
MAX_UPLOAD_BYTES = 15 * 1024 * 1024
ALLOWED_EXTENSIONS = {".docx", ".pdf"}
ALLOWED_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "http://localhost:5174",
    "http://127.0.0.1:5174",
]

app = FastAPI(title="Idea 4: Enterprise Contract Intelligence & Smart Search API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=ALLOWED_ORIGINS,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)


class LoginRequest(BaseModel):
    email: str
    password: str


class RegisterRequest(BaseModel):
    email: str
    password: str
    full_name: Optional[str] = ""
    department: Optional[str] = ""


class SmartSearchRequest(BaseModel):
    query: str
    contract_type: Optional[str] = "ALL"
    counterparty: Optional[str] = "ALL"
    effective_year: Optional[int] = None
    security_tier: Optional[str] = "ALL"
    top_k: int = 6


class ExportBriefRequest(BaseModel):
    query: str
    answer: str
    citations: list[dict[str, Any]]
    applied_filters: dict[str, Any] = {}
    accessible_count: int = 0


class AdminEmailRequest(BaseModel):
    email: str


class CreateAdminRequest(BaseModel):
    email: str
    password: str
    full_name: Optional[str] = ""
    department: Optional[str] = ""


def _get_permitted_contracts(user: dict[str, Any]) -> list[dict[str, Any]]:
    allowed = set(user.get("allowed_access_levels") or ["Standard"])
    all_docs = list_all_smart_contracts()
    return [c for c in all_docs if (c.get("access_level") or "Standard") in allowed]


def _build_filter_facets(permitted_contracts: list[dict[str, Any]], user: dict[str, Any]) -> dict[str, Any]:
    types = sorted({(c.get("contract_type") or "MSA").upper() for c in permitted_contracts})
    counterparties = sorted({c.get("counterparty") for c in permitted_contracts if c.get("counterparty")})
    years = sorted({int(c.get("effective_year")) for c in permitted_contracts if c.get("effective_year")}, reverse=True)
    tiers = list(user.get("allowed_access_levels") or ["Standard"])
    return {
        "contract_types": types,
        "counterparties": counterparties,
        "effective_years": years,
        "security_tiers": tiers,
    }


@app.on_event("startup")
def startup_sync_chroma() -> None:
    try:
        contracts = list_all_smart_contracts()
        chunks = sync_repository_index(contracts)
        print(f"[STARTUP] Indexed {chunks} clause chunk(s) across {len(contracts)} contract(s) in ChromaDB.")
    except Exception as e:
        print(f"[WARN] Startup ChromaDB sync notice: {e}")


@app.get("/health")
def health():
    return {
        "status": "ok",
        "service": "enterprise-smart-search",
        "port": 8002,
        "boot_id": SERVER_BOOT_ID,
    }


@app.post("/api/auth/login")
def login_user(req: LoginRequest):
    profile = verify_user_credentials(req.email, req.password)
    permitted = _get_permitted_contracts(profile)
    return {
        "user": profile,
        "contracts": permitted,
        "total_accessible": len(permitted),
        "filter_options": _build_filter_facets(permitted, profile),
        "session_token": issue_session_token(profile["email"]),
        "boot_id": SERVER_BOOT_ID,
    }


@app.post("/api/auth/register")
def register_user(req: RegisterRequest):
    profile = register_user_account(
        email=req.email,
        password=req.password,
        full_name=req.full_name,
        department=req.department,
    )
    permitted = _get_permitted_contracts(profile)
    return {
        "user": profile,
        "contracts": permitted,
        "total_accessible": len(permitted),
        "filter_options": _build_filter_facets(permitted, profile),
        "session_token": issue_session_token(profile["email"]),
        "boot_id": SERVER_BOOT_ID,
    }


@app.get("/api/contracts")
def get_accessible_contracts(user: dict = Depends(get_current_user)):
    permitted = _get_permitted_contracts(user)
    return {
        "contracts": permitted,
        "total_accessible": len(permitted),
        "filter_options": _build_filter_facets(permitted, user),
        "user": user,
        "boot_id": SERVER_BOOT_ID,
    }


@app.get("/api/contracts/{doc_id}")
def get_contract_detail(doc_id: str, user: dict = Depends(get_current_user)):
    contract = get_smart_contract(doc_id)
    if not contract:
        raise HTTPException(status_code=404, detail=f"Contract '{doc_id}' not found.")
    check_contract_access(user, contract)
    return {"contract": contract}


@app.post("/api/contracts/upload")
def upload_and_index_contract(
    doc_id: str = Form(...),
    title: str = Form(...),
    contract_type: str = Form("MSA"),
    counterparty: str = Form(""),
    effective_year: int = Form(2025),
    access_level: str = Form("Standard"),
    contract_file: UploadFile = File(...),
    user: dict = Depends(get_current_user),
):
    if not user.get("can_upload_contracts"):
        raise HTTPException(
            status_code=403,
            detail="Permission Denied: Uploading & indexing new repository contracts is restricted to Admin Group members.",
        )

    clean_name = Path(contract_file.filename or "").name.strip()
    if not clean_name or ".." in clean_name:
        raise HTTPException(status_code=400, detail="Invalid contract filename.")

    ext = Path(clean_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status_code=400, detail="Only .docx and .pdf files are supported.")

    data = contract_file.file.read()
    if not data:
        raise HTTPException(status_code=400, detail="Uploaded contract file is empty.")
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(status_code=400, detail="Contract file exceeds the 15 MB size limit.")

    clean_doc_id = re.sub(r"[^A-Za-z0-9._-]+", "-", doc_id.strip().upper())
    if not clean_doc_id:
        raise HTTPException(status_code=400, detail="Contract ID is required.")

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp) / clean_name
        tmp_path.write_bytes(data)
        clauses = extract_contract_clauses(str(tmp_path))
        if not clauses:
            raise HTTPException(
                status_code=400,
                detail=f"No structured clauses could be extracted from '{clean_name}'.",
            )

    storage_path = upload_contract_to_bucket(clean_name, data)
    norm_tier = normalize_access_level(access_level)

    record = upsert_smart_contract({
        "doc_id": clean_doc_id,
        "title": title.strip() or Path(clean_name).stem,
        "file_name": clean_name,
        "storage_path": storage_path,
        "parsed_clauses": clauses,
        "contract_type": (contract_type or "MSA").strip().upper(),
        "counterparty": (counterparty or "Enterprise Counterparty").strip(),
        "effective_year": int(effective_year or 2025),
        "access_level": norm_tier,
    })

    indexed_count = index_contract_in_chroma(record)
    permitted = _get_permitted_contracts(user)

    return {
        "status": "indexed",
        "contract": record,
        "indexed_chunks": indexed_count,
        "contracts": permitted,
        "total_accessible": len(permitted),
        "filter_options": _build_filter_facets(permitted, user),
    }


@app.post("/api/search")
def run_smart_search(req: SmartSearchRequest, user: dict = Depends(get_current_user)):
    clean_query = (req.query or "").strip()
    if not clean_query:
        raise HTTPException(status_code=400, detail="Please enter a search query.")

    allowed_levels = list(user.get("allowed_access_levels") or ["Standard"])
    permitted_contracts = _get_permitted_contracts(user)
    accessible_ids = [c["doc_id"] for c in permitted_contracts]

    # Ensure ChromaDB has latest repository records before querying
    sync_repository_index(permitted_contracts)

    hits = hybrid_permission_search(
        query=clean_query,
        allowed_access_levels=allowed_levels,
        contract_type=req.contract_type,
        counterparty=req.counterparty,
        effective_year=req.effective_year,
        security_tier=req.security_tier,
        top_k=max(1, min(req.top_k, 12)),
    )

    rag_result = synthesize_grounded_answer(clean_query, hits)

    applied_filters = {
        "contract_type": req.contract_type or "ALL",
        "counterparty": req.counterparty or "ALL",
        "effective_year": req.effective_year or "ALL",
        "security_tier": req.security_tier or "ALL",
    }

    cited_summary = [
        {
            "citation_index": c["citation_index"],
            "doc_id": c["doc_id"],
            "section_number": c["section_number"],
            "access_level": c["access_level"],
        }
        for c in rag_result["citations"]
    ]

    save_search_audit_log({
        "user_email": user["email"],
        "user_role": user["role"],
        "query_text": clean_query,
        "applied_filters": applied_filters,
        "allowed_access_levels": allowed_levels,
        "accessible_doc_ids": accessible_ids,
        "cited_sources": cited_summary,
        "answer_preview": rag_result["answer"][:500],
    })

    return {
        "query": clean_query,
        "answer": rag_result["answer"],
        "provider_used": rag_result["provider_used"],
        "citations": rag_result["citations"],
        "accessible_contract_count": len(permitted_contracts),
        "applied_filters": applied_filters,
        "user": user,
    }


@app.get("/api/search/audit-logs")
def get_search_audit_logs(user: dict = Depends(get_current_user)):
    logs = list_search_audit_logs(user=user, limit=60)
    return {
        "logs": logs,
        "is_admin": bool(user.get("is_admin")),
    }


@app.post("/api/search/export-brief")
def export_search_brief(req: ExportBriefRequest, user: dict = Depends(get_current_user)):
    if not (req.query or "").strip():
        raise HTTPException(status_code=400, detail="Query is required to export a Research Brief.")

    docx_bytes = build_research_brief_docx(
        query=req.query,
        answer=req.answer,
        citations=req.citations,
        applied_filters=req.applied_filters,
        user=user,
        accessible_count=req.accessible_count,
    )

    return Response(
        content=docx_bytes,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={
            "Content-Disposition": 'attachment; filename="Smart_Search_Research_Brief.docx"',
        },
    )


@app.get("/api/super-admin/users")
def super_admin_list_users(user: dict = Depends(require_super_admin)):
    return {"users": list_all_users_with_roles()}


@app.post("/api/super-admin/admins/promote")
def super_admin_promote_user(req: AdminEmailRequest, user: dict = Depends(require_super_admin)):
    promoted = promote_user_to_admin(req.email)
    return {
        "status": "promoted",
        "user": promoted,
        "users": list_all_users_with_roles(),
    }


@app.post("/api/super-admin/admins/create")
def super_admin_create_admin(req: CreateAdminRequest, user: dict = Depends(require_super_admin)):
    created = add_new_admin_user(
        email=req.email,
        password=req.password,
        full_name=req.full_name,
        department=req.department,
    )
    return {
        "status": "created",
        "user": created,
        "users": list_all_users_with_roles(),
    }


@app.post("/api/super-admin/admins/demote")
def super_admin_demote_admin(req: AdminEmailRequest, user: dict = Depends(require_super_admin)):
    demoted = demote_admin_to_common(req.email, actor_email=user["email"])
    return {
        "status": "demoted",
        "user": demoted,
        "users": list_all_users_with_roles(),
    }
