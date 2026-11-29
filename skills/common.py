"""Shared helpers for the skill modules: tender text, AI call with skill rules, verdict rules."""
import json
import re
from datetime import date, datetime
from typing import Dict, Optional

import company
from ai_analyzer import generate_json, normalize_verdict
from skills import textstore

SKILL_TOKENS = 32768   # verbatim PQ / TQ tables need a big output budget


def tender_text(tid: str, tender: Dict, limit: int = 180_000) -> str:
    t = textstore.load(tid)
    if not t:
        t = str(tender.get("raw_text", "") or "")
        extra = [tender.get("eligibility", ""), tender.get("checklist", ""), tender.get("brief", "")]
        t = "\n\n".join(x for x in [t] + [str(e) for e in extra] if x)
    return t[:limit]


def parse_date(s: str) -> Optional[date]:
    s = str(s or "")
    m = re.search(r"(\d{1,2})[-/. ](\d{1,2}|[A-Za-z]{3,9})[-/. ](\d{2,4})", s)
    if not m:
        return None
    d, mo, y = m.groups()
    y = int(y) + (2000 if len(y) == 2 else 0)
    try:
        mo_i = int(mo) if mo.isdigit() else datetime.strptime(mo[:3].title(), "%b").month
        return date(y, mo_i, int(d))
    except Exception:
        return None


def days_left(s: str) -> Optional[int]:
    d = parse_date(s)
    return (d - date.today()).days if d else None


def prebid_open(tender: Dict) -> bool:
    """House rule: open while the query date / meeting is in future, or passed with no pre-bid response yet."""
    if tender.get("prebid_response_received"):
        return False
    for f in ("prebid_query_date", "prebid_meeting"):
        dl = days_left(tender.get(f, ""))
        if dl is not None and dl >= -2:
            return True
    # no date found → treat as open (better to draft queries than to miss the window)
    return not any(parse_date(tender.get(f, "")) for f in ("prebid_query_date", "prebid_meeting"))


def ask(prompt: str) -> Dict:
    return generate_json(prompt, max_tokens=SKILL_TOKENS)


def profile_block() -> str:
    p = company.profile()
    staff = p.get("employees", {}) or {}
    return company.ai_context() + f"""
STAFF SPLIT: Category-1 degree holders {staff.get('category_1_degree','?')} (technical {staff.get('category_1_technical','?')}), BCA/graduate+DCA {staff.get('bca_or_graduate_dca','?')}, CS/IT/science graduates {staff.get('cs_it_science_graduates','?')}, others {staff.get('others','?')}.
PEOPLE WHO LEFT (never name or count): {', '.join(staff.get('left_nascent', []))}
OPEN DATA CONFLICTS (print these as 'CONFIRM', never pick one silently): {' | '.join(p.get('data_conflicts', []))}
TIME ALERTS: {' | '.join(p.get('time_alerts', []))}
EXPERIENCE DETAIL: {json.dumps([{k: v for k, v in pr.items() if k in ('name','client','value_cr','value_text','status','role','work_order','start','go_live','components','value_confirm')} for pr in company.projects()], ensure_ascii=False)[:6000]}
"""


def final_verdict(v: str, tender: Dict, hard_stop: str = "") -> str:
    """bid-no-bid-v2 rule B: while pre-bid is open, a curable gap is CONDITIONAL, not NO-BID.
    Only lapsed deadline, value < Rs 25 L, domain mismatch and a closed panel stay NO-BID."""
    v = normalize_verdict(v)
    if v == "NO-BID" and prebid_open(tender):
        hs = (hard_stop or "").lower()
        if not any(k in hs for k in ("deadline", "lapsed", "25 l", "below", "domain", "closed panel", "not empanelled")):
            return "CONDITIONAL"
    return v
