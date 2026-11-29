"""
AI Analyzer v7 — Gemini only (free tier), current model names.

What changed vs v5/v6:
- analyze_with_gemini() again accepts (text, prebid_passed, progress_cb, skip_extraction)
  — main.py calls it with 4 arguments; v5 only accepted 2 and every analysis failed.
- Model list uses models that still exist (Gemini 1.5 / 2.0 were shut down 1-Jun-2026).
  Override with env var GEMINI_MODELS="model-a,model-b".
- Company facts come from nascent_profile.json (company.ai_context()), not hardcoded text.
- Per-key cooldown helpers restored (/test-ai-keys needs them).
- generate_json() / generate_text() — one helper every skill module uses.
- _call() kept for doc_editor compatibility.
- normalize_verdict() — one verdict vocabulary everywhere: BID / CONDITIONAL / NO-BID / REVIEW.
- Rule-based fallback when no key works (zero API cost).
"""

import json
import logging
import os
import re
import time as _time_module
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

import company

logger = logging.getLogger(__name__)
CONFIG_PATH = Path(__file__).parent / "config.json"

# ~90k characters ≈ 22k tokens. Whole RFPs (200k+ chars) were sent to every call before — the main token drain.
MAX_GEMINI_INPUT_CHARS = int(os.environ.get("GEMINI_MAX_INPUT_CHARS", "90000"))
# Thinking tokens are billed as output and slow the call (timeouts → re-sends). Keep them low for document work.
GEMINI_THINKING = os.environ.get("GEMINI_THINKING", "low").strip().lower()   # minimal | low | medium | high | off
MAX_GROQ_INPUT_CHARS = 18_000
MAX_OUTPUT_TOKENS = 8192

_DEFAULT_MODELS = [
    "gemini-3.5-flash",          # stable GA Flash
    "gemini-3.1-flash-lite",     # fast, separate capacity pool
    "gemini-flash-latest",       # alias — often overloaded (503 "high demand"), so tried later
    "gemini-flash-lite-latest",
]
GEMINI_MODELS: List[str] = [m.strip() for m in os.environ.get("GEMINI_MODELS", "").split(",") if m.strip()] or _DEFAULT_MODELS

GROQ_MODELS = ["llama-3.3-70b-versatile", "llama-3.1-8b-instant"]

# Kept for backwards compatibility — modules that imported it get profile-based text.
NASCENT_CONTEXT = ""  # filled lazily by _ctx()


def _ctx() -> str:
    try:
        return company.ai_context()
    except Exception as e:
        logger.warning(f"profile context failed: {e}")
        return "Nascent Info Technologies Pvt. Ltd., Ahmedabad — IT / GIS / eGovernance company."


# ─────────────────────────────────────────
# PER-KEY COOLDOWN
# ─────────────────────────────────────────
_key_cooldown: Dict[str, float] = {}
KEY_COOLDOWN_SECS = 3600


def _key_hash(api_key: str) -> str:
    return api_key[-8:] if api_key else ""


def _is_key_cooling(api_key: str) -> bool:
    until = _key_cooldown.get(_key_hash(api_key), 0)
    return bool(until and _time_module.time() < until)


def _mark_key_cooling(api_key: str):
    _key_cooldown[_key_hash(api_key)] = _time_module.time() + KEY_COOLDOWN_SECS
    logger.warning(f"Key …{_key_hash(api_key)} exhausted on all models — cooling {KEY_COOLDOWN_SECS // 60} min")


# ─────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────
_config_restore_tried = False


