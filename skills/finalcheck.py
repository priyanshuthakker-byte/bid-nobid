"""
finalcheck.py — Final pre-submission check of a finished bid package (bid-final-check rules).

Read-only: never edits the bid files. Two passes, run one after the other and labelled honestly
("two-pass review, single session"):
  Pass A — compliance clerk: every document / form / evidence the RFP asks for → Present / Partial / Missing / Check
  Pass B — hostile evaluator: reasons a committee would reject or mark down (facts vs company profile, consistency,
           claims without evidence, leavers named, certificate validity vs bid validity, POA, price in technical envelope)
Plus the automatic lint gate on every file and the Submission Proof Record (name, size, pages, SHA-256).
Verdict: NOT READY (any missing mandatory item / knockout) · READY WITH FIXES · READY.
Latest document governs: corrigendum > pre-bid response > RFP. Prices are never computed or suggested.
"""
import hashlib
import io
import re
import tempfile
import zipfile
from datetime import date
from pathlib import Path
from typing import Dict, List, Tuple

import company
from skills import common
from skills import docstyle as ds
from skills.lint import lint_bytes, lint_text

RULES_A = """PASS A — COMPLIANCE CLERK. From the RFP text list every document / form / annexure / certificate / evidence the
bidder must submit (with clause + printed page; mark corrigendum changes "(Corr-N)"), plus EMD / fee / exemption proof,
POA, signatures / stamps / notarisation, envelope or cover separation, page limits, file size / format rules.
For each requirement find it in the PACK INVENTORY and set status Present / Partial / Missing / Check, with pack_ref
(file + page if known). "Not found" if the pack does not show it. Unreadable → "Check" (never Present).
Return JSON: {"tender_no": "", "deadline": "", "requirements": [{"item": "", "rfp_ref": "", "mandatory": true,
"status": "Present|Partial|Missing|Check", "pack_ref": "", "note": ""}], "format_checks": [{"check": "", "status": "", "where": ""}]}"""

RULES_B = """PASS B — HOSTILE EVALUATOR. Act as the evaluation committee looking for a reason to reject or mark down. Check the PACK
TEXT against the RFP and the COMPANY PROFILE: wrong or inconsistent facts (turnover, net worth, CIN, PAN, GSTIN, Udyam, address,
employee count, certificate numbers / validity), inconsistency between forms, claims without evidence, inflated credentials,
people who have left named in the team, certificate validity vs bid validity (CMMI expires 19-Dec-2026), POA / signatory
authority, unsigned mandatory forms, price appearing in the technical envelope, figures vs words mismatch, wrong client name
left from another bid, TQ marks lost through missing evidence. Every finding cites the RFP clause / page AND the pack file / page.
Do NOT compute or suggest prices. Return JSON: {"findings": [{"area": "", "finding": "", "rfp_ref": "", "pack_ref": "",
"severity": "Blocker|Major|Minor", "fix": "", "owner": "Parthav|Hitesh Patel|Accounts|CA|HR|Tech"}]}"""


def _pages(name: str, data: bytes) -> str:
    try:
        if name.lower().endswith(".pdf"):
            from pypdf import PdfReader
            return str(len(PdfReader(io.BytesIO(data)).pages))
    except Exception:
        return "?"
    return ""


MAX_TOTAL_BYTES = 200 * 1024 * 1024   # whole package after expansion (Render has 512 MB RAM)
MAX_ENTRY_BYTES = 60 * 1024 * 1024
MAX_FILES = 300
MAX_ZIP_DEPTH = 2


def unpack(files: List[Tuple[str, bytes]], _depth: int = 0, _budget: list = None) -> List[Tuple[str, bytes]]:
    """Expand ZIPs with hard limits: total expanded size, per-entry size, file count and nesting depth
    (a small 'zip bomb' upload must not exhaust memory). Sizes are checked from the ZIP header and
    re-checked while reading, so a lying header cannot get past the budget."""
    budget = _budget if _budget is not None else [MAX_TOTAL_BYTES, MAX_FILES]
    out = []
    for name, data in files:
        if budget[1] <= 0:
            break
        if name.lower().endswith(".zip") and _depth < MAX_ZIP_DEPTH:
            try:
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    for info in z.infolist():
                        if budget[1] <= 0 or budget[0] <= 0:
                            break
                        if info.is_dir() or info.file_size > min(MAX_ENTRY_BYTES, budget[0]):
                            continue
                        with z.open(info) as fh:
                            blob = fh.read(min(MAX_ENTRY_BYTES, budget[0]) + 1)
                        if len(blob) > min(MAX_ENTRY_BYTES, budget[0]):
                            continue   # header understated the size — skip
                        budget[0] -= len(blob)
                        inner = "/".join(x for x in re.split(r"[\\/]", info.filename) if x not in ("", ".", ".."))
                        out.extend(unpack([(f"{name[:-4]}/{inner}", blob)], _depth + 1, budget))
            except Exception:
                out.append((name, data)); budget[1] -= 1
        else:
            out.append((name, data)); budget[1] -= 1
    return out


