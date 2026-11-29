"""
Excel Processor v3 - Reads T247 Excel and classifies tenders
FIXED: Added invalidate_rules_cache() so profile saves take effect immediately
FIXED: Added 'bid' key handling in classify_tender
"""

import re, json
from pathlib import Path
from typing import List, Dict
from datetime import datetime, date

PROFILE_PATH = Path(__file__).parent / "nascent_profile.json"

# Cache for bid rules — invalidated when profile is saved
_rules_cache = None

def invalidate_rules_cache():
    """Call this after saving nascent_profile.json to force fresh rule load."""
    global _rules_cache
    _rules_cache = None

def load_rules() -> Dict:
    global _rules_cache
    if _rules_cache is not None:
        return _rules_cache
    try:
        p = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
        _rules_cache = p.get("bid_rules", {})
        return _rules_cache
    except Exception:
        return {}

def classify_tender(brief: str, estimated_cost: float,
                    eligibility: str, checklist: str) -> Dict:
    rules = load_rules()

    dnb_keywords = [k.lower().strip() for k in rules.get("do_not_bid", [])]
    dnb_remarks = {k.lower(): v for k, v in rules.get("do_not_bid_remarks", {}).items()}
    cond_keywords = [k.lower().strip() for k in rules.get("conditional", [])]
    pref_keywords = [k.lower().strip() for k in rules.get("preferred_sectors", [])]
    bid_keywords = [k.lower().strip() for k in rules.get("bid", [])]  # FIXED: explicit BID list
    min_val = rules.get("min_project_value_cr", 0.25)
    max_val = rules.get("max_project_value_cr", 100)

    brief_lower = str(brief or "").lower().strip()
    full_text = " ".join([str(brief or ""), str(eligibility or ""), str(checklist or "")]).lower()

    # Rule 1: DO NOT BID
    for kw in dnb_keywords:
        if kw in brief_lower:
            if any(pk in brief_lower for pk in pref_keywords):
                continue
            remark = dnb_remarks.get(kw, "")
            for dk, dr in dnb_remarks.items():
                if dk in brief_lower:
                    remark = dr
                    break
            if not remark:
                remark = f"Matches NO-BID rule: '{kw}' — not Nascent's service domain."
            return {"verdict": "NO-BID", "verdict_color": "RED", "reason": remark}

    # Rule 2: Value too low
    if estimated_cost and 0 < estimated_cost < (min_val * 1_00_00_000):
        return {"verdict": "NO-BID", "verdict_color": "RED",
                "reason": f"Project value below Nascent minimum threshold of Rs. {min_val} Cr."}

    # Rule 3: Value too high
    if estimated_cost and estimated_cost > (max_val * 1_00_00_000):
        return {"verdict": "CONDITIONAL", "verdict_color": "AMBER",
                "reason": f"Project value exceeds Rs. {max_val} Cr. Verify turnover eligibility. Raise pre-bid query for MSME relaxation."}

    # Rule 4: CONDITIONAL triggers
    for kw in cond_keywords:
        if kw in full_text:
            return {"verdict": "CONDITIONAL", "verdict_color": "AMBER",
                    "reason": f"Conditional trigger: '{kw}' — verify eligibility and raise pre-bid query."}

    # Rule 5: Explicit BID keywords (FIXED — was dead because 'bid' key missing)
    if bid_keywords:
        matched_bid = [kw for kw in bid_keywords if kw in full_text]
        if matched_bid:
            return {"verdict": "BID", "verdict_color": "GREEN",
                    "reason": f"Explicit BID match: {', '.join(matched_bid[:3])}."}

    # Rule 6: Preferred sectors → BID
    matched = [kw for kw in pref_keywords if kw in full_text]
    if matched:
        return {"verdict": "BID", "verdict_color": "GREEN",
                "reason": f"Matches Nascent preferred sector: {', '.join(matched[:3])}."}

    # Rule 7: Corrigendum → REVIEW
    if "corrigendum" in brief_lower or "addendum" in brief_lower:
        return {"verdict": "REVIEW", "verdict_color": "BLUE",
                "reason": "Corrigendum/Addendum — check original tender first."}

    # Rule 8: Default
    return {"verdict": "REVIEW", "verdict_color": "BLUE",
            "reason": "Requires manual review — insufficient data to auto-classify."}

def days_left(deadline_str: str) -> int:
    if not deadline_str:
        return 999
    for fmt in ["%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d %b %Y"]:
        try:
            d = datetime.strptime(str(deadline_str).split()[0], fmt).date()
            return (d - date.today()).days
        except Exception:
            continue
    return 999

def deadline_status(dl: int) -> str:
    if dl < 0: return "EXPIRED"
    if dl == 0: return "TODAY"
    if dl <= 3: return "URGENT"
    if dl <= 7: return "THIS_WEEK"
    if dl <= 14: return "SOON"
    return "OK"

