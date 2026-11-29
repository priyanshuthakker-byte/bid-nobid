"""
prebid_generator.py — quick heuristic pre-bid query LIST (no AI).
The FINAL letter is built by skills/prebid.py (pre-bid-queries house rules).
Pre-bid Query Generator v2
Generates pre-bid queries + ready-to-send DOCX letter.

Rules:
1. Only raise queries where bidder has GAPS (Conditional/Not Met status)
2. Never name Nascent — use "the bidder", "bidding firms"
3. Cite applicable guidelines (GFR, PPP-MSME, CVC, DPIIT)
4. Use RFP-specified query format if one exists
5. Output: query table + formatted letter DOCX
"""
import json
from pathlib import Path
from typing import List, Dict
from datetime import date
try:
    from guidelines_library import get_guideline_for_query, find_relevant_guidelines
    _has_guidelines = True
except ImportError:
    _has_guidelines = False
    def get_guideline_for_query(text): return ''
    def find_relevant_guidelines(text): return []

PROFILE_PATH = Path(__file__).parent / "nascent_profile.json"

# ── APPLICABLE GUIDELINES ─────────────────────────────────────────
GUIDELINES = {
    "msme_emd": {
        "name": "Public Procurement Policy for MSMEs Order 2012 (amended 2018) & DoE OM dated 16.11.2020",
        "provision": "MSME registered firms are exempted from payment of EMD/Bid Security",
        "trigger_words": ["emd", "earnest money", "bid security", "msme"],
    },
    "technology_neutral": {
        "name": "CVC Guidelines on transparency in public procurement",
        "provision": "Tender specifications should be technology-neutral and not restrict competition by mandating specific proprietary platforms",
        "trigger_words": ["microsoft", ".net", "asp.net", "ms sql", "oracle", "sap", "specific software"],
    },
    "startup": {
        "name": "DPIIT Notification on Startup India (GoI)",
        "provision": "DPIIT-recognized startups are exempted from prior experience and turnover criteria in public procurement",
        "trigger_words": ["startup", "dpiit"],
    },
    "open_source": {
        "name": "MeitY Policy on Open Source Software Adoption in Government (2015)",
        "provision": "Government should prefer Open Source Software; closed/proprietary stack should not be mandated without justification",
        "trigger_words": ["open source", "gis", "qgis", "postgis", "technology stack"],
    },
    "similar_work": {
        "name": "GFR Rule 174 / Standard CVC guidelines on experience criteria",
        "provision": "Similar work experience criteria should be interpreted broadly to encourage competition; both individual and cumulative experience should be considered",
        "trigger_words": ["similar work", "experience", "completed work", "work order"],
    },
    "turnover": {
        "name": "Standard procurement practice per GFR & CVC circulars",
        "provision": "Turnover criteria should allow average of last 2 or 3 financial years, not just last year",
        "trigger_words": ["turnover", "annual turnover", "average turnover"],
    },
}


def _load_profile() -> dict:
    try:
        return json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _find_applicable_guideline(query_text: str, criteria_text: str) -> str:
    """Find applicable government guideline using guidelines_library."""
    combined = (query_text + " " + criteria_text).lower()
    # Try live library first
    if _has_guidelines:
        matches = find_relevant_guidelines(combined)
        if matches:
            gl = matches[0]
            provision = gl.get('key_provisions',[''])[0]
            return f"{gl.get('cite_as', gl.get('name',''))} — {provision}"
    # Fallback to built-in dict
    for key, gl in GUIDELINES.items():
        if any(kw in combined for kw in gl['trigger_words']):
            return f"{gl['name']} — {gl['provision']}"
    return ""


