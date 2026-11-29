"""
proposal.py — Technical proposal written to the RFP's marks (bid-proposal rules).

1. Marks map first: one row per TQ criterion (verbatim) with max marks, Nascent's conservative slab today, evidence, gap action.
   Self-score = secured / at risk / unreachable + the three cheapest marks to gain.
2. Structure = the RFP's own (TECH-1.. / Section formats) in its order; default skeleton only when the RFP prescribes none.
3. Every section: criterion callout → their problem in their words (with page) → numbered approach
   (what / output / tool-standard / who) → proof (Nascent project + number) → one-line benefit.
4. Work plan (Gantt from the RFP timeline), team table (positions; names only from current staff), compliance matrix.
5. No marketing language (banned-phrase check), honesty rules: no invented project / certificate / person.
"""
import re
from datetime import date
from typing import Dict, List

from docx.enum.text import WD_ALIGN_PARAGRAPH

import company
from skills import common
from skills import docstyle as ds

BANNED = ["leverage", "robust", "seamless", "cutting-edge", "state-of-the-art", "holistic", "synergy", "world-class",
          "best-in-class", "end-to-end journey", "empower", "unlock", "paradigm", "game-changer", "one-stop solution",
          "fast-paced world"]

RULES = f"""TECHNICAL PROPOSAL RULES (Nascent house rules):
1. MARKS MAP FIRST: one row per TQ criterion — criterion VERBATIM, max marks, slabs, evidence needed, nascent_now (the
   conservative slab Nascent reaches today with real evidence; if unsure take the lower), section that answers it, gap_action.
2. STRUCTURE = the RFP's own technical proposal formats / sections (e.g. TECH-1 to TECH-7) with its titles, numbering and order,
   respecting page limits. Only if the RFP prescribes none use: Understanding of Scope · Approach & Methodology · Work Plan ·
   Team & Deployment · Relevant Experience · Comments on ToR · Compliance Matrix.
3. EVERY SECTION: (a) callout "Evaluation criterion addressed: <TQ id + text> — <max> marks"; (b) the client's problem in their
   words with RFP page; (c) approach as numbered steps, each {{step, what, output, tool_standard, who}}; (d) proof — a Nascent
   project with a number (VMC ~7 lakh properties surveyed, PCSCL 6,04,295 properties geo-tagged, OGC WMS/WFS, GIGW 3.0,
   ISO 27001); (e) one-sentence benefit.
4. Sentences <= 25 words, active voice, "we" for Nascent, the client's short name for the client. Digits with Indian grouping.
5. BANNED words: {', '.join(BANNED)}. Use the concrete thing instead.
6. HONESTY: never claim a project, number, certificate or person not in the profile. Ongoing stays ongoing, consortium says so.
   CONFIRM values printed as "CONFIRM: ...". A gap is addressed with a credible route (partner, OEM tie-up, hire before deployment).
7. JV mode: name Nascent's components; partner scope written neutrally ("the Consortium Lead will ...").
8. TEAM: positions with RFP minimum qualification / experience / role / deployment; propose positions, not people, unless the TQ
   scores CVs. Never name anyone who has left.
9. GANTT from the RFP's timeline: rows [activity, start_month, end_month], mark payment milestones.
10. COMPLIANCE MATRIX: a row for every "shall / must / should / will be required" in scope and PQ:
    clause/page · requirement (short verbatim) · Compliant / Partly compliant / Not compliant · where answered."""

SCHEMA = """Return ONE JSON object:
{"tender_no": "", "work": "", "short_name": "", "org_short": "", "client_short": "",
 "marks_map": [{"id": "TQ-1", "criterion": "verbatim", "max": 10, "slabs": "", "evidence_needed": "", "nascent_now": 7,
                "section": "", "gap_action": ""}],
 "qualifying_marks": "",
 "sections": [{"title": "exact RFP format title", "criterion": "TQ-x text — n marks", "understanding": ["2-4 sentences, RFP page"],
               "approach": [{"step": "1", "what": "", "output": "", "tool_standard": "", "who": ""}],
               "body": ["paragraphs / bullet lines"], "proof": ["Nascent project + number"], "benefit": ""}],
 "gantt": {"months": 12, "rows": [["activity", 1, 3]], "milestones": [0]},
 "team": [{"position": "", "qualification": "", "experience": "", "role": "", "deployment": "Onsite, n months"}],
 "compliance": [{"clause": "", "requirement": "", "compliance": "Compliant|Partly compliant|Not compliant", "where": ""}],
 "assumptions": [""]}"""


