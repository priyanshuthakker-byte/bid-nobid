"""
experience.py — judge a tender's past-experience criterion against ALL Nascent projects.

Reads the project list in nascent_profile.json (the detailed projects plus the imported project register)
and answers: which of our projects match this criterion, and is it Met / Conditional / Not Met.

What it reads from the criterion text:
  - the kind of work  (GIS, ERP, web portal, mobile app, eGovernance software, survey, social media, data centre …)
  - value             ("project of Rs 5 crore", "80% of estimated cost", "Rs 50 lakh")
  - how many          ("three similar works", "at least 2 projects")
  - time window       ("during last 7 years", "in the last five financial years")
  - client type       ("Government / PSU / ULB")
  - completed only?   ("completed", "successfully executed")

The rule for Nascent: a gap that a consortium partner, a pre-bid query or a combined-value reading could close is
CONDITIONAL, not NO-BID.
"""
import re
from datetime import date
from typing import Dict, List, Optional

import company

# kind of work → words that identify it (in the criterion and in a project's name / domain / tags / scope)
DOMAINS = {
    "gis": ["gis", "geospatial", "geo-spatial", "geographic information", "web gis", "mobile gis", "geo portal", "geoportal",
            "geo-tagging", "geotagging", "mapping", "cadastral", "land record", "remote sensing", "satellite", "base map",
            "utility mapping", "gis data", "image processing"],
    "drone": ["drone", "uav", "lidar", "aerial survey", "aerial photograph"],
    "survey": ["property survey", "door to door", "door-to-door", "field survey", "property tax survey", "household survey",
               "dgps", "total station"],
    "property_tax": ["property tax", "property assessment", "property survey"],
    "erp": ["erp", "enterprise resource", "dms", "document management", "workflow", "e-office", "eoffice"],
    "portal": ["portal", "website", "web site", "web application", "web app", "web-based", "web based", "cms"],
    "mobile": ["mobile app", "mobile application", "mobile-based application", "android", "ios", "mobile gis"],
    "egov": ["e-governance", "egovernance", "egov", "e-gov", "software development", "application development",
             "software solution", "it solution", "it project", "system integrat", "ict"],
    "smart_city": ["iccc", "command and control", "command & control", "smart city solution", "smart city platform",
                   "integrated command", "smart city management system", "smart city ict"],
    "tourism": ["tourism", "heritage", "pilgrim", "yatradham"],
    "social_media": ["social media", "digital marketing", "digital & social", "media buying", "paid promotion", "campaign"],
    "datacenter": ["data center", "data centre", "hosting", "disaster recovery", "cloud", "server"],
    "master_plan": ["master plan", "master planning", "development plan", "town planning", "gis based development plan"],
}

# software-type domains are usually accepted for each other when a tender says "IT / software / eGovernance project"
SOFTWARE = {"gis", "erp", "portal", "mobile", "egov", "smart_city", "property_tax"}

WORDS = {"one": 1, "single": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "ten": 10}


def _num(v) -> float:
    try:
        return float(str(v).replace(",", "").strip() or 0)
    except Exception:
        return 0.0


_STEMS = ("integrat", "customi", "warehous", "electrificat", "upgrad")
_RX: Dict[str, "re.Pattern"] = {}


def _kw(k: str):
    """Whole-word pattern for a keyword ('ict' must not match 'district', 'server' not 'observer')."""
    if k not in _RX:
        w = k.strip()
        tail = "" if w.endswith(_STEMS) else r"(?:s|es)?(?![a-z0-9])"     # plural allowed: "master plans"
        _RX[k] = re.compile(r"(?<![a-z0-9])" + re.escape(w) + tail)
    return _RX[k]


def _has(text: str, kws) -> bool:
    return any(_kw(k).search(text) for k in kws)


def project_text(p: Dict) -> str:
    return " ".join(str(x) for x in [p.get("name", ""), p.get("client", ""), p.get("domain", ""), " ".join(p.get("tags", []) or []),
                                     p.get("scope", ""), " ".join(p.get("components", []) or []) if isinstance(p.get("components"), list) else p.get("components", "")]).lower()


