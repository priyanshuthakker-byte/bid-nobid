"""
bnb.py — Bid/No-Bid Form, built to the bid-no-bid-v2 house rules.

Form order: client banner → 1 Tender Snapshot (decision folded in, gold key rows) → JV / Consortium Plan (JV only)
→ Scope of Work (summarised, bold heads + bullets) → Manpower (only when the RFP names positions)
→ PQ → TQ → Work Schedule → Payment Schedule → Payment Terms → Notes + Signature → BNB-Status tracker row
(continues straight after the signature, no new page).
Rules: RFP tables keep the RFP's own columns / words; Nascent adds columns after them. Banner = client details only.
No Risk Scorecard / Checklist / Cash Blocked / PBQ-candidate tables. Wide sections print landscape.
Never ';' or '|' as separators. Verdict: CONDITIONAL while a pre-bid query can still fix the gap.
"""
from datetime import date
from typing import Dict, List

from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

import company
from skills import common
from skills import docstyle as ds

TRACKER_COLS = ["Mail Date for Bid No Bid", "Tender ID", "Reference Number", "Portal Or Website", "Tender Title",
                "Tender Published Date", "Bid Submission Deadline", "Days Left", "Pre-Bid Meeting Date", "Days Left2",
                "Pre Bid to Heads", "Pre Bid to Client", "Pre Bid Response by clint side", "EMD Exemption (Y/N)",
                "EMD Amount (₹)", "Tender Processing Fees (₹)", "Tender Amount (₹)", "JV / Consortium Allowed",
                "Remarks / Action"]

RULES = """BID / NO-BID FORM RULES (Nascent house rules — follow exactly):
1. Anything taken from the RFP keeps the RFP's EXACT table structure: same column headers (exact header text), same row
   numbering (1. / a. / i) as printed), same words, every line / bullet in the same order. No shortening, no merging,
   no paraphrase, no fixing typos. Never add rows the RFP does not have. Sub-points a) b) c) each on their own line (use "\\n").
2. Scope of Work is SUMMARISED: bold heading per component + bullets with real quantities / deliverables.
3. Manpower section ONLY when the documents name positions / key personnel / CVs. Never infer roles. Otherwise "manpower": null.
4. Never separate items with ";" or "|" — one item per line.
5. Every Remarks cell starts with an emphasis line: {"k":"ok","t":"proof (cert no / project / figure)"} for Met,
   {"k":"risk","t":"working that fails, e.g. Average = (a+b+c)/3 = Rs x Cr vs Rs y Cr"} for Not Met,
   {"k":"key","t":"what must happen"} for Conditional. TQ remarks first line states marks: {"k":"ok","t":"10 marks — ..."}.
   Assumptions {"k":"asm"}, corrigendum changes {"k":"corr"}, pre-bid query markers {"k":"pbq","t":"PBQ-01: short point"}.
6. Put a PBQ marker on every PQ / TQ criterion where Nascent is not eligible OR not at full marks (worded for full marks),
   and on any clause that mentions consortium / lead bidder / JV while another clause bars it (or the reverse).
7. Verdict: BID = all PQ met solo. CONDITIONAL = met + curable gaps (pre-bid query, consortium/JV, undertaking).
   While the pre-bid window is open (or no pre-bid response yet) and ANY route (solo relaxed criterion, JV, consortium,
   subcontract, certificate accepted) can make Nascent eligible → CONDITIONAL, never NO-BID.
   NO-BID only for: deadline lapsed, value below Rs 25 lakh, domain mismatch (Nascent share < ~15-20% of scope or zero TQ marks
   even in consortium: SAP/ERP OEM, telecom core, NOC/SD-WAN, drone-only survey, GPS/VLTS, hardware supply, civil works),
   closed panel Nascent is not on. Put the reason in decision.hard_stop.
8. Bid mode: SOLO if Nascent qualifies alone (or with non-partner fixes). JV if Nascent cannot qualify alone AND the RFP allows
   JV/consortium/subcontracting of the failed part. In JV mode fill consortium_plan (who leads, who meets which PQ, work split).
9. Value: from RFP; if blank derive from EMD at 2% and mark it as an assumption.
10. Use Nascent facts ONLY from the company profile below. Experience: quote the best-matching projects with value and status.
    Values marked CONFIRM / value_confirm must be shown as {"k":"key","t":"CONFIRM: ..."} — never silently pick one.
    CMMI expires 19-Dec-2026: flag when bid validity / award crosses it. ISO/IEC 42001:2023 counts for AI certificate asks.
11. Page references: printed page number + file name when several files.
12. tracker_remarks: ONE short line, max 160 characters, pattern
    "VERDICT — top 2-3 challenges in short words · Est. Rs x (only if EMD-derived) · latest update". Separators only , · —
13. Notes: verdict basis as {"k":"key"} (TQ projection vs threshold), discrepancies {"k":"risk"}, EMD / exemption,
    physical submission, notarised POA, working days left, penalty / LD, IP, blacklisting, border-country, MSME, language.
"""