def selfscore(marks: List[Dict]) -> Dict:
    secured = at_risk = unreachable = total = 0.0
    gains = []
    for m in marks or []:
        try:
            mx = float(m.get("max") or 0); now = float(m.get("nascent_now") or 0)
        except (TypeError, ValueError):
            continue
        total += mx; secured += now
        gap = max(0.0, mx - now)
        act = str(m.get("gap_action", "")).lower()
        if gap and ("not possible" in act or "cannot" in act or "no route" in act):
            unreachable += gap
        elif gap:
            at_risk += gap
            gains.append((gap, m.get("id", ""), m.get("gap_action", "")))
    gains.sort(key=lambda g: -g[0])
    return {"total": total, "secured": secured, "at_risk": at_risk, "unreachable": unreachable,
            "cheapest": [f"{g[1]}: +{g[0]:g} marks — {g[2]}" for g in gains[:3]]}


def prose_warnings(d: Dict) -> List[str]:
    blob = " ".join(str(x) for s in d.get("sections", []) for x in (s.get("body", []) + s.get("understanding", []) + [s.get("benefit", "")]))
    return [w for w in BANNED if re.search(r"\b" + re.escape(w) + r"\b", blob, re.I)]


def build_prompt(tender: Dict, text: str, bnb: Dict = None) -> str:
    tq = ""
    if bnb and bnb.get("tq"):
        import json
        tq = "TQ TABLE FROM THE BID/NO-BID FORM (use it, don't re-derive): " + json.dumps(bnb["tq"], ensure_ascii=False)[:8000]
    return f"""You are Nascent Info Technologies' proposal writer. Write the technical proposal to the RFP's marks.
{RULES}

COMPANY PROFILE (only source of Nascent facts):
{common.profile_block(text[:40000])}
{tq}

TENDER DOCUMENTS:
{text}

{SCHEMA}"""