def load_config() -> Dict:
    cfg: Dict = {}
    global _config_restore_tried
    if not CONFIG_PATH.exists() and not _config_restore_tried:
        _config_restore_tried = True   # one Drive lookup per process, not one per call
        try:
            import persist
            persist.restore(CONFIG_PATH)
        except Exception:
            pass
    if CONFIG_PATH.exists():
        try:
            cfg = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    if os.environ.get("GEMINI_API_KEY"):
        cfg["gemini_api_key"] = os.environ["GEMINI_API_KEY"]
    if os.environ.get("GROQ_API_KEY"):
        cfg["groq_api_key"] = os.environ["GROQ_API_KEY"]
    extra = [os.environ[f"GEMINI_API_KEY_{i}"] for i in range(2, 10) if os.environ.get(f"GEMINI_API_KEY_{i}")]
    if extra:
        existing = cfg.get("gemini_api_keys", [])
        cfg["gemini_api_keys"] = list(dict.fromkeys(existing + extra))
    return cfg


def save_config(config: Dict):
    CONFIG_PATH.write_text(json.dumps(config, indent=2), encoding="utf-8")
    try:
        import persist
        persist.backup(CONFIG_PATH)   # survives Render restarts
    except Exception:
        pass


def get_api_key() -> str:
    return load_config().get("gemini_api_key", "")


def get_groq_key() -> str:
    return load_config().get("groq_api_key", "")


def get_all_api_keys() -> list:
    cfg = load_config()
    keys = list(cfg.get("gemini_api_keys", []))
    primary = cfg.get("gemini_api_key", "")
    if primary and primary not in keys:
        keys.insert(0, primary)
    return [k.strip() for k in keys if k and len(k.strip()) > 20]


# ─────────────────────────────────────────
# LOW-LEVEL CALLS
# ─────────────────────────────────────────
class AllModelsFailed(Exception):
    def __init__(self, msg, all_429=False):
        super().__init__(msg)
        self.all_429 = all_429


class AITimeout(Exception):
    """The model took too long. The request may already have been billed, so it is NOT re-sent elsewhere."""


# ── token meter (data/ai_usage.json: per-day totals, shown in Settings) ──────
_USAGE_FILE = Path(__file__).parent / "data" / "ai_usage.json"
_usage_lock = __import__("threading").Lock()


def _record_usage(model: str, meta: Dict, label: str = ""):
    try:
        day = _time_module.strftime("%Y-%m-%d")
        with _usage_lock:
            data = json.loads(_USAGE_FILE.read_text(encoding="utf-8")) if _USAGE_FILE.exists() else {}
            d = data.setdefault(day, {"calls": 0, "input": 0, "output": 0, "thinking": 0, "by_task": {}})
            d["calls"] += 1
            d["input"] += int(meta.get("promptTokenCount", 0) or 0)
            d["output"] += int(meta.get("candidatesTokenCount", 0) or 0)
            d["thinking"] += int(meta.get("thoughtsTokenCount", 0) or 0)
            if label:
                d["by_task"][label] = d["by_task"].get(label, 0) + int(meta.get("totalTokenCount", 0) or 0)
            for old_day in sorted(data)[:-30]:     # keep 30 days
                data.pop(old_day, None)
            _USAGE_FILE.parent.mkdir(parents=True, exist_ok=True)
            _USAGE_FILE.write_text(json.dumps(data), encoding="utf-8")
    except Exception as e:
        logger.warning(f"usage record failed: {e}")


def usage_summary() -> Dict:
    try:
        data = json.loads(_USAGE_FILE.read_text(encoding="utf-8")) if _USAGE_FILE.exists() else {}
    except Exception:
        data = {}
    today = data.get(_time_module.strftime("%Y-%m-%d"), {"calls": 0, "input": 0, "output": 0, "thinking": 0, "by_task": {}})
    return {"today": today, "days": [{"day": k, **{x: v.get(x, 0) for x in ("calls", "input", "output", "thinking")}}
                                      for k, v in sorted(data.items())[-14:]]}


_current_task = __import__("contextvars").ContextVar("ai_task", default="")


def _thinking_for(model: str) -> Optional[Dict]:
    if GEMINI_THINKING in ("off", "none", ""):
        return None
    level = "minimal" if "lite" in model and GEMINI_THINKING == "low" else GEMINI_THINKING
    return {"thinkingLevel": level}