SCHEMA = """Return ONE JSON object:
{
 "tender_no": "", "tender_id": "", "short_name": "2-4 word project short name", "org_short": "authority short name e.g. VMC",
 "client": {"name": "", "office": "", "address": "", "contacts": [{"name": "", "designation": "", "phone": "", "email": ""}],
            "phone": "", "email": [""], "website": "", "portal": "", "extra": [""]},
 "snapshot": [{"label": "Tender No. / Tender ID", "value": "", "key": false}, {"label": "Name of Work", "value": ""},
   {"label": "Procuring Authority", "value": ""}, {"label": "Portal", "value": ""}, {"label": "Tender Published Date", "value": ""},
   {"label": "Pre-Bid Query Last Date / E-mail", "value": "", "key": true}, {"label": "Pre-Bid Meeting", "value": ""},
   {"label": "Bid Submission End Date", "value": "", "key": true}, {"label": "Technical Bid Opening", "value": ""},
   {"label": "Estimated Value", "value": "", "key": true}, {"label": "Tender Fee / Processing Fee", "value": ""},
   {"label": "EMD / Exemption", "value": "", "key": true}, {"label": "Performance Security", "value": "", "key": true},
   {"label": "Contract Period", "value": ""}, {"label": "JV / Consortium / Subcontracting", "value": "", "key": true},
   {"label": "Mode of Selection", "value": "", "key": true}, {"label": "Bid Validity", "value": ""}, {"label": "Location", "value": ""}],
 "decision": {"verdict": "BID|CONDITIONAL|NO-BID", "verdict_line": "one line", "reasons": ["top 3 reasons"],
              "action": "single next step", "value": "", "emd": "", "due": "", "hard_stop": ""},
 "bid_mode": "SOLO|JV", "bid_mode_text": "",
 "consortium_plan": [{"label": "", "value": ""}],
 "scope": [{"heading": "", "bullets": [""]}],
 "manpower": null,
 "pq": {"headers": ["exact RFP column headers"], "rows": [{"cells": ["exact RFP cell text, one per header"], "clause": "Cl. / Pg.",
        "status": "Met|Conditional|Not Met", "remarks": [{"k": "ok|risk|key", "t": ""}, "detail line"]}]},
 "tq": {"headers": ["exact RFP column headers"], "rows": [{"cells": [""], "clause": "", "max_marks": "", "nascent_marks": "",
        "remarks": [{"k": "ok", "t": "10 marks — ..."}]}], "total_max": "", "nascent_as_is": "", "nascent_if_pbq": "", "qualifying": ""},
 "work_schedule": {"headers": [""], "rows": [[""]]},
 "payment_schedule": {"headers": [""], "rows": [[""]]},
 "payment_terms": [""],
 "notes": [{"k": "key", "t": ""}, ""],
 "pbq": [{"id": "PBQ-01", "clause": "", "point": "one line"}],
 "tracker": {"tenderId": "", "referenceNo": "", "portal": "", "title": "", "publishedDate": "", "deadline": "",
             "preBidDate": "", "emdExemption": "Yes|No", "emdAmount": "", "processingFee": "", "tenderAmount": "", "jv": ""},
 "tracker_remarks": ""
}
Leave out keys the documents don't give (never invent numbers). Empty tables → {"headers": [], "rows": []}."""


def build_prompt(tender: Dict, text: str) -> str:
    window = "OPEN (or no pre-bid response yet)" if common.prebid_open(tender) else "CLOSED"
    return f"""You are Nascent Info Technologies' senior bid analyst preparing the internal Bid/No-Bid Form for the heads.
Today: {date.today().strftime('%d-%b-%Y')}. Pre-bid window: {window}.

{RULES}

COMPANY PROFILE (only source of Nascent facts):
{common.profile_block(text[:40000])}

ALREADY EXTRACTED (use, but the RFP text below governs):
tender_no={tender.get('tender_no','')} | org={tender.get('org_name','')} | deadline={tender.get('bid_submission_date') or tender.get('deadline','')}
| EMD={tender.get('emd','')} | value={tender.get('estimated_cost','')} | prebid={tender.get('prebid_query_date','')}

TENDER DOCUMENTS (RFP + corrigenda; latest corrigendum governs):
{text}

{SCHEMA}"""


