import io
from datetime import datetime, timezone
from typing import Any
 
import docx
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls
 
NAVY = RGBColor(0x0F, 0x17, 0x2A)
INDIGO = RGBColor(0x4F, 0x46, 0xE5)
SLATE_DARK = RGBColor(0x1E, 0x29, 0x3B)
SLATE_BODY = RGBColor(0x33, 0x41, 0x55)
SLATE_MUTED = RGBColor(0x64, 0x74, 0x8B)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
 
 
def _set_cell_shading(cell, color_hex: str) -> None:
    shading = OxmlElement("w:shd")
    shading.set(qn("w:val"), "clear")
    shading.set(qn("w:color"), "auto")
    shading.set(qn("w:fill"), color_hex)
    cell._tc.get_or_add_tcPr().append(shading)
 
 
def _set_cell_margins(cell, top=80, bottom=80, left=120, right=120) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    tcMar = OxmlElement("w:tcMar")
    for m, val in [("top", top), ("bottom", bottom), ("left", left), ("right", right)]:
        node = OxmlElement(f"w:{m}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        tcMar.append(node)
    tcPr.append(tcMar)
 
 
def _set_table_borders(table, color_hex: str = "CBD5E1") -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{color_hex}"/>'
        f'<w:bottom w:val="single" w:sz="6" w:space="0" w:color="{color_hex}"/>'
        f'<w:left w:val="single" w:sz="6" w:space="0" w:color="{color_hex}"/>'
        f'<w:right w:val="single" w:sz="6" w:space="0" w:color="{color_hex}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{color_hex}"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)
 
 
def build_research_brief_docx(
    query: str,
    answer: str,
    citations: list[dict[str, Any]],
    applied_filters: dict[str, Any],
    user: dict[str, Any],
    accessible_count: int,
) -> bytes:
    """Generate a formatted Word (.docx) Smart Search Research Brief with verbatim citations."""
    doc = docx.Document()
    now_str = datetime.now(timezone.utc).strftime("%d %b %Y, %H:%M UTC")
 
    for section in doc.sections:
        section.page_width = Inches(8.5)
        section.page_height = Inches(11.0)
        section.top_margin = Inches(0.7)
        section.bottom_margin = Inches(0.7)
        section.left_margin = Inches(0.75)
        section.right_margin = Inches(0.75)
 
    # Header Banner
    banner = doc.add_table(rows=1, cols=1)
    banner.alignment = WD_TABLE_ALIGNMENT.CENTER
    bcell = banner.rows[0].cells[0]
    bcell.width = Inches(7.0)
    _set_cell_shading(bcell, "0F172A")
    _set_cell_margins(bcell, top=170, bottom=170, left=190, right=190)
 
    p1 = bcell.paragraphs[0]
    p1.paragraph_format.space_after = Pt(4)
    r1 = p1.add_run("ENTERPRISE CONTRACT INTELLIGENCE  •  CITED RESEARCH BRIEF")
    r1.bold = True
    r1.font.name = "Calibri"
    r1.font.size = Pt(9.5)
    r1.font.color.rgb = RGBColor(0x81, 0x8C, 0xF8)
 
    p2 = bcell.add_paragraph()
    p2.paragraph_format.space_after = Pt(4)
    r2 = p2.add_run("Smart Search Findings & Verbatim Evidence")
    r2.bold = True
    r2.font.name = "Calibri"
    r2.font.size = Pt(17)
    r2.font.color.rgb = WHITE
 
    p3 = bcell.add_paragraph()
    p3.paragraph_format.space_after = Pt(0)
    r3 = p3.add_run(
        f"Prepared for {user.get('full_name', '')} ({user.get('role_label', '')})   |   {now_str}"
    )
    r3.font.name = "Calibri"
    r3.font.size = Pt(9.5)
    r3.font.color.rgb = RGBColor(0xCB, 0xD5, 0xE1)
 
    sp = doc.add_paragraph()
    sp.paragraph_format.space_after = Pt(4)
 
    # Metadata Table
    filter_summary = ", ".join(
        f"{k}={v}" for k, v in (applied_filters or {}).items() if v and str(v).upper() != "ALL"
    ) or "None (All Permitted Contracts)"
 
    meta_tbl = doc.add_table(rows=5, cols=2)
    meta_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(meta_tbl)
    meta_rows = [
        ("Research Query", query),
        ("Authenticated User", f"{user.get('full_name', '')} <{user.get('email', '')}>"),
        ("Access Clearance", f"{user.get('role_label', '')} ({', '.join(user.get('allowed_access_levels') or [])})"),
        ("Repository Scope", f"{accessible_count} contract(s) accessible   |   Filters: {filter_summary}"),
        ("Cited Evidence Clauses", str(len(citations))),
    ]
    for r_i, (k_txt, v_txt) in enumerate(meta_rows):
        row = meta_tbl.rows[r_i]
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = Inches(2.0)
        c1.width = Inches(5.0)
        _set_cell_shading(c0, "F1F5F9")
        _set_cell_shading(c1, "FFFFFF")
        _set_cell_margins(c0, top=65, bottom=65, left=100, right=100)
        _set_cell_margins(c1, top=65, bottom=65, left=100, right=100)
        p_k = c0.paragraphs[0]
        p_k.paragraph_format.space_after = Pt(0)
        rk = p_k.add_run(k_txt)
        rk.bold = True
        rk.font.name = "Calibri"
        rk.font.size = Pt(9.2)
        rk.font.color.rgb = NAVY
 
        p_v = c1.paragraphs[0]
        p_v.paragraph_format.space_after = Pt(0)
        rv = p_v.add_run(v_txt)
        rv.font.name = "Calibri"
        rv.font.size = Pt(9.2)
        rv.font.color.rgb = SLATE_DARK
 
    # Synthesized Answer Box
    p_ah = doc.add_paragraph()
    p_ah.paragraph_format.space_before = Pt(12)
    p_ah.paragraph_format.space_after = Pt(4)
    p_ah.paragraph_format.keep_with_next = True
    rah = p_ah.add_run("1. Synthesized Answer (Grounded in Permitted Sources)")
    rah.bold = True
    rah.font.name = "Calibri"
    rah.font.size = Pt(12.5)
    rah.font.color.rgb = NAVY
 
    ans_box = doc.add_table(rows=1, cols=1)
    ans_box.alignment = WD_TABLE_ALIGNMENT.CENTER
    _set_table_borders(ans_box, "CBD5E1")
    acell = ans_box.rows[0].cells[0]
    acell.width = Inches(7.0)
    _set_cell_shading(acell, "F8FAFC")
    _set_cell_margins(acell, top=110, bottom=110, left=130, right=130)
    pa = acell.paragraphs[0]
    pa.paragraph_format.space_after = Pt(0)
    pa.paragraph_format.line_spacing = 1.18
    ra = pa.add_run(answer)
    ra.font.name = "Calibri"
    ra.font.size = Pt(10.0)
    ra.font.color.rgb = SLATE_DARK
 
    # Cited Evidence Cards
    p_ch = doc.add_paragraph()
    p_ch.paragraph_format.space_before = Pt(12)
    p_ch.paragraph_format.space_after = Pt(4)
    p_ch.paragraph_format.keep_with_next = True
    rch = p_ch.add_run("2. Verbatim Cited Contract Clauses")
    rch.bold = True
    rch.font.name = "Calibri"
    rch.font.size = Pt(12.5)
    rch.font.color.rgb = NAVY
 
    for cit in citations:
        idx = cit.get("citation_index", 1)
        ctbl = doc.add_table(rows=2, cols=1)
        ctbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        _set_table_borders(ctbl, "CBD5E1")
 
        c_top = ctbl.rows[0].cells[0]
        c_top.width = Inches(7.0)
        _set_cell_shading(c_top, "EEF2FF")
        _set_cell_margins(c_top, top=65, bottom=65, left=110, right=110)
        pt = c_top.paragraphs[0]
        pt.paragraph_format.space_after = Pt(0)
        rt = pt.add_run(
            f"[{idx}] {cit.get('doc_id')} ({cit.get('file_name')})  —  Section {cit.get('section_number')}: {cit.get('section_title')}  "
            f"[Page {cit.get('page', 1)}  |  {cit.get('access_level', 'Standard')}]"
        )
        rt.bold = True
        rt.font.name = "Calibri"
        rt.font.size = Pt(9.3)
        rt.font.color.rgb = INDIGO
 
        c_body = ctbl.rows[1].cells[0]
        c_body.width = Inches(7.0)
        _set_cell_shading(c_body, "FFFFFF")
        _set_cell_margins(c_body, top=80, bottom=80, left=110, right=110)
        pb = c_body.paragraphs[0]
        pb.paragraph_format.space_after = Pt(0)
        pb.paragraph_format.line_spacing = 1.15
        rb = pb.add_run(cit.get("text", ""))
        rb.font.name = "Calibri"
        rb.font.size = Pt(9.5)
        rb.font.color.rgb = SLATE_BODY
 
        sp2 = doc.add_paragraph()
        sp2.paragraph_format.space_after = Pt(4)
 
    p_ft = doc.add_paragraph()
    p_ft.paragraph_format.space_before = Pt(6)
    rft = p_ft.add_run(
        "Governance Notice: AI-assisted discovery grounded strictly in permission-filtered repository clauses. "
        "Verify exact source wording for legal interpretation."
    )
    rft.italic = True
    rft.font.name = "Calibri"
    rft.font.size = Pt(8.8)
    rft.font.color.rgb = SLATE_MUTED
 
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()