def call_gemini(prompt: str, api_key: str, json_mode: bool = True, max_tokens: int = MAX_OUTPUT_TOKENS, timeout: int = 180) -> str:
    """Try each model in order; raise AllModelsFailed if none answers.
    Only HTTP errors move on to the next model (Google does not bill those). A timeout stops here."""
    last_error, codes = None, []
    for model in GEMINI_MODELS:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        thinking = _thinking_for(model)
        for attempt in (1, 2):
            gen = {"temperature": 0.1, "maxOutputTokens": max_tokens}
            if json_mode:
                gen["responseMimeType"] = "application/json"
            if thinking and attempt == 1:
                gen["thinkingConfig"] = thinking
            body = json.dumps({"contents": [{"parts": [{"text": prompt}]}], "generationConfig": gen}).encode("utf-8")
            # key in header, not URL — keeps it out of proxy / access logs
            req = urllib.request.Request(url, data=body, method="POST",
                                         headers={"Content-Type": "application/json", "x-goog-api-key": api_key})
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    result = json.loads(resp.read().decode("utf-8"))
                _record_usage(model, result.get("usageMetadata", {}) or {}, _current_task.get())
                cand = (result.get("candidates") or [{}])[0]
                parts = (cand.get("content") or {}).get("parts") or []
                text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
                if not text:
                    raise RuntimeError(f"empty answer (finish: {cand.get('finishReason', '?')})")
                logger.info(f"Gemini OK: {model}")
                return text
            except urllib.error.HTTPError as e:
                try:
                    detail = e.read().decode("utf-8", "ignore")[:300]
                except Exception:
                    detail = ""
                if e.code == 400 and attempt == 1 and "thinking" in body.decode("utf-8", "ignore") and "hinking" in detail:
                    continue          # this model does not take thinkingLevel — same model, without it
                codes.append(e.code)
                last_error = f"{model}: HTTP {e.code}"
                if e.code in (400, 404, 429, 500, 503):
                    break
                raise
            except (TimeoutError, __import__("socket").timeout) as e:
                raise AITimeout(f"{model} took longer than {timeout}s — not re-sent to save tokens") from e
            except urllib.error.URLError as e:
                if "timed out" in str(e.reason).lower():
                    raise AITimeout(f"{model} took longer than {timeout}s — not re-sent to save tokens") from e
                last_error = f"{model}: {e}"
                codes.append(0)
                break
            except Exception as e:
                last_error = f"{model}: {e}"
                codes.append(0)
                break
    raise AllModelsFailed(f"All Gemini models failed. Last error: {last_error}",
                          all_429=bool(codes) and all(c == 429 for c in codes))


def call_groq(prompt: str, groq_key: str, json_mode: bool = True) -> str:
    last_error = None
    for model in GROQ_MODELS:
        payload = {"model": model, "messages": [{"role": "user", "content": prompt}],
                   "max_tokens": 4096, "temperature": 0.1}
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        req = urllib.request.Request("https://api.groq.com/openai/v1/chat/completions",
                                     data=json.dumps(payload).encode("utf-8"), method="POST",
                                     headers={"Content-Type": "application/json", "Authorization": "Bearer " + groq_key})
        try:
            with urllib.request.urlopen(req, timeout=90) as resp:
                return json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"]
        except Exception as e:
            last_error = e
            continue
    raise Exception(f"All Groq models failed: {last_error}")


def clean_json(text: str) -> Dict:
    text = (text or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.MULTILINE)
    text = re.sub(r"\s*```$", "", text, flags=re.MULTILINE)
    return json.loads(text.strip())


def salvage_json(text: str):
    if not text:
        return None
    last = text.rfind("}")
    first = text.find("{")
    if first != -1 and last > first:
        try:
            return json.loads(text[first:last + 1])
        except Exception:
            pass
    return None


