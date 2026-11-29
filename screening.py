"""
screening.py — Nascent's screening rules, applied to every imported tender. No AI, no tokens.

Order (first rule that decides wins):
  1. Not Nascent's line of work (civil, hardware supply, manpower, …) or a "do not bid" keyword   → Exclude
  2. AMC / O&M-only contract (no development or implementation)                                   → Exclude
  3. Pure supply (no software / services)                                                         → Exclude
  4. Value below Rs 25 lakh (value back-calculated from EMD ÷ 2 % when blank)                     → Exclude
  5. Field survey is the core work (drone, DGPS, total station, LiDAR, topographic)              → JV
  6. Past experience vs a usual PQ (one similar project ≈ 40 % of the tender value)             → Solo / JV
  7. Turnover likely short (usual ask ≈ 30 % of value vs our 3-year average)                    → JV
Tiers → verdict: Solo → BID · JV → CONDITIONAL · Exclude → NO-BID · Review → REVIEW.
House rule kept: a gap a partner or a pre-bid query can close is CONDITIONAL, never a straight NO-BID.
"""
import re
from datetime import datetime
from typing import Dict, List

import company
import experience

TIER_VERDICT = {"Solo": "BID", "JV": "CONDITIONAL", "Exclude": "NO-BID", "Review": "REVIEW"}
TIER_COLOR = {"Solo": "GREEN", "JV": "AMBER", "Exclude": "RED", "Review": "BLUE"}

# the kinds of work Nascent does (experience.DOMAINS keys)
NASCENT_DOMAINS = {"gis", "survey", "property_tax", "erp", "portal", "mobile", "egov", "smart_city", "tourism",
                   "social_media", "datacenter", "master_plan"}
# a keyword that names each kind of work, used to phrase the usual experience clause
DOMAIN_WORD = {"gis": "GIS", "survey": "property survey", "property_tax": "property tax", "erp": "ERP", "portal": "web portal",
               "mobile": "mobile app", "egov": "e-governance software", "smart_city": "smart city", "tourism": "tourism",
               "social_media": "social media", "datacenter": "data centre", "master_plan": "master plan", "drone": "drone"}

NOT_OURS = ["civil work", "construction of", "road work", "building work", "repair of building", "painting work",
            "plumbing", "sewer", "pipeline laying", "water supply scheme", "electrical work", "electrification",
            "street light", "solar", "transformer", "substation", "cctv installation", "manpower supply",
            "outsourcing of manpower", "security guard", "housekeeping", "catering", "printing of", "stationery",
            "furniture", "vehicle", "hiring of vehicle", "hiring of taxi", "hiring of car", "hiring of bus", "medical equipment", "medicine", "drugs", "laboratory equipment",
            "uniform", "ration", "fuel", "dredging", "boundary wall", "tree plantation", "desilting",
            "substation", "switchgear", "kv", "transmission line", "bridge", "railway line", "bye pass", "lift irrigation",
            "lift scheme", "dam", "canal", "irrigation project", "hydro", "boiler", "pump", "construction work",
            "road from", "construction of road", "warehous", "auction", "sale of", "sarfaesi", "laboratory", "lab instrument",
            "mobile network", "in-building solution", "corrosion", "pipelines", "tower", "civil", "sd wan", "sd-wan",
            "networking", "voip", "firewall", "cyber security", "email solution", "hiring of professionals",
            "rpa", "spares", "motor", "lube oil", "oil sample", "allotment", "renting", "lease", "shops", "culvert", "sump",
            "dental", "liquid nitrogen", "microscope", "video wall", "furnace", "chair", "kitchen", "hostel", "toilet",
            "ambulance", "x-ray", "mri", "ultrasound", "generator", "ups ", "air condition", "hvac", "lift", "elevator",
            "fire fighting", "fire alarm", "streetlight", "street light", "led ", "flooring", "roofing", "plantation",
            "blood bank", "equipment", "instrument", "laboratory", "printer", "scanner", "computers", "laptop", "desktop"]
