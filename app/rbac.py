import base64
import hashlib
import hmac
import json
import os
import re
import time
from typing import Any, Optional
from fastapi import Header, HTTPException
from supabase import create_client
 
from app.config import SUPABASE_URL, SUPABASE_KEY, AUTH_SECRET_KEY, SESSION_TTL_SECONDS
 
if not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError("Missing SUPABASE_URL or SUPABASE_KEY in .env")
 
_supabase = create_client(SUPABASE_URL, SUPABASE_KEY)
 
PBKDF2_ITERATIONS = 120_000
EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
 
 
def _hash_password(password: str, salt_bytes: Optional[bytes] = None) -> str:
    salt = salt_bytes or os.urandom(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt.hex()}${dk.hex()}"
 
 
def _verify_password(plain_password: str, stored_hash: str) -> bool:
    if not plain_password or not stored_hash:
        return False
    parts = stored_hash.split("$")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        return False
    try:
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        expected_hex = parts[3]
        dk = hashlib.pbkdf2_hmac("sha256", plain_password.encode("utf-8"), salt, iterations)
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False
 
 
def _is_in_admin_group(email: str) -> bool:
    clean = (email or "").strip().lower()
    if not clean:
        return False
    try:
        res = (
            _supabase.table("admin_group")
            .select("email")
            .ilike("email", clean)
            .limit(1)
            .execute()
        )
        return bool(res.data)
    except Exception as e:
        print(f"[WARN] Could not query public.admin_group ({e})")
        return False
 
 
def _build_user_profile(user_row: dict[str, Any]) -> dict[str, Any]:
    email = (user_row.get("email") or "").strip().lower()
    is_admin = _is_in_admin_group(email)
 
    if is_admin:
        return {
            "email": email,
            "full_name": user_row.get("full_name") or email.split("@")[0].replace(".", " ").title(),
            "department": user_row.get("department") or "Legal & Executive",
            "role": "admin_group",
            "role_label": "Admin Group",
            "is_admin": True,
            "allowed_access_levels": ["Standard", "Confidential", "Restricted"],
            "can_upload_contracts": True,
        }
 
    return {
        "email": email,
        "full_name": user_row.get("full_name") or email.split("@")[0].replace(".", " ").title(),
        "department": user_row.get("department") or "Procurement & Operations",
        "role": "common_user",
        "role_label": "Common Login",
        "is_admin": False,
        "allowed_access_levels": ["Standard"],
        "can_upload_contracts": False,
    }
 
 
def verify_user_credentials(email: str, password: str) -> dict[str, Any]:
    clean_email = (email or "").strip().lower()
    if not EMAIL_REGEX.match(clean_email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if not password:
        raise HTTPException(status_code=400, detail="Password is required.")
 
    res = (
        _supabase.table("app_users")
        .select("*")
        .ilike("email", clean_email)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=401, detail="Invalid email or password.")
 
    user_row = res.data[0]
    if not _verify_password(password, user_row.get("password_hash", "")):
        raise HTTPException(status_code=401, detail="Invalid email or password.")
 
    return _build_user_profile(user_row)
 
 
def register_user_account(
    email: str,
    password: str,
    full_name: Optional[str] = "",
    department: Optional[str] = "",
) -> dict[str, Any]:
    clean_email = (email or "").strip().lower()
    if not EMAIL_REGEX.match(clean_email):
        raise HTTPException(status_code=400, detail="Please enter a valid email address.")
    if len(password or "") < 8 or not re.search(r"[A-Za-z]", password) or not re.search(r"\d", password):
        raise HTTPException(
            status_code=400,
            detail="Password must be at least 8 characters and include both letters and numbers.",
        )
 
    existing = (
        _supabase.table("app_users")
        .select("email")
        .ilike("email", clean_email)
        .limit(1)
        .execute()
    )
    if existing.data:
        raise HTTPException(status_code=409, detail="An account with this email already exists.")
 
    resolved_name = (full_name or "").strip() or clean_email.split("@")[0].replace(".", " ").title()
    resolved_dept = (department or "").strip() or "General"
    pwd_hash = _hash_password(password)
 
    insert_row = {
        "email": clean_email,
        "password_hash": pwd_hash,
        "full_name": resolved_name,
        "department": resolved_dept,
    }
    _supabase.table("app_users").insert(insert_row).execute()
    return _build_user_profile(insert_row)
 
 
def issue_session_token(email: str) -> str:
    clean_email = (email or "").strip().lower()
    exp = int(time.time()) + SESSION_TTL_SECONDS
    payload = json.dumps({"email": clean_email, "exp": exp}, separators=(",", ":")).encode("utf-8")
    b64_payload = base64.urlsafe_b64encode(payload).decode("ascii")
    sig = hmac.new(AUTH_SECRET_KEY.encode("utf-8"), b64_payload.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{b64_payload}.{sig}"
 
 
def verify_session_token(token: str) -> dict[str, Any]:
    if not token or "." not in token:
        raise HTTPException(status_code=401, detail="Missing or malformed session token.")
    b64_payload, provided_sig = token.split(".", 1)
    expected_sig = hmac.new(
        AUTH_SECRET_KEY.encode("utf-8"), b64_payload.encode("ascii"), hashlib.sha256
    ).hexdigest()
    if not hmac.compare_digest(provided_sig, expected_sig):
        raise HTTPException(status_code=401, detail="Invalid session token signature.")
    try:
        raw = base64.urlsafe_b64decode(b64_payload.encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
    except Exception:
        raise HTTPException(status_code=401, detail="Corrupted session token.")
 
    if int(time.time()) >= int(data.get("exp", 0)):
        raise HTTPException(status_code=401, detail="Session expired. Please sign in again.")
    return data
 
 
def get_current_user(
    x_user_email: Optional[str] = Header(None, alias="X-User-Email"),
    x_session_token: Optional[str] = Header(None, alias="X-Session-Token"),
) -> dict[str, Any]:
    if not x_user_email or not x_session_token:
        raise HTTPException(status_code=401, detail="Authentication headers missing. Please sign in.")
    token_data = verify_session_token(x_session_token)
    clean_email = x_user_email.strip().lower()
    if token_data.get("email") != clean_email:
        raise HTTPException(status_code=401, detail="Session token does not match active user.")
 
    res = (
        _supabase.table("app_users")
        .select("*")
        .ilike("email", clean_email)
        .limit(1)
        .execute()
    )
    if not res.data:
        raise HTTPException(status_code=401, detail="User account no longer exists.")
    return _build_user_profile(res.data[0])
 
 
def check_contract_access(user: dict[str, Any], contract: dict[str, Any]) -> None:
    lvl = (contract.get("access_level") or "Standard").strip()
    if lvl not in user.get("allowed_access_levels", ["Standard"]):
        raise HTTPException(
            status_code=403,
            detail=f"Access Denied: Contract '{contract.get('doc_id')}' requires '{lvl}' clearance.",
        )
