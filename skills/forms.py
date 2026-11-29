"""
forms.py — Bid forms & annexures package (bid-forms rules).

Cover → Index → one annexure per RFP format, in RFP order and wording → Submission Checklist (last).
- The RFP's own format always wins: its text verbatim, blanks filled with Nascent data from nascent_profile.json.
- Data tables (bidder details, certificates, turnover, net worth, directors, signatory, contact, experience) are
  generated here from the profile — never retyped by the AI, so figures cannot drift.
- Signature, seal, photo, stamp paper and notary marks stay as highlighted ==...== to-fill markers.
- CA formats are marked "to be issued on CA letterhead"; HR certificates are signed by the HR signatory.
- CONFIRM values print highlighted and are listed in the delivery note. Employee count is never blank.
"""
from datetime import date
from typing import Dict, List

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Pt

import company
from skills import common
from skills import docstyle as ds

LIBRARY = {
    "forwarding": ("Forwarding Letter cum Declaration",
                   "I, the undersigned @SIG_NAME, @SIG_DESG, authorised signatory of @NAME, hereby submit our bid for @WORK. "
                   "We have read and understood the bid document including all addenda and corrigenda issued up to the date of "
                   "submission and accept them without condition. The information and documents furnished are true and authentic. "
                   "We understand that any false information will lead to rejection of the bid at any stage. "
                   "The bid shall remain valid for the period stated in the RFP."),
    "blacklisting": ("Non-Blacklisting Declaration",
                     "We hereby declare that @NAME has not been blacklisted or debarred by any Central / State Government "
                     "department, PSU, local body or autonomous body in India as on the date of submission of this bid."),
    "terms": ("Acceptance of Terms and Corrigenda",
              "We confirm that we have read and accept all terms and conditions of @REF including all corrigenda / addenda "
              "issued, and submit the signed copies with this bid."),
    "land_border": ("Land-Border Country Declaration",
                    "I have read the clause regarding restrictions on procurement from a bidder of a country which shares a land "
                    "border with India. I certify that @NAME is not from such a country and is eligible to be considered."),
    "no_conflict": ("No Conflict of Interest",
                    "We confirm that we have no conflict of interest in this assignment. Neither the firm nor its proposed personnel "
                    "are engaged in activities that conflict with the services, and we have not been associated with preparing the "
                    "design, specifications or other documents for this project."),
    "employee": ("Employee Strength Certificate (on HR letterhead)",
                 "This is to certify that M/s @NAME has @EMP full-time employees on its payroll in India as on @DATE, including "
                 "GIS experts, software developers, mobile application developers, database administrators and technical support staff."),
}

RULES = """BID FORMS RULES:
1. List EVERY format the RFP asks for (Annexure / Form / Appendix / Schedule / "Formats for Bid Submission"), in RFP order,
   with the RFP's number, title, page and signing requirement (letterhead / stamp paper Rs value / notarised / CA / HR / bank).
2. For letters and declarations: copy the RFP's text VERBATIM, keep its numbering, table columns and sign-off. Fill the blanks
   with these tokens (the app replaces them with verified data): @NAME @ADDRESS @CIN @PAN @GSTIN @UDYAM @TEL @EMAIL
   @WEBSITE @SIG_NAME @SIG_DESG @CONTACT_NAME @CONTACT_MOBILE @CONTACT_EMAIL @YEARS @EMP @DATE @REF @WORK @AUTH.
   Leave signature / seal / photo / stamp / notary marks as ==Signature of Authorised Signatory== style markers.
3. For data tables use "prefill" instead of typing numbers: bidder | certs | turnover | networth | directors | signatory |
   contact | experience:<PROJECT KEY or name>. If the RFP table has other columns, give "table":{"headers":[RFP columns]}
   and the app maps the same values into them.
4. RFP asks for a declaration but gives no format → "library": forwarding | blacklisting | terms | land_border | no_conflict | employee.
5. CA formats (turnover / net worth / solvency certificate by CA): set "ca": true. Bank formats: "bank": true. HR: "hr": true.
6. Experience: pick the best-matching projects from the profile for the RFP's similar-work definition.
7. Never invent a value. Unknown → ==To fill: ...==."""