STRONG_SOFTWARE = ["software development", "application development", "portal", "web application", "mobile app",
                   "gis-based", "gis based", "web gis", "erp", "e-governance", "egovernance", "digital platform",
                   "development of software", "development and implementation", "design, development"]
AMC_WORDS = ["annual maintenance", "amc", "comprehensive maintenance", "maintenance contract", "o&m", "operation and maintenance",
             "operations and maintenance", "support and maintenance"]
BUILD_WORDS = ["development", "implementation", "design", "develop", "creation", "migration", "upgrad", "enhancement",
               "new ", "setting up", "establishment", "rfp for selection", "system integrator", "consultan"]
SUPPLY_WORDS = ["supply of", "procurement of", "purchase of", "supply, installation", "supply and installation",
                "supply installation", "sitc", "engineering, procurement", "epc ", "design, supply", "design, engineering, supply",
                "procurement:", "rate contract", "as per specification"]
SERVICE_WORDS = ["software development", "application development", "development of software", "development and implementation",
                 "design, development", "customi", "portal", "web gis", "gis based", "gis-based", "erp", "mobile app",
                 "survey and mapping", "gis mapping", "consultan"]
FIELD_SURVEY = ["drone", "uav", "lidar", "dgps", "total station", "topographic", "aerial survey", "aerial photograph",
                "ground control point", "gcp", "bathymetric", "geotechnical"]


def _num(v) -> float:
    try:
        return float(re.sub(r"[^\d.]", "", str(v)) or 0)
    except Exception:
        return 0.0


def tender_value_cr(t: Dict):
    """(value in Rs Cr, how we know it)."""
    v = _num(t.get("estimated_cost_cr"))
    if v:
        return v, "given"
    raw = _num(t.get("estimated_cost"))
    if raw:
        return raw / 1e7, "given"
    emd = _num(t.get("emd"))
    if emd:
        return round(emd / 0.02 / 1e7, 2), "from EMD ÷ 2 %"
    return 0.0, "unknown"


def _do_not_bid_words() -> List[str]:
    try:
        from excel_processor import load_rules
        return [k.lower().strip() for k in load_rules().get("do_not_bid", []) if k.strip()]
    except Exception:
        return []


