"""
AI Analyzer v5 - Gemini reads the ENTIRE tender (no unnecessary chunking)
- Duplicates removed (old v4 had two copies of analyze_with_gemini /
  normalize_status / merge_results — the broken ones silently won)
- GROQ_MODELS defined (was a NameError before)
- Full document is sent to Gemini up to ~200k chars (~50k tokens).
  smart_chunk is now only a FALLBACK for huge docs / Groq's smaller limit.
- maxOutputTokens raised 2048 -> 8192 so the JSON is never cut mid-table.
"""

import json
import re
import urllib.request
import urllib.error
import logging
from pathlib import Path
from typing import Dict, Any

logger = logging.getLogger(__name__)
CONFIG_PATH = Path(__file__).parent / "config.json"

# ─────────────────────────────────────────
# LIMITS — tune here, nowhere else
# ─────────────────────────────────────────
# Gemini 1.5/2.0 models have a ~1M token context window. Free tier per-minute
# token limits are the real ceiling, so we cap input around 200k characters
# (~50k tokens) which comfortably fits free-tier flash limits.
MAX_GEMINI_INPUT_CHARS = 200_000
# Groq free tier is ~12k tokens/minute for llama-3.3-70b — keep input small.
MAX_GROQ_INPUT_CHARS = 18_000
MAX_OUTPUT_TOKENS = 8192


# ─────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────
def load_config() -> Dict:
    cfg = {}
    if CONFIG_PATH.exists():
        try:
            cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass

    # Override/supplement with environment variables (for Render deployment)
    import os
    if os.environ.get("GEMINI_API_KEY"):
        cfg["gemini_api_key"] = os.environ["GEMINI_API_KEY"]
    if os.environ.get("GROQ_API_KEY"):
        cfg["groq_api_key"] = os.environ["GROQ_API_KEY"]

    extra_keys = []
    for i in range(2, 6):
        k = os.environ.get(f"GEMINI_API_KEY_{i}")
        if k:
            extra_keys.append(k)
    if extra_keys:
        existing = cfg.get("gemini_api_keys", [])
        cfg["gemini_api_keys"] = list(set(existing + extra_keys))

    return cfg


def save_config(config: Dict):
    CONFIG_PATH.write_text(json.dumps(config, indent=2), encoding="utf-8")


def get_api_key() -> str:
    return load_config().get("gemini_api_key", "")


def get_groq_key() -> str:
    return load_config().get("groq_api_key", "")


def get_all_api_keys() -> list:
    """Return all configured Gemini keys — primary first, no empties."""
    config = load_config()
    keys = list(config.get("gemini_api_keys", []))
    primary = config.get("gemini_api_key", "")
    if primary and primary not in keys:
        keys.insert(0, primary)
    return [k for k in keys if k and k.strip() and len(k.strip()) > 20]


