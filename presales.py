"""
Pre-Sales Module v1 — for Bid/No-Bid System
Covers everything BETWEEN the bid/no-bid decision and bid submission:
1. Pre-sales activity tracker (checklist per tender)
2. AI-generated Pre-Sales Pack (win themes, solution outline,
   competitor landscape, costing skeleton, client questions)
"""

import json
import logging
from datetime import datetime
from typing import Dict, List

from ai_analyzer import (get_all_api_keys, get_groq_key, call_gemini,
                         call_groq, clean_json, salvage_json,
                         NASCENT_CONTEXT, prepare_text)

logger = logging.getLogger(__name__)

# ─────────────────────────────────────────
# 1. PRE-SALES ACTIVITY TEMPLATE
# ─────────────────────────────────────────
PRESALES_ACTIVITIES = [
    {"id": "rfp_study",        "label": "RFP fully studied & summarised",        "owner": "Bid Team"},
    {"id": "go_decision",      "label": "Go / No-Go sign-off taken",             "owner": "Management"},
    {"id": "prebid_queries",   "label": "Pre-bid queries drafted & sent",        "owner": "Bid Team"},
    {"id": "prebid_meeting",   "label": "Pre-bid meeting attended",              "owner": "BD / PM"},
    {"id": "site_visit",       "label": "Site visit / client meeting done",      "owner": "BD"},
    {"id": "oem_tieup",        "label": "OEM / partner / consortium tie-up",     "owner": "Management"},
    {"id": "solution_outline", "label": "Solution approach & architecture drafted", "owner": "Tech Lead"},
    {"id": "effort_estimate",  "label": "Effort estimation completed",           "owner": "Tech Lead"},
    {"id": "costing",          "label": "Costing & pricing finalised",           "owner": "Finance"},
    {"id": "competitor",       "label": "Competitor analysis done",              "owner": "BD"},
    {"id": "win_themes",       "label": "Win themes finalised",                  "owner": "Bid Team"},
    {"id": "emd_arranged",     "label": "EMD / tender fee arranged",             "owner": "Finance"},
    {"id": "docs_compiled",    "label": "All PQ/TQ documents compiled",          "owner": "Bid Team"},
]


def new_presales_checklist() -> List[Dict]:
    """Fresh checklist for a tender."""
    return [{**a, "done": False, "done_at": None, "remark": ""}
            for a in PRESALES_ACTIVITIES]


def presales_progress(checklist: List[Dict]) -> Dict:
    total = max(len(checklist), 1)
    done = sum(1 for a in checklist if a.get("done"))
    return {"done": done, "total": total, "pct": round(done / total * 100)}