def generate_text(prompt: str, json_mode: bool = False, max_tokens: int = MAX_OUTPUT_TOKENS) -> str:
    """Rotate through keys (skipping cooling ones); Groq last if a key exists. Raises on total failure."""
    keys = [k for k in get_all_api_keys() if not _is_key_cooling(k)]
    errors = []
    for k in keys:
        try:
            return call_gemini(prompt, k, json_mode=json_mode, max_tokens=max_tokens)
        except AllModelsFailed as e:
            if e.all_429:
                _mark_key_cooling(k)
            errors.append(str(e))
        except AITimeout:
            raise                 # do not send the same big prompt again with another key
        except Exception as e:
            errors.append(str(e))
    g = get_groq_key()
    if g:
        try:
            return call_groq(prompt, g, json_mode=json_mode)
        except Exception as e:
            errors.append(str(e))
    if not get_all_api_keys():
        raise RuntimeError("No Gemini API key configured. Add GEMINI_API_KEY in Render or Settings.")
    raise RuntimeError("AI unavailable: " + (errors[-1] if errors else "all keys cooling (quota) — try again later"))


def generate_json(prompt: str, max_tokens: int = MAX_OUTPUT_TOKENS) -> Dict:
    txt = generate_text(prompt, json_mode=True, max_tokens=max_tokens)
    try:
        return clean_json(txt)
    except json.JSONDecodeError:
        s = salvage_json(txt)
        if s is not None:
            return s
        raise RuntimeError("AI returned invalid JSON — try again")


def _call(prompt: str, key: str = "", keys: list = None, groq_key: str = "", max_tokens: int = MAX_OUTPUT_TOKENS) -> str:
    """Compatibility wrapper (doc_editor)."""
    return generate_text(prompt, json_mode=False, max_tokens=max_tokens)


# ─────────────────────────────────────────
# MAIN ANALYSIS PROMPT
# ─────────────────────────────────────────
def build_prompt(text_chunk: str, prebid_passed: bool, skip_extraction: bool = False) -> str:
    prebid_note = (
        "PRE-BID QUERY WINDOW IS OPEN. For every gap write a pre-bid query whose aim is to make Nascent "
        "ELIGIBLE and earn FULL MARKS (solo, consortium, JV or any other route). Give strong, valid justification. "
        "If the tender can become eligible through a query, the recommendation must be CONDITIONAL, not NO_BID."
        if not prebid_passed else
        "PRE-BID DEADLINE HAS PASSED. Do not suggest pre-bid queries. Note gaps and alternative routes."
    )
    skip_note = (
        "PQ/TQ/payment tables were already extracted by the rule engine. Return pq_criteria, tq_criteria and "
        "payment_terms as EMPTY lists; focus on snapshot fields, scope, assessment, notes and pre-bid queries."
        if skip_extraction else ""
    )
    return f"""You are a senior bid analyst at Nascent Info Technologies Pvt. Ltd.
Read this entire tender document carefully — every section, clause and table.
Extract with 100% accuracy. Do not assume anything that is not in the document.

{_ctx()}

{prebid_note}
{skip_note}

TENDER DOCUMENT:
{text_chunk}

Return ONLY one valid JSON object. No markdown.

RULES:
1. tender_no / portal / dates / fees / EMD / PBG / contract period: EXACT as printed, with time and Rs. symbol.
2. pq_criteria and tq_criteria: every row WORD-FOR-WORD in the RFP's own order and wording. Never merge or shorten rows.
3. tq_criteria details: "Max Marks: X | Nascent Estimated: Y/X".
4. Be honest: a real gap is "Conditional" (query can fix) or "Not Met" — never "Met".
5. Check every clause that mentions consortium / JV / subcontracting and report it in jv_allowed; raise a clarification if it restricts Nascent.
6. Lists: one item per array element. Never join items with ";" or "|".
7. Pre-bid queries: logical, persuasive, human language; quote the exact RFP clause; no guideline-citation lines.

{{
  "tender_no": "", "org_name": "", "tender_name": "", "portal": "",
  "bid_start_date": "", "bid_submission_date": "", "bid_opening_date": "", "commercial_opening_date": "",
  "prebid_meeting": "", "prebid_query_date": "", "prebid_query_email": "",
  "estimated_cost": "", "tender_fee": "", "emd": "", "emd_exemption": "", "performance_security": "",
  "contract_period": "", "bid_validity": "", "location": "", "contact": "",
  "jv_allowed": "", "mode_of_selection": "", "tender_type": "", "post_implementation": "", "technology_mandatory": "",
  "scope_items": ["detailed scope point with real data"],
  "pq_criteria": [{{"sl_no": "1", "clause_ref": "Cl./Pg.", "criteria": "exact RFP text", "details": "documents required", "nascent_status": "Met / Not Met / Conditional", "nascent_remark": "honest remark"}}],
  "tq_criteria": [{{"sl_no": "1", "clause_ref": "", "criteria": "exact RFP text", "details": "Max Marks: X | Nascent Estimated: Y/X", "nascent_status": "", "nascent_remark": ""}}],
  "payment_terms": ["exact milestone and percentage"],
  "prebid_queries": [{{"query_no": "Q1", "clause_ref": "", "page_no": "", "rfp_text": "exact RFP text", "query": "persuasive query text", "suggested_change": "exact wording Nascent wants (if a marking scheme / criterion change)", "gap_addressed": "", "priority": "HIGH / MEDIUM"}}],
  "overall_recommendation": "BID / CONDITIONAL / NO_BID",
  "recommendation_reason": "specific reason naming the real gaps and strengths",
  "notes": ["critical action item"]
}}"""


