import re
from pathlib import Path
from typing import Any
import docx
from pypdf import PdfReader
 
SECTION_NUM_RE = re.compile(r"^(\d+(?:\.\d+)+)\s+(.+)$")
TOP_HEADING_RE = re.compile(r"^(\d+)\.\s+([A-Z][A-Z0-9\s,&/-]{2,})$")
 
 
def _parse_lines_into_clauses(lines_with_pages: list[tuple[int, str]]) -> list[dict[str, Any]]:
    """
    Convert structured lines (with page numbers) into clean clause-level chunks
    preserving section numbers (e.g., 1.1, 3.1, 4.2) and section headings.
    """
    clauses: list[dict[str, Any]] = []
    current_topic = "General Provisions"
    active_clause: dict[str, Any] | None = None
 
    for page_num, raw_line in lines_with_pages:
        line = re.sub(r"\s+", " ", (raw_line or "")).strip()
        if not line:
            continue
 
        # Track top-level section banner (e.g. "3. DATA RETENTION & SECURITY")
        top_m = TOP_HEADING_RE.match(line)
        if top_m:
            current_topic = top_m.group(2).strip().title()
            continue
 
        # Detect numbered sub-clause (e.g. "3.1 Provider shall retain...")
        sec_m = SECTION_NUM_RE.match(line)
        if sec_m:
            sec_num = sec_m.group(1).strip()
            rest = sec_m.group(2).strip()
 
            # Check if this line is a pure heading (short, no period at end) or full clause body
            is_heading_only = len(rest) <= 75 and not rest.endswith(".") and ":" not in rest
            if is_heading_only:
                if active_clause and active_clause["text"].strip():
                    clauses.append(active_clause)
                active_clause = {
                    "section_number": sec_num,
                    "section_title": rest,
                    "page": page_num,
                    "text": "",
                }
            else:
                if active_clause and active_clause["section_number"] == sec_num and not active_clause["text"]:
                    active_clause["text"] = f"{sec_num} {rest}"
                else:
                    if active_clause and active_clause["text"].strip():
                        clauses.append(active_clause)
                    active_clause = {
                        "section_number": sec_num,
                        "section_title": current_topic,
                        "page": page_num,
                        "text": f"{sec_num} {rest}",
                    }
            continue
 
        # Append body text to the currently open clause
        if active_clause is not None:
            if active_clause["text"]:
                active_clause["text"] += " " + line
            else:
                active_clause["text"] = f"{active_clause['section_number']} {line}"
 
    if active_clause and active_clause["text"].strip():
        clauses.append(active_clause)
 
    return clauses
 
 
def _extract_with_docling(file_path: str) -> list[dict[str, Any]]:
    """Primary parser using Docling DocumentConverter for layout-aware clause extraction."""
    from docling.document_converter import DocumentConverter
 
    converter = DocumentConverter()
    conv_res = converter.convert(file_path)
    doc = conv_res.document
 
    lines_with_pages: list[tuple[int, str]] = []
    # Iterate document text items with provenance page numbers when available
    if hasattr(doc, "texts") and doc.texts:
        for item in doc.texts:
            txt = getattr(item, "text", "") or ""
            page_no = 1
            prov = getattr(item, "prov", None)
            if prov and len(prov) > 0:
                page_no = int(getattr(prov[0], "page_no", 1) or 1)
            for subline in txt.splitlines():
                if subline.strip():
                    lines_with_pages.append((page_no, subline.strip()))
    else:
        md = doc.export_to_markdown()
        for raw in md.splitlines():
            clean = raw.lstrip("#").strip()
            if clean:
                lines_with_pages.append((1, clean))
 
    return _parse_lines_into_clauses(lines_with_pages)
 
 
def _extract_fallback(file_path: str) -> list[dict[str, Any]]:
    """Deterministic fallback parser using python-docx / pypdf if Docling models are offline."""
    p = Path(file_path)
    ext = p.suffix.lower()
    lines_with_pages: list[tuple[int, str]] = []
 
    if ext == ".docx":
        d = docx.Document(str(p))
        for idx, para in enumerate(d.paragraphs):
            txt = para.text.strip()
            if txt:
                approx_page = max(1, (idx // 14) + 1)
                lines_with_pages.append((approx_page, txt))
    elif ext == ".pdf":
        reader = PdfReader(str(p))
        for page_idx, page in enumerate(reader.pages, start=1):
            text = page.extract_text() or ""
            for line in text.splitlines():
                if line.strip():
                    lines_with_pages.append((page_idx, line.strip()))
 
    return _parse_lines_into_clauses(lines_with_pages)
 
 
def extract_contract_clauses(file_path: str) -> list[dict[str, Any]]:
    """
    Extract structured clauses with section numbers, titles, and page numbers.
    Uses Docling first and falls back cleanly to python-docx / pypdf if needed.
    """
    try:
        clauses = _extract_with_docling(file_path)
        if clauses:
            return clauses
    except Exception as e:
        print(f"[INFO] Docling fallback triggered for {Path(file_path).name}: {e}")
 
    return _extract_fallback(file_path)