def project_domains(p: Dict) -> set:
    t = " " + project_text(p) + " "
    return {d for d, kws in DOMAINS.items() if _has(t, kws)}


def criterion_domains(text: str) -> set:
    t = " " + text.lower() + " "
    found = {d for d, kws in DOMAINS.items() if _has(t, kws)}
    if not found and any(k in t for k in ("similar work", "similar project", "similar nature", "it/ites", "software")):
        found = {"egov"}
    return found


def project_year(p: Dict) -> Optional[int]:
    """Latest year we can read from the project (completion / go-live / FY / end)."""
    for k in ("completion", "completion_date", "end", "year_end", "go_live", "go_live_date", "fy", "start", "year_start"):
        v = str(p.get(k, "") or "")
        ys = [int(y) for y in re.findall(r"(20\d{2})", v)]
        m = re.search(r"20(\d{2})\s*-\s*(\d{2})\b", v)       # FY 2019-20 → 2020
        if m:
            ys.append(2000 + int(m.group(2)))
        if ys:
            return max(ys)
    return None


def is_completed(p: Dict) -> bool:
    s = str(p.get("status", "")).lower()
    return any(k in s for k in ("complet", "go-live", "go live", "o&m", "under o", "live")) and "incomplet" not in s


def is_ongoing(p: Dict) -> bool:
    return "going" in str(p.get("status", "")).lower()


def usable(p: Dict) -> bool:
    s = str(p.get("status", "")).lower()
    if "incomplet" in s or "expired" in s or "closed" in s and "complet" not in s:
        return False
    return _num(p.get("value_cr")) > 0 and "empanel" not in str(p.get("name", "")).lower()


def is_govt(p: Dict) -> bool:
    ct = str(p.get("client_type", "") or ("Govt" if p.get("govt") else "")).lower()
    if ct:
        return "gov" in ct or "psu" in ct or "ulb" in ct
    c = str(p.get("client", "")).lower()
    return any(k in c for k in ("municipal", "corporation", "authority", "government", "govt", "ministry", "department",
                                "board", "commission", "smart city", "panchayat", "nigam", "ongc", "kvic", "ncert", "cbse",
                                "district", "council", "institute"))


def alternatives(text: str) -> bool:
    """True when the clause lists kinds of work as choices ("GIS or ERP", "web portal / mobile app"),
    not as one combined requirement ("mobile GIS")."""
    t = " " + text.lower().replace("\n", " ") + " "
    hits = sorted((m.start(), m.end(), d) for d, kws in DOMAINS.items() for k in kws for m in _kw(k).finditer(t))
    for (s1, e1, d1), (s2, e2, d2) in zip(hits, hits[1:]):
        gap = t[e1:s2]
        if d1 != d2 and 0 <= len(gap) <= 30 and re.search(r"\bor\b|/|\beither\b|and/or", gap):
            return True
    return False


def read_criterion(text: str, est_cost_cr: float = 0) -> Dict:
    t = text.lower().replace("\n", " ")
    need: Dict = {"domains": criterion_domains(text), "any_of": alternatives(text), "value_cr": 0.0, "count": 1, "years": None,
                  "govt": bool(re.search(r"\b(government|govt|psu|ulb|public sector|state|central)\b", t)),
                  "completed": bool(re.search(r"\bcomplet|successfully (executed|implemented)|executed\b", t))}
    # value: "Rs. 5 crore", "INR 50 lakh", "₹ 2.5 Cr"
    m = re.search(r"(?:rs\.?|inr|₹)\s*([\d,.]+)\s*(crore|cr\b|lakh|lac|lakhs)", t) or re.search(r"([\d,.]+)\s*(crore|cr\b|lakh|lac|lakhs)", t)
    if m:
        v = _num(m.group(1))
        need["value_cr"] = v / 100 if m.group(2).startswith("la") else v
    # percentage of estimated cost
    pct = re.findall(r"(\d{2,3})\s*%\s*(?:of\s*(?:the\s*)?)?(?:estimated|project|tender|contract)", t)
    if pct and est_cost_cr and not need["value_cr"]:
        need["value_cr"] = round(est_cost_cr * min(int(x) for x in pct) / 100, 2)
        need["pct_options"] = [int(x) for x in pct]
    # count
    m = re.search(r"\b(\d|one|two|three|four|five|single)\s*(?:\(\w+\)\s*)?(?:[a-z/&\-]+\s+){0,4}?(?:works?|projects?|assignments?|orders?)\b", t)
    if m:
        n = m.group(1)
        need["count"] = WORDS.get(n, int(n) if n.isdigit() else 1)
    # years window
    m = re.search(r"(?:last|past|preceding)\s*(\d+|one|two|three|four|five|six|seven|eight|ten)\s*(?:\(\d+\)\s*)?(?:financial\s*|calendar\s*)?years?", t)
    if m:
        n = m.group(1)
        need["years"] = WORDS.get(n, int(n) if n.isdigit() else None)
    return need


