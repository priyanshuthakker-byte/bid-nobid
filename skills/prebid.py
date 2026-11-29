"""
prebid.py — FINAL Pre-Bid Query letter, built to the pre-bid-queries house rules (v2.11).

- RFP's own query format first: same columns, names, number and order (never add / merge / drop a column).
  If the RFP has no format: Sl. No. | Clause / Page | Content of RFP | Clarification Sought.
- One table, one running number. No Section A / B, no colours / highlights / shading (header light grey, black bold),
  no guideline-citation lines, no signature line. On the Nascent letterhead.
- Every query aims at Nascent becoming ELIGIBLE with FULL MARKS on every criterion (solo, consortium, JV or any route),
  with strong, logical, persuasive justification built from the RFP's own facts — but NEUTRAL: never reveals Nascent's gaps.
- Always scans consortium / JV / lead-bidder clauses and raises a clarification when any clause mentions them.
- Existing | Suggested table only when a marking slab / threshold ladder changes; otherwise paragraphs + "Proposed wording:".
- List markers a) b) (i) start on new lines.
"""
import json
import re
from datetime import date
from typing import Dict, List

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

import company
from skills import common
from skills import docstyle as ds

RULES = """PRE-BID QUERY RULES (Nascent house rules — follow exactly):
1. RFP FORMAT FIRST: if the RFP prescribes a pre-bid query format, copy its column names, number and order exactly into
   format.columns and map each with format.roles (values: sl, ref, page, content, clarify, suggest, remarks).
   Never add, merge, rename or drop a column. If there is no format, use
   ["Sl. No.", "RFP Clause / Page No.", "Content of RFP requiring clarification", "Clarification sought / Suggestion"]
   with roles ["sl", "ref", "content", "clarify"].
2. FULL-MARKS TARGET: make a scorecard of EVERY PQ and TQ criterion against the company profile. Raise a query on every
   criterion where Nascent is not eligible OR not at full marks; set the proposed wording / slab at the level where Nascent
   qualifies with FULL marks (also subjective criteria: presentation / demo → ask for published sub-marks).
3. CONSORTIUM / JV SCAN: check every clause that mentions consortium, joint venture, JV, lead bidder, lead member, partner
   or subcontracting. If any clause mentions them, raise a clarification. If one clause allows and another bars, quote both
   verbatim and ask for consortium (up to 3 members) + subcontracting of non-core items.
4. STRONG JUSTIFICATION, NOT NORMAL WORDING: every change request carries 2-4 short paragraphs built from the RFP's own facts
   (deployed team size, BOQ quantities, the clause that already tests the same capability, contract length, payment cash
   flow), the effect on competition / fair evaluation, and why the change helps the authority (wider competition, better
   price, no added risk). Short direct sentences. State the request firmly: "We request ...", "Please confirm ...".
   NO boilerplate: no "It is respectfully submitted", no "for kind consideration", no "Justification:" / "Suggestion:" labels,
   no closing "kindly consider the revision proposed above".
5. NEUTRAL: queries are shared with all bidders. NEVER reveal Nascent's gaps or figures, never write "we do not have",
   never name Nascent inside a query. Ask on general grounds.
6. NO guideline citation lines. If a rule supports the ask, say it in plain words inside the reasoning.
7. "Proposed wording:" line where exact text should change. Use an Existing | Suggested table (cmp) ONLY when a multi-tier
   marking slab or threshold ladder changes.
8. Default asks when the RFP has them: JV barred → allow consortium (up to 3, lead meets turnover, others collective) +
   subcontracting of non-core items. Experience windows → 10 years, completed OR ongoing; ULB / Smart City SPV /
   Development Authority / statutory bodies count as Government; consortium projects at full value.
   Narrow qualifications → add MCA / M.Sc (IT / CS / Geo-informatics). Payroll tenure → "on payroll before deployment".
   Proprietary stack → "or equivalent open-source stack (Java / PostgreSQL / PostGIS)". MSE EMD / fee exemption.
   Payment within 30 days. LD / penalty cap. Performance security at 3-5%. Extension: bid date at least 15 working days
   after the authority publishes its response.
9. Content cell = the relevant RFP lines VERBATIM (enough that the reader need not open the RFP). Never join quotes with "/".
10. Order: eligibility / technical marks first, then commercial (payment, LD, EMD, PBG), then clarifications. No fixed count
    (typically 12-25). Drop weak points rather than padding.
11. Each a) b) c) / (i) (ii) / 1. 2. item starts on its own line ("\\n" before the marker)."""