def prepare_text(full_text: str, limit: int = MAX_GEMINI_INPUT_CHARS) -> str:
    return full_text if len(full_text) <= limit else focus_text(full_text, ["pq", "tq", "dates", "money", "scope"], limit)


FOCUS = {
    "pq": ["Pre-Qualification", "Pre Qualification", "Prequalification", "Eligibility Criteria", "Qualifying Criteria",
           "Minimum Eligibility", "Qualification Criteria", "Eligibility Condition"],
    "tq": ["Technical Evaluation", "Evaluation Criteria", "Marking Scheme", "Technical Score", "Evaluation Methodology",
           "Technical Qualification", "QCBS", "Scoring"],
    "scope": ["Scope of Work", "Scope of Services", "Scope of the Project", "Deliverables", "Functional Requirement", "Terms of Reference"],
    "dates": ["Schedule of Bidding", "Important Dates", "Key Dates", "Pre-Bid", "Pre Bid", "Bid Submission", "Data Sheet", "NIT"],
    "money": ["EMD", "Earnest Money", "Bid Security", "Tender Fee", "Performance Security", "Payment Terms", "Payment Schedule"],
    "forms": ["Annexure", "Format", "Form ", "Declaration", "Affidavit", "Undertaking", "Cover Letter"],
    "team": ["Key Personnel", "Manpower", "Team Composition", "Resource Deployment", "Curriculum Vitae", "CV "],
}


def focus_text(full_text: str, topics, limit: int = MAX_GEMINI_INPUT_CHARS) -> str:
    """Keep the opening pages plus every passage around the headings a task needs.
    Cuts a 300-page RFP to the parts that matter instead of sending all of it."""
    if len(full_text) <= limit:
        return full_text
    low = full_text.lower()
    head = min(8000, limit // 8)
    spans = [(0, head)]
    per_topic = max(6000, (limit - head) // max(1, len(topics)))
    for t in topics:
        budget = per_topic
        hits = sorted({m.start() for kw in FOCUS.get(t, [t]) for m in re.finditer(re.escape(kw.lower()), low)})
        for i in hits:
            if budget <= 0:
                break
            win = min(budget, 9000)
            spans.append((max(0, i - 300), min(len(full_text), i + win)))
            budget -= win
    spans.sort()
    merged = []
    for a, b in spans:
        if merged and a <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], b))
        else:
            merged.append((a, b))
    out = "\n\n[...]\n\n".join(full_text[a:b] for a, b in merged)
    return out[:limit]