def generate_prebid_queries(tender_data: Dict) -> List[Dict]:
    """
    Generate pre-bid queries from tender data.
    Only raises queries for gaps (Conditional/Not Met PQ/TQ).
    Uses AI-generated queries from step9 if available.
    Falls back to gap-based heuristic generation.
    """
    queries = []

    # ── PRIORITY 1: Use AI-generated queries from step9 ──────────
    ai_queries = tender_data.get("prebid_queries", [])
    if ai_queries and isinstance(ai_queries, list) and len(ai_queries) > 0:
        # AI already did the work in step9 — use those queries
        for q in ai_queries:
            if not isinstance(q, dict):
                continue
            # Ensure no Nascent name in query text
            query_text = str(q.get("query", "") or "")
            query_text = query_text.replace("Nascent Info Technologies", "the bidder")
            query_text = query_text.replace("Nascent", "the bidder")

            # Find applicable guideline if not already set
            guideline = str(q.get("guideline_cited","") or "")
            if not guideline or guideline == "None":
                guideline = _find_applicable_guideline(
                    query_text,
                    str(q.get("rfp_text","") or "")
                )

            guideline = ""   # house rule (pre-bid-queries v2.11): no guideline-citation lines
            queries.append({
                "query_no":           q.get("query_no", f"Q{len(queries)+1}"),
                "priority":           q.get("priority", "MEDIUM"),
                "clause_ref":         q.get("clause_ref", "—"),
                "page_no":            q.get("page_no", "—"),
                "rfp_text":           str(q.get("rfp_text","") or ""),
                "query":              query_text,
                "guideline_cited":    guideline,
                "clarification_sought": str(q.get("clarification_sought","") or ""),
                "gap_addressed":      str(q.get("gap_addressed","") or ""),
            })
        return queries[:15]

    # ── PRIORITY 2: Generate from PQ/TQ gap analysis ─────────────
    pq_criteria = tender_data.get("pq_criteria", [])
    tq_criteria = tender_data.get("tq_criteria", [])

    gap_items = []
    for item in pq_criteria:
        if isinstance(item, dict) and item.get("nascent_status") in ("Conditional", "Not Met"):
            gap_items.append(("PQ", item))
    for item in tq_criteria:
        if isinstance(item, dict) and item.get("nascent_status") in ("Conditional",):
            gap_items.append(("TQ", item))

    q_num = 1
    for item_type, item in gap_items:
        criteria = str(item.get("criteria","") or item.get("eval_criteria","") or "")
        criteria_lower = criteria.lower()
        clause = str(item.get("clause_ref","—") or "—")
        page = str(item.get("page_no","—") or "—")
        remark = str(item.get("nascent_remark","") or "")
        header = str(item.get("clause_header","") or "")
        calc = str(item.get("calculation_shown","") or "")

        query_text = ""
        rfp_text = criteria[:300] if criteria else "—"
        guideline = ""

        # EMD exemption
        if any(kw in criteria_lower for kw in ["emd","earnest money","bid security"]):
            query_text = (
                "Whether MSME-registered bidders are eligible for exemption from "
                "payment of Earnest Money Deposit (EMD) / Bid Security under the "
                "Public Procurement Policy for MSMEs Order 2012 (as amended in 2018)? "
                "If yes, please confirm the documentation required to claim this exemption."
            )
            guideline = _find_applicable_guideline(query_text, criteria)

        # Technology stack
        elif any(kw in criteria_lower for kw in [".net","asp.net","ms sql","microsoft stack","mssql","sql server"]):
            query_text = (
                "Whether the technology platform specification mentioned in the RFP is "
                "mandatory, or whether bidders using equivalent Open Source technology "
                "frameworks (e.g. Java/Spring Boot, Python, React.js, PostgreSQL) that "
                "achieve the same functional outcomes may participate? "
                "Kindly clarify in the interest of technology neutrality and broader competition."
            )
            guideline = _find_applicable_guideline(query_text, criteria)

        # Turnover criteria
        elif any(kw in criteria_lower for kw in ["turnover","annual turnover","average annual"]):
            query_text = (
                "Whether the annual turnover criterion will be evaluated on the basis of "
                "average turnover of the last 2 (two) or 3 (three) financial years, "
                "or only the immediately preceding financial year? "
                "Kindly clarify the computation method to be adopted."
            )
            guideline = _find_applicable_guideline(query_text, criteria)

        # Similar work / experience
        elif any(kw in criteria_lower for kw in ["similar work","similar nature","experience","completed"]):
            query_text = (
                "Whether the similar work experience requirement can be met by "
                "(a) a single completed work order of the requisite value, OR "
                "(b) multiple work orders cumulatively meeting the requisite value? "
                "Also, whether work currently under execution / ongoing (not yet completed) "
                "will be considered for meeting the experience criterion?"
            )
            guideline = _find_applicable_guideline(query_text, criteria)

        # Employee / staff count
        elif any(kw in criteria_lower for kw in ["employee","staff","manpower","minimum.*employees","100 employees","200 employees"]):
            query_text = (
                "Whether the minimum employee/staff strength criteria encompasses all "
                "categories of employees on payroll (technical, non-technical, support, "
                "management), or only technical/IT staff specifically? "
                "Kindly clarify the basis for determination of eligible employee count."
            )
            guideline = _find_applicable_guideline(query_text, criteria)

        # Local office requirement
        elif any(kw in criteria_lower for kw in ["local office","office in","registered office","state office","branch"]):
            query_text = (
                "Whether having a registered/operational office in the state is a "
                "mandatory eligibility criterion at the time of bid submission, or "
                "whether a commitment/undertaking to establish a local office within "
                "a specified period after contract award would be acceptable?"
            )
            guideline = ""

        # CERT-In / STQC
        elif any(kw in criteria_lower for kw in ["cert-in","cert in","stqc","meity empanelled"]):
            query_text = (
                "Whether CERT-In / STQC empanelment is mandatory for the bidding entity itself, "
                "or whether the requirement can be fulfilled by associating/sub-contracting "
                "with CERT-In/STQC empanelled firms for the specific activities requiring such empanelment? "
                "Kindly clarify the scope of this requirement."
            )
            guideline = ""

        # Consortium / JV
        elif any(kw in criteria_lower for kw in ["consortium","joint venture","jv","partner"]):
            query_text = (
                "Kindly confirm whether consortium/joint venture bids are permissible. "
                "If yes, please specify: (a) maximum number of consortium members, "
                "(b) eligibility sharing criteria between lead and associate members, "
                "(c) any restrictions on lead member's minimum qualifying share."
            )
            guideline = ""

        # Generic for remaining conditional items
        else:
            if remark and len(remark) > 20:
                query_text = (
                    f"With reference to the criteria specified under {header or 'this clause'}, "
                    f"kindly clarify the exact scope and interpretation of the requirement: "
                    f"{criteria[:150]}... "
                    f"Specifically, whether the condition applies at bid submission stage "
                    f"or can be fulfilled at contract execution stage."
                )
            else:
                continue  # Skip if we can't form a meaningful query

        guideline = ""   # house rule: no guideline-citation lines
        if query_text:
            queries.append({
                "query_no":           f"Q{q_num}",
                "priority":           "HIGH" if item.get("nascent_status") == "Not Met" else "MEDIUM",
                "clause_ref":         clause,
                "page_no":            page,
                "rfp_text":           rfp_text,
                "query":              query_text,
                "guideline_cited":    guideline,
                "clarification_sought": f"Written confirmation from the Tender Authority on the above.",
                "gap_addressed":      f"{item_type} — {header or criteria[:40]}",
            })
            q_num += 1

    # ── PRIORITY 3: Always add MSME EMD query if EMD > 0 ─────────
    emd = tender_data.get("emd","")
    emd_val = emd.get("value","") if isinstance(emd, dict) else str(emd or "")
    emd_exemption = tender_data.get("emd_exemption","")
    emd_exempt_val = emd_exemption.get("value","") if isinstance(emd_exemption, dict) else str(emd_exemption or "")

    has_emd_query = any("emd" in str(q.get("query","")).lower() or "earnest" in str(q.get("query","")).lower() for q in queries)
    if emd_val and emd_val not in ("—","0","") and not has_emd_query and "msme" not in str(emd_exempt_val).lower():
        queries.insert(0, {
            "query_no":           "Q1",
            "priority":           "HIGH",
            "clause_ref":         emd.get("clause_ref","—") if isinstance(emd, dict) else "—",
            "page_no":            emd.get("page_no","—") if isinstance(emd, dict) else "—",
            "rfp_text":           f"EMD: {emd_val}",
            "query":              "Whether MSME-registered bidders are exempt from payment of Earnest Money Deposit (EMD) under the Public Procurement Policy for MSMEs Order 2012 (as amended in 2018) and DoE OM F.No.6/18/2019-PPD dated 16.11.2020? If yes, please confirm the documents required to claim exemption.",
            "guideline_cited":    "",
            "clarification_sought": "Written confirmation of MSME EMD exemption and required documentation.",
            "gap_addressed":      "MSME EMD exemption",
        })
        # Re-number
        for i, q in enumerate(queries):
            q["query_no"] = f"Q{i+1}"

    return queries[:15]