def match(text: str, est_cost_cr: float = 0, projects: List[Dict] = None) -> Dict:
    """Return {'status': Met|Conditional|Not Met|Review, 'remark': str, 'projects': [...], 'need': {...}}."""
    projects = projects if projects is not None else company.projects()
    need = read_criterion(text, est_cost_cr)
    if not need["domains"]:
        return {"status": "Review", "remark": "Kind of work not clear from the criterion — check manually.", "projects": [], "need": need}
    this_year = date.today().year
    pool = []
    for p in projects:
        if not usable(p):
            continue
        dom = project_domains(p)
        if not dom:
            continue
        # every kind of work the clause names must be there ("mobile GIS" needs mobile AND GIS);
        # the generic "software / eGovernance" word is satisfied by any software project
        core = need["domains"] - {"egov"} if len(need["domains"]) > 1 else need["domains"]
        if need["any_of"]:
            exact = bool(core & dom) or ("egov" in need["domains"] and bool(dom & SOFTWARE))
        else:
            exact = core <= dom or (core == {"egov"} and bool(dom & SOFTWARE))
        partial = bool(dom & need["domains"]) and not exact
        broad = bool(dom & SOFTWARE) and bool(need["domains"] & ({"egov"} | SOFTWARE)) and not exact
        if not (exact or partial or broad):
            continue
        y = project_year(p)
        # no date on record → cannot prove it is inside "last N years": never counts as a full match
        in_window = need["years"] is None or (y is not None and y >= this_year - need["years"])
        pool.append({"p": p, "exact": exact, "value": _num(p.get("value_cr")), "year": y, "in_window": in_window,
                     "solo": str(p.get("role", "Solo")).lower() in ("solo", "lead bidder", "prime", ""),
                     "done": is_completed(p), "ongoing": is_ongoing(p), "govt": is_govt(p),
                     "verify": bool(p.get("verify") or p.get("value_confirm"))})

    def ok(x, strict=True):
        if need["value_cr"] and x["value"] < need["value_cr"]:
            return False
        if strict and need["years"] and not x["in_window"]:
            return False
        if strict and need["govt"] and not x["govt"]:
            return False
        if strict and need["completed"] and not x["done"]:
            return False
        return x["exact"] or not strict

    full = sorted([x for x in pool if ok(x) and x["solo"]], key=lambda x: -x["value"])
    via_partner = sorted([x for x in pool if ok(x) and not x["solo"]], key=lambda x: -x["value"])
    near = sorted([x for x in pool if ok(x, strict=False) and x not in full + via_partner], key=lambda x: -x["value"])
    smaller = sorted([x for x in pool if x["exact"] and x not in full + via_partner + near], key=lambda x: -x["value"])

    def line(x):
        p = x["p"]
        bits = [p.get("name", ""), p.get("client", "") if p.get("client") != p.get("name") else "",
                f"Rs {x['value']:g} Cr", str(x["year"] or p.get("fy", "") or ""), p.get("status", ""),
                "" if x["solo"] else p.get("role", ""), "WO on file" if (p.get("work_order") or p.get("docs")) else "",
                "year to confirm" if (need["years"] and not x["year"]) else "",
                "verify value" if x["verify"] else ""]
        return " · ".join(b for b in bits if b)

    want = need["count"]
    label = "/".join(sorted(need["domains"])).upper()
    asked = (f"{want} × " if want > 1 else "") + (f"Rs {need['value_cr']:g} Cr " if need["value_cr"] else "") + label + \
            (f" in last {need['years']} yrs" if need["years"] else "") + (" (Govt)" if need["govt"] else "") + \
            (" completed" if need["completed"] else "")
    if len(full) >= want:
        return {"status": "Met", "need": need, "projects": [line(x) for x in full[:want + 2]],
                "remark": f"Asked: {asked}. Meets with: " + " | ".join(line(x) for x in full[:want])}
    if len(full) + len(via_partner) >= want:
        return {"status": "Conditional", "need": need, "projects": [line(x) for x in (full + via_partner)[:want + 2]],
                "remark": f"Asked: {asked}. Meets only if consortium-member experience is accepted: " +
                          " | ".join(line(x) for x in (full + via_partner)[:want]) +
                          ". Raise pre-bid query to accept experience as consortium member / pro-rata share."}
    if near or (smaller and need["value_cr"]):
        cand = (full + via_partner + near + smaller)[:4]
        why = []
        if need["value_cr"] and smaller:
            tot = sum(x["value"] for x in smaller[:3])
            why.append(f"largest matching project Rs {smaller[0]['value']:g} Cr; top 3 combined Rs {tot:g} Cr")
        if near:
            why.append("close match on scope/time/client type")
        return {"status": "Conditional", "need": need, "projects": [line(x) for x in cand],
                "remark": f"Asked: {asked}. Not fully met ({'; '.join(why)}). Route: pre-bid query to relax value / count / "
                          f"period or accept combined value, or bid with a consortium partner who meets it. Closest: " +
                          " | ".join(line(x) for x in cand)}
    return {"status": "Not Met", "need": need, "projects": [],
            "remark": f"Asked: {asked}. No matching Nascent project found in {len(projects)} projects on record. "
                      f"Only a consortium / JV partner with this experience can qualify."}