# ─────────────────────────────────────────
# NASCENT PROFILE CONTEXT
# ─────────────────────────────────────────
NASCENT_CONTEXT = """
NASCENT INFO TECHNOLOGIES PVT. LTD. — COMPLETE PROFILE:

BASICS:
- Private Limited Company | Incorporated: 23 June 2006 | CIN: U72200GJ2006PTC048723
- 19 years in operation | HQ: Ahmedabad, Gujarat | No branch offices in other states
- MSME: UDYAM-GJ-01-0007420 (Lifetime) | PAN: AACCN3670J | GSTIN: 24AACCN3670J1ZG
- Authorised Signatory: Hitesh Patel (CAO) | POA validity: check before submission
- MD: Maulik Bhagat

FINANCIALS:
- FY 2022-23: Rs.16.36 Cr | FY 2023-24: Rs.16.36 Cr | FY 2024-25: Rs.18.83 Cr
- Average last 3 FY: Rs.17.18 Cr | Average last 2 FY: Rs.17.60 Cr
- Net Worth: Rs.26.09 Cr

CERTIFICATIONS (all active):
- CMMI V2.0 Level 3 | Valid till 19-Dec-2026
- ISO 9001:2015 | Valid till 08-Sep-2028
- ISO/IEC 27001:2022 | Valid till 08-Sep-2028
- ISO/IEC 20000-1:2018 | Valid till 08-Sep-2028
- CERT-In: NOT HELD | STQC: NOT HELD | SAP: NOT PARTNER | Oracle: NOT PARTNER

EMPLOYEES: 67 total (11 GIS, 21 IT/Dev, QA, PM, BA, support)

TECHNOLOGY STACK:
- GIS: QGIS, ArcGIS, GeoServer, PostGIS, CityLayers 2.0
- Backend: Java / Spring Boot (PRIMARY), Python, Node.js
- Frontend: React.js, Angular
- Mobile: Android Native, iOS Native (Flutter — CHECK with tech team)
- Database: PostgreSQL, MySQL, Oracle (MS SQL Server — CHECK capability)
- Cloud: AWS, Azure
- .NET / C# / ASP.NET: NOT primary stack — CHECK if team has capability
- Microsoft SQL Server: NOT primary — CHECK if team has experience

KEY PROJECTS (for experience matching):
1. AMC GIS | Ahmedabad MC | Rs.10.55 Cr | Completed | Web GIS
2. PCSCL Smart City GIS+ERP | Pimpri-Chinchwad | Rs.61.19 Cr | Ongoing | Consortium (Atos lead)
3. KVIC Geo Portal + Mobile GIS | KVIC (Central PSU) | Rs.5.15 Cr | Completed | Mobile GIS + Central Server + PAN India geo-tagging
4. TCGL Tourism Portal | Tourism Corp Gujarat | Rs.9.31 Cr | Completed | Web Portal + GIS + Booking + Payment Gateway
5. JuMC GIS | Junagadh MC | Rs.9.78 Cr | Ongoing | Web GIS + Survey
6. VMC GIS+ERP | Vadodara MC | Rs.20.5 Cr | Completed | Consortium | Web GIS + ERP modules
7. BMC GIS Mobile App | Bhavnagar MC | Rs.4.2 Cr | Completed | Mobile GIS + Web GIS
8. AMC Heritage App | Ahmedabad MC | Rs.4.72 Cr | Completed | Mobile App + AR/QR
9. CEICED eGov Portal | Gujarat State | Rs.3.59 Cr | Ongoing | Web Portal + Mobile

BID DECISION RULES:
- NOT MET (flag clearly): CERT-In required, SAP/Oracle mandatory partner, specific ERP OEM authorization
- CONDITIONAL (raise pre-bid query): Office in specific state, 100+ employees, CERT-In, OEM partner, .NET-specific experience, value >100Cr
- MET: GIS, web portal, mobile app, eGov, Smart City, ULB/Municipal, IT services, turnover, certifications (CMMI/ISO), blacklisting, company registration
"""

# ─────────────────────────────────────────
# MODELS
# ─────────────────────────────────────────
# Free Gemini models — tried in order if one hits quota
GEMINI_MODELS = [
    "gemini-2.0-flash",          # 1M context, best free quota — try first
    "gemini-1.5-pro-latest",     # strongest reasoning
    "gemini-2.0-flash-lite",
    "gemini-1.5-flash-latest",
]

# Free Groq models — tried in order (THIS WAS MISSING BEFORE → NameError)
GROQ_MODELS = [
    "llama-3.3-70b-versatile",
    "llama-3.1-8b-instant",
]