def smart_chunk(full_text: str, limit: int = MAX_GEMINI_INPUT_CHARS) -> str:
    if len(full_text) <= limit:
        return full_text
    head, section, tail = int(limit * 0.30), int(limit * 0.14), int(limit * 0.06)
    parts = [full_text[:head]]
    for kws in [
        ["Pre-Qualification Criteria", "Pre Qualification", "Eligibility Criteria", "Qualifying Criteria", "Minimum Eligibility"],
        ["Technical Evaluation Criteria", "Technical Evaluation", "Evaluation Criteria", "Marking Scheme", "Evaluation Methodology"],
        ["Scope of Work", "Scope of Services", "Deliverables", "Functional Requirements"],
        ["Payment Terms", "Payment Schedule", "Payment Milestone"],
    ]:
        for kw in kws:
            i = full_text.find(kw)
            if i != -1:
                parts.append(full_text[max(0, i - 200):i + section])
                break
    parts.append(full_text[-tail:])
    return "\n\n[...]\n\n".join(parts)[:limit]


# ─────────────────────────────────────────
# NORMALISERS
# ─────────────────────────────────────────
def normalize_status(status_text: str) -> tuple:
    s = str(status_text).lower().replace("-", " ").replace("_", " ")
    if "not met" in s or "critical" in s:
        return "Not Met", "RED"
    if "conditional" in s or "partial" in s or "pending" in s:
        return "Conditional", "AMBER"
    if "met" in s:
        return "Met", "GREEN"
    return "Review", "BLUE"


def normalize_verdict(v: Any) -> str:
    """Map any verdict text to BID / CONDITIONAL / NO-BID / REVIEW."""
    if isinstance(v, dict):
        v = v.get("verdict", "")
    s = str(v or "").upper().replace("_", "-")
    if "NO-BID" in s or "NO BID" in s or "NOBID" in s:
        return "NO-BID"
    if "CONDITIONAL" in s:
        return "CONDITIONAL"
    if "BID" in s:
        return "BID"
    return "REVIEW"


def _normalize_criteria_list(items: list) -> list:
    out = []
    for item in items or []:
        if not isinstance(item, dict):
            continue
        status, color = normalize_status(item.get("nascent_status", "Review"))
        out.append({
            "sl_no": item.get("sl_no", ""),
            "clause_ref": item.get("clause_ref", "—"),
            "criteria": item.get("criteria", ""),
            "details": item.get("details", item.get("documents_required", "")),
            "nascent_status": status,
            "nascent_color": color,
            "nascent_remark": item.get("nascent_remark", ""),
        })
    return out


