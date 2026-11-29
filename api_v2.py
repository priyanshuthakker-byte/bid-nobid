"""
api_v2.py — small, fast JSON API for the new front end (static/app.html).

Every list is paginated and never ships the raw RFP text. Expired tenders are archived automatically:
they drop out of the lists unless ?archived=1 is asked for, but are never deleted.
Who-did-what is written to the activity log (data/activity.json, backed up to Drive).
"""
import json
import re
import threading
from contextvars import ContextVar
from datetime import date, datetime
from pathlib import Path

from fastapi import APIRouter, Body, File, HTTPException, Request, UploadFile
from fastapi.responses import JSONResponse

import auth

router = APIRouter(prefix="/api/v2")
current_user: ContextVar[str] = ContextVar("current_user", default="Team")

ACTIVITY_FILE = Path(__file__).resolve().parent / "data" / "activity.json"
_act_lock = threading.Lock()
ACTIVITY_MAX = 3000

STAGES = ["Identified", "Analysed", "Pre-bid Sent", "Documents Ready", "Submitted",
          "Under Evaluation", "Won", "Lost", "No-Bid", "Not Interested"]
OPEN_WORK = {"Analysed", "Pre-bid Sent", "Documents Ready"}
DONE = {"Submitted", "Under Evaluation", "Won", "Lost"}
HEAVY = {"raw_text", "full_text", "doc_b64", "pq_criteria_excel", "checklist_raw"}


def M():
    import main
    return main


# ── activity log ─────────────────────────────────────────────────────────────
def _load_activity() -> list:
    import persist
    persist.TRACKED.setdefault(ACTIVITY_FILE, "activity.json")
    persist.restore(ACTIVITY_FILE)
    try:
        return json.loads(ACTIVITY_FILE.read_text(encoding="utf-8")) if ACTIVITY_FILE.exists() else []
    except Exception:
        return []


def log_activity(tid, text: str, user: str = None):
    import persist
    entry = {"ts": datetime.now().isoformat(timespec="seconds"), "user": user or current_user.get(),
             "tid": str(tid or ""), "text": str(text)[:400]}
    with _act_lock:
        items = _load_activity()
        items.append(entry)
        items = items[-ACTIVITY_MAX:]
        ACTIVITY_FILE.parent.mkdir(parents=True, exist_ok=True)
        ACTIVITY_FILE.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
    persist.backup(ACTIVITY_FILE, "activity.json")
    return entry


def activity(tid: str = "", limit: int = 50) -> list:
    items = _load_activity()
    if tid:
        items = [a for a in items if a.get("tid") == str(tid)]
    return list(reversed(items[-limit:]))


# ── helpers ──────────────────────────────────────────────────────────────────
def _num(v) -> float:
    try:
        return float(str(v).replace(",", "").strip() or 0)
    except Exception:
        return 0.0


def _prebid_date(t: dict) -> str:
    for k in ("prebid_query_date", "prebid_date", "pre_bid_date", "prebid_meeting", "prebid_meeting_date", "pre_bid_meeting"):
        if t.get(k):
            return str(t[k])
    return ""


def summary(tid: str, t: dict) -> dict:
    d = M().days_left(t.get("deadline") or t.get("bid_submission_date") or "")
    pb = _prebid_date(t)
    status = t.get("status") or t.get("stage") or "Identified"
    return {
        "id": str(tid), "tender_no": t.get("ref_no", ""), "name": (t.get("brief") or t.get("tender_name") or "")[:220],
        "org": t.get("org_name") or t.get("organization") or "", "state": t.get("state") or t.get("location") or "",
        "value_cr": round(_num(t.get("estimated_cost_cr")), 2), "emd": t.get("emd", ""),
        "deadline": t.get("deadline") or t.get("bid_submission_date") or "", "days_left": d if d != 999 else None,
        "prebid_date": pb, "prebid_days": (M().days_left(pb) if pb else None),
        "verdict": t.get("verdict") or "REVIEW", "reason": str(t.get("reason") or "")[:240],
        "status": status, "gem": str(t.get("is_gem", "")).lower() == "true",
        "analysed": bool(t.get("bid_no_bid_done") in (True, "True", "true") or t.get("analysed_at")),
        "archived": is_archived(t, d), "assigned_to": t.get("assigned_to", ""),
        "outcome": t.get("outcome", ""),
    }


def is_archived(t: dict, d: int = None) -> bool:
    if t.get("archived") is True:
        return True
    status = t.get("status") or ""
    if status in DONE:
        return False          # submitted / won / lost stay in Results and Tracker
    if d is None:
        d = M().days_left(t.get("deadline") or t.get("bid_submission_date") or "")
    return d != 999 and d < 0


def _all():
    return M().load_db().get("tenders", {})


# ── login ────────────────────────────────────────────────────────────────────
@router.post("/login")
def login(request: Request, body: dict = Body(...)):
    name = str(body.get("name", "")).strip()
    if not name:
        raise HTTPException(400, "Please type your name")
    if auth.enabled() and not auth.check_password(str(body.get("password", ""))):
        raise HTTPException(401, "Wrong team password")
    resp = JSONResponse({"status": "ok", "name": name[:40]})
    resp.set_cookie(auth.COOKIE, auth.make_token(name), max_age=auth.MAX_AGE, httponly=True,
                    samesite="lax",
                    secure=request.headers.get("x-forwarded-proto", request.url.scheme) == "https")
    log_activity("", "Signed in", user=name[:40])
    return resp


