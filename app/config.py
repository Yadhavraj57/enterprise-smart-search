import os
from pathlib import Path
from dotenv import load_dotenv
 
# Resolve project root: enterprise-smart-search/
ROOT_DIR = Path(__file__).resolve().parents[1]
load_dotenv(ROOT_DIR / ".env")
 
SUPABASE_URL: str = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_KEY: str = (
    os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    or os.getenv("SUPABASE_KEY")
    or os.getenv("SUPABASE_ANON_KEY")
    or ""
).strip()
 
GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "").strip()
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "").strip()
 
AUTH_SECRET_KEY: str = (
    os.getenv("AUTH_SECRET_KEY")
    or SUPABASE_KEY
    or "enterprise-smart-search-dev-secret"
).strip()
 
SESSION_TTL_SECONDS: int = 25 * 60  # 25-minute session window matching POC 1
 
CHROMA_DIR: Path = ROOT_DIR / "chroma_smart_search"
CHROMA_COLLECTION: str = "enterprise_contracts_v1"
 
CONTRACTS_TABLE: str = "smart_search_contracts"
AUDIT_TABLE: str = "smart_search_audit_logs"
STORAGE_BUCKET: str = "original-contracts"