def _state_from_location(loc: str) -> str:
    """'City, State, Country' → State"""
    parts = [p.strip() for p in (loc or "").split(",")]
    return parts[1] if len(parts) >= 3 else (parts[0] if parts else "")

def _to_num(val) -> float:
    try:
        return float(str(val).replace(",", "")) if val else 0.0
    except Exception:
        return 0.0

def process_excel(filepath: str) -> List[Dict]:
    import openpyxl
    # read_only streams rows instead of loading the whole workbook — Tender247 exports run to 3,000 rows / 2 MB
    wb = openpyxl.load_workbook(filepath, data_only=True, read_only=True)
    all_tenders = []

    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        sn = sheet_name.lower().strip()
        is_gem = (sn == "gem tenders" or sn.startswith("gem")) and "non" not in sn
        source = "GeM" if is_gem else "Non-GeM"

        # header row = first row (of the top 10) that has a T247 ID / tender brief column
        head_rows = list(ws.iter_rows(min_row=1, max_row=10, values_only=True))
        hdr_i = next((i for i, r in enumerate(head_rows)
                      if any(str(c or "").strip().lower() in ("t247 id", "t247id", "tender brief", "brief") for c in r)), 0)
        if not head_rows:
            continue
        headers = [re.sub(r"\s+", " ", str(c or "")).strip().lower() for c in head_rows[hdr_i]]

        def col(*names):
            for name in names:
                for i, h in enumerate(headers):
                    if name in h:
                        return i
            return None

        idx = {
            "t247_id":      col("t247 id", "t247id"),
            "ref_no":       col("reference no", "ref no"),
            "brief":        col("tender brief", "brief", "description", "title"),
            "cost":         col("estimated cost", "cost", "value"),
            "deadline":     col("deadline", "last date", "submission date"),
            "location":     col("location", "state", "city"),
            "org":          col("organization", "organisation", "dept"),
            "doc_fee":      col("document fee", "doc fee", "tender fee"),
            "emd":          col("emd", "earnest"),
            "msme":         col("msme exemption", "msme"),
            "startup":      col("startup exemption", "startup"),
            "quantity":     col("quantity"),
            "eligibility":  col("eligibility criteria", "eligibility"),
            "checklist":    col("checklist"),
            # GeM-specific
            "bid_opening":  col("bid opening date", "opening date"),
            "bid_validity": col("bid offer validity", "validity"),
            "ministry":     col("ministry", "ministry/state"),
            "department":   col("department name"),
            "office":       col("office name"),
            "turnover_req": col("minimum average annual turnover", "turnover of the bidder"),
            "exp_years":    col("years of past experience", "past experience required"),
            "contract_per": col("contract period"),
            "similar_cat":  col("similar category"),
            "eval_method":  col("evaluation method"),
            "pbg_pct":      col("epbg percentage", "pbg percentage"),
            "mse_pref":     col("mse purchase preference"),
            "mii_pref":     col("mii purchase preference"),
            "type_of_bid":  col("type of bid"),
            "doc_required": col("document required from seller"),
            "past_exp":     col("past experience of similar"),
            "prebid":       col("pre bid meeting", "pre-bid meeting", "prebid meeting", "pre bid", "pre-bid", "prebid"),
            "prebid_query": col("query submission", "last date for query", "last date of query", "clarification end"),
            "published":    col("published date", "publish date", "published on", "start date"),
            "portal":       col("website", "portal"),
        }

        for row in ws.iter_rows(min_row=hdr_i + 2, values_only=True):
            t247_id = row[idx["t247_id"]] if idx["t247_id"] is not None else None
            if not t247_id:
                continue

            def cell(key):
                i = idx.get(key)
                return row[i] if i is not None and i < len(row) else ""

            def cs(key):
                v = cell(key)
                if hasattr(v, "strftime"):          # Excel date cell → dd-mm-yyyy like the text dates
                    return v.strftime("%d-%m-%Y")
                return str(v or "").strip()

            brief    = cs("brief")          # full text, no truncation
            cost     = _to_num(cell("cost"))
            deadline = cs("deadline")
            org      = cs("org")
            location = cs("location")
            emd      = _to_num(cell("emd"))
            doc_fee  = cs("doc_fee")
            msme     = cs("msme")
            ref_no   = cs("ref_no")
            elig     = cs("eligibility")
            chklist  = cs("checklist")      # full text, no truncation

            cost_cr = round(cost / 1_00_00_000, 2) if cost else 0
            classification = classify_tender(brief, cost, elig, chklist)
            dl = days_left(deadline)

            tender = {
                # ── Core identity ─────────────────────────────────
                "t247_id":           str(t247_id),
                "ref_no":            ref_no,
                "tender_name":       brief,          # UI uses tender_name
                "brief":             brief,          # also keep brief
                # ── Organisation ─────────────────────────────────
                "org_name":          org,
                "organization":      org,
                "location":          location,
                "state":             _state_from_location(location),
                # ── Financials ───────────────────────────────────
                "estimated_cost":    cost,           # raw rupees — UI's fmtCr() converts
                "estimated_cost_cr": cost_cr,
                "emd":               emd,            # numeric
                "tender_fee":        doc_fee,
                "doc_fee":           doc_fee,
                # ── Dates ────────────────────────────────────────
                "deadline":              deadline,
                "bid_submission_date":   deadline,   # alias used in analysis
                "prebid_meeting":        cs("prebid"),
                "prebid_query_date":     cs("prebid_query"),
                "published_date":        cs("published"),
                "portal":                cs("portal"),
                "days_left":             dl,
                "deadline_status":       deadline_status(dl),
                # ── Eligibility ──────────────────────────────────
                "msme_exempt":       msme,           # field name analysis code uses
                "msme_exemption":    msme,
                "startup_exemption": cs("startup"),
                "quantity":          cs("quantity"),
                "eligibility":       elig,           # full text for AI
                # ── Documents ────────────────────────────────────
                "checklist":         chklist,        # full text — analysis checklist tab
                "checklist_raw":     chklist,        # alias
                # ── Source ───────────────────────────────────────
                "source":            source,
                "tender_type":       source,
                "is_gem":            is_gem,
                # ── Verdict (rule-based, no API) ─────────────────
                "verdict":           classification["verdict"],
                "verdict_color":     classification["verdict_color"],
                "reason":            classification["reason"],
                "bid_no_bid_done":   False,
                # ── Pipeline ─────────────────────────────────────
                "stage":             "Identified",
                "status":            "Identified",
                "imported_at":       datetime.now().isoformat(),
            }

            # ── GeM: structured fields + pre-built PQ (no AI needed) ─────────
            if is_gem:
                tr  = cs("turnover_req")
                exp = cs("exp_years")
                cat = cs("similar_cat")
                mse = cs("mse_pref")
                mii = cs("mii_pref")
                tender.update({
                    "bid_opening_date":  cs("bid_opening"),
                    "bid_validity":      cs("bid_validity"),
                    "ministry":          cs("ministry"),
                    "department":        cs("department"),
                    "office":            cs("office"),
                    "turnover_required": tr,
                    "experience_years":  exp,
                    "contract_period":   cs("contract_per"),
                    "similar_category":  cat,
                    "evaluation_method": cs("eval_method"),
                    "pbg_percentage":    cs("pbg_pct"),
                    "mse_preference":    mse,
                    "mii_preference":    mii,
                    "type_of_bid":       cs("type_of_bid"),
                    "doc_required":      cs("doc_required"),
                    "past_exp_required": cs("past_exp"),
                    # Ready-made PQ list from Excel — shown without AI call
                    "pq_criteria_excel": _gem_pq(tr, exp, cat, mse, mii),
                })

            all_tenders.append(tender)

    return all_tenders