def merge_results(regex_data: Dict, ai_data: Dict, prebid_passed: bool = False) -> Dict:
    """Merge AI (or rule) results into extractor data. AI wins on every real value."""
    if not ai_data or "error" in ai_data:
        return regex_data
    result = dict(regex_data)
    fields = ["tender_no", "org_name", "tender_name", "portal", "bid_submission_date", "bid_opening_date",
              "bid_start_date", "prebid_meeting", "prebid_query_date", "prebid_query_email", "estimated_cost",
              "tender_fee", "emd", "emd_exemption", "performance_security", "contract_period", "location",
              "contact", "jv_allowed", "mode_of_selection", "tender_type", "post_implementation", "bid_validity",
              "commercial_opening_date", "technology_mandatory"]
    empty = {"—", "Not mentioned", "Not specified", "To be confirmed", "Refer document", "", "As per tender",
             "Not stated", "Not found in document", None}
    for k in fields:
        v = ai_data.get(k)
        if v and str(v).strip() not in empty:
            result[k] = v if isinstance(v, list) else str(v).strip()

    for k in ("scope_items", "payment_terms", "notes", "work_schedule", "similar_projects", "corrigendum"):
        if ai_data.get(k):
            result[k] = ai_data[k]
    if ai_data.get("pq_criteria"):
        result["pq_criteria"] = _normalize_criteria_list(ai_data["pq_criteria"])
    if ai_data.get("tq_criteria"):
        result["tq_criteria"] = _normalize_criteria_list(ai_data["tq_criteria"])
    if ai_data.get("checklist") and not result.get("submission_checklist"):
        result["submission_checklist"] = ai_data["checklist"]

    queries = ai_data.get("prebid_queries") or ai_data.get("_prebid_queries") or []
    if queries and not prebid_passed:
        norm = []
        for i, q in enumerate(queries, 1):
            if isinstance(q, str):
                q = {"query": q}
            if isinstance(q, dict) and q.get("query"):
                q.setdefault("query_no", f"Q{i}")
                norm.append(q)
        result["prebid_queries"] = norm

    rec = ai_data.get("overall_recommendation", "")
    if rec:
        pq = result.get("pq_criteria", [])
        green = sum(1 for p in pq if p.get("nascent_color") == "GREEN")
        amber = sum(1 for p in pq if p.get("nascent_color") == "AMBER")
        red = sum(1 for p in pq if p.get("nascent_color") == "RED")
        v = normalize_verdict(rec)
        # House rule: query window open + fixable gap → CONDITIONAL, not straight NO-BID
        if v == "NO-BID" and not prebid_passed and result.get("prebid_queries"):
            v = "CONDITIONAL"
        label = {"BID": ("BID RECOMMENDED", "GREEN"), "CONDITIONAL": ("CONDITIONAL BID", "AMBER"),
                 "NO-BID": ("NO-BID RECOMMENDED", "RED"), "REVIEW": ("REVIEW", "BLUE")}[v]
        result["overall_verdict"] = {"verdict": label[0], "code": v, "reason": ai_data.get("recommendation_reason", ""),
                                     "color": label[1], "green": green, "amber": amber, "red": red}
    return result


# ─────────────────────────────────────────
# PUBLIC ENTRY POINT
# ─────────────────────────────────────────
def _rule_fallback(full_text: str, prebid_passed: bool, reason: str) -> Dict[str, Any]:
    try:
        from rule_analyzer import analyze_with_rules
        r = analyze_with_rules(full_text, prebid_passed)
        r["_fallback_reason"] = reason
        r["analysis_mode"] = "rule_based"
        return r
    except Exception as e:
        logger.error(f"Rule-based fallback failed: {e}")
        return {"error": f"{reason}. Rule-based fallback also failed: {e}"}


def analyze_with_gemini(full_text: str, prebid_passed: bool = False,
                        progress_cb=None, skip_extraction: bool = False) -> Dict[str, Any]:
    if not get_all_api_keys() and not get_groq_key():
        return _rule_fallback(full_text, prebid_passed, "No AI key configured — rule-based analysis used")

    prompt = build_prompt(prepare_text(full_text), prebid_passed, skip_extraction=skip_extraction)
    if progress_cb:
        try:
            progress_cb("thinking", 0, 1)
        except Exception:
            pass
    try:
        _tok = _current_task.set("analysis")
        try:
            result = generate_json(prompt)
        finally:
            _current_task.reset(_tok)
    except Exception as e:
        logger.error(f"AI analysis failed: {e}")
        return _rule_fallback(full_text, prebid_passed, f"AI unavailable ({str(e)[:120]}) — rule-based analysis used")
    if progress_cb:
        try:
            progress_cb("done", 1, 1, result)
        except Exception:
            pass
    return result
