import os
import io
from pathlib import Path
from dotenv import load_dotenv
from supabase import create_client
import docx

# Resolve project root whether this script is run from root or backend/
SCRIPT_DIR = Path(__file__).resolve().parent
ROOT_DIR = SCRIPT_DIR.parent if SCRIPT_DIR.name.lower() == "backend" else SCRIPT_DIR

load_dotenv(ROOT_DIR / ".env")
if not os.getenv("SUPABASE_URL"):
    load_dotenv(SCRIPT_DIR / ".env")

SUPABASE_URL = os.getenv("SUPABASE_URL", "").strip()
SUPABASE_KEY = (
    os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    or os.getenv("SUPABASE_KEY")
    or os.getenv("SUPABASE_ANON_KEY")
    or ""
).strip()

if not SUPABASE_URL or not SUPABASE_KEY:
    raise RuntimeError(f"Missing SUPABASE_URL or SUPABASE_KEY in {ROOT_DIR / '.env'}")

supabase = create_client(SUPABASE_URL, SUPABASE_KEY)


SAMPLE_CONTRACTS = [
    {
        "doc_id": "MSA-2025-089",
        "title": "Master Services Agreement — Acme Cloud Analytics",
        "file_name": "MSA_AcmeCloud_2025.docx",
        "contract_type": "MSA",
        "counterparty": "Acme Cloud Analytics Inc.",
        "effective_year": 2025,
        "access_level": "Standard",  # General Legal & Procurement
        "header_lines": [
            "MASTER SERVICES AGREEMENT (MSA-2025-089)",
            "Agreement ID: MSA-2025-089",
            "Effective Date: January 15, 2025",
            'Parties: Stemline Enterprise Ltd. ("Client") and Acme Cloud Analytics Inc. ("Provider")',
            "Access Level: General Legal & Procurement",
        ],
        "clauses": [
            {
                "section_number": "1.1",
                "section_title": "Scope of Services — Cloud Clinical Analytics",
                "page": 1,
                "text": '1.1 Provider shall deliver cloud-based clinical data analytics and reporting services ("Services") as detailed in Exhibit A.',
            },
            {
                "section_number": "1.2",
                "section_title": "Quarterly Operational & Compliance Reporting",
                "page": 1,
                "text": "1.2 Provider shall deliver quarterly operational and compliance reports to Client within ten (10) business days following the end of each calendar quarter.",
            },
            {
                "section_number": "2.1",
                "section_title": "Annual Subscription Fee",
                "page": 1,
                "text": "2.1 Client shall pay Provider an annual subscription fee of $120,000 USD, invoiced in four equal quarterly installments of $30,000 USD.",
            },
            {
                "section_number": "2.2",
                "section_title": "Payment Terms (Net 45) & Late Interest",
                "page": 1,
                "text": '2.2 All undisputed invoices are payable within forty-five (45) days of receipt ("Net 45"). Late payments shall accrue interest at 1.0% per month.',
            },
            {
                "section_number": "3.1",
                "section_title": "Mandatory 5-Year Data Retention",
                "page": 2,
                "text": "3.1 Provider shall retain all Client transactional and study datasets in encrypted active storage for a mandatory period of five (5) years following the completion of each study.",
            },
            {
                "section_number": "3.2",
                "section_title": "Secure Purge & Certificate of Destruction",
                "page": 2,
                "text": "3.2 Upon expiration of the five-year retention period, Provider shall securely purge all Client data within thirty (30) days and issue a written Certificate of Destruction.",
            },
            {
                "section_number": "4.1",
                "section_title": "Annual Audit Rights",
                "page": 2,
                "text": "4.1 Client or its designated third-party auditor may audit Provider's data security, billing, and data retention records once per calendar year upon fifteen (15) days' prior written notice.",
            },
            {
                "section_number": "4.2",
                "section_title": "Audit Log Retention Alignment",
                "page": 2,
                "text": "4.2 Provider must maintain complete audit logs corresponding to the active data retention period specified in Section 3.1.",
            },
            {
                "section_number": "5.1",
                "section_title": "Initial Term & Auto-Renewal",
                "page": 3,
                "text": "5.1 This Agreement shall remain in effect for an initial term of three (3) years from the Effective Date and shall automatically renew for successive one (1) year periods unless either party provides written notice of non-renewal at least ninety (90) days prior to the end of the current term.",
            },
            {
                "section_number": "5.2",
                "section_title": "Termination for Cause",
                "page": 3,
                "text": "5.2 Either party may terminate this Agreement for cause if the other party materially breaches any term and fails to cure such breach within thirty (30) days of receiving written notice.",
            },
        ],
    },
    {
        "doc_id": "MSA-2025-114",
        "title": "Logistics & Cold-Chain Services Agreement — BioLogistics Global",
        "file_name": "MSA_BioLogistics_2025.docx",
        "contract_type": "MSA",
        "counterparty": "BioLogistics Global Corp.",
        "effective_year": 2025,
        "access_level": "Restricted",  # Restricted — Executive & Legal Only
        "header_lines": [
            "LOGISTICS & COLD-CHAIN SERVICES AGREEMENT (MSA-2025-114)",
            "Agreement ID: MSA-2025-114",
            "Effective Date: February 28, 2025",
            'Parties: Stemline Enterprise Ltd. ("Client") and BioLogistics Global Corp. ("Provider")',
            "Access Level: Restricted — Executive & Legal Only",
        ],
        "clauses": [
            {
                "section_number": "1.1",
                "section_title": "Cold-Chain Temperature Transit SLA (2°C to 8°C)",
                "page": 1,
                "text": "1.1 Provider shall maintain temperature-controlled transit between 2°C and 8°C for all biological samples.",
            },
            {
                "section_number": "1.2",
                "section_title": "Temperature Excursion Logs & Summaries",
                "page": 1,
                "text": "1.2 Provider shall submit monthly temperature excursion logs and quarterly performance summaries to Client's Supply Chain Lead.",
            },
            {
                "section_number": "2.1",
                "section_title": "7-Year Chain-of-Custody & Telemetry Retention",
                "page": 1,
                "text": "2.1 Chain-of-custody logs and sensor telemetry records shall be retained by Provider for seven (7) years in compliance with regulatory standards.",
            },
            {
                "section_number": "3.1",
                "section_title": "Termination for Convenience (60 Days' Notice)",
                "page": 2,
                "text": "3.1 Client may terminate this Agreement for convenience at any time upon sixty (60) days' prior written notice without early termination penalty.",
            },
            {
                "section_number": "3.2",
                "section_title": "Immediate Termination on Critical Temperature Excursion",
                "page": 2,
                "text": "3.2 In the event of a critical temperature excursion affecting more than 5% of shipments in a quarter, Client may terminate immediately upon written notice.",
            },
        ],
    },
]