@router.post("/logout")
def logout():
    resp = JSONResponse({"status": "ok"})
    resp.delete_cookie(auth.COOKIE)
    return resp


@router.get("/me")
def me(request: Request):
    return {"name": auth.user_from_request(request) or "", "login_required": auth.enabled()}


# ── Today ────────────────────────────────────────────────────────────────────
@router.get("/today")
def today():
    db = _all()
    rows = [summary(k, t) for k, t in db.items()]
    live = [r for r in rows if not r["archived"]]
    soon = sorted([r for r in live if r["days_left"] is not None and 0 <= r["days_left"] <= 7],
                  key=lambda r: r["days_left"])
    prebid = sorted([r for r in live if r["prebid_days"] is not None and 0 <= r["prebid_days"] <= 7],
                    key=lambda r: r["prebid_days"])
    decide = [r for r in live if r["verdict"] in ("BID", "CONDITIONAL") and r["status"] == "Identified"]
    decide.sort(key=lambda r: (r["days_left"] if r["days_left"] is not None else 999))
    work = [r for r in live if r["status"] in OPEN_WORK]
    try:
        from ai_analyzer import get_all_api_keys
        keys = len(get_all_api_keys())
    except Exception:
        keys = 0
    try:
        import company
        alerts = company.profile().get("time_alerts", []) or []
    except Exception:
        alerts = []
    last_import = max((str(t.get("imported_at", "")) for t in db.values()), default="")
    return {
        "counts": {"live": len(live), "archived": len(rows) - len(live), "due_7": len(soon),
                   "prebid_7": len(prebid), "to_decide": len(decide), "in_work": len(work),
                   "submitted": sum(1 for r in rows if r["status"] in ("Submitted", "Under Evaluation"))},
        "due_soon": soon[:12], "prebid_soon": prebid[:8], "to_decide": decide[:12], "in_work": work[:12],
        "activity": activity(limit=15), "ai_keys": keys, "alerts": alerts[:6],
        "last_import": last_import,
    }