SCHEMA = """Return ONE JSON object:
{"tender_no": "", "work": "exact name of work", "authority": "addressee with address lines", "short_name": "", "org_short": "",
 "dates": {"submission": "", "opening": ""}, "corrigenda": ["Corrigendum 1 dated ..."],
 "annexures": [{"annex": "Annexure-1", "title": "exact RFP title", "page": "", "signing": "letterhead / stamp paper Rs 300 notarised / CA",
                "text": ["paragraph with @TOKENS", "a) point on its own line"], "prefill": "", "library": "",
                "table": {"headers": [], "rows": [[]]}, "ca": false, "bank": false, "hr": false,
                "online": "Yes/No", "hard_copy": "Yes/No"}],
 "checklist_extra": [{"document": "", "ref": "", "signing": ""}]}"""


def tokens(work: str, ref: str, auth: str) -> Dict[str, str]:
    c, s, cp = company.co(), company.signatory(), company.contact_person()
    return {"@NAME": company.name(), "@ADDRESS": company.address(), "@CIN": c.get("cin", ""), "@PAN": c.get("pan", ""),
            "@GSTIN": c.get("gstin", ""), "@UDYAM": c.get("udyam", ""), "@TEL": company.phone(),
            "@EMAIL": company.tender_email(), "@WEBSITE": company.website(), "@SIG_NAME": s.get("name", ""),
            "@SIG_DESG": s.get("designation", ""), "@CONTACT_NAME": cp.get("name", ""), "@CONTACT_MOBILE": cp.get("mobile", ""),
            "@CONTACT_EMAIL": cp.get("email", ""), "@YEARS": str(company.years_in_operation()),
            "@EMP": str(company.employees()), "@DATE": date.today().strftime("%d %B %Y"), "@REF": ref, "@WORK": work, "@AUTH": auth}


def fill(text, tk: Dict[str, str]):
    if isinstance(text, dict):
        return {**text, "t": fill(text.get("t", ""), tk)}
    s = str(text or "")
    for k in sorted(tk, key=len, reverse=True):
        s = s.replace(k, tk[k])
    return s


def _marks(lines):
    """==...== markers → yellow highlighted to-fill lines."""
    out = []
    for ln in ds.as_lines(lines):
        t = ln.get("t", "") if isinstance(ln, dict) else ln
        out.append({"k": "key", "t": t.replace("==", "")} if "==" in t else ln)
    return out


