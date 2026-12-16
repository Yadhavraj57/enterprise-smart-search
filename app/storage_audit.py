from typing import Any, Optional
from supabase import create_client
from app.config import SUPABASE_URL, SUPABASE_KEY, CONTRACTS_TABLE, AUDIT_TABLE, STORAGE_BUCKET
 
if not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError("Missing SUPABASE_URL or SUPABASE_KEY in .env")
 
supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
 
 
def normalize_access_level(raw: Optional[str]) -> str:
    val = (raw or "").strip().lower()
    if val in {"confidential"}:
        return "Confidential"
    if val in {"restricted", "highly confidential", "secret"}:
        return "Restricted"
    return "Standard"
 
 
def list_all_smart_contracts() -> list[dict[str, Any]]:
    try:
        res = supabase.table(CONTRACTS_TABLE).select("*").order("doc_id").execute()
        rows = res.data or []
        return [{**r, "access_level": normalize_access_level(r.get("access_level"))} for r in rows]
    except Exception as e:
        print(f"[WARN] Could not list {CONTRACTS_TABLE} ({e})")
        return []
 
 
def get_smart_contract(doc_id: str) -> Optional[dict[str, Any]]:
    clean_id = (doc_id or "").strip().upper()
    if not clean_id:
        return None
    try:
        res = (
            supabase.table(CONTRACTS_TABLE)
            .select("*")
            .eq("doc_id", clean_id)
            .limit(1)
            .execute()
        )
        if res.data:
            row = res.data[0]
            return {**row, "access_level": normalize_access_level(row.get("access_level"))}
    except Exception as e:
        print(f"[WARN] Could not fetch {clean_id} from {CONTRACTS_TABLE} ({e})")
    return None
 
 
def upsert_smart_contract(record: dict[str, Any]) -> dict[str, Any]:
    payload = {
        **record,
        "access_level": normalize_access_level(record.get("access_level")),
    }
    res = supabase.table(CONTRACTS_TABLE).upsert(payload, on_conflict="doc_id").execute()
    return (res.data or [payload])[0]
 
 
def upload_contract_to_bucket(file_name: str, file_bytes: bytes) -> str:
    storage_path = f"smart-search/{file_name}"
    content_type = (
        "application/pdf"
        if file_name.lower().endswith(".pdf")
        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )
    try:
        supabase.storage.from_(STORAGE_BUCKET).upload(
            path=storage_path,
            file=file_bytes,
            file_options={"content-type": content_type, "upsert": "true"},
        )
    except Exception as e:
        print(f"[WARN] Storage upload notice for {storage_path}: {e}")
    return storage_path
 
 
def save_search_audit_log(payload: dict[str, Any]) -> dict[str, Any]:
    try:
        res = supabase.table(AUDIT_TABLE).insert(payload).execute()
        return (res.data or [payload])[0]
    except Exception as e:
        print(f"[WARN] Could not insert into {AUDIT_TABLE} ({e})")
        return payload
 
 
def list_search_audit_logs(user: dict[str, Any], limit: int = 50) -> list[dict[str, Any]]:
    try:
        q = supabase.table(AUDIT_TABLE).select("*").order("created_at", desc=True).limit(limit)
        if not user.get("is_admin"):
            q = q.eq("user_email", user["email"])
        res = q.execute()
        return res.data or []
    except Exception as e:
        print(f"[WARN] Could not read {AUDIT_TABLE} ({e})")
        return []