def screen(t: Dict) -> Dict:
    title = " ".join(str(t.get(k, "") or "") for k in ("brief", "tender_name")).lower()
    reasons: List[str] = []
    doms = experience.criterion_domains(title)     # the title decides; generic eligibility text is not used here
    ours = doms & NASCENT_DOMAINS
    value, basis = tender_value_cr(t)

    def out(tier, extra=None):
        return {"tier": tier, "verdict": TIER_VERDICT[tier], "color": TIER_COLOR[tier], "reasons": reasons,
                "domains": sorted(doms), "value_cr": round(value, 2), "value_basis": basis,
                "screened_at": datetime.now().isoformat(timespec="seconds"), **(extra or {})}

    # 1. not our line of work (unless the title is clearly software / GIS work too)
    hit, hit_at = None, 10 ** 6
    for w in NOT_OURS + _do_not_bid_words():
        m = experience._kw(w).search(title)
        if m and m.start() < hit_at:
            hit, hit_at = w, m.start()
    soft = [m.start() for w in STRONG_SOFTWARE for m in [experience._kw(w).search(title)] if m]
    # Tender247 often joins several works in one brief: what the title OPENS with decides
    strong = bool(soft) and not (hit_at < 100 and min(soft) > hit_at + 150)
    if hit and not strong:
        reasons.append(f"Not Nascent's line of work ('{hit}').")
        return out("Exclude")
    if not ours and not doms:
        reasons.append("No GIS / software / eGovernance work found in the title — check manually if the title is vague.")
        return out("Review")
    if not ours:
        reasons.append("Only " + ", ".join(sorted(doms)) + " work — outside Nascent's services.")
        return out("Exclude")

    # 2. AMC / O&M only
    if experience._has(title, AMC_WORDS) and not any(w in title for w in BUILD_WORDS):
        reasons.append("AMC / O&M-only contract — Nascent does not bid maintenance-only work.")
        return out("Exclude")

    # 3. pure supply
    if any(w in title for w in SUPPLY_WORDS) and not any(w in title for w in SERVICE_WORDS):
        reasons.append("Pure supply tender — no software or services.")
        return out("Exclude")

    # 4. value
    if value and value < 0.25:
        reasons.append(f"Value Rs {value * 100:.1f} L ({basis}) is below the Rs 25 L minimum.")
        return out("Exclude")
    if not value:
        reasons.append("Value not given and no EMD to estimate it — experience and turnover cannot be checked; open the NIT.")
        return out("Review")

    tier = "Solo"

    # 5. field survey as core work
    fs = [w for w in FIELD_SURVEY if experience._kw(w).search(title)]
    if fs:
        tier = "JV"
        reasons.append(f"Field survey is core work ({', '.join(fs[:3])}) — bid with a survey partner (JV).")

    # 5b. statutory Master / Development Plan: Nascent has the GIS part, not the planning authorship
    if "master_plan" in ours:
        tier = "JV"
        reasons.append("Master / Development Plan — needs a town-planning partner (Nascent brings GIS, base map, geo-database).")

    # 6. experience against a usual PQ: one similar project of about 40 % of the tender value
    exp_status, exp_text = "", ""
    if value:
        # a title listing choices ("GIS or ERP") accepts either; a combined scope ("GIS-based mobile app") needs all
        joiner = " or " if experience.alternatives(title) else " and "
        words = joiner.join(DOMAIN_WORD[d] for d in sorted(ours) if d in DOMAIN_WORD)
        clause = f"completed one project of {words} of Rs {round(value * 0.4, 2)} crore"
        r = experience.match(clause)
        exp_status, exp_text = r["status"], r["remark"]
        if r["status"] == "Met":
            reasons.append("Experience: " + (r["projects"][0] if r["projects"] else "matching project on record") + ".")
        elif r["status"] == "Conditional":
            tier = "JV"
            reasons.append("Experience only partly matches a usual PQ (one similar project ≈ 40 % of value) — "
                           "pre-bid query or partner. Closest: " + (r["projects"][0] if r["projects"] else "—") + ".")
        else:
            tier = "JV"
            reasons.append("No similar project near 40 % of the value — needs a partner with this experience, "
                           "or a pre-bid query to relax it.")

    # 7. turnover
    try:
        avg3 = float(company.avg_turnover(3) or 0)
    except Exception:
        avg3 = 0
    if value and avg3 and value * 0.3 > avg3:
        tier = "JV"
        reasons.append(f"Turnover likely short: usual ask ≈ Rs {value * 0.3:.1f} Cr vs our 3-yr average Rs {avg3} Cr — "
                       f"MSE relaxation query or lead partner.")

    if tier == "Solo":
        reasons.insert(0, "Nascent's line of work (" + ", ".join(DOMAIN_WORD.get(d, d) for d in sorted(ours)) + ").")
    return out(tier, {"experience": exp_status, "experience_note": exp_text[:400]})


def apply(t: Dict, force: bool = False) -> bool:
    """Screen a tender and set its verdict — unless someone analysed it or set the verdict by hand."""
    r = screen(t)
    t["screen"] = r
    if not force and (t.get("bid_no_bid_done") in (True, "True", "true") or t.get("verdict_manual")
                      or t.get("manual_verdict") or t.get("analysed_at")):   # manual_verdict = older "set verdict" lock
        return False
    t["verdict"] = r["verdict"]
    t["verdict_color"] = r["color"]
    t["reason"] = " ".join(r["reasons"])[:600]
    return True