# ── Tenders list ─────────────────────────────────────────────────────────────
@router.get("/tenders")
def tenders(q: str = "", verdict: str = "", status: str = "", archived: int = 0, gem: str = "",
            sort: str = "deadline", page: int = 1, size: int = 50, due: int = -1, state: str = "", org: str = "",
            min_value: float = 0, max_value: float = 0, domain: str = "", dir: str = "asc", owner: str = "",
            analysed: str = ""):
    size = max(5, min(size, 200))
    rows = [summary(k, t) for k, t in _all().items()]
    if not archived:
        rows = [r for r in rows if not r["archived"]]
    elif archived == 2:
        rows = [r for r in rows if r["archived"]]
    if verdict:
        want = {v.strip().upper() for v in verdict.split(",")}
        rows = [r for r in rows if r["verdict"].upper() in want]
    if status:
        want = {s.strip() for s in status.split(",")}
        rows = [r for r in rows if r["status"] in want]
    if state:
        want = {x.strip().lower() for x in state.split(",")}
        rows = [r for r in rows if r["state"].lower() in want]
    if org:
        rows = [r for r in rows if org.lower() in r["org"].lower()]
    if min_value:
        rows = [r for r in rows if r["value_cr"] >= min_value]
    if max_value:
        rows = [r for r in rows if 0 < r["value_cr"] <= max_value]
    if owner:
        rows = [r for r in rows if owner.lower() in (r["assigned_to"] or "").lower()]
    if analysed in ("0", "1"):
        rows = [r for r in rows if r["analysed"] == (analysed == "1")]
    if domain:
        import experience
        want = {d.strip() for d in domain.split(",")}
        rows = [r for r in rows if experience.criterion_domains(r["name"] + " " + r["org"]) & want]
    if due >= 0:
        rows = [r for r in rows if r["days_left"] is not None and 0 <= r["days_left"] <= due]
    if gem in ("0", "1"):
        rows = [r for r in rows if r["gem"] == (gem == "1")]
    if q:
        words = q.lower().split()
        rows = [r for r in rows if all(w in " ".join([r["id"], r["tender_no"], r["name"], r["org"], r["state"]]).lower()
                                       for w in words)]
    key = {
        "deadline": lambda r: (r["days_left"] if r["days_left"] is not None else 9999),
        "value": lambda r: r["value_cr"],
        "org": lambda r: r["org"].lower(),
        "verdict": lambda r: ["BID", "CONDITIONAL", "REVIEW", "NO-BID"].index(r["verdict"]) if r["verdict"] in
        ["BID", "CONDITIONAL", "REVIEW", "NO-BID"] else 9,
        "name": lambda r: r["name"].lower(),
        "state": lambda r: r["state"].lower(),
        "status": lambda r: STAGES.index(r["status"]) if r["status"] in STAGES else 99,
        "id": lambda r: r["id"],
        "prebid": lambda r: (r["prebid_days"] if r["prebid_days"] is not None else 9999),
    }.get(sort, lambda r: (r["days_left"] if r["days_left"] is not None else 9999))
    rows.sort(key=key, reverse=(dir == "desc"))
    total = len(rows)
    page = max(1, page)
    facets, states = {}, {}
    for r in rows:
        facets[r["verdict"]] = facets.get(r["verdict"], 0) + 1
        if r["state"]:
            states[r["state"]] = states.get(r["state"], 0) + 1
    return {"total": total, "page": page, "size": size, "pages": max(1, -(-total // size)),
            "facets": facets, "states": sorted(states.items(), key=lambda x: -x[1])[:40],
            "value_cr": round(sum(r["value_cr"] for r in rows), 2), "items": rows[(page - 1) * size: page * size]}


@router.post("/tenders/bulk")
def tenders_bulk(body: dict = Body(...)):
    """Same change for many tenders at once (stage, verdict, owner, archive)."""
    ids = [str(i) for i in body.get("ids", [])][:500]
    change = {k: v for k, v in (body.get("set") or {}).items() if k in ("status", "verdict", "assigned_to", "archived")}
    if not ids or not change:
        raise HTTPException(400, "Choose tenders and a change")
    m = M()
    with m.db_lock:
        db = m.load_db()
        n = 0
        for i in ids:
            t = db["tenders"].get(i)
            if not t:
                continue
            t.update(change)
            if "status" in change:
                t["stage"] = change["status"]
                t["status_updated_at"] = datetime.now().isoformat()
                import money
                money.on_stage_change(t, change["status"], current_user.get())
            if "verdict" in change:
                t["verdict_manual"] = True
            n += 1
        m.save_db(db)
    log_activity("", f"Bulk change on {n} tenders: " + ", ".join(f"{k} → {v}" for k, v in change.items()))
    return {"status": "ok", "changed": n}


# ── Dashboard ────────────────────────────────────────────────────────────────
@router.get("/dashboard")
def dashboard(archived: int = 0):
    from datetime import timedelta
    db = _all()
    rows = [(summary(k, t), t) for k, t in db.items()]
    live = [(r, t) for r, t in rows if archived or not r["archived"]]
    by = lambda key: sorted(({} if False else __import__("collections").Counter(key(r) for r, _ in live)).items(), key=lambda x: -x[1])
    verdict = dict(by(lambda r: r["verdict"]))
    stage = [(s, sum(1 for r, _ in rows if r["status"] == s)) for s in STAGES]
    states = by(lambda r: r["state"] or "—")[:12]
    orgs = by(lambda r: r["org"] or "—")[:12]
    val_state = {}
    for r, _ in live:
        val_state[r["state"] or "—"] = val_state.get(r["state"] or "—", 0) + r["value_cr"]
    today = date.today()
    weeks = []
    for w in range(8):
        a, b = today + timedelta(days=7 * w), today + timedelta(days=7 * w + 6)
        n = [r for r, _ in rows if r["days_left"] is not None and 7 * w <= r["days_left"] <= 7 * w + 6]
        weeks.append({"label": a.strftime("%d %b"), "to": b.strftime("%d %b"), "count": len(n),
                      "bid": sum(1 for r in n if r["verdict"] in ("BID", "CONDITIONAL"))})
    buckets = [("< 50 L", 0, 0.5), ("50 L–2 Cr", 0.5, 2), ("2–10 Cr", 2, 10), ("10–50 Cr", 10, 50), ("50 Cr +", 50, 1e9)]
    value = [(lbl, sum(1 for r, _ in live if lo <= r["value_cr"] < hi)) for lbl, lo, hi in buckets]
    import experience
    doms = {}
    for r, _ in live:
        for d in experience.criterion_domains(r["name"]) or {"other"}:
            doms[d] = doms.get(d, 0) + 1
    emd_blocked = 0.0
    for r, t in rows:
        if r["status"] in ("Submitted", "Under Evaluation"):
            try:
                emd_blocked += float(str(t.get("emd", "0")).replace(",", "") or 0)
            except Exception:
                pass
    try:
        from ai_analyzer import usage_summary
        ai = usage_summary()
    except Exception:
        ai = {}
    res = results()
    return {"counts": {"tenders": len(live), "value_cr": round(sum(r["value_cr"] for r, _ in live), 1),
                       "bid": verdict.get("BID", 0), "conditional": verdict.get("CONDITIONAL", 0),
                       "nobid": verdict.get("NO-BID", 0), "review": verdict.get("REVIEW", 0),
                       "won": res["won"], "submitted": res["submitted"], "win_rate": res["win_rate"]},
            "verdict": verdict, "stage": stage, "states": states, "orgs": orgs,
            "value_by_state": sorted(((k, round(v, 1)) for k, v in val_state.items()), key=lambda x: -x[1])[:10],
            "weeks": weeks, "value_buckets": value, "domains": sorted(doms.items(), key=lambda x: -x[1]),
            "emd_blocked": emd_blocked, "ai": ai}


@router.get("/calendar")
def calendar(month: str = "", scope: str = "short"):
    """Bid due dates and pre-bid dates for one month (YYYY-MM).
    scope: short = short-listed (Solo / JV) + BID / CONDITIONAL + tenders being worked on · prebid = pre-bid dates only · all"""
    from skills.common import parse_date
    y, m = (int(x) for x in (month or date.today().strftime("%Y-%m")).split("-"))
    events = []
    for k, t in _all().items():
        r = summary(k, t)
        if scope == "short":
            keep = ((t.get("screen") or {}).get("tier") in ("Solo", "JV") or r["verdict"] in ("BID", "CONDITIONAL")
                    or r["status"] not in ("Identified", "No-Bid", "Not Interested"))
            if not keep:
                continue
        kinds = (("prebid", r["prebid_date"]),) if scope == "prebid" else (("due", r["deadline"]), ("prebid", r["prebid_date"]))
        for kind, raw in kinds:
            d = parse_date(raw)
            if d and d.year == y and d.month == m:
                events.append({"day": d.day, "kind": kind, "id": r["id"], "name": r["name"][:80], "verdict": r["verdict"],
                               "status": r["status"]})
    return {"month": f"{y:04d}-{m:02d}", "events": sorted(events, key=lambda e: e["day"])}


# ── Tender workspace ─────────────────────────────────────────────────────────
@router.get("/tender/{tid}")
def tender(tid: str):
    t = M().get_tender(tid)
    if not t:
        raise HTTPException(404, "Tender not found")
    try:
        from skills import textstore
        has_text = bool(textstore.load(tid)) or len(str(t.get("raw_text", ""))) > 200
    except Exception:
        has_text = len(str(t.get("raw_text", ""))) > 200
    files = [f for f in M()._load_vault() if str(f.get("t247_id", "")) == str(tid)]
    detail = {k: v for k, v in t.items() if k not in HEAVY}
    return {"summary": summary(tid, t), "tender": detail, "has_text": has_text,
            "files": files, "activity": activity(tid, 60), "stages": STAGES}


@router.post("/tender/{tid}")
def update_tender(tid: str, body: dict = Body(...)):
    m = M()
    allowed = {"status", "verdict", "notes_internal", "assigned_to", "archived", "outcome", "outcome_value",
               "outcome_competitor", "outcome_notes", "prebid_date"}
    with m.db_lock:
        db = m.load_db()
        t = db["tenders"].get(str(tid))
        if not t:
            raise HTTPException(404, "Tender not found")
        changes = []
        for k, v in body.items():
            if k in allowed and t.get(k) != v:
                changes.append(f"{k.replace('_', ' ')} → {v if not isinstance(v, str) else v[:80]}")
                t[k] = v
        if "status" in body:
            t["stage"] = body["status"]
            t["status_updated_at"] = datetime.now().isoformat()
            import money
            changes += money.on_stage_change(t, body["status"], current_user.get())
            if body["status"] in ("Won", "Lost"):
                t["outcome"] = body["status"]
                t.setdefault("outcome_date", datetime.now().isoformat())
            elif "outcome" not in body:
                t["outcome"] = ""      # moved back to a non-final stage: the old Won/Lost no longer counts
                t.pop("outcome_date", None)
        if "verdict" in body:
            t["verdict_manual"] = True
        t["updated_at"] = datetime.now().isoformat()
        db["tenders"][str(tid)] = t
        m.save_db(db)
    if changes:
        log_activity(tid, "; ".join(changes))
    return {"status": "ok", "summary": summary(tid, t)}


@router.post("/tender/{tid}/note")
def add_note(tid: str, body: dict = Body(...)):
    text = str(body.get("text", "")).strip()
    if not text:
        raise HTTPException(400, "Empty note")
    return {"status": "ok", "entry": log_activity(tid, "Note: " + text)}


# ── Tracker (board) ──────────────────────────────────────────────────────────
@router.get("/tracker")
def tracker():
    cols = {s: [] for s in ["Analysed", "Pre-bid Sent", "Documents Ready", "Submitted", "Under Evaluation"]}
    for k, t in _all().items():
        r = summary(k, t)
        if r["status"] in cols and t.get("archived") is not True:   # someone moved it here on purpose
            cols[r["status"]].append(r)
    for v in cols.values():
        v.sort(key=lambda r: (r["days_left"] if r["days_left"] is not None else 9999))
    return {"columns": [{"stage": s, "items": v} for s, v in cols.items()]}


# ── Results ──────────────────────────────────────────────────────────────────
@router.get("/results")
def results():
    db = _all()
    rows = [summary(k, t) for k, t in db.items()]
    done = [r for r in rows if r["status"] in ("Submitted", "Under Evaluation", "Won", "Lost") or r["outcome"]]
    won = [r for r in done if (r["outcome"] or r["status"]) == "Won"]
    lost = [r for r in done if (r["outcome"] or r["status"]) == "Lost"]
    decided = len(won) + len(lost)
    by_verdict = {}
    for r in rows:
        by_verdict[r["verdict"]] = by_verdict.get(r["verdict"], 0) + 1
    return {"submitted": len(done), "won": len(won), "lost": len(lost),
            "pending": len(done) - decided, "win_rate": round(100 * len(won) / decided) if decided else None,
            "won_value_cr": round(sum(_num(db[r["id"]].get("outcome_value")) or r["value_cr"] for r in won), 2),
            "by_verdict": by_verdict,
            "items": sorted(done, key=lambda r: r["deadline"] or "", reverse=True)[:300]}


@router.get("/activity")
def activity_route(tid: str = "", limit: int = 100):
    return {"items": activity(tid, max(1, min(limit, 500)))}


# ── Settings (no key values ever leave the server) ───────────────────────────
@router.get("/settings")
def settings_view(request: Request):
    from ai_analyzer import GEMINI_MODELS, GEMINI_THINKING, _is_key_cooling, get_all_api_keys, usage_summary
    keys = get_all_api_keys()
    try:
        import gdrive_sync
        drive = bool(gdrive_sync.is_available())
    except Exception:
        drive = False
    try:
        from core.config import settings as _s
        version = _s.app_version
    except Exception:
        version = "8"
    return {"ai": {"keys": [{"preview": f"key {i + 1} · …{k[-4:]}", "cooling": bool(_is_key_cooling(k))}
                            for i, k in enumerate(keys)], "models": list(GEMINI_MODELS),
                   "thinking": GEMINI_THINKING, "usage": usage_summary()},
            "drive": drive, "login": auth.enabled(), "user": auth.user_from_request(request) or "", "version": version}


@router.post("/settings/keys")
def settings_keys(body: dict = Body(...)):
    """Save Gemini keys typed in Settings. Keys are written, never read back."""
    from ai_analyzer import load_config, save_config
    keys = [str(k).strip() for k in body.get("keys", []) if str(k).strip().startswith("AIza") and len(str(k).strip()) > 30]
    if not keys:
        raise HTTPException(400, "No valid Gemini key found (keys start with 'AIza')")
    cfg = load_config()
    cfg["gemini_api_keys"] = keys
    cfg["gemini_api_key"] = keys[0]
    save_config(cfg)
    log_activity("", f"Gemini keys updated ({len(keys)})")
    return {"status": "ok", "count": len(keys)}


# ── Company profile editing (merge edits into nascent_profile.json, backed up to Drive) ──
_REPLACE = {"turnover_by_year"}   # tables edited as a whole: removed rows must go away


def _merge(dst: dict, src: dict):
    for k, v in src.items():
        if isinstance(v, dict) and isinstance(dst.get(k), dict) and k not in _REPLACE:
            _merge(dst[k], v)
        else:
            dst[k] = v


@router.post("/profile")
def profile_save(body: dict = Body(...)):
    import company
    allowed = {"company", "finance", "certifications", "employees", "projects", "data_conflicts", "time_alerts"}
    edits = {k: v for k, v in body.items() if k in allowed}
    if not edits:
        raise HTTPException(400, "Nothing to save")
    prof = json.loads(company.PROFILE_PATH.read_text(encoding="utf-8"))
    _merge(prof, edits)
    fin = prof.get("finance", {}) or {}
    tby = fin.get("turnover_by_year") or {}
    if "finance" in edits and tby:
        vals = [_num(v) for _, v in sorted(tby.items())]
        for n in (2, 3, 5):
            if len(vals) >= n:
                fin[f"avg_turnover_last_{n}_fy"] = round(sum(vals[-n:]) / n, 2)
    prof["_updated"] = datetime.now().strftime("%d-%b-%Y")
    prof["_rev"] = int(prof.get("_rev", 0) or 0) + 1
    text = json.dumps(prof, indent=2, ensure_ascii=False)
    company.PROFILE_PATH.write_text(text, encoding="utf-8")
    try:   # older code paths keep a runtime copy; keep it identical
        import os
        rt = Path(os.environ.get("BIDNOBID_RUNTIME_DIR", "/tmp/bid-nobid")) / "nascent_profile.json"
        if rt.exists():
            rt.write_text(text, encoding="utf-8")
    except Exception:
        pass
    drive = False
    try:
        import gdrive_sync
        if gdrive_sync.is_available():
            tmp = Path(__file__).resolve().parent / "data" / "nascent_profile.json"
            tmp.parent.mkdir(parents=True, exist_ok=True)
            tmp.write_text(text, encoding="utf-8")
            drive = bool(gdrive_sync.save_to_drive(tmp, filename="nascent_profile.json"))
    except Exception as e:
        print(f"profile Drive backup failed: {e}")
    try:
        from excel_processor import invalidate_rules_cache
        invalidate_rules_cache()
    except Exception:
        pass
    log_activity("", "Company profile updated: " + ", ".join(sorted(edits)))
    return {"status": "ok", "drive": drive}


# ── Project register import (Excel) → past experience used by every eligibility check ──
_STATE_HINTS = [("pimpri", "Maharashtra"), ("pcmc", "Maharashtra"), ("pcscl", "Maharashtra"), ("mcgm", "Maharashtra"),
                ("cidco", "Maharashtra"), ("karnataka", "Karnataka"), ("keltron", "Kerala"), ("kbjnl", "Karnataka"),
                ("kvic", "National"), ("khadi", "National"), ("ncert", "National"), ("cbse", "National"), ("ciet", "National"),
                ("inflibnet", "National"), ("ministry", "National"), ("(mot)", "National"), ("mot-", "National"),
                ("negd", "National"), ("dgde", "National"), ("bharat coking", "Jharkhand"), ("daman", "DNH & DD"),
                ("dda", "Delhi"), ("uppcl", "Uttar Pradesh"), ("isro", "National"), ("isha foundation", "Tamil Nadu"),
                ("adani power maharashtra", "Maharashtra"), ("mp madhyam", "Madhya Pradesh")]
_PRIVATE = ("adani", "suzlon", "torrent", "cadila", "zydus", "isha foundation", "nirma", "sunplast", "agatsu", "woods @",
            "gujarat info petro")


def _cell(row, idx):
    if idx is None or idx >= len(row):
        return ""
    v = row[idx]
    if v is None:
        return ""
    if hasattr(v, "strftime"):
        return v.strftime("%d-%m-%Y")
    return str(v).strip()


def parse_project_register(data: bytes, filename: str = "") -> list:
    """Read a project register (xlsx / csv). Header row is found by its 'Project Name' column."""
    import csv
    import io
    rows = []
    if filename.lower().endswith(".csv"):
        rows = list(csv.reader(io.StringIO(data.decode("utf-8-sig", "ignore"))))
    else:
        import openpyxl
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
        best = None
        for ws in wb.worksheets:
            r = [list(x) for x in ws.iter_rows(values_only=True)]
            if any(any(str(c or "").strip().lower() in ("project name", "name of project", "project") for c in row) for row in r[:15]):
                best = r
                break
        rows = best or [list(x) for x in wb.worksheets[0].iter_rows(values_only=True)]
    hdr_i = next((i for i, r in enumerate(rows[:20]) if any(str(c or "").strip().lower() in ("project name", "name of project", "project")
                                                             for c in r)), None)
    if hdr_i is None:
        raise HTTPException(400, "Could not find a 'Project Name' column in the file")
    hdr = [str(c or "").strip().lower() for c in rows[hdr_i]]

    def col(*names, exclude=()):
        for n in names:
            for i, h in enumerate(hdr):
                if n in h and not any(x in h for x in exclude):
                    return i
        return None
    C = {"name": col("project name", "name of project", "project"), "client": col("client (full", "client name", "client", exclude=("short", "type", "contact")),
         "client_type": col("client type"), "state": col("state"), "domain": col("domain", "category"), "status": col("status"),
         "role": col("nascent role", "role"), "partner": col("consortium partner", "partner"), "tender_no": col("tender no"),
         "loi": col("loi"), "work_order": col("wo no", "work order"), "start": col("start"), "go_live": col("go-live", "go live"),
         "completion": col("completion"), "fy": col("duration", "financial year", "fy"),
         "value_cr": col("contract value", "value (rs cr", "value"), "scope": col("scope"), "technology": col("technology"),
         "area": col("area / scale", "scale"), "contact": col("client contact"), "docs": col("supporting docs", "documents"),
         "gem": col("gem contract"), "notes": col("remarks", "notes")}
    out = []
    for r in rows[hdr_i + 1:]:
        name = _cell(r, C["name"])
        if not name or name.lower().startswith(("total", "#")):
            continue
        p = {k: _cell(r, i) for k, i in C.items() if i is not None}
        p = {k: v for k, v in p.items() if v not in ("", "None")}
        p["name"] = name
        p.setdefault("client", name)
        try:
            p["value_cr"] = round(float(str(p.get("value_cr", "0")).replace(",", "") or 0), 3)
        except Exception:
            p["value_cr"] = 0
        low = (p["name"] + " " + p["client"]).lower()
        hint = next((st for k, st in _STATE_HINTS if k in low), None)
        if hint:
            p["state"] = hint
        if any(k in low for k in _PRIVATE):
            p["client_type"] = "Private"
        elif not p.get("client_type"):
            import experience
            p["client_type"] = "Govt" if experience.is_govt(p) else ""
        role = p.get("role", "")
        p["role"] = role or ("Sub-contractor" if "through" in low or "thru" in low else "Solo")
        status = p.get("status", "")
        p["status"] = ("Ongoing" if "going" in status.lower() else status or "Completed")
        p["tags"] = [t.strip() for t in re.split(r"[+,/&]", p.get("domain", "")) if t.strip()]
        if "found (see" in p.get("work_order", "").lower():
            p["work_order"] = "on file"
        p["source"] = "register"
        p["verify"] = True
        out.append(p)
    return out


@router.post("/profile/import-projects")
async def import_projects(file: UploadFile = File(...)):
    import company
    data = await file.read()
    rows = parse_project_register(data, file.filename or "")
    if not rows:
        raise HTTPException(400, "No project rows found")
    prof = json.loads(company.PROFILE_PATH.read_text(encoding="utf-8"))
    detailed = [p for p in prof.get("projects", []) if p.get("source") != "register"]

    import experience
    same = experience.same_project
    added, merged = [], 0
    for r in rows:
        twin = next((d for d in detailed if same(d, r)), None)
        if twin:
            for k in ("fy", "docs", "work_order", "go_live", "completion", "domain", "client_type", "state"):
                if r.get(k) and not twin.get(k):
                    twin[k] = r[k]
            merged += 1
        else:
            added.append(r)
    prof["projects"] = detailed + added
    prof["project_register_imported"] = {"file": file.filename, "on": datetime.now().strftime("%d-%m-%Y"),
                                         "rows": len(rows), "added": len(added), "merged": merged}
    profile_save({"projects": prof["projects"]})
    # profile_save merges lists by replacing; keep the import note too
    prof2 = json.loads(company.PROFILE_PATH.read_text(encoding="utf-8"))
    prof2["project_register_imported"] = prof["project_register_imported"]
    company.PROFILE_PATH.write_text(json.dumps(prof2, indent=2, ensure_ascii=False), encoding="utf-8")
    log_activity("", f"Project register imported: {len(added)} added, {merged} matched existing projects")
    return {"status": "ok", "rows": len(rows), "added": len(added), "merged": merged, "total": len(prof["projects"])}


@router.post("/experience/check")
def experience_check(body: dict = Body(...)):
    """Paste any experience clause → which Nascent projects meet it."""
    import experience
    text = str(body.get("text", "")).strip()
    if not text:
        raise HTTPException(400, "Paste the experience clause")
    r = experience.match(text, est_cost_cr=float(body.get("est_cost_cr") or 0))
    r["need"] = {k: (sorted(v) if isinstance(v, set) else v) for k, v in r["need"].items()}
    return r



# ── Screening: re-run rules, morning short list ──────────────────────────────
@router.post("/screen")
def rescreen(body: dict = Body(default={})):
    """Run Nascent's screening rules again (after the register or rules change). Analysed / hand-set verdicts stay."""
    import screening
    scope = (body or {}).get("scope", "live")
    m = M()
    with m.db_lock:
        db = m.load_db()
        n = changed = 0
        tally = {}
        for k, t in db["tenders"].items():
            if scope == "live" and is_archived(t):
                continue
            n += 1
            if screening.apply(t, force=bool((body or {}).get("force"))):
                changed += 1
            tier = t["screen"]["tier"]
            tally[tier] = tally.get(tier, 0) + 1
        m.save_db(db)
    log_activity("", f"Screening re-run on {n} tenders ({changed} verdicts updated)")
    return {"status": "ok", "screened": n, "updated": changed, "tiers": tally}


def shortlist_rows(days: int = 3):
    from datetime import timedelta
    since = (datetime.now() - timedelta(days=days)).isoformat()
    out = []
    for k, t in _all().items():
        sc = t.get("screen") or {}
        if sc.get("tier") not in ("Solo", "JV") or is_archived(t):
            continue
        if (t.get("status") or "Identified") not in ("Identified", "Analysed", "Pre-bid Sent", "Documents Ready"):
            continue          # already submitted, decided or dropped — not "worth bidding" any more
        r = summary(k, t)
        r["tier"] = sc.get("tier")
        r["why"] = " ".join(sc.get("reasons", []))[:400]
        r["new"] = str(t.get("imported_at", "")) >= since
        out.append(r)
    out.sort(key=lambda r: (not r["new"], r["tier"] != "Solo", r["days_left"] if r["days_left"] is not None else 9999))
    return out


@router.get("/shortlist")
def shortlist(days: int = 3):
    rows = shortlist_rows(days)
    return {"total": len(rows), "new": sum(1 for r in rows if r["new"]),
            "solo": sum(1 for r in rows if r["tier"] == "Solo"), "jv": sum(1 for r in rows if r["tier"] == "JV"),
            "items": rows[:200]}


@router.get("/shortlist.xlsx")
def shortlist_xlsx(days: int = 3):
    from fastapi.responses import Response
    from skills.excel import tender_register
    db = _all()
    ts = []
    for r in shortlist_rows(days):
        t = dict(db[r["id"]])
        t["status"] = ("NEW · " if r["new"] else "") + r["tier"]
        t["reason"] = r["why"]
        ts.append(t)
    data = tender_register(ts, title="Short List — Solo / JV (screened)")
    fn = f"Short_List_{datetime.now().strftime('%d%b%y')}.xlsx"
    return Response(content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{fn}"'})



# ── Money: EMD / fees / BG tracker ──────────────────────────────────────────
def _money_rows(status: str = "", typ: str = ""):
    import money
    rows = []
    for k, t in _all().items():
        for e in t.get("money", []) or []:
            if status and e.get("status") != status:
                continue
            if typ and e.get("type") != typ:
                continue
            s = summary(k, t)
            rows.append({**e, "tid": k, "tender": s["name"][:140], "tender_no": s["tender_no"], "org": s["org"],
                         "stage": s["status"], "alerts": money.alerts_for(e, t)})
    return rows


@router.get("/money")
def money_list(status: str = "", type: str = ""):
    import money
    rows = _money_rows(status, type)
    allrows = rows if not (status or type) else _money_rows()
    fy0 = date(date.today().year if date.today().month >= 4 else date.today().year - 1, 4, 1)

    def in_fy(e):
        d = money.parse_date(e.get("paid_on"))
        if d is None:          # undated: fall back to when the entry was made
            try:
                d = datetime.fromisoformat(str(e.get("updated_at", ""))[:19]).date()
            except Exception:
                return False
        return d >= fy0
    totals = {
        "blocked": sum(e["amount"] for e in allrows if e.get("status") == "Paid" and e.get("type") in money.REFUNDABLE),
        "refund_due": sum(e["amount"] for e in allrows if e.get("status") == "Refund due"),
        "to_pay": sum(e["amount"] for e in allrows if e.get("status") == "To pay"),
        "fees_fy": sum(e["amount"] for e in allrows if e.get("type") in ("Tender fee", "Processing fee")
                       and e.get("status") == "Paid" and in_fy(e)),
        "alerts": sum(1 for e in allrows if e["alerts"]),
    }
    rows.sort(key=lambda e: (not e["alerts"], e.get("status") not in ("Refund due", "To pay"), e.get("paid_on") or ""))
    return {"totals": totals, "items": rows, "types": money.TYPES, "statuses": money.STATUSES}


@router.post("/tender/{tid}/money")
def money_save(tid: str, body: dict = Body(...)):
    import money
    m = M()
    allowed = {"type", "amount", "mode", "ref_no", "bank", "paid_on", "valid_till", "status", "refund_on", "notes"}
    data = {k: v for k, v in body.items() if k in allowed}
    if data.get("type") and data["type"] not in money.TYPES:
        raise HTTPException(400, "Unknown type")
    if data.get("status") and data["status"] not in money.STATUSES:
        raise HTTPException(400, "Unknown status")
    with m.db_lock:
        db = m.load_db()
        t = db["tenders"].get(str(tid))
        if not t:
            raise HTTPException(404, "Tender not found")
        lst = t.setdefault("money", [])
        e = next((x for x in lst if x.get("id") == body.get("id")), None) if body.get("id") else None
        if e:
            e.update(data)
            e["amount"] = money.amount(e.get("amount"))
            e["updated_at"] = datetime.now().isoformat(timespec="seconds")
            e["updated_by"] = current_user.get()
        else:
            e = money.new_entry(**data, updated_by=current_user.get())
            lst.append(e)
        m.save_db(db)
    log_activity(tid, f"{e['type']} Rs {e['amount']:,.0f} — {e['status']}" + (f" ({e['ref_no']})" if e.get("ref_no") else ""))
    return {"status": "ok", "entry": e}


@router.delete("/tender/{tid}/money/{eid}")
def money_delete(tid: str, eid: str):
    m = M()
    with m.db_lock:
        db = m.load_db()
        t = db["tenders"].get(str(tid))
        if not t:
            raise HTTPException(404, "Tender not found")
        before = len(t.get("money", []))
        t["money"] = [x for x in t.get("money", []) if x.get("id") != eid]
        m.save_db(db)
    if before != len(t["money"]):
        log_activity(tid, "Money entry deleted")
    return {"status": "ok"}


@router.get("/money.xlsx")
def money_xlsx():
    import io
    from fastapi.responses import Response
    from openpyxl import Workbook
    import company
    from skills.xlstyle import banner, finish, fit_rows, header, put
    d = money_list()
    cols = ["Sr.", "T247 ID", "Tender No.", "Tender", "Authority", "Type", "Amount (Rs)", "Mode", "Ref. No.", "Bank",
            "Paid on", "Valid till", "Status", "Refund on", "Alert", "Notes"]
    widths = [5, 12, 20, 42, 28, 14, 14, 10, 18, 16, 12, 12, 13, 12, 30, 30]
    wb = Workbook(); ws = wb.active; ws.title = "EMD-Fees-BG"
    banner(ws, 1, f"{company.name()} — EMD / Tender Fee / BG Tracker", len(cols), "title")
    tt = d["totals"]
    banner(ws, 2, f"Blocked Rs {tt['blocked']:,.0f}  ·  Refund due Rs {tt['refund_due']:,.0f}  ·  To pay Rs {tt['to_pay']:,.0f}  ·  "
                  f"Fees this FY Rs {tt['fees_fy']:,.0f}  ·  {date.today().strftime('%d %B %Y')}", len(cols), "sub")
    header(ws, 3, cols, widths)
    fills = {"Paid": "amber", "Refund due": "red", "To pay": "gold", "Refunded": "green", "Released": "green",
             "Exempted": "grey", "Forfeited": "red", "Adjusted": "blue"}
    r = 4
    for i, e in enumerate(d["items"], 1):
        vals = [i, e["tid"], e["tender_no"], e["tender"], e["org"], e["type"], e["amount"], e.get("mode", ""), e.get("ref_no", ""),
                e.get("bank", ""), e.get("paid_on", ""), e.get("valid_till", ""), e.get("status", ""), e.get("refund_on", ""),
                "\n".join(e["alerts"]), e.get("notes", "")]
        for c, v in enumerate(vals, 1):
            if c == 7:
                put(ws, r, c, v, bold=True, h="right", fmt="#,##,##0")
            elif c == 13:
                put(ws, r, c, v, bold=True, h="center", fill=fills.get(v))
            elif c == 15 and v:
                put(ws, r, c, v, bold=True, color="9C0006")
            else:
                put(ws, r, c, v)
        r += 1
    fit_rows(ws, 4, r - 1, widths)
    finish(ws, 3, len(cols), landscape=True, filt=True, freeze_col=5)
    buf = io.BytesIO(); wb.save(buf)
    return Response(content=buf.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="EMD_Fee_BG_Tracker_{date.today().strftime("%d%b%y")}.xlsx"'})