def _gem_pq(turnover, exp_years, similar_cat, mse_pref, mii_pref) -> list:
    """Build structured PQ from GeM Excel fields — zero API cost."""
    pq = []
    if turnover:
        pq.append({"criteria": f"Min. Average Annual Turnover: {turnover}",
                   "clause_ref": "GeM Portal", "nascent_status": "Review",
                   "nascent_remark": f"Required: {turnover}. Verify against Nascent financials."})
    if exp_years:
        pq.append({"criteria": f"Years of Past Experience (same/similar): {exp_years}",
                   "clause_ref": "GeM Portal", "nascent_status": "Review",
                   "nascent_remark": f"Required: {exp_years}. Check Nascent project history."})
    if similar_cat:
        pq.append({"criteria": f"Similar Category: {similar_cat}",
                   "clause_ref": "GeM Portal", "nascent_status": "Review",
                   "nascent_remark": "Verify Nascent's GeM category registration."})
    if mse_pref and mse_pref.lower() not in ("", "no", "none"):
        pq.append({"criteria": f"MSE Purchase Preference: {mse_pref}",
                   "clause_ref": "GeM Portal", "nascent_status": "Met",
                   "nascent_remark": "Nascent is MSME registered — eligible."})
    if mii_pref and mii_pref.lower() not in ("", "no", "none"):
        pq.append({"criteria": f"MII Purchase Preference: {mii_pref}",
                   "clause_ref": "GeM Portal", "nascent_status": "Review",
                   "nascent_remark": "Check MII compliance for this category."})
    return pq

def quick_classify(brief: str, cost: float = 0, eligibility: str = "") -> Dict:
    return classify_tender(brief, cost, eligibility, "")