# ─────────────────────────────────────────
# GEMINI API CALL
# ─────────────────────────────────────────
def call_gemini(prompt: str, api_key: str) -> str:
    """Try each free model in order — if one is quota-exceeded, move to next."""
    last_error = None
    for model in GEMINI_MODELS:
        url = (
            "https://generativelanguage.googleapis.com/v1beta/models/"
            f"{model}:generateContent?key={api_key}"
        )
        payload = json.dumps({
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": MAX_OUTPUT_TOKENS,
                "responseMimeType": "application/json",
            }
        }).encode("utf-8")
        req = urllib.request.Request(
            url, data=payload,
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as resp:
                result = json.loads(resp.read().decode("utf-8"))
            text = result["candidates"][0]["content"]["parts"][0]["text"]
            logger.info(f"Gemini success using model: {model}")
            return text
        except urllib.error.HTTPError as e:
            e.read()  # drain
            if e.code in (429, 500, 503):
                logger.warning(f"Model {model} unavailable ({e.code}) — trying next")
                last_error = e
                continue
            elif e.code == 404:
                logger.warning(f"Model {model} not found — trying next")
                last_error = e
                continue
            elif e.code == 400 and model != GEMINI_MODELS[-1]:
                # Usually 'request too large' — let caller retry with chunked text
                logger.warning(f"Model {model} rejected request (400) — trying next")
                last_error = e
                continue
            else:
                raise
        except Exception as e:
            last_error = e
            logger.warning(f"Model {model} failed: {e} — trying next")
            continue

    raise Exception(
        f"All Gemini models quota exceeded. "
        f"Add a new API key in Settings or wait until tomorrow. "
        f"Last error: {last_error}"
    )


# ─────────────────────────────────────────
# GROQ API CALL (fallback)
# ─────────────────────────────────────────
def call_groq(prompt: str, groq_key: str) -> str:
    """Call Groq API — free tier fallback."""
    last_error = None
    for model in GROQ_MODELS:
        url = "https://api.groq.com/openai/v1/chat/completions"
        payload = json.dumps({
            "model": model,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 4096,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
        }).encode("utf-8")
        req = urllib.request.Request(
            url, data=payload,
            headers={"Content-Type": "application/json",
                     "Authorization": "Bearer " + groq_key},
            method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                result = json.loads(resp.read().decode("utf-8"))
            return result["choices"][0]["message"]["content"]
        except urllib.error.HTTPError as e:
            e.read()
            if e.code in (400, 413, 429, 503):
                last_error = e
                continue
            raise
        except Exception as e:
            last_error = e
            continue
    raise Exception(f"All Groq models exhausted: {last_error}")


def clean_json(text: str) -> Dict:
    text = text.strip()
    text = re.sub(r'^```(?:json)?\s*', '', text, flags=re.MULTILINE)
    text = re.sub(r'\s*```$', '', text, flags=re.MULTILINE)
    return json.loads(text.strip())


def salvage_json(text: str):
    """Last-resort: pull the biggest {...} block out of a messy response."""
    try:
        match = re.search(r'\{.*\}', text, re.DOTALL)
        if match:
            return json.loads(match.group(0))
    except Exception:
        pass
    return None


# ─────────────────────────────────────────
# MAIN ANALYSIS PROMPT
# ─────────────────────────────────────────
def build_prompt(text_chunk: str, prebid_passed: bool) -> str:
    prebid_note = (
        "PRE-BID DEADLINE HAS NOT PASSED. For every gap or conditional item, "
        "write the EXACT pre-bid query text that Nascent should send — specific wording, "
        "reference the exact clause number, cite GFR 2017 Rule 144 or MSME Policy 2012 "
        "where applicable."
        if not prebid_passed else
        "PRE-BID DEADLINE HAS PASSED. Do not suggest pre-bid queries. "
        "Note gaps directly and suggest alternative approaches."
    )

    return f"""You are a senior bid analyst at Nascent Info Technologies Pvt. Ltd.
Read this entire tender document carefully — every section, every clause, every table.
Extract ALL information with 100% accuracy. Do not skip anything. Do not assume anything not in the document.

{NASCENT_CONTEXT}

{prebid_note}

TENDER DOCUMENT:
{text_chunk}

Return ONLY a valid JSON object. No markdown. No explanation. Just JSON.

CRITICAL INSTRUCTIONS:
1. tender_no: Extract EXACT tender number as printed (e.g. "BMC-SECRETARY/01/2025-26"). Never put "To be confirmed" if the number is in the document.
2. portal: Extract the ACTUAL portal URL from the document (e.g. "https://tender.nprocure.com"). Never default to a previously seen portal.
3. bid_submission_date: Extract ONLINE deadline with exact time (e.g. "01/04/2026 upto 18:00 hrs"). If there is also a physical submission date, put BOTH.
4. tender_fee: Extract EXACT amount with Rs. symbol.
5. emd: Extract EXACT amount with Rs. symbol.
6. performance_security: Extract EXACT percentage or amount.
7. contract_period: Extract EXACT duration including all phases.
8. scope_items: Write DETAILED bullets — include technology stack, deliverables, timelines, quantities, phases. Each bullet must be a complete sentence with actual data from the document.
9. pq_criteria: Extract ALL PQ criteria WORD-FOR-WORD from the document. Every single row of the PQ table. Do not combine or skip any.
10. tq_criteria: Extract ALL TQ parameters with their EXACT MARKS as stated. Calculate total marks. Show Nascent's estimated score for each.
11. For Nascent status — be HONEST: if RFP requires .NET and Nascent uses Java, mark as Conditional with pre-bid query. Never mark something as Met when there is a real gap.
12. payment_terms: Extract EXACT payment percentages and milestone triggers from the contract.

{{
  "tender_no": "exact tender number",
  "org_name": "full organization name and address",
  "tender_name": "complete project title word-for-word",
  "portal": "exact URL from tender document",
  "bid_start_date": "start date with time",
  "bid_submission_date": "ONLINE deadline | PHYSICAL deadline if different",
  "bid_opening_date": "technical bid opening date",
  "commercial_opening_date": "commercial bid opening date or when it will be intimated",
  "prebid_meeting": "date, mode, or Not Applicable",
  "prebid_query_date": "exact deadline for queries with time and email",
  "estimated_cost": "exact amount with Rs. symbol",
  "tender_fee": "exact amount — mode of payment — payable to whom",
  "emd": "exact amount — mode of payment — payable to whom",
  "emd_exemption": "exact MSME exemption clause as stated in document",
  "performance_security": "exact percentage and conditions",
  "contract_period": "exact duration with all phases",
  "bid_validity": "number of days",
  "location": "project delivery location",
  "contact": "email and phone from tender",
  "jv_allowed": "exact text from tender on JV/consortium/subcontracting",
  "mode_of_selection": "QCBS/L1/etc with exact weightage",
  "tender_type": "contract type",
  "post_implementation": "AMC or support period",
  "technology_mandatory": "list any mandatory technology stack requirements",
  "scope_items": [
    "Detailed scope point 1 with actual content",
    "Detailed scope point 2",
    "Include: phases, deliverables, technology, quantities, timelines, SLA"
  ],
  "pq_criteria": [
    {{
      "sl_no": "1",
      "clause_ref": "Clause number and page e.g. Cl.1 Pg.8",
      "criteria": "EXACT WORD-FOR-WORD text from the PQ table in tender",
      "details": "supporting documents required as stated in tender",
      "nascent_status": "Met / Not Met / Conditional",
      "nascent_remark": "Specific honest remark: what Nascent has, what is missing. If pre-bid query needed, write the EXACT query text to send."
    }}
  ],
  "tq_criteria": [
    {{
      "sl_no": "1",
      "clause_ref": "Clause number and page",
      "criteria": "EXACT WORD-FOR-WORD text from TQ scoring table",
      "details": "Max Marks: X | Nascent Estimated: Y/X",
      "nascent_status": "Met / Not Met / Conditional",
      "nascent_remark": "Score justification with specific evidence from Nascent portfolio"
    }}
  ],
  "payment_terms": [
    "Exact payment milestone 1: trigger and percentage/amount",
    "Exact payment milestone 2"
  ],
  "overall_recommendation": "BID / NO_BID / CONDITIONAL",
  "recommendation_reason": "Specific reason with actual gaps and strengths mentioned",
  "notes": [
    "Critical action item 1 — specific and actionable",
    "Action item 2"
  ]
}}"""


# ─────────────────────────────────────────
# TEXT SIZING — full document by default
# ─────────────────────────────────────────
def prepare_text(full_text: str, limit: int = MAX_GEMINI_INPUT_CHARS) -> str:
    """
    NEW BEHAVIOUR: send the WHOLE tender if it fits in `limit`.
    Only fall back to smart_chunk for genuinely huge documents.
    """
    if len(full_text) <= limit:
        return full_text
    logger.info(f"Document is {len(full_text)} chars — exceeds {limit}, smart-chunking")
    return smart_chunk(full_text, limit)


def smart_chunk(full_text: str, limit: int = MAX_GEMINI_INPUT_CHARS) -> str:
    """
    FALLBACK ONLY for very long tenders: keep the most important sections
    instead of blind truncation. Windows are sized relative to `limit`.
    """
    if len(full_text) <= limit:
        return full_text

    head = int(limit * 0.30)       # NIT, dates, amounts
    section = int(limit * 0.14)    # each keyword section
    tail = int(limit * 0.06)       # SLA, penalties, contact

    result_parts = [full_text[:head]]

    section_keywords = [
        ["Pre-Qualification Criteria", "Pre Qualification", "Eligibility Criteria",
         "Qualifying Criteria", "Minimum Eligibility"],
        ["Technical Evaluation Criteria", "Technical Evaluation", "Evaluation Criteria",
         "Technical Score", "Marking Scheme", "Evaluation Methodology"],
        ["Scope of Work", "Scope of Services", "Technology Stack",
         "Functionalities", "Features", "Deliverables"],
        ["Payment Terms", "Payment Schedule", "Payment Break", "Payment Milestone"],
    ]
    for kws in section_keywords:
        for kw in kws:
            idx = full_text.find(kw)
            if idx != -1:
                result_parts.append(full_text[max(0, idx - 200):idx + section])
                break

    result_parts.append(full_text[-tail:])
    combined = "\n\n[...]\n\n".join(result_parts)
    return combined[:limit]


# ─────────────────────────────────────────
# RESULT NORMALIZER
# ─────────────────────────────────────────
def normalize_status(status_text: str) -> tuple:
    """Returns (display_status, color)"""
    s = str(status_text).lower()
    if "not met" in s or "critical" in s:
        return "Not Met", "RED"
    elif "conditional" in s or "partial" in s or "pending" in s:
        return "Conditional", "AMBER"
    elif "met" in s:
        return "Met", "GREEN"
    return "Review", "BLUE"


def _normalize_criteria_list(items: list) -> list:
    out = []
    for item in items:
        status, color = normalize_status(item.get("nascent_status", "Review"))
        out.append({
            "sl_no": item.get("sl_no", ""),
            "clause_ref": item.get("clause_ref", "—"),
            "criteria": item.get("criteria", ""),
            "details": item.get("details", ""),
            "nascent_status": status,
            "nascent_color": color,
            "nascent_remark": item.get("nascent_remark", ""),
        })
    return out


def merge_results(regex_data: Dict, ai_data: Dict,
                  prebid_passed: bool = False) -> Dict:
    """Merge AI results with regex fallback. AI wins on every real value."""
    if not ai_data or "error" in ai_data:
        return regex_data

    result = dict(regex_data)

    field_map = {
        "tender_no": "tender_no",
        "org_name": "org_name",
        "tender_name": "tender_name",
        "portal": "portal",
        "bid_submission_date": "bid_submission_date",
        "bid_opening_date": "bid_opening_date",
        "bid_start_date": "bid_start_date",
        "prebid_meeting": "prebid_meeting",
        "prebid_query_date": "prebid_query_date",
        "estimated_cost": "estimated_cost",
        "tender_fee": "tender_fee",
        "emd": "emd",
        "emd_exemption": "emd_exemption",
        "performance_security": "performance_security",
        "contract_period": "contract_period",
        "location": "location",
        "contact": "contact",
        "jv_allowed": "jv_allowed",
        "mode_of_selection": "mode_of_selection",
        "tender_type": "tender_type",
        "post_implementation": "post_implementation",
        "bid_validity": "bid_validity",
        "commercial_opening_date": "commercial_opening_date",
        "technology_mandatory": "technology_mandatory",
    }

    EMPTY_VALUES = {"—", "Not mentioned", "Not specified", "To be confirmed",
                    "Refer document", "", "As per tender", None}

    for ai_key, result_key in field_map.items():
        ai_val = ai_data.get(ai_key)
        if ai_val and str(ai_val).strip() not in EMPTY_VALUES:
            result[result_key] = str(ai_val).strip() if not isinstance(ai_val, list) else ai_val

    if ai_data.get("scope_items"):
        result["scope_items"] = ai_data["scope_items"]
    if ai_data.get("pq_criteria"):
        result["pq_criteria"] = _normalize_criteria_list(ai_data["pq_criteria"])
    if ai_data.get("tq_criteria"):
        result["tq_criteria"] = _normalize_criteria_list(ai_data["tq_criteria"])
    if ai_data.get("payment_terms"):
        result["payment_terms"] = ai_data["payment_terms"]
    if ai_data.get("notes"):
        result["notes"] = ai_data["notes"]

    rec = ai_data.get("overall_recommendation", "")
    reason = ai_data.get("recommendation_reason", "")
    if rec:
        pq = result.get("pq_criteria", [])
        green = sum(1 for p in pq if p.get("nascent_color") == "GREEN")
        amber = sum(1 for p in pq if p.get("nascent_color") == "AMBER")
        red = sum(1 for p in pq if p.get("nascent_color") == "RED")

        rec_lower = rec.lower()
        if "no_bid" in rec_lower or "no bid" in rec_lower:
            verdict, color = "NO-BID RECOMMENDED", "RED"
        elif "conditional" in rec_lower:
            verdict, color = "CONDITIONAL BID", "AMBER"
        else:
            verdict, color = "BID RECOMMENDED", "GREEN"

        result["overall_verdict"] = {
            "verdict": verdict,
            "reason": reason,
            "color": color,
            "green": green,
            "amber": amber,
            "red": red,
        }

    return result


# ─────────────────────────────────────────
# PUBLIC ENTRY POINT (single definition — multi-key + Groq fallback)
# ─────────────────────────────────────────
def analyze_with_gemini(full_text: str,
                        prebid_passed: bool = False) -> Dict[str, Any]:
    all_keys = get_all_api_keys()
    if not all_keys:
        return {"error": "No Gemini API key configured. Go to Settings to add it."}

    # FULL document — chunking only if it genuinely doesn't fit
    text_chunk = prepare_text(full_text, MAX_GEMINI_INPUT_CHARS)
    prompt = build_prompt(text_chunk, prebid_passed)
    logger.info(f"[AI] Sending {len(text_chunk)}/{len(full_text)} chars to Gemini "
                f"({'FULL DOCUMENT' if len(text_chunk) == len(full_text) else 'smart-chunked'})")

    response_text = ""
    for key_idx, api_key in enumerate(all_keys):
        logger.info(f"Trying API key {key_idx + 1}/{len(all_keys)}")
        try:
            response_text = call_gemini(prompt, api_key)
            result = clean_json(response_text)
            logger.info(f"Gemini success with key {key_idx + 1}")
            return result
        except json.JSONDecodeError as e:
            logger.error(f"JSON parse error: {e}")
            salvaged = salvage_json(response_text)
            if salvaged:
                return salvaged
            return {"error": f"Gemini returned invalid JSON: {str(e)[:100]}"}
        except urllib.error.HTTPError as e:
            body = ""
            try:
                body = e.read().decode("utf-8", errors="ignore")
            except Exception:
                pass
            logger.error(f"Gemini HTTP {e.code} on key {key_idx + 1}: {body[:100]}")
            if e.code in (429, 503):
                continue  # quota — try next key
            return {"error": f"Gemini API error {e.code}: {body[:100]}"}
        except Exception as e:
            logger.error(f"Gemini failed on key {key_idx + 1}: {e}")
            if "quota" in str(e).lower() or "429" in str(e):
                continue
            return {"error": str(e)[:200]}

    # All Gemini keys exhausted — Groq fallback (with its own smaller limit)
    groq_key = get_groq_key()
    if groq_key:
        try:
            logger.info("Trying Groq as fallback...")
            groq_chunk = prepare_text(full_text, MAX_GROQ_INPUT_CHARS)
            groq_prompt = build_prompt(groq_chunk, prebid_passed)
            response_text = call_groq(groq_prompt, groq_key)
            result = clean_json(response_text)
            logger.info("Groq fallback success")
            return result
        except json.JSONDecodeError:
            salvaged = salvage_json(response_text)
            if salvaged:
                return salvaged
        except Exception as e:
            logger.error(f"Groq fallback failed: {e}")

    return {
        "error": (
            "All API keys quota exceeded. "
            "Options: (1) Add a new Gemini key at aistudio.google.com, "
            "(2) Add free Groq key at console.groq.com, "
            "or (3) Wait until tomorrow (quota resets at midnight)."
        )
    }