def build_docx(d: Dict, tender: Dict) -> bytes:
    doc = ds.new_document(letterhead=True, footer_text=f"{company.name()} — Technical Proposal")
    for _ in range(5):
        doc.add_paragraph()
    ds.para(doc, {"k": "b", "t": "TECHNICAL PROPOSAL"}, size=18, align=WD_ALIGN_PARAGRAPH.CENTER)
    ds.para(doc, d.get("work") or tender.get("tender_name", ""), size=12, align=WD_ALIGN_PARAGRAPH.CENTER)
    ds.para(doc, f"Ref: {d.get('tender_no') or tender.get('tender_no', '')}", align=WD_ALIGN_PARAGRAPH.CENTER)
    ds.para(doc, f"Submitted to: {tender.get('org_name', '')}", align=WD_ALIGN_PARAGRAPH.CENTER)
    ds.para(doc, f"Submitted by: {company.name()}", bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
    ds.para(doc, date.today().strftime("%B %Y"), align=WD_ALIGN_PARAGRAPH.CENTER)
    doc.add_page_break()
    ds.heading(doc, "Contents")
    secs = d.get("sections") or []
    ds.para(doc, [f"{i}. {s.get('title', '')}" for i, s in enumerate(secs, 1)] +
            [f"{len(secs) + 1}. Work Plan", f"{len(secs) + 2}. Team & Deployment", "Annexure A — Compliance Matrix",
             "Annexure B — Assumptions"])
    for i, s in enumerate(secs, 1):
        doc.add_page_break()
        ds.heading(doc, s.get("title", ""), number=i)
        if s.get("criterion"):
            ds.para(doc, {"k": "key", "t": "Evaluation criterion addressed: " + s["criterion"]})
        ds.para(doc, s.get("understanding") or [])
        if s.get("approach"):
            ds.table(doc, ["Step", "What we do", "Output", "Tool / Standard", "Responsibility"],
                     [[a.get("step", ""), a.get("what", ""), a.get("output", ""), a.get("tool_standard", ""), a.get("who", "")]
                      for a in s["approach"]], size=8.5)
        ds.para(doc, s.get("body") or [])
        if s.get("proof"):
            ds.para(doc, [{"k": "ok", "t": p} for p in s["proof"]])
        if s.get("benefit"):
            ds.para(doc, {"k": "b", "t": "Benefit to the Authority: " + s["benefit"]})
    g = d.get("gantt") or {}
    months = int(g.get("months") or 12)
    months = max(1, min(months, 36))
    doc.add_page_break()
    ds.heading(doc, "Work Plan", number=len(secs) + 1)
    rows = []
    for ri, r in enumerate(g.get("rows") or []):
        try:
            act, a, b = r[0], int(r[1]), int(r[2])
        except Exception:
            continue
        rows.append([{"k": "b", "t": act} if ri in (g.get("milestones") or []) else act] +
                    ["X" if a <= m <= b else "" for m in range(1, months + 1)])
    if rows:
        t = ds.table(doc, ["Activity"] + [f"M{m}" for m in range(1, months + 1)], rows, size=7)
        for row in t.rows[1:]:
            for c in row.cells[1:]:
                if c.text.strip() == "X":
                    c.text = ""; ds.shade(c, "navy")
    ds.heading(doc, "Team & Deployment", number=len(secs) + 2)
    ds.table(doc, ["Position", "Qualification (RFP minimum)", "Experience", "Role", "Deployment"],
             [[t.get("position", ""), t.get("qualification", ""), t.get("experience", ""), t.get("role", ""), t.get("deployment", "")]
              for t in d.get("team") or []], size=8.5)
    ds.new_section(doc, True)
    ds.heading(doc, "Annexure A — Compliance Matrix")
    ds.table(doc, ["#", "RFP Clause / Page", "Requirement", "Compliance", "Where answered"],
             [[str(i), c.get("clause", ""), c.get("requirement", ""), c.get("compliance", ""), c.get("where", "")]
              for i, c in enumerate(d.get("compliance") or [], 1)], size=8, status_col=3)
    ds.heading(doc, "Annexure B — Assumptions")
    ds.para(doc, [{"k": "asm", "t": a} for a in d.get("assumptions") or ["None"]])
    return ds.to_bytes(doc)


def selfscore_docx(d: Dict, score: Dict, tender: Dict) -> bytes:
    """Internal marks map + self-score (for the heads, not for submission)."""
    doc = ds.new_document(footer_text="TQ Self-Score — Internal", landscape=True)
    ds.heading(doc, f"TQ Self-Score — {d.get('short_name') or tender.get('tender_name', '')[:60]}")
    ds.kv_table(doc, [["Total marks", f"{score['total']:g}"], ["Secured today", {"k": "ok", "t": f"{score['secured']:g}"}],
                      ["At risk (gain possible)", {"k": "key", "t": f"{score['at_risk']:g}"}],
                      ["Unreachable", {"k": "risk", "t": f"{score['unreachable']:g}"}],
                      ["Qualifying marks", d.get("qualifying_marks", "")],
                      ["Cheapest marks to gain", score["cheapest"] or ["—"]]], key_rows=[1, 2, 5])
    doc.add_paragraph()
    ds.table(doc, ["ID", "Criterion (verbatim)", "Max", "Nascent now", "Evidence needed", "Section", "Gap action"],
             [[m.get("id", ""), m.get("criterion", ""), str(m.get("max", "")), str(m.get("nascent_now", "")),
               m.get("evidence_needed", ""), m.get("section", ""), m.get("gap_action", "")] for m in d.get("marks_map") or []], size=8)
    return ds.to_bytes(doc)


def run(tid: str, tender: Dict, progress=lambda m: None, bnb_json: Dict = None) -> Dict:
    text = common.tender_text(tid, tender, skill="proposal")
    if len(text) < 500:
        raise RuntimeError("Full tender text not found. Upload the tender documents on Analyse once, then run this again.")
    progress("AI is building the marks map and writing the proposal…")
    d = common.ask(build_prompt(tender, text, bnb_json), task="proposal")
    if not d.get("sections"):
        raise RuntimeError("AI returned no proposal sections — try again")
    score = selfscore(d.get("marks_map", []))
    progress("Building the proposal and self-score…")
    data = build_docx(d, tender)
    t = dict(tender); t.update({k: d.get(k) or t.get(k) for k in ("tender_no", "short_name", "org_short")})
    from skills.lint import lint_bytes
    fname = ds.file_name(t, "TechProposal")
    return {"filename": fname, "data": data, "score": score, "banned_words": prose_warnings(d),
            "extra_files": [{"filename": ds.file_name(t, "TQSelfScore"), "data": selfscore_docx(d, score, t)}],
            "lint": lint_bytes(data, fname, client=tender.get("org_name"))}
