import base64
import hashlib
import hmac
import json
import os
import re
import time
from typing import Any, Optional
from fastapi import Depends, Header, HTTPException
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


def _is_in_super_admin_group(email: str) -> bool:
    clean = (email or "").strip().lower()
    if not clean:
        return False
    try:
        res = (
            _supabase.table("super_admin_group")
            .select("email")
            .ilike("email", clean)
            .limit(1)
            .execute()
        )
        return bool(res.data)
    except Exception as e:
        print(f"[WARN] Could not query public.super_admin_group ({e})")
        return False


def _build_user_profile(user_row: dict[str, Any]) -> dict[str, Any]:
    email = (user_row.get("email") or "").strip().lower()
    is_super_admin = _is_in_super_admin_group(email)
    is_admin = True if is_super_admin else _is_in_admin_group(email)

    if is_super_admin:
        return {
            "email": email,
            "full_name": user_row.get("full_name") or email.split("@")[0].replace(".", " ").title(),
            "department": user_row.get("department") or "System Governance",
            "role": "super_admin",
            "role_label": "Super Admin",
            "is_admin": True,
            "is_super_admin": True,
            "allowed_access_levels": ["Standard", "Confidential", "Restricted"],
            "can_upload_contracts": True,
            "can_manage_admins": True,
        }

    if is_admin:
        return {
            "email": email,
            "full_name": user_row.get("full_name") or email.split("@")[0].replace(".", " ").title(),
            "department": user_row.get("department") or "Legal & Executive",
            "role": "admin_group",
            "role_label": "Admin Group",
            "is_admin": True,
            "is_super_admin": False,
            "allowed_access_levels": ["Standard", "Confidential", "Restricted"],
            "can_upload_contracts": True,
            "can_manage_admins": False,
        }

    return {
        "email": email,
        "full_name": user_row.get("full_name") or email.split("@")[0].replace(".", " ").title(),
        "department": user_row.get("department") or "Procurement & Operations",
        "role": "common_user",
        "role_label": "Common Login",
        "is_admin": False,
        "is_super_admin": False,
        "allowed_access_levels": ["Standard"],
        "can_upload_contracts": False,
        "can_manage_admins": False,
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


def require_super_admin(user: dict[str, Any] = Depends(get_current_user)) -> dict[str, Any]:
    """Strict server-side guard: blocks Common Users and regular Admins (403)."""
    if not user.get("is_super_admin"):
        raise HTTPException(
            status_code=403,
            detail="Permission Denied: Only Super Admins can add, promote, or manage admins.",
        )
    return user


def list_all_users_with_roles() -> list[dict[str, Any]]:
    users_res = _supabase.table("app_users").select("email, full_name, department").execute()
    admins_res = _supabase.table("admin_group").select("email").execute()
    supers_res = _supabase.table("super_admin_group").select("email").execute()

    admin_set = {(r.get("email") or "").strip().lower() for r in (admins_res.data or [])}
    super_set = {(r.get("email") or "").strip().lower() for r in (supers_res.data or [])}

    directory: list[dict[str, Any]] = []
    for row in (users_res.data or []):
        em = (row.get("email") or "").strip().lower()
        if not em:
            continue
        is_sa = em in super_set
        is_adm = is_sa or (em in admin_set)
        directory.append({
            "email": em,
            "full_name": row.get("full_name") or em.split("@")[0].replace(".", " ").title(),
            "department": row.get("department") or "General",
            "role": "super_admin" if is_sa else ("admin_group" if is_adm else "common_user"),
            "role_label": "Super Admin" if is_sa else ("Admin Group" if is_adm else "Common Login"),
            "is_super_admin": is_sa,
            "is_admin": is_adm,
        })

    role_rank = {"super_admin": 0, "admin_group": 1, "common_user": 2}
    directory.sort(key=lambda u: (role_rank.get(u["role"], 3), u["email"]))
    return directory


def promote_user_to_admin(target_email: str) -> dict[str, Any]:
    clean_email = (target_email or "").strip().lower()
    if not EMAIL_REGEX.match(clean_email):
        raise HTTPException(status_code=400, detail="Please provide a valid email address.")

    user_res = _supabase.table("app_users").select("*").ilike("email", clean_email).limit(1).execute()
    if not user_res.data:
        raise HTTPException(status_code=404, detail=f"User '{clean_email}' does not exist.")

    if _is_in_super_admin_group(clean_email):
        raise HTTPException(status_code=400, detail="User is already a Super Admin.")
    if _is_in_admin_group(clean_email):
        raise HTTPException(status_code=409, detail="User is already in the Admin Group.")

    _supabase.table("admin_group").upsert({"email": clean_email}, on_conflict="email").execute()
    return _build_user_profile(user_res.data[0])


def add_new_admin_user(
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

    existing = _supabase.table("app_users").select("email").ilike("email", clean_email).limit(1).execute()
    if existing.data:
        raise HTTPException(
            status_code=409,
            detail="Account already exists. Use 'Promote to Admin' in the user directory instead.",
        )

    resolved_name = (full_name or "").strip() or clean_email.split("@")[0].replace(".", " ").title()
    resolved_dept = (department or "").strip() or "Legal & Executive"
    insert_row = {
        "email": clean_email,
        "password_hash": _hash_password(password),
        "full_name": resolved_name,
        "department": resolved_dept,
    }
    _supabase.table("app_users").insert(insert_row).execute()
    _supabase.table("admin_group").upsert({"email": clean_email}, on_conflict="email").execute()
    return _build_user_profile(insert_row)


def demote_admin_to_common(target_email: str, actor_email: str) -> dict[str, Any]:
    clean_email = (target_email or "").strip().lower()
    if clean_email == (actor_email or "").strip().lower():
        raise HTTPException(status_code=400, detail="You cannot modify your own role.")
    if _is_in_super_admin_group(clean_email):
        raise HTTPException(status_code=403, detail="Cannot demote a Super Admin.")
    if not _is_in_admin_group(clean_email):
        raise HTTPException(status_code=400, detail="User is not currently in the Admin Group.")

    _supabase.table("admin_group").delete().ilike("email", clean_email).execute()
    user_res = _supabase.table("app_users").select("*").ilike("email", clean_email).limit(1).execute()
    if not user_res.data:
        raise HTTPException(status_code=404, detail="User account not found.")
    return _build_user_profile(user_res.data[0])