def read_text(name: str, data: bytes) -> str:
    from extractor import read_document
    suffix = Path(name).suffix.lower()
    if suffix not in (".pdf", ".docx", ".doc", ".xlsx", ".xls", ".txt", ".html", ".htm"):
        return ""
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=True) as f:
        f.write(data); f.flush()
        try:
            return read_document(Path(f.name)) or ""
        except Exception:
            return ""


def run(tid: str, tender: Dict, files: List[Tuple[str, bytes]], progress=lambda m: None) -> Dict:
    rfp = common.tender_text(tid, tender, limit=60_000, skill="finalcheck")
    if len(rfp) < 500:
        raise RuntimeError("RFP text not found for this tender. Analyse the RFP + corrigenda first, then run the final check.")
    progress("Reading the bid package…")
    pack = unpack(files)
    proof, inventory, texts, lint_rows = [], [], [], []
    client = tender.get("org_name", "")
    for name, data in pack:
        txt = read_text(name, data)
        proof.append({"file": name, "size_kb": round(len(data) / 1024, 1), "pages": _pages(name, data),
                      "sha256": hashlib.sha256(data).hexdigest()})
        if name.lower().endswith((".docx", ".xlsx")):
            lr = lint_bytes(data, name, client=client)
        else:
            lr = lint_text(txt, name, [], client=client)
        if not txt.strip() and name.lower().endswith(".pdf"):
            lr["warnings"].append("No text layer (scanned PDF) — NOT ASSESSED, check by eye")
        lint_rows.append(lr)
        heads = "; ".join(dict.fromkeys(re.findall(r"(?im)^\s*((?:annexure|appendix|form|format|schedule)[\s\-]*[\w\.\-]{0,8}[^\n]{0,60})", txt)))[:400]
        inventory.append(f"- {name} ({len(txt)} chars, {_pages(name, data) or '-'} pages) titles: {heads}")
        texts.append(f"=== {name} ===\n{txt[:12000]}")
    pack_text = "\n\n".join(texts)[:90_000]

    progress("Pass A — compliance clerk…")
    a = common.ask(task="finalcheck", prompt=f"""{RULES_A}

RFP + CORRIGENDA + PRE-BID RESPONSE (latest governs):
{rfp}

PACK INVENTORY:
{chr(10).join(inventory)}

PACK TEXT (excerpts):
{pack_text[:40000]}""")
    progress("Pass B — hostile evaluator…")
    b = common.ask(task="finalcheck", prompt=f"""{RULES_B}

COMPANY PROFILE (true facts):
{common.profile_block(rfp[:40000])}

RFP (excerpt):
{rfp[:50000]}

PACK TEXT:
{pack_text}""")

    reqs = a.get("requirements", []) or []
    finds = b.get("findings", []) or []
    for lr in lint_rows:
        for e in lr["errors"]:
            finds.append({"area": "Automatic check", "finding": e, "pack_ref": lr["file"], "severity": "Major", "fix": "Correct and re-save", "owner": "Parthav"})
    missing_mand = [r for r in reqs if r.get("mandatory", True) and r.get("status") == "Missing"]
    blockers = [f for f in finds if f.get("severity") == "Blocker"]
    if missing_mand or blockers:
        verdict = "NOT READY"
    elif any(r.get("status") in ("Partial", "Check") for r in reqs) or any(f.get("severity") in ("Major", "Minor") for f in finds):
        verdict = "READY WITH FIXES"
    else:
        verdict = "READY"
    deadline = a.get("deadline") or tender.get("bid_submission_date") or tender.get("deadline", "")
    dl = common.days_left(deadline)

    progress("Building the report…")
    doc = ds.new_document(footer_text="Final Check Report — Internal", landscape=True)
    vk = {"READY": "ok", "NOT READY": "risk"}.get(verdict, "key")
    ds.heading(doc, f"Final Check — {tender.get('tender_name') or tender.get('brief', '')[:80]}")
    ds.kv_table(doc, [["Tender", a.get("tender_no") or tender.get("tender_no", "")], ["Verdict", {"k": vk, "t": verdict}],
                      ["Deadline", f"{deadline}" + (f" ({dl} days left)" if dl is not None else "")],
                      ["Review", "Two-pass review (single session) — Pass A compliance clerk, Pass B hostile evaluator"],
                      ["Files checked", str(len(pack))],
                      ["Fixes", f"{len(blockers) + len(missing_mand)} Blocker · {sum(1 for f in finds if f.get('severity') == 'Major')} Major · "
                                f"{sum(1 for f in finds if f.get('severity') == 'Minor')} Minor"]], key_rows=[1, 2])
    ds.heading(doc, "Fixes (Blockers first)", number=1)
    order = {"Blocker": 0, "Major": 1, "Minor": 2}
    fix_rows = [[{"k": "risk", "t": "Blocker"}, f"Missing: {r.get('item', '')}", r.get("rfp_ref", ""), "", "Parthav"] for r in missing_mand]
    for f in sorted(finds, key=lambda x: order.get(x.get("severity"), 3)):
        sev = f.get("severity", "")
        fix_rows.append([{"k": {"Blocker": "risk", "Major": "key"}.get(sev, ""), "t": sev},
                         [f.get("finding", ""), {"k": "b", "t": "Fix: " + f.get("fix", "")}] if f.get("fix") else f.get("finding", ""),
                         f.get("rfp_ref", ""), f.get("pack_ref", ""), f.get("owner", "")])
    ds.table(doc, ["Priority", "What to fix", "RFP ref", "Pack file / page", "Owner"], fix_rows, size=8)
    ds.heading(doc, "Pass A — Requirements vs Package", number=2)
    ds.table(doc, ["#", "Requirement", "RFP ref", "Mandatory", "Status", "Pack ref", "Note"],
             [[str(i), r.get("item", ""), r.get("rfp_ref", ""), "Yes" if r.get("mandatory", True) else "No",
               r.get("status", ""), r.get("pack_ref", ""), r.get("note", "")] for i, r in enumerate(reqs, 1)], size=8, status_col=4)
    if a.get("format_checks"):
        ds.table(doc, ["Format check", "Status", "Where"], [[c.get("check", ""), c.get("status", ""), c.get("where", "")] for c in a["format_checks"]], size=8)
    ds.heading(doc, "Pass B — Evaluator Findings", number=3)
    ds.table(doc, ["Area", "Finding", "RFP ref", "Pack ref", "Severity"],
             [[f.get("area", ""), f.get("finding", ""), f.get("rfp_ref", ""), f.get("pack_ref", ""), f.get("severity", "")] for f in finds], size=8)
    ds.heading(doc, "Automatic Checks (per file)", number=4)
    ds.table(doc, ["File", "Result", "Errors", "Warnings", "To fill"],
             [[l["file"], {"k": {"PASS": "ok", "FAIL": "risk"}.get(l["verdict"], "key"), "t": l["verdict"]},
               l["errors"] or "—", l["warnings"] or "—", l["to_fill"] or "—"] for l in lint_rows], size=7.5)
    ds.heading(doc, "Submission Proof Record", number=5)
    ds.table(doc, ["File", "Size (KB)", "Pages", "SHA-256"], [[p["file"], str(p["size_kb"]), p["pages"], p["sha256"]] for p in proof], size=7)
    ds.para(doc, ["", "Submitted by: ______________________   Portal: ______________________",
                  "Receipt / acknowledgement no.: ______________________   Date-time: ______________________",
                  {"k": "asm", "t": "If any file changes after this check, re-run the check before upload."}])
    data = ds.to_bytes(doc)
    t = dict(tender)
    fname = ds.file_name(t, "FinalCheck", verdict.replace(" ", ""))
    return {"filename": fname, "data": data, "verdict": verdict, "days_left": dl,
            "blockers": [r.get("item") for r in missing_mand] + [f.get("finding") for f in blockers][:10],
            "counts": {"files": len(pack), "requirements": len(reqs), "findings": len(finds)}}
