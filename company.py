"""
company.py — single place every module reads Nascent facts from.

All values come from nascent_profile.json (editable on the Company Profile page,
backed up to Google Drive). Nothing here is hardcoded except safe fallbacks.
"""
import json
from datetime import date, datetime
from pathlib import Path
from typing import Dict, List

PROFILE_PATH = Path(__file__).parent / "nascent_profile.json"

_cache: Dict = {}
_cache_mtime: float = 0.0


def profile() -> Dict:
    """Return the profile dict (cached until the file changes)."""
    global _cache, _cache_mtime
    try:
        m = PROFILE_PATH.stat().st_mtime
        if _cache and m == _cache_mtime:
            return _cache
        _cache = json.loads(PROFILE_PATH.read_text(encoding="utf-8"))
        _cache_mtime = m
    except Exception:
        _cache = _cache or {}
    return _cache


def co() -> Dict:
    return profile().get("company", {}) or {}


def fin() -> Dict:
    return profile().get("finance", {}) or {}


def name() -> str:
    return co().get("name", "Nascent Info Technologies Pvt. Ltd.")


def address() -> str:
    return co().get("address", "")


def phone() -> str:
    return co().get("phone", "")


def tender_email() -> str:
    return co().get("tender_email", "")


def website() -> str:
    return co().get("website", "")


def signatory() -> Dict:
    s = co().get("signatory") or {}
    if not s and co().get("authorised_signatory"):
        n, _, d = co()["authorised_signatory"].partition(",")
        s = {"name": n.strip(), "designation": d.strip()}
    return s


def contact_person() -> Dict:
    return co().get("contact_person") or {}


def incorporated() -> date:
    raw = str(co().get("incorporated", "") or "")
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(raw, fmt).date()
        except ValueError:
            continue
    return date(int(co().get("year_of_incorporation", 2006) or 2006), 1, 1)


def years_in_operation(as_on: date = None) -> int:
    as_on = as_on or date.today()
    d = incorporated()
    return as_on.year - d.year - ((as_on.month, as_on.day) < (d.month, d.day))


def employees() -> int:
    return int((profile().get("employees") or {}).get("total_confirmed") or 0)


def turnover_by_year() -> Dict[str, float]:
    return {k: v for k, v in (fin().get("turnover_by_year") or {}).items() if v is not None}


def avg_turnover(n: int) -> float:
    t = turnover_by_year()
    yrs = sorted(t)[-n:]
    return round(sum(t[y] for y in yrs) / len(yrs), 2) if yrs else 0.0


def turnover_line(n: int = 3) -> str:
    t = turnover_by_year()
    yrs = sorted(t)[-n:]
    return " | ".join(f"FY {y}: Rs. {t[y]:.2f} Cr" for y in yrs)


def net_worth() -> float:
    return float(fin().get("net_worth_cr") or 0)


def banker() -> str:
    return fin().get("banker") or (co().get("bank") or {}).get("name", "")


def projects() -> List[Dict]:
    return profile().get("projects", []) or []


def retired_terms() -> List[str]:
    """Strings that must never appear in a generated document."""
    terms = list(co().get("address_retired") or [])
    terms += (profile().get("employees") or {}).get("left_nascent", [])
    return [t for t in terms if t]


def letterhead_lines() -> List[str]:
    c = co()
    return [
        c.get("name", ""),
        c.get("address", ""),
        " | ".join(x for x in [f"Tel: {c.get('phone','')}" if c.get("phone") else "",
                               c.get("tender_email", ""), c.get("website", "")] if x),
        " | ".join(x for x in [f"CIN: {c.get('cin','')}", f"PAN: {c.get('pan','')}",
                               f"GSTIN: {c.get('gstin','')}", f"UDYAM: {c.get('udyam','')}"] if x),
    ]


def ai_context() -> str:
    """Company profile text for AI prompts — built from the profile, never hardcoded."""
    p = profile()
    c, f = co(), fin()
    certs = p.get("certifications", {}) or {}
    cert_lines = []
    for k, v in certs.items():
        if isinstance(v, dict) and v.get("status", "ACTIVE") != "NOT HELD":
            label = v.get("standard") or (f"CMMI {v.get('version','')} Level {v.get('level','')}" if k == "cmmi" else k)
            vt = v.get("valid_to")
            cert_lines.append(f"- {label}" + (f" | valid till {vt}" if vt else ""))
        elif v is False:
            cert_lines.append(f"- {k.upper()}: NOT HELD")
    proj_lines = []
    for i, pr in enumerate(projects(), 1):
        role = pr.get("role", "Solo")
        proj_lines.append(
            f"{i}. {pr.get('name','')} | {pr.get('client','')} | Rs.{pr.get('value_cr','?')} Cr | "
            f"{pr.get('status','')} | {role} | {', '.join(pr.get('tags', []))}"
        )
    tech = p.get("technology", {}) or {}
    rules = p.get("bid_rules", {}) or {}
    return f"""
NASCENT INFO TECHNOLOGIES PVT. LTD. — COMPANY PROFILE (from nascent_profile.json):
- {c.get('legal_status','Private Limited Company')} | Incorporated {c.get('incorporated','')} | {years_in_operation()} years in operation
- CIN {c.get('cin','')} | PAN {c.get('pan','')} | GSTIN {c.get('gstin','')} | MSME {c.get('udyam','')}
- Office: {c.get('address','')} (no branch offices in other states)
- Authorised signatory: {signatory().get('name','')} ({signatory().get('designation','')})
FINANCIALS (CA-certified): {turnover_line(5)}
- Average last 3 FY: Rs.{avg_turnover(3)} Cr | last 2 FY: Rs.{avg_turnover(2)} Cr | last 5 FY: Rs.{avg_turnover(5)} Cr
- Net worth FY 2024-25: Rs.{net_worth()} Cr | Banker: {banker()}
CERTIFICATIONS:
{chr(10).join(cert_lines)}
- CERT-In empanelment: NOT HELD | STQC: NOT HELD | SAP / Oracle / Esri partner: NOT HELD
EMPLOYEES: {employees()} on rolls ({(p.get('employees') or {}).get('as_on','')})
TECHNOLOGY: GIS {', '.join(tech.get('gis', []))} | Backend {', '.join(tech.get('backend', []))} | Frontend {', '.join(tech.get('frontend', []))} | Mobile {', '.join(tech.get('mobile', []))} | DB {', '.join(tech.get('database', []))}
NOT PRIMARY STACK: {', '.join(tech.get('not_primary', []))}
PAST PROJECTS (experience):
{chr(10).join(proj_lines)}
BID RULES: conditional triggers {', '.join(rules.get('conditional', [])[:25])}
""".strip()