SCHEMA = """Return ONE JSON object:
{
 "tender": {"tender_no": "", "full_name": "", "authority_short": "", "short_name": "", "addressee": ["To,", "The ...", "address lines"],
            "to_extra": ["query e-mail and any other contact given in the RFP"], "query_email": "", "query_deadline": "",
            "meeting": "", "subject": "Pre-Bid Queries — <tender no> — <name of work>"},
 "format": {"source": "RFP clause / page of the prescribed format, or 'none'", "title": "",
            "columns": ["exact column names"], "roles": ["sl|ref|page|content|clarify|suggest|remarks"]},
 "intro": "one or two sentences (no boilerplate)",
 "queries": [{"topic": "2-6 words", "ref": "Clause x.y", "page": "", "content": "verbatim RFP text",
              "clarify": ["paragraph 1", "paragraph 2", "Please confirm ..."], "proposed_wording": "",
              "cmp": {"existing": ["slab lines"], "suggested": ["slab lines"]}, "remarks": ""}],
 "scorecard": [{"criterion": "", "nascent_now": "eligible / marks now", "target": "full marks", "query_no": 1}]
}
Omit "cmp" unless a marking slab / threshold ladder changes."""


def build_prompt(tender: Dict, text: str, bnb: Dict = None) -> str:
    marks = ""
    if bnb:
        marks = "BID/NO-BID FORM PBQ MARKERS (start from these): " + json.dumps(bnb.get("pbq", []), ensure_ascii=False)[:4000]
    passed = "" if common.prebid_open(tender) else (
        "NOTE: the query date may have passed — use subject prefix 'Request for Clarification' and include the extension request.")
    return f"""You are Nascent Info Technologies' bid manager writing the FINAL pre-bid query letter. Today {date.today():%d-%b-%Y}.
{passed}
{RULES}

COMPANY PROFILE (for the scorecard only — never quote its figures in a query):
{common.profile_block(text[:40000])}

{marks}

TENDER DOCUMENTS:
{text}

{SCHEMA}"""


def _strip_names(s: str) -> str:
    # neutral wording: never name the bidder inside a query
    return re.sub(r"Nascent( Info Technologies( Pvt\.? Ltd\.?| Private Limited)?)?", "the bidder", s or "")