# ── fallback: build the same structure from the app's own analysis (no AI) ──
def from_analysis(tender: Dict) -> Dict:
    def rows(items):
        out = []
        for it in items or []:
            st = it.get("nascent_status", "Review")
            k = "ok" if st == "Met" else "risk" if st == "Not Met" else "key"
            out.append({"cells": [it.get("sl_no", ""), it.get("criteria", ""), it.get("details", "")],
                        "clause": it.get("clause_ref", ""), "status": st,
                        "remarks": [{"k": k, "t": it.get("nascent_remark", "")}]})
        return out
    v = tender.get("verdict") or (tender.get("overall_verdict") or {}).get("verdict", "REVIEW")
    return {
        "tender_no": tender.get("tender_no", ""), "short_name": (tender.get("tender_name") or tender.get("brief") or "")[:40],
        "client": {"name": tender.get("org_name", ""), "portal": tender.get("portal", ""), "extra": [tender.get("contact", "")]},
        "snapshot": [{"label": a, "value": tender.get(b, ""), "key": k} for a, b, k in [
            ("Tender No.", "tender_no", False), ("Name of Work", "tender_name", False), ("Procuring Authority", "org_name", False),
            ("Pre-Bid Query Last Date", "prebid_query_date", True), ("Pre-Bid Meeting", "prebid_meeting", False),
            ("Bid Submission End Date", "bid_submission_date", True), ("Estimated Value", "estimated_cost", True),
            ("Tender Fee", "tender_fee", False), ("EMD / Exemption", "emd", True), ("Performance Security", "performance_security", True),
            ("Contract Period", "contract_period", False), ("JV / Consortium", "jv_allowed", True),
            ("Mode of Selection", "mode_of_selection", True), ("Location", "location", False)]],
        "decision": {"verdict": v, "verdict_line": (tender.get("overall_verdict") or {}).get("reason", tender.get("reason", "")),
                     "reasons": [], "action": "Review the rule-based form against the RFP (AI was not available)",
                     "value": tender.get("estimated_cost", ""), "emd": tender.get("emd", ""), "due": tender.get("bid_submission_date", "")},
        "bid_mode": "SOLO",
        "scope": [{"heading": "Scope of Work", "bullets": tender.get("scope_items", [])}],
        "pq": {"headers": ["Sl. No.", "Criteria", "Documents Required"], "rows": rows(tender.get("pq_criteria"))},
        "tq": {"headers": ["Sl. No.", "Criteria", "Marks"], "rows": [
            {"cells": [r["cells"][0], r["cells"][1], r["cells"][2]], "clause": r["clause"], "remarks": r["remarks"]}
            for r in rows(tender.get("tq_criteria"))]},
        "payment_terms": tender.get("payment_terms", []),
        "notes": [{"k": "asm", "t": "Prepared from the rule-based analysis — verify every row against the RFP."}] + list(tender.get("notes", [])),
        "tracker_remarks": "",
    }


# ── builder ───────────────────────────────────────────────────
def _banner(doc, d: Dict, verdict: str):
    c = d.get("client", {}) or {}
    t = doc.add_table(rows=1, cols=2); t.style = "Table Grid"
    left, right = t.rows[0].cells
    lines = [{"k": "b", "t": c.get("name", "")}]
    for k in ("office", "address"):
        if c.get(k):
            lines.append(c[k])
    for ct in c.get("contacts", []) or []:
        lines.append(" , ".join(x for x in [ct.get("name", ""), ct.get("designation", "")] if x))
        lines += [x for x in [ct.get("phone", ""), ct.get("email", "")] if x]
    if c.get("phone"):
        lines.append("Tel: " + c["phone"])
    for e in (c.get("email") if isinstance(c.get("email"), list) else [c.get("email")]) or []:
        if e:
            lines.append("E-mail: " + e)
    for k in ("website", "portal"):
        if c.get(k):
            lines.append(c[k])
    lines += [x for x in c.get("extra", []) or [] if x]
    ds.cell_write(left, lines, size=8.5, color="FFFFFF", fill="navy")
    for p in left.paragraphs:
        for r in p.runs:
            r.font.color.rgb = ds.RGBColor.from_string("FFFFFF")
    dec = d.get("decision", {}) or {}
    dl = common.days_left(dec.get("due", ""))
    vk = {"BID": "ok", "NO-BID": "risk"}.get(verdict, "key")
    ds.cell_write(right, [{"k": "b", "t": "BID / NO-BID FORM"}, d.get("short_name", ""),
                          {"k": vk, "t": verdict + (" — subject to PBQ acceptance" if verdict == "CONDITIONAL" else "")},
                          dec.get("verdict_line", ""),
                          f"Value: {dec.get('value', '') or '—'}", f"EMD: {dec.get('emd', '') or '—'}",
                          f"Due: {dec.get('due', '') or '—'}" + (f" ({dl} days left)" if dl is not None else ""),
                          {"k": "asm", "t": f"Prepared {date.today().strftime('%d %B %Y')}"}], size=8.5, fill="gold")
    left.width, right.width = Cm(11.5), Cm(6.3)
    doc.add_paragraph()


