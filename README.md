# Enterprise Contract Intelligence & Smart Search (POC 2)
 
Permission-aware contract discovery and cited legal research assistant built with **FastAPI**, **ChromaDB**, **Docling**, **Google Gemini 2.5 Flash** (with **Groq Llama 3.3 70B** fallback), **Supabase**, and **React (Vite)**.
 
## Key Features
- **Pre-Retrieval Role-Based Access Control (RBAC):** Enforces clearance tiers (`Standard`, `Confidential`, `Restricted`) inside ChromaDB metadata `where` filters before vector similarity search runs.
- **Structure-Aware Clause Chunking:** Segments `.docx` and `.pdf` agreements along numbered legal sections (`1.1`, `3.1`, `4.2`) via Docling with `python-docx` and `pypdf` fallbacks.
- **Weighted Hybrid Retrieval:** Combines 70% semantic vector similarity (`all-MiniLM-L6-v2`) with 30% lexical keyword overlap.
- **Interactive Citation Verification:** Clickable `[1]` and `[2]` inline citations scroll a split-screen Document Previewer directly to the highlighted source clause.
- **Governance & Brief Export:** Logs queries and cited sources to Supabase (`smart_search_audit_logs`) and exports formatted `.docx` Research Briefs.
 
## Local Setup & Launch
 
1. **Create `.env` in the repository root:**
   ```env
   SUPABASE_URL=[https://your-project-ref.supabase.co](https://your-project-ref.supabase.co)
   SUPABASE_SERVICE_ROLE_KEY=your-service-role-key
   GEMINI_API_KEY=your-gemini-api-key
   GROQ_API_KEY=your-groq-api-key
   AUTH_SECRET_KEY=your-session-signing-secret
   ```
 
2. **Install Python dependencies and seed sample contracts:**
   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   pip install -r requirements.txt
   python seed_idea4_contracts.py
   ```
 
3. **Install frontend dependencies:**
   ```powershell
   cd frontend
   npm install
   cd ..
   ```
 
4. **Start backend (`127.0.0.1:8002`) and frontend (`127.0.0.1:5174`):**
   ```powershell
   .\start.ps1
   ```