def build_docx_bytes(contract: dict) -> bytes:
    doc = docx.Document()
    for line in contract["header_lines"]:
        p = doc.add_paragraph(line)
        if line == contract["header_lines"][0]:
            p.runs[0].bold = True
    for cl in contract["clauses"]:
        doc.add_heading(f"{cl['section_number']} {cl['section_title']}", level=2)
        doc.add_paragraph(cl["text"])
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def main():
    sample_dir = ROOT_DIR / "sample_contracts"
    sample_dir.mkdir(parents=True, exist_ok=True)

    for contract in SAMPLE_CONTRACTS:
        docx_bytes = build_docx_bytes(contract)
        local_path = sample_dir / contract["file_name"]
        local_path.write_bytes(docx_bytes)

        storage_path = f"smart-search/{contract['file_name']}"
        try:
            supabase.storage.from_("original-contracts").upload(
                path=storage_path,
                file=docx_bytes,
                file_options={
                    "content-type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                    "upsert": "true",
                },
            )
        except Exception as e:
            print(f"[WARN] Storage upload notice for {contract['file_name']}: {e}")

        row = {
            "doc_id": contract["doc_id"],
            "title": contract["title"],
            "file_name": contract["file_name"],
            "storage_path": storage_path,
            "parsed_clauses": contract["clauses"],
            "contract_type": contract["contract_type"],
            "counterparty": contract["counterparty"],
            "effective_year": contract["effective_year"],
            "access_level": contract["access_level"],
        }
        supabase.table("smart_search_contracts").upsert(row, on_conflict="doc_id").execute()
        print(
            f"[OK] Saved {local_path.name} -> sample_contracts/ & public.smart_search_contracts (access_level='{contract['access_level']}')"
        )


if __name__ == "__main__":
    main()