def _rfp_table(doc, block: Dict, extra_headers: List[str], extra_fn, status_idx=None, size=7.5):
    headers = list(block.get("headers") or [])
    rows = block.get("rows") or []
    if not rows:
        ds.para(doc, {"k": "asm", "t": "Not specified in the tender documents."})
        return
    if not headers:
        n = max(len(r.get("cells", r) if isinstance(r, dict) else r) for r in rows)
        headers = [f"Col {i + 1}" for i in range(n)]
    out = []
    for r in rows:
        cells = list(r.get("cells", []) if isinstance(r, dict) else r)
        cells += [""] * (len(headers) - len(cells))
        out.append(cells[:len(headers)] + (extra_fn(r) if isinstance(r, dict) else [""] * len(extra_headers)))
    ds.table(doc, headers + extra_headers, out, size=size,
             status_col=(len(headers) + status_idx) if status_idx is not None else None)


def build_docx(d: Dict, tender: Dict) -> bytes:
    verdict = common.final_verdict((d.get("decision") or {}).get("verdict", "REVIEW"), tender,
                                   (d.get("decision") or {}).get("hard_stop", ""))
    d.setdefault("decision", {})["verdict"] = verdict
    doc = ds.new_document(letterhead=False, footer_text="Bid / No-Bid Form — Internal")
    _banner(doc, d, verdict)
    n = 0

    def sec(title, landscape=False):
        nonlocal n
        if landscape:
            ds.new_section(doc, True)
        n += 1
        ds.heading(doc, title, number=n)

    # 1 Snapshot (decision folded in)
    sec("Tender Snapshot")
    snap = [r for r in d.get("snapshot", []) if r.get("value")]
    rows = [[r.get("label", ""), r.get("value", "")] for r in snap]
    keys = [i for i, r in enumerate(snap) if r.get("key")]
    dec = d["decision"]
    rows.append([f"Bid Decision — {verdict}", [{"k": "b", "t": dec.get("verdict_line", "")}] + list(dec.get("reasons", []))])
    rows.append(["Action Required Now", {"k": "key", "t": dec.get("action", "")}])
    keys += [len(rows) - 2, len(rows) - 1]
    if d.get("bid_mode_text"):
        rows.insert(0, ["Bid Mode", {"k": "b", "t": d["bid_mode_text"]}]); keys = [k + 1 for k in keys] + [0]
    ds.kv_table(doc, rows, key_rows=keys)

    if d.get("bid_mode") == "JV" and d.get("consortium_plan"):
        sec("JV / Consortium Plan")
        ds.kv_table(doc, [[r.get("label", ""), r.get("value", "")] for r in d["consortium_plan"]])

    sec("Scope of Work")
    for s in d.get("scope", []) or []:
        ds.para(doc, {"k": "b", "t": s.get("heading", "")}, space_after=1)
        for b in s.get("bullets", []) or []:
            ds.para(doc, b, style="List Bullet", space_after=1)

    land = True
    if d.get("manpower") and (d["manpower"].get("rows")):
        sec("Manpower Requirement", landscape=True)
        _rfp_table(doc, d["manpower"], ["Nascent Availability"], lambda r: [r.get("remarks", "")] if isinstance(r, dict) else [""])
        land = False

    sec("Pre-Qualification (PQ) Criteria", landscape=land)
    _rfp_table(doc, d.get("pq", {}), ["Clause / Page", "Nascent Status", "Remarks"],
               lambda r: [r.get("clause", ""), r.get("status", ""), r.get("remarks", "")], status_idx=1)

    sec("Technical Qualification (TQ) Criteria")
    tq = d.get("tq", {}) or {}
    _rfp_table(doc, tq, ["Clause / Page", "Max Marks", "Nascent Est.", "Remarks"],
               lambda r: [r.get("clause", ""), r.get("max_marks", ""), r.get("nascent_marks", ""), r.get("remarks", "")])
    if tq.get("total_max") or tq.get("nascent_as_is"):
        ds.para(doc, [{"k": "key", "t": f"TQ total: Nascent {tq.get('nascent_as_is', '?')} / {tq.get('total_max', '?')} as the RFP stands"
                       + (f" — {tq['nascent_if_pbq']} if all PBQs are accepted" if tq.get("nascent_if_pbq") else "")
                       + (f" (qualifying {tq['qualifying']})" if tq.get("qualifying") else "")}])

    for key, title in (("work_schedule", "Work Schedule"), ("payment_schedule", "Payment Schedule")):
        sec(title)
        _rfp_table(doc, d.get(key) or {}, [], lambda r: [])

    sec("Payment Terms")
    ds.para(doc, d.get("payment_terms") or [{"k": "asm", "t": "Not specified in the tender documents."}])

    sec("Notes")
    ds.para(doc, d.get("notes") or [])
    if d.get("pbq"):
        ds.para(doc, {"k": "b", "t": "Pre-Bid Query points"}, space_after=1)
        ds.para(doc, [{"k": "pbq", "t": f"{q.get('id', '')}: {q.get('clause', '')} — {q.get('point', '')}"} for q in d["pbq"]])

    # signature
    cp = company.contact_person()
    sig = doc.add_table(rows=1, cols=3); sig.style = "Table Grid"
    for cell, lines in zip(sig.rows[0].cells, [
            [{"k": "b", "t": "Prepared by"}, cp.get("name", ""), cp.get("designation", ""), company.name()],
            [{"k": "b", "t": "Reviewed by"}, " ", " "], [{"k": "b", "t": "Approved by"}, " ", " "]]):
        ds.cell_write(cell, lines, size=8.5)

    # tracker row — straight after the signature, same page
    tr = d.get("tracker", {}) or {}
    dl1 = common.days_left(tr.get("deadline") or dec.get("due", ""))
    dl2 = common.days_left(tr.get("preBidDate", ""))
    p = doc.add_paragraph(); p.paragraph_format.space_before = Pt(8)
    ds.write_line(p, {"k": "b", "t": "BNB-Status Tracker Row (copy the row into the sheet)"})
    row = [date.today().strftime("%d %B %Y"), tr.get("tenderId") or tender.get("t247_id", ""),
           tr.get("referenceNo") or d.get("tender_no", ""), tr.get("portal", ""), tr.get("title") or tender.get("tender_name", ""),
           tr.get("publishedDate", ""), tr.get("deadline") or dec.get("due", ""), "" if dl1 is None else str(dl1),
           tr.get("preBidDate", ""), "" if dl2 is None else str(dl2), "", "", "", tr.get("emdExemption", ""),
           tr.get("emdAmount", ""), tr.get("processingFee", ""), tr.get("tenderAmount", ""), tr.get("jv", ""),
           (d.get("tracker_remarks") or verdict)[:160]]
    ds.table(doc, TRACKER_COLS, [row], size=6.5)
    return ds.to_bytes(doc)


def run(tid: str, tender: Dict, progress=lambda m: None) -> Dict:
    text = common.tender_text(tid, tender, skill="bnb")
    used_ai = True
    if len(text) < 500:
        raise RuntimeError("Full tender text not found. Upload the tender documents on Analyse once, then run this again.")
    progress("AI is reading the full tender (Bid/No-Bid rules)…")
    try:
        d = common.ask(build_prompt(tender, text), task="bnb")
    except Exception as e:
        progress(f"AI unavailable ({str(e)[:80]}) — building from the rule-based analysis")
        d, used_ai = from_analysis(tender), False
    progress("Building the Word form…")
    data = build_docx(d, tender)
    verdict = d["decision"]["verdict"]
    t = dict(tender); t.update({k: d.get(k) or t.get(k) for k in ("tender_no", "short_name", "org_short")})
    fname = ds.file_name(t, "BNB", verdict)
    from skills.lint import lint_bytes
    return {"filename": fname, "data": data, "verdict": verdict, "used_ai": used_ai, "json": d,
            "lint": lint_bytes(data, fname, client=(d.get("client") or {}).get("name"))}