# ─────────────────────────────────────────
# 2. AI PRE-SALES PACK
# ─────────────────────────────────────────
def build_presales_prompt(tender_data: Dict) -> str:
    """Build prompt from already-analysed tender data (no re-reading the RFP)."""
    snapshot = {
        "tender_no": tender_data.get("tender_no", ""),
        "org_name": tender_data.get("org_name", ""),
        "tender_name": tender_data.get("tender_name", "") or tender_data.get("brief", ""),
        "estimated_cost": tender_data.get("estimated_cost", ""),
        "contract_period": tender_data.get("contract_period", ""),
        "mode_of_selection": tender_data.get("mode_of_selection", ""),
        "technology_mandatory": tender_data.get("technology_mandatory", ""),
        "scope_items": tender_data.get("scope_items", [])[:20],
        "pq_criteria": [
            {"criteria": p.get("criteria", "")[:300],
             "status": p.get("nascent_status", "")}
            for p in tender_data.get("pq_criteria", [])
        ][:15],
        "tq_criteria": [
            {"criteria": t.get("criteria", "")[:300],
             "details": t.get("details", ""),
             "status": t.get("nascent_status", "")}
            for t in tender_data.get("tq_criteria", [])
        ][:15],
        "payment_terms": tender_data.get("payment_terms", [])[:10],
        "verdict": tender_data.get("overall_verdict", {}),
    }

    return f"""You are a senior pre-sales consultant at Nascent Info Technologies Pvt. Ltd.
The bid/no-bid analysis for this tender is already DONE (see below). Your job now is
PRE-SALES: help the team WIN this bid.

{NASCENT_CONTEXT}

ANALYSED TENDER DATA:
{json.dumps(snapshot, indent=1, default=str)}

Return ONLY valid JSON. No markdown.

{{
  "executive_summary": "3-4 sentence pitch of why Nascent should win this — specific to this tender",
  "win_themes": [
    "Theme 1: specific Nascent strength mapped to a specific tender requirement (cite the project from portfolio)",
    "Theme 2", "Theme 3", "Theme 4"
  ],
  "solution_outline": [
    "Phase/component 1: what Nascent will propose, with technology",
    "Component 2", "..."
  ],
  "tq_score_strategy": [
    "For each TQ parameter where Nascent can gain marks: which project citation / certificate / CV maximises the score"
  ],
  "competitor_landscape": [
    "Likely competitor type 1 for this kind of tender (GIS/ULB/eGov in India) and how Nascent differentiates",
    "Competitor type 2"
  ],
  "pricing_strategy": [
    "Pricing consideration 1 (mode of selection, QCBS weightage, L1 dynamics, payment terms cash-flow impact)",
    "Consideration 2"
  ],
  "costing_skeleton": [
    {{"head": "Manpower (role-wise)", "note": "roles and indicative count based on scope"}},
    {{"head": "Software/Licenses", "note": "..."}},
    {{"head": "Hardware/Cloud", "note": "..."}},
    {{"head": "Survey/Field work", "note": "if applicable"}},
    {{"head": "AMC/O&M period", "note": "..."}},
    {{"head": "PBG + EMD financing cost", "note": "..."}},
    {{"head": "Contingency & margin", "note": "..."}}
  ],
  "client_questions": [
    "Smart question 1 to ask the client in pre-bid meeting / site visit that shows expertise",
    "Question 2"
  ],
  "risks": [
    "Delivery/commercial risk 1 specific to this tender and mitigation",
    "Risk 2"
  ],
  "action_plan": [
    {{"action": "specific next step", "owner": "Bid Team/Tech Lead/Finance/Management", "by_when": "relative deadline e.g. 'within 2 days' or 'before pre-bid meeting'"}}
  ]
}}"""


def generate_presales_pack(tender_data: Dict) -> Dict:
    """Generate AI pre-sales pack from stored tender analysis."""
    if not tender_data:
        return {"error": "Tender not found. Run Bid/No-Bid analysis first."}
    if not (tender_data.get("scope_items") or tender_data.get("pq_criteria")
            or tender_data.get("brief") or tender_data.get("tender_name")):
        return {"error": "Not enough analysed data. Run Bid/No-Bid analysis on the tender documents first."}

    prompt = build_presales_prompt(tender_data)

    response_text = ""
    for api_key in get_all_api_keys():
        try:
            response_text = call_gemini(prompt, api_key)
            pack = clean_json(response_text)
            pack["generated_at"] = datetime.now().isoformat()
            return pack
        except json.JSONDecodeError:
            salvaged = salvage_json(response_text)
            if salvaged:
                salvaged["generated_at"] = datetime.now().isoformat()
                return salvaged
        except Exception as e:
            if "quota" in str(e).lower() or "429" in str(e):
                continue
            logger.error(f"Pre-sales pack Gemini error: {e}")
            break

    groq_key = get_groq_key()
    if groq_key:
        try:
            response_text = call_groq(prompt, groq_key)
            pack = clean_json(response_text)
            pack["generated_at"] = datetime.now().isoformat()
            return pack
        except Exception as e:
            logger.error(f"Pre-sales pack Groq error: {e}")

    return {"error": "AI unavailable (quota). Add a Gemini/Groq key in Settings and retry."}