def build_docx(d: Dict, tender: Dict) -> bytes:
    t = d.get("tender", {}) or {}
    fmt = d.get("format", {}) or {}
    cols = fmt.get("columns") or ["Sl. No.", "RFP Clause / Page No.", "Content of RFP requiring clarification", "Clarification sought / Suggestion"]
    roles = fmt.get("roles") or ["sl", "ref", "content", "clarify"][:len(cols)]
    roles += ["remarks"] * (len(cols) - len(roles))

    doc = ds.new_document(letterhead=True)
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    ds.write_line(p, f"Date: {date.today().strftime('%d %B %Y')}")
    ds.para(doc, t.get("addressee") or ["To,", tender.get("org_name", "The Tender Inviting Authority")], space_after=0)
    ds.para(doc, t.get("to_extra") or [], space_after=0)
    doc.add_paragraph()
    tno = t.get("tender_no") or tender.get("tender_no", "")
    subj = t.get("subject") or f"Pre-Bid Queries — {tno} — {t.get('full_name') or tender.get('tender_name', '')}"
    if not common.prebid_open(tender) and not subj.lower().startswith("request for clarification"):
        subj = "Request for Clarification — " + subj.split("—", 1)[-1].strip()
    ds.para(doc, {"k": "b", "t": "Subject: " + subj})
    if tno:
        ds.para(doc, "Ref: " + tno)
    ds.para(doc, "Dear Sir / Madam,")
    ds.para(doc, d.get("intro") or "With reference to the above tender, we request clarification on the following points.")
    if fmt.get("title"):
        ds.para(doc, {"k": "b", "t": fmt["title"]}, align=WD_ALIGN_PARAGRAPH.CENTER)

    tbl = doc.add_table(rows=1, cols=len(cols)); tbl.style = "Table Grid"
    for i, c in enumerate(cols):
        ds.cell_write(tbl.rows[0].cells[i], {"k": "b", "t": c}, size=9, fill="grey", align=WD_ALIGN_PARAGRAPH.CENTER)
    ds._repeat_header(tbl.rows[0])
    for n, q in enumerate(d.get("queries", []) or [], 1):
        cells = tbl.add_row().cells
        for i, role in enumerate(roles):
            cell = cells[i]
            if role == "sl":
                ds.cell_write(cell, {"k": "b", "t": str(n)}, size=9, align=WD_ALIGN_PARAGRAPH.CENTER)
            elif role == "ref":
                ds.cell_write(cell, [q.get("ref", "")] + ([f"Page {q['page']}"] if q.get("page") and "page" not in roles else []), size=9)
            elif role == "page":
                ds.cell_write(cell, q.get("page", ""), size=9)
            elif role == "content":
                ds.cell_write(cell, q.get("content", ""), size=9)
            elif role in ("clarify", "suggest"):
                lines = [{"k": "b", "t": q.get("topic", "")}] if role == "clarify" else []
                if role == "clarify" and "content" not in roles and q.get("content"):
                    lines += [{"k": "b", "t": "RFP says:"}, q["content"]]
                body = [_strip_names(x) for x in (q.get("clarify") or [])]
                if role == "clarify" or "suggest" not in roles:
                    lines += body
                if (role == "suggest") or ("suggest" not in roles):
                    if q.get("proposed_wording"):
                        lines.append({"k": "b", "t": "Proposed wording: " + _strip_names(q["proposed_wording"])})
                ds.cell_write(cell, lines, size=9)
                if q.get("cmp") and ((role == "suggest") or ("suggest" not in roles)):
                    ex, sg = q["cmp"].get("existing", []), q["cmp"].get("suggested", [])
                    inner = cell.add_table(rows=1, cols=2)
                    inner.style = "Table Grid"
                    ds.cell_write(inner.rows[0].cells[0], {"k": "b", "t": "Existing (as per RFP)"}, size=8, fill="grey")
                    ds.cell_write(inner.rows[0].cells[1], {"k": "b", "t": "Suggested"}, size=8, fill="grey")
                    r = inner.add_row().cells
                    ds.cell_write(r[0], ex, size=8); ds.cell_write(r[1], sg, size=8)
            else:
                ds.cell_write(cell, q.get("remarks", ""), size=9)
    widths = {"sl": 1.1, "ref": 2.6, "page": 1.6, "content": 5.4, "clarify": 7.6, "suggest": 5.0, "remarks": 2.5}
    for row in tbl.rows:
        for i, role in enumerate(roles):
            row.cells[i].width = Cm(widths.get(role, 3))

    doc.add_paragraph()
    cp = company.contact_person()
    ds.para(doc, ["Thanking you,", "", "Yours faithfully,", f"For {company.name()}", "",
                  {"k": "b", "t": cp.get("name", "")}, cp.get("designation", ""),
                  f"E-mail: {cp.get('email', '')}" if cp.get("email") else "",
                  f"Mobile: {cp.get('mobile', '')}" if cp.get("mobile") else "",
                  f"Tel: {company.phone()}" if company.phone() else ""], space_after=0)
    return ds.to_bytes(doc)


def run(tid: str, tender: Dict, progress=lambda m: None, bnb_json: Dict = None) -> Dict:
    text = common.tender_text(tid, tender, skill="prebid")
    if len(text) < 500:
        raise RuntimeError("Full tender text not found. Upload the tender documents on Analyse once, then run this again.")
    progress("AI is writing the pre-bid queries (full-marks scorecard + consortium scan)…")
    d = common.ask(build_prompt(tender, text, bnb_json), task="prebid")
    if not d.get("queries"):
        raise RuntimeError("AI returned no queries — try again")
    progress("Building the letter…")
    data = build_docx(d, tender)
    t = dict(tender)
    tt = d.get("tender", {}) or {}
    t.update({"tender_no": tt.get("tender_no") or t.get("tender_no"), "org_short": tt.get("authority_short") or t.get("org_short"),
              "short_name": tt.get("short_name") or t.get("short_name")})
    # Tender Key rule (bid-no-bid-v2 v2.20): <TenderID>_T247-<T247ID>_PreBidQueries_..._FINAL.docx
    fname = ds.file_name(t, "PreBidQueries", "FINAL")
    from skills.lint import lint_bytes
    return {"filename": fname, "data": data, "queries": len(d.get("queries", [])), "json": d,
            "lint": lint_bytes(data, fname, client=tender.get("org_name"))}