def prefill(block: str) -> Dict:
    """Return {"headers": [...], "rows": [[...]]} from verified data."""
    c, f = company.co(), company.fin()
    b = (block or "").strip()
    if b == "bidder":
        rows = [["Name of the Bidder", company.name()], ["Legal Status", c.get("legal_status", "")],
                ["Date of Incorporation", c.get("incorporated", "")], ["Years in Operation", str(company.years_in_operation())],
                ["Registered Office Address", company.address()], ["Telephone / Fax", f"{c.get('phone', '')} / {c.get('fax', '')}"],
                ["E-mail / Website", f"{company.tender_email()} / {company.website()}"], ["CIN", c.get("cin", "")],
                ["PAN", c.get("pan", "")], ["GSTIN", c.get("gstin", "")], ["Udyam (MSME) Registration", c.get("udyam", "")],
                ["Authorised Signatory", f"{company.signatory().get('name', '')}, {company.signatory().get('designation', '')}"],
                ["Contact Person", f"{company.contact_person().get('name', '')}, {company.contact_person().get('designation', '')}, "
                                   f"{company.contact_person().get('mobile', '')}, {company.contact_person().get('email', '')}"]]
        return {"headers": ["Particulars", "Details"], "rows": rows}
    if b == "certs":
        rows = []
        for v in (company.profile().get("certifications") or {}).values():
            if isinstance(v, dict) and v.get("status", "ACTIVE") == "ACTIVE":
                nm = v.get("standard") or (f"CMMI {v.get('version', '')} Level {v.get('level', '')}" if "level" in v else "")
                no = v.get("cert_no") or v.get("benchmark_id") or ""
                note = {"k": "key", "t": "CONFIRM number / validity"} if v.get("confirm") else ""
                rows.append([nm, no, v.get("valid_from", ""), v.get("valid_to", ""), v.get("issuer", ""), note])
        return {"headers": ["Certificate", "Number", "Valid From", "Valid To", "Issued By", "Note"], "rows": rows}
    if b.startswith("turnover"):
        n = int(b.split()[-1]) if b.split()[-1].isdigit() else 3
        exact = f.get("turnover_exact_inr") or {}
        yrs = sorted(company.turnover_by_year())[-n:]
        rows = []
        for y in yrs:
            e = exact.get(y) or {}
            rows.append([f"FY {y}", f"Rs. {company.turnover_by_year()[y]:.2f} Cr",
                         f"Rs. {e['inr']:,}" if e.get("inr") else "", e.get("words", "")])
        rows.append([{"k": "b", "t": f"Average ({n} years)"}, {"k": "b", "t": f"Rs. {company.avg_turnover(n):.2f} Cr"}, "", ""])
        return {"headers": ["Financial Year", "Turnover (Rs. Crore)", "Turnover (Rs.)", "In Words"], "rows": rows}
    if b == "networth":
        rows = [["FY 2024-25", f"Rs. {company.net_worth()} Cr", {"k": "key", "t": f.get("net_worth_confirm", "")} if f.get("net_worth_confirm") else ""]]
        return {"headers": ["Financial Year", "Net Worth", "Note"], "rows": rows}
    if b == "directors":
        return {"headers": ["Name", "Designation"], "rows": [[d.get("name", ""), d.get("role", "")] for d in c.get("directors", [])]}
    if b == "signatory":
        s = company.signatory()
        return {"headers": ["Particulars", "Details"], "rows": [["Name", s.get("name", "")], ["Designation", s.get("designation", "")],
                                                                ["Mobile", s.get("mobile", "")], ["E-mail", s.get("email", "")],
                                                                ["Authority", s.get("poa_last", c.get("poa_validity", ""))]]}
    if b == "contact":
        cp = company.contact_person()
        return {"headers": ["Particulars", "Details"], "rows": [["Name", cp.get("name", "")], ["Designation", cp.get("designation", "")],
                                                                ["Mobile", cp.get("mobile", "")], ["E-mail", cp.get("email", "")],
                                                                ["Telephone", company.phone()]]}
    if b.startswith("experience"):
        key = b.split(":", 1)[-1].strip().lower()
        pr = next((p for p in company.projects() if key and (key in p.get("name", "").lower() or key in p.get("client", "").lower()
                                                             or key in (p.get("project_full_name", "") or "").lower())), None)
        if not pr:
            return {"headers": ["Particulars", "Details"], "rows": [["Project", {"k": "key", "t": f"==To fill: project '{key}' not in profile=="}]]}
        val = pr.get("value_text") or f"Rs. {pr.get('value_cr', '')} Cr"
        rows = [["Name of Client", pr.get("client", "")], ["Client Address", pr.get("client_address", "")],
                ["Contact / Authority", pr.get("authority", "") or pr.get("contact", "")],
                ["Phone / E-mail", " / ".join(x for x in [pr.get("authority_phone", ""), pr.get("authority_email", "")] if x)],
                ["Name of Project", pr.get("project_full_name") or pr.get("name", "")],
                ["Description of Work", pr.get("description", "") or ", ".join(pr.get("tags", []))],
                ["Work Order / Award", pr.get("work_order", "")], ["Start", pr.get("start", "")], ["Go-Live", pr.get("go_live", "")],
                ["O&M Period", pr.get("om_period", "")], ["Status", pr.get("status_detail") or pr.get("status", "")],
                ["Contract Value", val], ["Role", pr.get("consortium_detail") or pr.get("role", "")]]
        if pr.get("value_confirm"):
            rows.append(["Note", {"k": "key", "t": "CONFIRM: " + pr["value_confirm"]}])
        return {"headers": ["Particulars", "Details"], "rows": [r for r in rows if r[1]]}
    return {"headers": [], "rows": []}