def relevant_projects(text: str, limit: int = 25) -> List[Dict]:
    """Projects most related to a tender, for the AI prompt (instead of sending the whole register)."""
    doms = criterion_domains(text) or {"egov"}
    scored = []
    for p in company.projects():
        if not usable(p):
            continue
        d = project_domains(p)
        s = 3 * len(d & doms) + (1 if d & SOFTWARE else 0) + min(_num(p.get("value_cr")), 30) / 10
        if s > 0:
            scored.append((s, p))
    scored.sort(key=lambda x: -x[0])
    return [p for _, p in scored[:limit]]


# client short names → one key, so the register's "PCMC" and the profile's "Pimpri-Chinchwad Smart City" are seen as the same client
_ALIASES = [("pimpri", "pcmc"), ("pcscl", "pcmc"), ("pcmc", "pcmc"), ("vadodara municipal", "vmc"), ("vmc", "vmc"),
            ("vadodara smart city", "vscdl"), ("ahmedabad municipal", "amc"), ("amc", "amc"), ("smart city ahmedabad", "amc-heritage"),
            ("bhavnagar", "bmc"), ("bmc", "bmc"), ("khadi", "kvic"), ("kvic", "kvic"), ("tourism corporation of gujarat", "tcgl"),
            ("tcgl", "tcgl"), ("junagadh", "jumc"), ("jumc", "jumc"), ("chief electrical", "ceiced"), ("ceiced", "ceiced"),
            ("gandhinagar municipal", "gmc"), ("ongc", "ongc"), ("yatradham", "yatradham"), ("gspc", "gspc"),
            ("gujarat state petroleum", "gspc"), ("indextb", "indextb"), ("industrial extension", "indextb")]


def client_key(p: Dict) -> str:
    t = (str(p.get("client", "")) + " " + str(p.get("name", ""))).lower()
    for k, v in _ALIASES:
        if k in t:
            return v
    return re.sub(r"[^a-z]", "", str(p.get("client", "")).lower())[:14]


def same_project(a: Dict, b: Dict) -> bool:
    """Same client and value within 20 % → same project (same-client projects with different values stay separate)."""
    va, vb = _num(a.get("value_cr")), _num(b.get("value_cr"))
    if not va or not vb or client_key(a) != client_key(b):
        return False
    return abs(va - vb) <= 0.20 * max(va, vb)