def build_prompt(tender: Dict, text: str) -> str:
    return f"""You are Nascent Info Technologies' bid executive preparing the technical-bid forms & annexures package.
{RULES}

COMPANY PROFILE (choose experience projects from here):
{common.profile_block(text[:40000])}

TENDER DOCUMENTS:
{text}

{SCHEMA}"""


def _map_table(rfp_headers: List[str], data: Dict) -> Dict:
    """Put prefilled values into the RFP's own columns where the RFP table is a 2-column particulars table."""
    if not rfp_headers or not data.get("rows"):
        return data
    if len(rfp_headers) == len(data["headers"]):
        return {"headers": rfp_headers, "rows": data["rows"]}
    if len(rfp_headers) >= 3 and len(data["headers"]) == 2:   # e.g. Sl. No. | Particulars | Details
        return {"headers": rfp_headers, "rows": [[str(i)] + r + [""] * (len(rfp_headers) - 3) for i, r in enumerate(data["rows"], 1)]}
    return data


def build_docx(d: Dict, tender: Dict) -> Dict:
    work = d.get("work") or tender.get("tender_name", "")
    ref = d.get("tender_no") or tender.get("tender_no", "")
    auth = d.get("authority") or tender.get("org_name", "")
    tk = tokens(work, ref, auth)
    doc = ds.new_document(letterhead=True, footer_text=f"{company.name()} — Technical Bid")
    # cover
    for _ in range(4):
        doc.add_paragraph()
    ds.para(doc, {"k": "b", "t": "TECHNICAL BID — FORMS & ANNEXURES"}, size=16, align=WD_ALIGN_PARAGRAPH.CENTER)
    ds.para(doc, work, size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    ds.para(doc, f"Ref: {ref}", align=WD_ALIGN_PARAGRAPH.CENTER)
    ds.para(doc, f"Submitted to: {auth}", align=WD_ALIGN_PARAGRAPH.CENTER)
    ds.para(doc, f"Submitted by: {company.name()}", align=WD_ALIGN_PARAGRAPH.CENTER, bold=True)
    for k, v in (d.get("dates") or {}).items():
        if v:
            ds.para(doc, f"{k.title()}: {v}", align=WD_ALIGN_PARAGRAPH.CENTER)
    anx = d.get("annexures") or []
    doc.add_page_break()
    ds.heading(doc, "Index")
    ds.table(doc, ["#", "Annexure", "Title", "RFP Page", "Signing / Notary"],
             [[str(i), a.get("annex", ""), a.get("title", ""), a.get("page", ""), a.get("signing", "")] for i, a in enumerate(anx, 1)],
             size=8.5)
    to_fill = 0
    for a in anx:
        doc.add_page_break()
        ds.heading(doc, f"{a.get('annex', '')} — {a.get('title', '')}")
        if a.get("signing"):
            ds.para(doc, {"k": "asm", "t": a["signing"]})
        if a.get("ca"):
            ds.para(doc, {"k": "key", "t": "To be issued on the CA's letterhead — "
                                           f"{company.fin().get('ca_firm', 'Chartered Accountant')}"})
        if a.get("hr"):
            hr = company.co().get("hr_signatory") or {}
            ds.para(doc, {"k": "key", "t": f"On HR letterhead — signed by {hr.get('name', '')}, {hr.get('designation', '')}"})
        body = a.get("text") or []
        if a.get("library") in LIBRARY and not body:
            body = [LIBRARY[a["library"]][1]]
        if body:
            lines = _marks([fill(x, tk) for x in ds.as_lines(body)])
            to_fill += sum(1 for x in lines if isinstance(x, dict) and x.get("k") == "key")
            ds.para(doc, lines)
        if a.get("prefill"):
            t = _map_table((a.get("table") or {}).get("headers"), prefill(a["prefill"]))
            if t.get("rows"):
                ds.table(doc, t["headers"], t["rows"], size=8.5)
        elif (a.get("table") or {}).get("rows"):
            t = a["table"]
            ds.table(doc, t.get("headers") or [""] * len(t["rows"][0]),
                     [[fill(c, tk) for c in r] for r in t["rows"]], size=8.5)
        doc.add_paragraph()
        s = company.signatory()
        ds.para(doc, [f"Date: {date.today().strftime('%d %B %Y')}", "Place: Ahmedabad", "",
                      {"k": "key", "t": "Signature & Seal of Authorised Signatory"},
                      f"Name: {s.get('name', '')}", f"Designation: {s.get('designation', '')}", f"For {company.name()}"],
                space_after=0)
        to_fill += 1
    doc.add_page_break()
    ds.heading(doc, "Submission Checklist")
    rows = [[str(i), a.get("title", ""), f"{a.get('annex', '')} {('p.' + a['page']) if a.get('page') else ''}".strip(),
             a.get("signing", ""), a.get("online", ""), a.get("hard_copy", ""), {"k": "key", "t": "To fill"}] for i, a in enumerate(anx, 1)]
    for x in d.get("checklist_extra") or []:
        rows.append([str(len(rows) + 1), x.get("document", ""), x.get("ref", ""), x.get("signing", ""), "", "", {"k": "key", "t": "To fill"}])
    for c in d.get("corrigenda") or []:
        rows.append([str(len(rows) + 1), f"Signed copy of {c}", "", "Letterhead", "", "", {"k": "key", "t": "To fill"}])
    ds.table(doc, ["#", "Document", "RFP Ref", "Signing / Notary", "Online", "Hard Copy", "Status"], rows, size=8)
    return {"data": ds.to_bytes(doc), "annexures": len(anx), "to_fill": to_fill}


def run(tid: str, tender: Dict, progress=lambda m: None) -> Dict:
    text = common.tender_text(tid, tender, skill="forms")
    if len(text) < 500:
        raise RuntimeError("Full tender text not found. Upload the tender documents on Analyse once, then run this again.")
    progress("AI is listing the RFP formats and filling them…")
    try:
        d = common.ask(build_prompt(tender, text), task="forms")
    except Exception as e:
        progress(f"AI unavailable ({str(e)[:80]}) — using the standard form library")
        d = {"annexures": [{"annex": f"Form-{i}", "title": LIBRARY[k][0], "library": k, "signing": "Letterhead"}
                           for i, k in enumerate(LIBRARY, 1)] +
             [{"annex": "Form-7", "title": "Bidder Details", "prefill": "bidder"},
              {"annex": "Form-8", "title": "Average Annual Turnover", "prefill": "turnover 3", "ca": True},
              {"annex": "Form-9", "title": "Certifications", "prefill": "certs"}]}
    progress("Building the forms package…")
    out = build_docx(d, tender)
    t = dict(tender); t.update({k: d.get(k) or t.get(k) for k in ("tender_no", "short_name", "org_short")})
    fname = ds.file_name(t, "Forms")
    from skills.lint import lint_bytes
    conflicts = company.profile().get("data_conflicts", [])
    return {"filename": fname, "data": out["data"], "annexures": out["annexures"], "to_fill": out["to_fill"],
            "confirm_items": conflicts, "lint": lint_bytes(out["data"], fname, client=tender.get("org_name"))}
