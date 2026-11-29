"""
Bid/No-Bid Automation v6.2 — Production-ready
FIXES APPLIED:
- CRITICAL: Constants moved above startup event (NameError on Render fixed)
- CRITICAL: CORS locked to ALLOWED_ORIGIN env var (was wildcard *)
- CRITICAL: Path traversal fix in /download endpoint
- CRITICAL: Admin token guard on /config, /upload-db, /sync-drive
- CRITICAL: Config keys read from env vars first, disk write skipped on Render
- WARN: Deprecated @app.on_event replaced with lifespan
- WARN: Threading lock added to DB read/write
- WARN: File size limit on uploads (50MB)
- WARN: Temp dir cleanup on startup
"""

import zipfile, tempfile, shutil, json, re, os, base64, hashlib
import threading
import asyncio
import uuid
from pathlib import Path
from datetime import datetime, date, timedelta
from contextlib import asynccontextmanager
from fastapi import FastAPI, UploadFile, File, Form, HTTPException, Body, Request, BackgroundTasks, Depends
from typing import List
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import text
from extractor import TenderExtractor, read_document
from nascent_checker import NascentChecker
from ai_analyzer import analyze_with_gemini, merge_results, load_config, save_config, get_all_api_keys, call_gemini, normalize_verdict, GEMINI_MODELS
try:
    from core.api_pool import get_pool, get_slots, refresh_pool
    API_POOL_AVAILABLE = True
except ImportError:
    API_POOL_AVAILABLE = False
try:
    import doc_editor
    DOC_EDITOR_AVAILABLE = True
except ImportError:
    DOC_EDITOR_AVAILABLE = False
    doc_editor = None
from excel_processor import process_excel
from prebid_generator import generate_prebid_queries
from chatbot import process_message, load_history
from gdrive_sync import init_drive, save_to_drive, load_from_drive, is_available as drive_available
from tracker import (get_deadline_alerts, get_pipeline_stats,
                     get_win_loss_stats, generate_doc_checklist,
                     PIPELINE_STAGES, STAGE_COLORS)
from core.config import settings
from core.database import engine, Base, get_db_session
from core.models import User, WorkItem, TenderRecord, TenderSource, IngestedTender, ClauseEvidence
from core.auth import hash_password, verify_password, create_access_token, decode_token
from core.worker import work_queue
from core.ingestion import registry as ingestion_registry, JsonApiSource, CpppFeedSource, StatePortalTableSource
try:
    from pdf_merger import merge_submission_package, get_doc_order_preview
    PDF_MERGE_AVAILABLE = True
except Exception:
    PDF_MERGE_AVAILABLE = False
    def merge_submission_package(*a, **k):
        return {"status": "error", "errors": ["pdf_merger not available"]}
    def get_doc_order_preview(*a, **k):
        return []

try:
    from boq_engine import extract_boq_from_scope, calculate_boq_totals, get_boq_constants
    BOQ_AVAILABLE = True
except ImportError:
    BOQ_AVAILABLE = False


# ── FIX 1: Constants defined HERE — above everything that uses them ──────────
BASE_DIR = Path(__file__).parent
OUTPUT_DIR = BASE_DIR / "data"
TEMP_DIR = BASE_DIR / "temp"
OUTPUT_DIR.mkdir(exist_ok=True, parents=True)
TEMP_DIR.mkdir(exist_ok=True, parents=True)
DB_FILE = OUTPUT_DIR / "tenders_db.json"
DRAFTS_DIR = OUTPUT_DIR / "drafts"
LATEST_EXCEL_FILE = OUTPUT_DIR / "latest_tenders_import.xlsx"
PROFILE_PATH = BASE_DIR / "nascent_profile.json"
DRAFTS_DIR.mkdir(exist_ok=True, parents=True)

# ── FIX 2: Threading lock for safe concurrent DB access ─────────────────────
_db_lock = threading.RLock()
db_lock = _db_lock
import time as _time
_last_drive_restore = 0.0  # rate-limit Drive calls in load_db to once per minute

# ── IN-MEMORY DB CACHE — eliminates repeated 20MB JSON parse on every request ──
# load_db() was called 51+ times per request, each time reading & parsing the full file.
# Cache invalidates only when file mtime changes (write always updates mtime).
_db_cache: dict = {}
_db_cache_mtime: float = 0.0

# ── Background Job Store — file-based (survives OOM restarts) ──────────────
JOBS_DIR = OUTPUT_DIR / "jobs"
JOBS_DIR.mkdir(exist_ok=True, parents=True)
_jobs_lock = threading.Lock()
_bg_stop = threading.Event()  # stops background schedulers on shutdown
_digest_lock = threading.Lock()
_digest_state = {"last_generated_at": "", "last_generated_date": "", "status": "idle", "error": ""}

def _job_file(job_id: str) -> Path:
    safe = re.sub(r"[^a-zA-Z0-9_\-]", "", job_id)
    return JOBS_DIR / f"{safe}.json"

def _set_job(job_id: str, **kwargs):
    with _jobs_lock:
        jf = _job_file(job_id)
        try:
            existing = json.loads(jf.read_text()) if jf.exists() else {}
        except Exception:
            existing = {}
        # Merge dicts instead of overwriting for streaming fields
        for merge_key in ("segments", "seg_log"):
            if merge_key in kwargs:
                existing[merge_key] = {**existing.get(merge_key, {}), **kwargs.pop(merge_key)}
        existing.update(kwargs)
        doc_b64 = existing.pop("doc_b64", None)
        result_dict = existing.get("result")
        if isinstance(result_dict, dict) and not doc_b64:
            doc_b64 = result_dict.pop("doc_b64", None)
        elif isinstance(result_dict, dict):
            result_dict.pop("doc_b64", None)
        try:
            jf.parent.mkdir(parents=True, exist_ok=True)   # folder may have been cleaned while running
            jf.write_text(json.dumps(existing))
        except Exception as e:
            print(f"job {job_id}: could not save status: {e}")
        if doc_b64:
            try:
                safe_job_id = re.sub(r"[^a-zA-Z0-9_-]", "", job_id)
                (JOBS_DIR / f"{safe_job_id}.b64").write_text(doc_b64)
            except Exception:
                pass

def _get_job(job_id: str) -> dict:
    with _jobs_lock:
        jf = _job_file(job_id)
        if not jf.exists():
            return {}
        try:
            data = json.loads(jf.read_text())
            # Re-attach b64 if result is being fetched and file exists
            safe_job_id = re.sub(r"[^a-zA-Z0-9_-]", "", job_id)
            b64f = JOBS_DIR / f"{safe_job_id}.b64"
            if data.get("status") == "done" and b64f.exists():
                if data.get("result"):
                    data["result"]["doc_b64"] = b64f.read_text()
            return data
        except Exception:
            return {}


def _extract_basic_no_ai(all_text: str) -> dict:
    """Lightweight, rules-only extraction for no-AI mode."""
    lines = [ln.strip() for ln in (all_text or "").splitlines() if ln.strip()]

    def _pick(keyword_groups, limit=8):
        out = []
        for ln in lines:
            ll = ln.lower()
            if any(any(k in ll for k in group) for group in keyword_groups):
                if 20 <= len(ln) <= 500:
                    out.append(ln)
            if len(out) >= limit:
                break
        return out

    def _extract_scope_headers():
        out, in_scope = [], False
        stop_words = ["payment terms", "eligibility", "technical criteria", "general conditions", "commercial bid"]
        for ln in lines:
            ll = ln.lower()
            if "scope of work" in ll or "scope" == ll.strip(":.- "):
                in_scope = True
                continue
            if in_scope and any(sw in ll for sw in stop_words):
                break
            if in_scope and 3 <= len(ln) <= 160:
                if re.match(r"^(\d+(\.\d+)*|[ivx]+\.|[a-z]\)|[-•])\s+", ln, re.I) or ln.isupper():
                    out.append(ln)
            if len(out) >= 20:
                break
        return out

    def _parse_mark(ln: str) -> int:
        m = re.search(r"(\d{1,3})(?:\s*/\s*\d{1,3}|\s*marks?)", ln, re.I)
        if not m:
            return 0
        try:
            return int(m.group(1))
        except Exception:
            return 0

    pq_lines = _pick([["turnover", "experience", "eligibility", "emd", "solvency", "iso", "gst", "pan", "bidder"]], limit=20)
    tq_lines = _pick([["technical", "methodology", "team", "qualification", "marks", "scoring", "evaluation"]], limit=20)
    scope_lines = _extract_scope_headers() or _pick([["scope", "work", "supply", "implementation", "deliverable", "services"]], limit=12)
    pay_lines = _pick([["payment", "milestone", "invoice", "terms", "schedule"]], limit=10)

    return {
        "pq_criteria": [
            {"criterion": x, "clause": x, "documents_required": "Refer tender", "status": "REVIEW", "nascent_remark": "No-AI extract"}
            for x in pq_lines
        ],
        "tq_criteria": [
            {
                "criterion": x,
                "clause": x,
                "max_marks": _parse_mark(x),
                "nascent_marks": 0,
                "status": "REVIEW",
                "nascent_remark": "No-AI extract",
            }
            for x in tq_lines
        ],
        "scope_items": scope_lines,
        "payment_terms": pay_lines,
    }


# ── FIX 3: Admin token for sensitive endpoints ───────────────────────────────
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")

def check_admin(request: Request):
    """Raises 403 if ADMIN_TOKEN env var is set and request doesn't provide it."""
    if not ADMIN_TOKEN:
        return  # No token configured → open (backward compat for local dev)
    token = request.headers.get("X-Admin-Token", "") or request.query_params.get("token", "")
    if token == ADMIN_TOKEN:
        return
    import auth as _auth   # with the team password ON, a signed-in member may open settings too
    if _auth.is_signed_in_member(request):
        return
    raise HTTPException(403, "Admin token required. Set X-Admin-Token header.")

MAX_UPLOAD_BYTES = 50 * 1024 * 1024  # 50 MB
auth_scheme = HTTPBearer(auto_error=False)


def _current_user(credentials: HTTPAuthorizationCredentials | None) -> dict:
    if not credentials:
        return {}
    payload = decode_token(credentials.credentials)
    return payload or {}


def _require_role(credentials: HTTPAuthorizationCredentials | None, allowed_roles: set[str]) -> dict:
    user = _current_user(credentials)
    if not user:
        raise HTTPException(401, "Authentication required")
    if user.get("role") not in allowed_roles:
        raise HTTPException(403, "Insufficient role")
    return user


def _handle_tender_scoring(payload: dict) -> dict:
    """Initial worker handler; can evolve into full ML scoring."""
    risk_score = float(payload.get("risk_score", 0) or 0)
    margin_score = float(payload.get("margin_score", 0) or 0)
    fit_score = float(payload.get("fit_score", 0) or 0)
    win_probability = max(0.0, min(100.0, (margin_score * 0.35 + fit_score * 0.45 + (100 - risk_score) * 0.20)))
    return {
        "win_probability": round(win_probability, 2),
        "recommended": "BID" if win_probability >= 65 else "CONDITIONAL" if win_probability >= 45 else "NO-BID",
    }


def _extract_clause_candidates(text_blob: str) -> list[dict]:
    text_blob = text_blob or ""
    patterns = {
        "emd": r"(?:emd|earnest money deposit)[^.\n]{0,140}",
        "turnover": r"(?:turnover|annual turnover)[^.\n]{0,180}",
        "experience": r"(?:experience|work order|completion certificate)[^.\n]{0,200}",
        "security": r"(?:performance security|pbg|bank guarantee)[^.\n]{0,180}",
        "timeline": r"(?:timeline|completion period|contract period|delivery period)[^.\n]{0,180}",
    }
    found = []
    for ctype, pattern in patterns.items():
        for m in re.finditer(pattern, text_blob, flags=re.IGNORECASE):
            snippet = m.group(0).strip()
            if len(snippet) < 12:
                continue
            found.append({
                "clause_type": ctype,
                "clause_text": snippet[:500],
                "evidence_text": snippet[:500],
                "confidence": 0.55,
            })
            if len(found) >= 100:
                return found
    return found


def _handle_ingestion_sync(payload: dict) -> dict:
    if not settings.database_enabled:
        raise RuntimeError("DATABASE_URL is required")
    source_name = str(payload.get("source_name", "")).strip()
    endpoint = str(payload.get("endpoint", "")).strip()
    source_type = str(payload.get("source_type", "json_api")).strip().lower()
    if not source_name:
        raise RuntimeError("source_name is required")
    if source_type == "json_api":
        source = JsonApiSource(endpoint=endpoint)
    elif source_type == "cppp_feed":
        source = CpppFeedSource(endpoint=endpoint)
    elif source_type == "state_portal_table":
        source = StatePortalTableSource(endpoint=endpoint)
    else:
        raise RuntimeError(f"unsupported source_type: {source_type}")
    items = source.fetch()
    inserted = 0
    with get_db_session() as db:
        for row in items[:500]:
            ext_id = str(row.get("id") or row.get("external_id") or row.get("tender_id") or "")
            if not ext_id:
                ext_id = f"{source_name}-{uuid.uuid4().hex[:12]}"
            exists = (
                db.query(IngestedTender)
                .filter(IngestedTender.source_name == source_name, IngestedTender.external_id == ext_id)
                .first()
            )
            if exists:
                continue
            title = str(row.get("title") or row.get("brief") or row.get("tender_name") or "")
            org = str(row.get("org_name") or row.get("organization") or "")
            deadline = str(row.get("deadline") or row.get("bid_submission_date") or "")
            ref = str(row.get("ref_no") or row.get("reference_no") or "")
            raw_text = str(row.get("raw_text") or row.get("description") or "")
            db.add(
                IngestedTender(
                    source_name=source_name,
                    external_id=ext_id,
                    title=title[:1000],
                    org_name=org[:255],
                    deadline=deadline[:120],
                    reference_no=ref[:255],
                    payload_json=json.dumps(row, default=str),
                    raw_text=raw_text[:20000],
                )
            )
            inserted += 1
    return {"inserted": inserted, "fetched": len(items), "source_name": source_name, "source_type": source_type}


def _handle_clause_index(payload: dict) -> dict:
    if not settings.database_enabled:
        raise RuntimeError("DATABASE_URL is required")
    t247_id = str(payload.get("t247_id", "")).strip()
    source_record_id = int(payload.get("source_record_id") or 0)
    if not t247_id and not source_record_id:
        raise RuntimeError("t247_id or source_record_id is required")

    if t247_id:
        tender = get_tender(t247_id)
        text_blob = " ".join([
            str(tender.get("eligibility", "")),
            str(tender.get("checklist", "")),
            str(tender.get("raw_text", "")),
            str(tender.get("brief", "")),
        ])
    else:
        with get_db_session() as db:
            row = db.query(IngestedTender).filter(IngestedTender.id == source_record_id).first()
            if not row:
                raise RuntimeError("source record not found")
            text_blob = " ".join([row.title or "", row.raw_text or "", row.payload_json or ""])

    clauses = _extract_clause_candidates(text_blob)
    with get_db_session() as db:
        if t247_id:
            db.query(ClauseEvidence).filter(ClauseEvidence.t247_id == t247_id).delete()
        elif source_record_id:
            db.query(ClauseEvidence).filter(ClauseEvidence.source_record_id == source_record_id).delete()
        for c in clauses:
            db.add(
                ClauseEvidence(
                    t247_id=t247_id,
                    source_record_id=source_record_id,
                    clause_type=c["clause_type"],
                    clause_text=c["clause_text"],
                    evidence_text=c["evidence_text"],
                    confidence=c["confidence"],
                )
            )
    return {"indexed": len(clauses), "t247_id": t247_id, "source_record_id": source_record_id}

# ── FIX 4: Lifespan replaces deprecated @app.on_event("startup") ────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    # Clean up old job files on startup
    import time as _startup_time
    try:
        if JOBS_DIR.exists():
            cutoff = _startup_time.time() - 7200  # 2 hours
            for jf in JOBS_DIR.glob("*.json"):
                try:
                    if jf.stat().st_mtime < cutoff:
                        jf.unlink(missing_ok=True)
                        b64f = jf.with_suffix(".b64")
                        if b64f.exists(): b64f.unlink(missing_ok=True)
                except Exception:
                    pass
    except Exception:
        pass
    import time
    print("Starting Bid/No-Bid System v7.0...")
    OUTPUT_DIR.mkdir(exist_ok=True, parents=True)
    TEMP_DIR.mkdir(exist_ok=True, parents=True)

    # Cleanup stale temp dirs from previous crashed runs
    for stale in TEMP_DIR.glob("tender_*"):
        try:
            if stale.is_dir():
                age = datetime.now().timestamp() - stale.stat().st_mtime
                if age > 3600:
                    shutil.rmtree(stale, ignore_errors=True)
        except Exception:
            pass

    drive_ok = init_drive()
    print(f"Google Drive: {'Connected' if drive_ok else 'Not configured'}")
    try:
        import persist
        persist.restore_all()   # settings, vault index, partners, watchlist, letterhead
    except Exception as _pe:
        print(f"persist restore failed: {_pe}")
    if not drive_ok:
        print("WARNING: Google Drive not configured — tenders_db.json is ephemeral on Render!")

    if drive_ok:
        for attempt in range(3):
            try:
                if load_from_drive(DB_FILE):
                    print(f"Loaded {len(load_db().get('tenders', {}))} tenders from Drive")
                    break
                time.sleep(2)
            except Exception as e:
                print(f"Drive load attempt {attempt+1} failed: {e}")
                time.sleep(2)
    else:
        count = len(load_db().get("tenders", {})) if DB_FILE.exists() else 0
        print(f"Local DB: {count} tenders")

    print(f"BOQ: {'loaded' if BOQ_AVAILABLE else 'missing boq_engine.py'}")
    print(f"Admin token: {'set' if ADMIN_TOKEN else 'not set (admin routes open)'}")
    print("Server ready — v7.0")
    if settings.database_enabled and engine is not None:
        try:
            Base.metadata.create_all(bind=engine)
            work_queue.register("tender_scoring", _handle_tender_scoring)
            work_queue.register("ingestion_sync", _handle_ingestion_sync)
            work_queue.register("clause_index", _handle_clause_index)
            work_queue.start()
            with get_db_session() as db:
                if not db.query(TenderSource).first():
                    db.add(TenderSource(name="manual", source_type="manual", base_url="", is_active=True, config_json="{}"))
            print("Postgres connected and worker started")
        except Exception as e:
            print(f"Database bootstrap failed: {e}")
    else:
        print("DATABASE_URL not set — running in file-db mode")
    # Remove Tender247 credentials/tokens left in config.json by older versions
    try:
        _c = load_config()
        _stale = [k for k in list(_c) if k.startswith("t247_")]
        if _stale:
            for k in _stale:
                _c.pop(k, None)
            save_config(_c)
            print(f"Removed old Tender247 settings: {', '.join(_stale)}")
    except Exception:
        pass
    # Restore profile from Drive (always, to get latest edits)
    try:
        if drive_available():
            _prof_local = BASE_DIR / "nascent_profile.json"
            _prof_drive = OUTPUT_DIR / "nascent_profile.json"
            if load_from_drive(_prof_drive, filename="nascent_profile.json"):
                _prof_bytes = _prof_drive.read_bytes()
                # newer copy wins: a profile shipped with a deploy (higher _rev) is not overwritten by an older Drive copy
                def _rev(b):
                    try:
                        return int(json.loads(b).get("_rev", 0))
                    except Exception:
                        return -1
                _local_bytes = _prof_local.read_bytes() if _prof_local.exists() else b""
                if len(_prof_bytes) > 50 and _rev(_prof_bytes) >= _rev(_local_bytes):
                    _prof_local.write_bytes(_prof_bytes)
                    print("✅ Profile restored from Drive")
                elif _local_bytes:
                    _prof_drive.write_bytes(_local_bytes)
                    save_to_drive(_prof_drive, filename="nascent_profile.json")
                    print("✅ Newer profile from this deploy copied to Drive")
    except Exception:
        pass

    # Restore token usage log from Drive (persists across restarts)
    try:
        if drive_available():
            _tok_drive = OUTPUT_DIR / "token_usage.json"
            if load_from_drive(_tok_drive, filename="token_usage.json"):
                _tok_bytes = _tok_drive.read_bytes()
                if len(_tok_bytes) > 10:
                    _TOKEN_LOG_FILE.write_bytes(_tok_bytes)
                    print("✅ Token usage log restored from Drive")
    except Exception:
        pass

    # Background Drive sync every 5 minutes — safety net if a save_db call was skipped
    def _periodic_drive_sync():
        _time.sleep(90)  # wait for startup to settle
        while True:
            try:
                if drive_available() and DB_FILE.exists():
                    # Use cached DB to check tender count — no re-parse
                    if _db_cache.get("tenders"):
                        save_to_drive(DB_FILE)
            except Exception as _pe:
                print(f"⚠️ Periodic Drive sync error: {_pe}")
            _time.sleep(300)

    threading.Thread(target=_periodic_drive_sync, daemon=True, name="drive-sync").start()
    threading.Thread(target=_run_daily_digest_scheduler, daemon=True, name="daily-digest").start()

    # ── One-time DB compaction — strip duplicate/heavy fields from all tenders ──
    # checklist_raw duplicates checklist (saves ~4MB across 1999 tenders)
    # reason duplicates verdict data — not needed in main DB
    _STRIP_FIELDS = {"checklist_raw", "_excel_eligibility", "_excel_checklist"}
    try:
        _cdb = load_db()
        _changed = False
        for _tid, _t in _cdb.get("tenders", {}).items():
            _v = _t.get("verdict")
            if _v and _v not in ("BID", "CONDITIONAL", "NO-BID", "REVIEW"):
                _t.setdefault("verdict_label", _v if isinstance(_v, str) else "")
                _t["verdict"] = normalize_verdict(_v)
                _changed = True
            for _sf in _STRIP_FIELDS:
                if _sf in _t:
                    del _t[_sf]
                    _changed = True
        if _changed:
            save_db(_cdb)
            print(f"✅ DB compacted — stripped duplicate fields from {len(_cdb['tenders'])} tenders")
    except Exception as _ce:
        print(f"⚠️ DB compaction failed: {_ce}")

    yield
    # Shutdown: nothing needed
    try:
        work_queue.stop()
    except Exception:
        pass
    try:
        _bg_stop.set()
    except Exception:
        pass

app = FastAPI(title=settings.app_name, version=settings.app_version, lifespan=lifespan)

# ── FIX 5: CORS locked to env var, not wildcard ──────────────────────────────
_allowed_origin = os.environ.get("ALLOWED_ORIGIN", "*")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[_allowed_origin] if _allowed_origin != "*" else ["*"],
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)

# ── Team login: every page and API needs a signed-in person (see auth.py) ─────
import auth as _auth
import api_v2 as _api_v2
from fastapi.responses import RedirectResponse


@app.middleware("http")
async def _require_login(request: Request, call_next):
    path = request.url.path
    user = _auth.user_from_request(request)
    if not user and not _auth.is_public(path) and request.method != "OPTIONS":
        wants_html = request.method == "GET" and "text/html" in request.headers.get("accept", "")
        if wants_html:
            return RedirectResponse("/login?next=" + path, status_code=303)
        return JSONResponse({"detail": "Please sign in"}, status_code=401)
    token = _api_v2.current_user.set(user or "Team")
    try:
        return await call_next(request)
    finally:
        _api_v2.current_user.reset(token)


app.include_router(_api_v2.router)


def _log_activity(tid, text: str):
    try:
        _api_v2.log_activity(tid, text)
    except Exception as e:
        print(f"activity log failed: {e}")


# ── DB helpers ───────────────────────────────────────────────────────────────
def load_db() -> dict:
    """Return parsed DB dict. Uses in-memory cache keyed by file mtime —
    avoids re-parsing 20MB JSON on every one of the 51+ calls per request."""
    global _last_drive_restore, _db_cache, _db_cache_mtime
    with _db_lock:
        # ── Cache hit: file unchanged since last parse ──────────────────────
        if DB_FILE.exists():
            try:
                mtime = DB_FILE.stat().st_mtime
                if mtime == _db_cache_mtime and _db_cache.get("tenders"):
                    return _db_cache   # 🟢 zero parse cost — return shared ref
            except Exception:
                pass
        # ── Cache miss: (re)parse from disk ────────────────────────────────
        if DB_FILE.exists():
            try:
                raw = DB_FILE.read_bytes()
                parsed = json.loads(raw)
                if parsed.get("tenders"):
                    _db_cache = parsed
                    _db_cache_mtime = DB_FILE.stat().st_mtime
                    return _db_cache
            except Exception:
                pass
    # Slow path: Drive restore — rate-limited to once per 60s
    now = _time.time()
    if drive_available() and (now - _last_drive_restore) > 60.0:
        _last_drive_restore = now
        try:
            DB_FILE.parent.mkdir(exist_ok=True, parents=True)
            if load_from_drive(DB_FILE):
                data = json.loads(DB_FILE.read_bytes())
                if data.get("tenders"):
                    print(f"🔄 load_db: restored {len(data['tenders'])} tenders from Drive")
                    with _db_lock:
                        _db_cache = data
                        _db_cache_mtime = DB_FILE.stat().st_mtime
                    return _db_cache
        except Exception:
            pass
    return {"tenders": {}}

_drive_save_lock = threading.Lock()  # prevents concurrent Drive uploads

def _drive_save_bg(db_snapshot_bytes: bytes, tender_count: int):
    """Runs in background thread — uploads DB to Drive without blocking callers."""
    if not _drive_save_lock.acquire(blocking=False):
        # Another upload already in progress — skip (periodic sync will catch it)
        print("⚠️ Drive sync skipped — upload already in progress")
        return
    try:
        ok = save_to_drive(DB_FILE, content_bytes=db_snapshot_bytes)
        if not ok and drive_available():
            print(f"⚠️ Drive sync failed — {tender_count} tenders on disk only")
    except Exception as _e:
        print(f"⚠️ Drive sync exception: {_e}")
    finally:
        _drive_save_lock.release()

def save_db(db: dict):
    global _db_cache, _db_cache_mtime
    # 1. Write compact JSON to disk (no indent = ~30% smaller, faster parse)
    db_bytes = json.dumps(db, separators=(',', ':'), default=str).encode("utf-8")
    with _db_lock:
        DB_FILE.parent.mkdir(exist_ok=True, parents=True)
        DB_FILE.write_bytes(db_bytes)
        # Update in-memory cache so next load_db() call costs zero
        _db_cache = db
        try:
            _db_cache_mtime = DB_FILE.stat().st_mtime
        except Exception:
            _db_cache_mtime = _time.time()
    # 2. Upload to Drive in background — never blocks analysis or API calls
    if drive_available():
        t_count = len(db.get("tenders", {}))
        threading.Thread(
            target=_drive_save_bg,
            args=(db_bytes, t_count),
            daemon=True,
            name="drive-save"
        ).start()

def get_tender(t247_id: str) -> dict:
    return load_db()["tenders"].get(str(t247_id), {})

def save_tender(t247_id: str, data: dict):
    db = load_db()
    db["tenders"][str(t247_id)] = data
    save_db(db)

def _safe_doc_type(doc_type: str) -> str:
    return re.sub(r"[^\w\-]", "_", (doc_type or "analysis").strip().lower())[:40] or "analysis"

def _draft_path(t247_id: str, doc_type: str = "analysis") -> Path:
    safe_tid = re.sub(r"[^\w\-]", "_", str(t247_id))[:40] or "unknown"
    return DRAFTS_DIR / f"{safe_tid}_{_safe_doc_type(doc_type)}.md"

def _build_tender_draft(tender: dict, doc_type: str = "analysis") -> str:
    title = tender.get("tender_name") or tender.get("brief") or f"Tender {tender.get('t247_id', '')}"
    verdict = tender.get("verdict", "REVIEW")
    sections = [
        f"# {doc_type.replace('_', ' ').title()} Draft",
        "",
        "## Tender",
        f"- T247 ID: {tender.get('t247_id','')}",
        f"- Reference: {tender.get('ref_no','')}",
        f"- Name: {title}",
        f"- Organization: {tender.get('org_name','')}",
        f"- Deadline: {tender.get('deadline','')}",
        f"- Verdict: {verdict}",
        "",
        "## Executive Summary",
        str(tender.get("reason", "Summary pending.")),
        "",
        "## Key Eligibility",
        str(tender.get("eligibility", "Not available")),
        "",
        "## Compliance & Risk Notes",
        str(tender.get("compliance_notes", tender.get("risk_flags", "Add compliance comments here."))),
        "",
        "## Pre-Bid Queries",
    ]
    queries = tender.get("prebid_queries", []) or []
    if queries:
        for i, q in enumerate(queries, 1):
            qtxt = q.get("query") if isinstance(q, dict) else str(q)
            sections.append(f"{i}. {qtxt}")
    else:
        sections.append("1. No pending pre-bid queries.")
    sections.extend(["", "## Draft Document Body", "Write or edit final content here before download."])
    return "\n".join(sections)

def extract_all_zips(folder: Path):
    for nested in list(folder.rglob("*.zip")):
        try:
            out = nested.parent / (nested.stem + "_inner")
            out.mkdir(exist_ok=True)
            with zipfile.ZipFile(nested, "r") as zf:
                zf.extractall(out)
            extract_all_zips(out)
        except Exception:
            pass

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

def prebid_passed(date_str: str) -> bool:
    return days_left(date_str) < 0

# ══════════════════════════════════════════════════════════════════════════════
# ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.get("/", response_class=HTMLResponse)
def root():
    """New TenderIQ app (7 screens). The previous interface stays at /classic."""
    page = BASE_DIR / "static" / "app.html"
    if not page.exists():
        return classic()
    return HTMLResponse(content=page.read_text(encoding="utf-8"), headers={"Cache-Control": "no-cache"})


@app.get("/classic", response_class=HTMLResponse)
def classic():
    index = BASE_DIR / "index.html"
    if index.exists():
        return HTMLResponse(content=index.read_text(encoding="utf-8"))
    return HTMLResponse("<h1>Bid/No-Bid</h1>")


@app.get("/login", response_class=HTMLResponse)
def login_page():
    page = BASE_DIR / "static" / "login.html"
    return HTMLResponse(content=page.read_text(encoding="utf-8") if page.exists() else "<h1>Login</h1>")


@app.get("/assets/{name}")
def static_asset(name: str):
    from fastapi.responses import FileResponse
    for folder in (BASE_DIR / "static", BASE_DIR / "assets"):
        f = folder / Path(name).name
        if f.is_file():
            return FileResponse(f, headers={"Cache-Control": "public, max-age=3600"})
    raise HTTPException(404, "Not found")

@app.get("/healthz")
def healthz():
    return {"status": "ok"}


@app.get("/health/deep")
def health_deep():
    db_state = "disabled"
    if settings.database_enabled and engine is not None:
        try:
            with get_db_session() as db:
                db.execute(text("SELECT 1"))
            db_state = "ok"
        except Exception:
            db_state = "error"
    return {
        "status": "ok" if db_state != "error" else "degraded",
        "database": db_state,
        "drive": "ok" if drive_available() else "disabled",
        "worker": "running" if settings.database_enabled else "disabled",
        "sources": ingestion_registry.list_sources(),
    }

@app.get("/health")
def health():
    config = load_config()
    db = load_db()
    ai_keys = get_all_api_keys()
    return {
        "status": "ok",
        "version": "7.0",
        "ai_configured": bool(ai_keys),
        "ai_keys_count": len(ai_keys),
        "drive_sync": drive_available(),
        "tenders_loaded": len(db.get("tenders", {})),
        "boq_available": BOQ_AVAILABLE,
        "drive_warning": not drive_available(),
    }


@app.post("/auth/bootstrap-admin")
def bootstrap_admin(data: dict = Body(...)):
    if not settings.database_enabled:
        raise HTTPException(400, "DATABASE_URL is required for user auth")
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", "")).strip()
    if len(username) < 3 or len(password) < 8:
        raise HTTPException(400, "Username/password too short")
    with get_db_session() as db:
        if db.query(User).filter(User.username == username).first():
            return {"status": "exists"}
        user = User(username=username, password_hash=hash_password(password), role="admin")
        db.add(user)
    return {"status": "created", "username": username}


@app.post("/auth/login")
def login(data: dict = Body(...)):
    if not settings.database_enabled:
        raise HTTPException(400, "DATABASE_URL is required for user auth")
    username = str(data.get("username", "")).strip()
    password = str(data.get("password", "")).strip()
    with get_db_session() as db:
        user = db.query(User).filter(User.username == username, User.is_active == True).first()
        if not user or not verify_password(password, user.password_hash):
            raise HTTPException(401, "Invalid credentials")
        token = create_access_token(subject=user.username, role=user.role)
    return {"access_token": token, "token_type": "bearer", "role": user.role}


@app.get("/auth/me")
def auth_me(credentials: HTTPAuthorizationCredentials | None = Depends(auth_scheme)):
    user = _current_user(credentials)
    if not user:
        raise HTTPException(401, "Not authenticated")
    return {"username": user.get("sub"), "role": user.get("role")}


@app.post("/work-items")
def create_work_item(
    data: dict = Body(...),
    credentials: HTTPAuthorizationCredentials | None = Depends(auth_scheme),
):
    _require_role(credentials, {"admin", "analyst"})
    if not settings.database_enabled:
        raise HTTPException(400, "DATABASE_URL is required for work queue")
    work_type = str(data.get("work_type", "")).strip()
    payload = data.get("payload", {})
    if not work_type:
        raise HTTPException(400, "work_type is required")
    with get_db_session() as db:
        item = WorkItem(work_type=work_type, payload_json=json.dumps(payload))
        db.add(item)
        db.flush()
        item_id = item.id
    return {"status": "queued", "id": item_id}


@app.get("/work-items/{item_id}")
def get_work_item(
    item_id: int,
    credentials: HTTPAuthorizationCredentials | None = Depends(auth_scheme),
):
    _require_role(credentials, {"admin", "analyst", "viewer"})
    if not settings.database_enabled:
        raise HTTPException(400, "DATABASE_URL is required for work queue")
    with get_db_session() as db:
        item = db.query(WorkItem).filter(WorkItem.id == item_id).first()
        if not item:
            raise HTTPException(404, "Work item not found")
        return {
            "id": item.id,
            "work_type": item.work_type,
            "status": item.status,
            "attempts": item.attempts,
            "payload": json.loads(item.payload_json or "{}"),
            "result": json.loads(item.result_json or "{}"),
            "error": item.error_text,
        }


@app.post("/platform/sync-json-to-postgres")
def sync_json_to_postgres(credentials: HTTPAuthorizationCredentials | None = Depends(auth_scheme)):
    _require_role(credentials, {"admin"})
    if not settings.database_enabled:
        raise HTTPException(400, "DATABASE_URL is required")
    db_data = load_db()
    tenders = db_data.get("tenders", {})
    synced = 0
    with get_db_session() as db:
        for t247_id, t in tenders.items():
            row = db.query(TenderRecord).filter(TenderRecord.t247_id == str(t247_id)).first()
            if not row:
                row = TenderRecord(t247_id=str(t247_id))
                db.add(row)
            row.verdict = str(t.get("verdict", ""))
            row.org_name = str(t.get("org_name", ""))
            row.tender_name = str(t.get("tender_name", t.get("brief", "")))
            row.estimated_cost = str(t.get("estimated_cost", t.get("estimated_cost_cr", "")))
            row.status = str(t.get("status", "Identified"))
            row.payload_json = json.dumps(t, default=str)
            synced += 1
    return {"status": "ok", "synced": synced}


@app.get("/platform/tenders")
def list_platform_tenders(
    limit: int = 50,
    credentials: HTTPAuthorizationCredentials | None = Depends(auth_scheme),
):
    _require_role(credentials, {"admin", "analyst", "viewer"})
    if not settings.database_enabled:
        raise HTTPException(400, "DATABASE_URL is required")
    limit = max(1, min(limit, 500))
    with get_db_session() as db:
        rows = (
            db.query(TenderRecord)
            .order_by(TenderRecord.updated_at.desc())
            .limit(limit)
            .all()
        )
        return {
            "items": [
                {
                    "t247_id": r.t247_id,
                    "verdict": r.verdict,
                    "org_name": r.org_name,
                    "tender_name": r.tender_name,
                    "estimated_cost": r.estimated_cost,
                    "win_probability": r.win_probability,
                    "risk_score": r.risk_score,
                    "status": r.status,
                    "updated_at": r.updated_at.isoformat() if r.updated_at else "",
                }
                for r in rows
            ]
        }


@app.get("/platform/sources")
def list_platform_sources(credentials: HTTPAuthorizationCredentials | None = Depends(auth_scheme)):
    _require_role(credentials, {"admin", "analyst", "viewer"})
    if not settings.database_enabled:
        raise HTTPException(400, "DATABASE_URL is required")
    with get_db_session() as db:
        rows = db.query(TenderSource).order_by(TenderSource.name.asc()).all()
        return {
            "items": [
                {
                    "id": r.id,
                    "name": r.name,
                    "source_type": r.source_type,
                    "base_url": r.base_url,
                    "is_active": r.is_active,
                    "config": json.loads(r.config_json or "{}"),
                }
                for r in rows
            ]
        }


@app.post("/platform/sources")
def upsert_platform_source(
    data: dict = Body(...),
    credentials: HTTPAuthorizationCredentials | None = Depends(auth_scheme),
):
    _require_role(credentials, {"admin"})
    if not settings.database_enabled:
        raise HTTPException(400, "DATABASE_URL is required")
    name = str(data.get("name", "")).strip()
    source_type = str(data.get("source_type", "json_api")).strip()
    base_url = str(data.get("base_url", "")).strip()
    config = data.get("config", {}) or {}
    if not name:
        raise HTTPException(400, "name is required")
    with get_db_session() as db:
        row = db.query(TenderSource).filter(TenderSource.name == name).first()
        if not row:
            row = TenderSource(name=name, source_type=source_type)
            db.add(row)
        row.source_type = source_type
        row.base_url = base_url
        row.is_active = bool(data.get("is_active", True))
        row.config_json = json.dumps(config, default=str)
    return {"status": "saved", "name": name}


@app.post("/platform/ingestion/run")
def run_ingestion(
    data: dict = Body(...),
    credentials: HTTPAuthorizationCredentials | None = Depends(auth_scheme),
):
    _require_role(credentials, {"admin", "analyst"})
    if not settings.database_enabled:
        raise HTTPException(400, "DATABASE_URL is required")
    source_name = str(data.get("source_name", "")).strip()
    if not source_name:
        raise HTTPException(400, "source_name is required")
    with get_db_session() as db:
        src = db.query(TenderSource).filter(TenderSource.name == source_name).first()
        if not src:
            raise HTTPException(404, "source not found")
        payload = {
            "source_name": src.name,
            "source_type": src.source_type,
            "endpoint": src.base_url,
            "config": json.loads(src.config_json or "{}"),
        }
        item = WorkItem(work_type="ingestion_sync", payload_json=json.dumps(payload))
        db.add(item)
        db.flush()
        work_id = item.id
    return {"status": "queued", "work_item_id": work_id}


@app.post("/platform/ingestion/preview")
def preview_ingestion(
    data: dict = Body(...),
    credentials: HTTPAuthorizationCredentials | None = Depends(auth_scheme),
):
    _require_role(credentials, {"admin", "analyst"})
    source_type = str(data.get("source_type", "json_api")).strip().lower()
    endpoint = str(data.get("endpoint", "")).strip()
    if not endpoint:
        raise HTTPException(400, "endpoint is required")

    if source_type == "json_api":
        source = JsonApiSource(endpoint=endpoint)
    elif source_type == "cppp_feed":
        source = CpppFeedSource(endpoint=endpoint)
    elif source_type == "state_portal_table":
        source = StatePortalTableSource(endpoint=endpoint)
    else:
        raise HTTPException(400, f"Unsupported source_type: {source_type}")

    rows = source.fetch()
    return {
        "status": "ok",
        "source_type": source_type,
        "count": len(rows),
        "sample": rows[:5],
    }


@app.get("/platform/ingested")
def list_ingested(
    limit: int = 100,
    source_name: str = "",
    credentials: HTTPAuthorizationCredentials | None = Depends(auth_scheme),
):
    _require_role(credentials, {"admin", "analyst", "viewer"})
    if not settings.database_enabled:
        raise HTTPException(400, "DATABASE_URL is required")
    limit = max(1, min(limit, 1000))
    with get_db_session() as db:
        q = db.query(IngestedTender)
        if source_name:
            q = q.filter(IngestedTender.source_name == source_name)
        rows = q.order_by(IngestedTender.updated_at.desc()).limit(limit).all()
        return {
            "items": [
                {
                    "id": r.id,
                    "source_name": r.source_name,
                    "external_id": r.external_id,
                    "title": r.title,
                    "org_name": r.org_name,
                    "deadline": r.deadline,
                    "reference_no": r.reference_no,
                    "updated_at": r.updated_at.isoformat() if r.updated_at else "",
                }
                for r in rows
            ]
        }


@app.post("/platform/clauses/index")
def enqueue_clause_index(
    data: dict = Body(...),
    credentials: HTTPAuthorizationCredentials | None = Depends(auth_scheme),
):
    _require_role(credentials, {"admin", "analyst"})
    if not settings.database_enabled:
        raise HTTPException(400, "DATABASE_URL is required")
    payload = {
        "t247_id": str(data.get("t247_id", "")).strip(),
        "source_record_id": int(data.get("source_record_id") or 0),
    }
    with get_db_session() as db:
        item = WorkItem(work_type="clause_index", payload_json=json.dumps(payload))
        db.add(item)
        db.flush()
        work_id = item.id
    return {"status": "queued", "work_item_id": work_id}


@app.get("/platform/clauses")
def list_clause_evidence(
    t247_id: str = "",
    source_record_id: int = 0,
    clause_type: str = "",
    limit: int = 200,
    credentials: HTTPAuthorizationCredentials | None = Depends(auth_scheme),
):
    _require_role(credentials, {"admin", "analyst", "viewer"})
    if not settings.database_enabled:
        raise HTTPException(400, "DATABASE_URL is required")
    limit = max(1, min(limit, 2000))
    with get_db_session() as db:
        q = db.query(ClauseEvidence)
        if t247_id:
            q = q.filter(ClauseEvidence.t247_id == t247_id)
        if source_record_id:
            q = q.filter(ClauseEvidence.source_record_id == source_record_id)
        if clause_type:
            q = q.filter(ClauseEvidence.clause_type == clause_type)
        rows = q.order_by(ClauseEvidence.created_at.desc()).limit(limit).all()
        return {
            "items": [
                {
                    "id": r.id,
                    "t247_id": r.t247_id,
                    "source_record_id": r.source_record_id,
                    "clause_type": r.clause_type,
                    "clause_text": r.clause_text,
                    "evidence_text": r.evidence_text,
                    "confidence": r.confidence,
                }
                for r in rows
            ]
        }

@app.get("/api-quota-status")
def api_quota_status():
    """Lightweight status endpoint used by dashboard UI."""
    keys = get_all_api_keys()
    return {
        "status": "ok" if keys else "no_key",
        "daily_limit": "unknown",
        "today_used": "unknown",
        "keys_count": len(keys),
    }

_TOKEN_LOG_FILE = OUTPUT_DIR / "token_usage.json"
_token_log_lock = threading.Lock()

def _save_token_log(data: dict):
    """Write token log locally + backup to Drive so it survives restarts."""
    try:
        _TOKEN_LOG_FILE.write_text(json.dumps(data, indent=2))
    except Exception:
        pass
    # Drive backup — async so it doesn't slow down the analysis path
    def _drive_save():
        try:
            if drive_available():
                save_to_drive(_TOKEN_LOG_FILE, filename="token_usage.json")
        except Exception:
            pass
    import threading as _thr
    _thr.Thread(target=_drive_save, daemon=True).start()


def _load_token_log() -> dict:
    """Load token log — prefer Drive-restored file if present."""
    if _TOKEN_LOG_FILE.exists():
        try:
            return json.loads(_TOKEN_LOG_FILE.read_text())
        except Exception:
            pass
    return {"today": {}, "history": {}, "total": {"calls": 0, "input_tokens": 0, "output_tokens": 0}}


def record_token_usage(input_tokens: int, output_tokens: int, key_masked: str = ""):
    """Call after each Gemini API call — persists to Drive, survives restarts."""
    today = datetime.now().strftime("%Y-%m-%d")
    with _token_log_lock:
        data = _load_token_log()
        # Today summary
        d = data.setdefault("today", {})
        if d.get("date") != today:
            # Roll yesterday into history
            if d.get("date"):
                hist = data.setdefault("history", {})
                hist[d["date"]] = {"calls": d.get("calls", 0),
                                   "input_tokens": d.get("input_tokens", 0),
                                   "output_tokens": d.get("output_tokens", 0)}
                # Keep only last 30 days
                for old in sorted(hist.keys())[:-30]:
                    del hist[old]
            data["today"] = {"date": today, "calls": 0, "input_tokens": 0,
                             "output_tokens": 0, "keys": {}}
            d = data["today"]
        d["calls"] = d.get("calls", 0) + 1
        d["input_tokens"] = d.get("input_tokens", 0) + input_tokens
        d["output_tokens"] = d.get("output_tokens", 0) + output_tokens
        # Per-key tracking
        if key_masked:
            kd = d.setdefault("keys", {}).setdefault(key_masked, {"calls": 0, "tokens": 0})
            kd["calls"] += 1
            kd["tokens"] += input_tokens + output_tokens
        # All-time total
        t = data.setdefault("total", {"calls": 0, "input_tokens": 0, "output_tokens": 0})
        t["calls"] = t.get("calls", 0) + 1
        t["input_tokens"] = t.get("input_tokens", 0) + input_tokens
        t["output_tokens"] = t.get("output_tokens", 0) + output_tokens
        _save_token_log(data)


@app.get("/token-usage")
def token_usage():
    """Return today's and all-time Gemini token/call usage — persisted on Drive."""
    keys = get_all_api_keys()
    data = _load_token_log()
    today_str = datetime.now().strftime("%Y-%m-%d")
    today = data.get("today", {})
    if today.get("date") != today_str:
        today = {"date": today_str, "calls": 0, "input_tokens": 0, "output_tokens": 0}
    total = data.get("total", {"calls": 0, "input_tokens": 0, "output_tokens": 0})
    history = data.get("history", {})

    # Per free tier: 1500 requests/day per key, 1M tokens/day per key
    RPD_PER_KEY = 1500
    keys_count = len(keys)
    total_rpd   = RPD_PER_KEY * max(keys_count, 1)
    calls_today = today.get("calls", 0)
    rpd_used_pct = round(calls_today / max(total_rpd, 1) * 100, 1)
    rpd_remaining = max(0, total_rpd - calls_today)

    TOKENS_PER_KEY = 1_000_000
    total_tok_limit = TOKENS_PER_KEY * max(keys_count, 1)
    used_tok = today.get("input_tokens", 0) + today.get("output_tokens", 0)
    tok_remaining = max(0, total_tok_limit - used_tok)
    tok_pct = round(used_tok / max(total_tok_limit, 1) * 100, 1)

    # Last 7 days history for sparkline
    last7 = []
    for i in range(6, -1, -1):
        from datetime import timedelta
        day = (datetime.now() - timedelta(days=i)).strftime("%Y-%m-%d")
        if day == today_str:
            last7.append({"date": day, "calls": calls_today})
        else:
            h = history.get(day, {})
            last7.append({"date": day, "calls": h.get("calls", 0)})

    return {
        "status": "ok" if keys else "no_key",
        "keys_count": keys_count,
        "today_calls": calls_today,
        "today_tokens_used": used_tok,
        "rpd_limit": total_rpd,
        "rpd_remaining": rpd_remaining,
        "rpd_pct_used": rpd_used_pct,
        "token_limit": total_tok_limit,
        "token_remaining": tok_remaining,
        "token_pct_used": tok_pct,
        "total_all_time": total,
        "per_key_today": today.get("keys", {}),
        "last7_days": last7,
        "reset_time": "Midnight IST (Google quota resets daily)",
    }

# ══ SELF-DIAGNOSE ════════════════════════════════════════════════════════════
@app.get("/diagnose")
def diagnose():
    results = []
    overall = "OK"

    def chk(name, fn):
        nonlocal overall
        try:
            status, detail, fix = fn()
            if status == "ERROR": overall = "ERROR"
            elif status == "WARN" and overall == "OK": overall = "WARN"
            results.append({"name": name, "status": status, "detail": detail, "fix": fix})
        except Exception as e:
            overall = "ERROR"
            results.append({"name": name, "status": "ERROR", "detail": str(e), "fix": "Check server logs"})

    chk("Database", lambda: ("WARN","Database empty","Import Excel or upload tenders_db.json") if len(load_db().get("tenders",{}))==0 else ("OK",f"{len(load_db().get('tenders',{}))} tenders in database",""))
    chk("Google Drive", lambda: ("OK","Google Drive connected","") if drive_available() else (("ERROR","GDRIVE_CREDENTIALS not set — data will be LOST on restart","Add env var in Render dashboard") if not os.environ.get("GDRIVE_CREDENTIALS") else ("WARN","Drive credentials set but connection failed","Check JSON format")))
    chk("Gemini AI", lambda: ("OK",f"{len(get_all_api_keys())} key(s) configured","") if load_config().get("gemini_api_key") else ("ERROR","No Gemini API key","Settings → add key from aistudio.google.com"))
    chk("BOQ Engine", lambda: ("OK","BOQ engine loaded","") if BOQ_AVAILABLE else ("ERROR","boq_engine.py missing","Add boq_engine.py to GitHub repo"))
    chk("Required Files", lambda: (("OK","All required files present","") if not [f for f in ["extractor.py","company.py","skills/bnb.py","nascent_checker.py","ai_analyzer.py","excel_processor.py","prebid_generator.py","chatbot.py","gdrive_sync.py","tracker.py","nascent_profile.json"] if not (BASE_DIR/f).exists()] else ("ERROR",f"Missing: {', '.join([f for f in ['extractor.py','company.py','skills/bnb.py','nascent_checker.py','ai_analyzer.py','excel_processor.py','prebid_generator.py','chatbot.py','gdrive_sync.py','tracker.py','nascent_profile.json'] if not (BASE_DIR/f).exists()])}", "Add to GitHub")))
    chk("Company Profile", lambda: ("OK","Profile complete","") if (BASE_DIR/"nascent_profile.json").exists() and all(k in json.loads((BASE_DIR/"nascent_profile.json").read_text()) for k in ["company","finance","certifications","employees","projects","bid_rules"]) else ("WARN","Profile incomplete or missing","Company Profile → fill all sections"))
    def _check_data_dir():
        try:
            OUTPUT_DIR.mkdir(exist_ok=True, parents=True)
            probe = OUTPUT_DIR / "_test.tmp"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return ("OK", "Data directory writable", "")
        except Exception:
            return ("ERROR", "Cannot write data", "Check Render disk")
    chk("Data Directory", _check_data_dir)
    chk("Admin Security", lambda: ("OK","Admin token configured","") if ADMIN_TOKEN else ("WARN","ADMIN_TOKEN env var not set — config endpoints are open","Set ADMIN_TOKEN in Render environment"))

    return {"overall": overall, "timestamp": datetime.now().isoformat(), "checks": results,
            "summary": {"ok": sum(1 for r in results if r["status"]=="OK"),
                        "warn": sum(1 for r in results if r["status"]=="WARN"),
                        "error": sum(1 for r in results if r["status"]=="ERROR")}}

@app.post("/diagnose/ai")
def diagnose_with_ai(data: dict = Body(...)):
    error_text = data.get("error", "").strip()
    if not error_text:
        raise HTTPException(400, "No error text provided")
    config = load_config()
    api_key = config.get("gemini_api_key", "")
    if not api_key:
        return {"root_cause": "No Gemini API key — go to Settings first.", "fixes": [], "severity": "WARN", "affected_file": "config"}
    prompt = f"""You are a senior Python/FastAPI developer diagnosing an error in the NIT Bid/No-Bid tender management system.
Stack: Python 3.11, FastAPI, Uvicorn, Gemini AI, Google Drive API, Render free tier.
Files: main.py, ai_analyzer.py, company.py, skills/*.py, nascent_checker.py, boq_engine.py, gdrive_sync.py, excel_processor.py, extractor.py, tracker.py, chatbot.py, index.html

ERROR:
{error_text[:3000]}

Return ONLY valid JSON, no markdown:
{{"root_cause":"one sentence what went wrong","affected_file":"filename or deployment","severity":"CRASH|WARN|MINOR","fixes":[{{"step":1,"action":"exact action","where":"GitHub|Render|Settings|Code"}}],"can_auto_fix":false}}"""
    try:
        from ai_analyzer import call_gemini, clean_json
        return clean_json(call_gemini(prompt, api_key))
    except Exception as e:
        return {"root_cause": f"AI diagnosis unavailable: {e}", "fixes": [{"step": 1, "action": "Check API key in Settings", "where": "Settings"}], "severity": "WARN", "affected_file": "unknown", "can_auto_fix": False}

# ══ EXCEL IMPORT ════════════════════════════════════════════════════════════
IMPORT_FIELDS = ["ref_no", "brief", "tender_name", "org_name", "organization", "location", "estimated_cost", "estimated_cost_cr",
                 "deadline", "bid_submission_date", "days_left", "deadline_status", "doc_fee", "tender_fee", "emd", "msme_exempt",
                 "msme_exemption", "startup_exemption", "quantity", "eligibility", "checklist", "source", "tender_type", "is_gem",
                 "state", "prebid_meeting", "prebid_query_date", "published_date", "portal", "bid_opening_date", "bid_validity",
                 "ministry", "department", "office", "turnover_required", "experience_years", "contract_period",
                 "similar_category", "evaluation_method", "pbg_percentage", "mse_preference", "mii_preference", "type_of_bid",
                 "doc_required", "past_exp_required", "pq_criteria_excel"]
_HEAVY_ARCHIVED = ("checklist", "checklist_raw", "eligibility", "doc_required", "pq_criteria_excel")


def _import_excel_bytes(content: bytes, filename: str = "", progress=None) -> dict:
    """Merge a Tender247 export into the database: new tenders are added, existing ones (same T247 ID) are updated,
    analysed / hand-set verdicts are kept. Heavy text of closed, never-analysed tenders is dropped to keep memory low."""
    import screening
    say = progress or (lambda *_: None)
    TEMP_DIR.mkdir(parents=True, exist_ok=True)
    LATEST_EXCEL_FILE.parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(tempfile.mktemp(suffix=".xlsx", dir=str(TEMP_DIR)))
    tmp.write_bytes(content)
    try:
        LATEST_EXCEL_FILE.write_bytes(content)
        say("Reading the Excel…", 5)
        tenders = process_excel(str(tmp))
    finally:
        tmp.unlink(missing_ok=True)
    say(f"Merging {len(tenders)} tenders…", 35)
    now = datetime.now().isoformat(timespec="seconds")
    added = updated = 0
    tiers: dict = {}
    with db_lock:
        db = load_db()
        for i, t in enumerate(tenders):
            tid = str(t.get("t247_id", "")).strip()
            if not tid:
                continue
            existing = db["tenders"].get(tid)
            if existing:
                for field in IMPORT_FIELDS:
                    v = t.get(field)
                    if v not in (None, ""):
                        existing[field] = v
                existing["last_seen_in_import"] = now
                screening.apply(existing)            # keeps analysed / hand-set verdicts
                rec = existing
                updated += 1
            else:
                t["imported_at"] = now
                t["last_seen_in_import"] = now
                screening.apply(t)
                db["tenders"][tid] = t
                rec = t
                added += 1
            tier = (rec.get("screen") or {}).get("tier", "Review")
            tiers[tier] = tiers.get(tier, 0) + 1
            if i % 300 == 0:
                say(f"Screening {i + 1} of {len(tenders)}…", 35 + int(50 * i / max(1, len(tenders))))
        # keep memory and the Drive copy small: closed tenders nobody worked on lose their long text fields
        trimmed = 0
        for t in db["tenders"].values():
            if days_left(t.get("deadline", "")) < -30 and not t.get("bid_no_bid_done") and (t.get("status") or "Identified") == "Identified":
                for k in _HEAVY_ARCHIVED:
                    if t.pop(k, None) is not None:
                        trimmed += 1
        say("Saving…", 90)
        save_db(db)
    _log_activity("", f"Tender list imported ({filename or 'Excel'}): {added} new, {updated} updated")
    return {"status": "success", "total": len(tenders), "added": added, "updated": updated, "imported": len(tenders),
            "tiers": tiers, "bid": tiers.get("Solo", 0), "conditional": tiers.get("JV", 0),
            "no_bid": tiers.get("Exclude", 0), "review": tiers.get("Review", 0)}


@app.post("/import-excel")
async def import_excel(file: UploadFile = File(...)):
    """Old screens: same import, run off the main thread, small reply."""
    if not file.filename.lower().endswith((".xlsx", ".xls", ".xlsm")):
        raise HTTPException(400, "Please upload an Excel file")
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File too large (max 50MB)")
    return await asyncio.to_thread(_import_excel_bytes, content, file.filename)


@app.post("/api/v2/import")
async def import_excel_job(file: UploadFile = File(...)):
    """New screens: start the import in the background and return a job id to poll (/analyse-status/{job})."""
    if not file.filename.lower().endswith((".xlsx", ".xls", ".xlsm")):
        raise HTTPException(400, "Please upload the Tender247 Excel (.xlsx)")
    content = await file.read()
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File too large (max 50MB)")
    job_id = "imp-" + uuid.uuid4().hex[:10]
    _set_job(job_id, status="running", progress="Starting…", pct=1)

    def run():
        try:
            res = _import_excel_bytes(content, file.filename,
                                      progress=lambda msg, pct: _set_job(job_id, progress=msg, pct=pct))
            _set_job(job_id, status="done", progress="Done", pct=100, result=res)
        except Exception as e:
            _set_job(job_id, status="error", error=str(e)[:300])
    threading.Thread(target=run, daemon=True, name=job_id).start()
    return {"job_id": job_id}

@app.post("/sync-excel-latest")
def sync_excel_latest():
    if not LATEST_EXCEL_FILE.exists():
        raise HTTPException(404, "No previously imported Excel found. Import once first.")
    tenders = process_excel(str(LATEST_EXCEL_FILE))
    db = load_db()
    added = updated = 0
    for t in tenders:
        tid = str(t.get("t247_id", ""))
        if not tid:
            continue
        if tid in db["tenders"]:
            db["tenders"][tid].update(t)
            updated += 1
        else:
            db["tenders"][tid] = t
            added += 1
    save_db(db)
    return {"status": "success", "source": str(LATEST_EXCEL_FILE), "total": len(tenders), "added": added, "updated": updated}

# ══ DASHBOARD ═══════════════════════════════════════════════════════════════
@app.get("/dashboard")
def dashboard():
    db = load_db()
    tenders = list(db["tenders"].values())
    return {"stats": {
        "total": len(tenders),
        "bid": sum(1 for t in tenders if t.get("verdict") == "BID"),
        "no_bid": sum(1 for t in tenders if t.get("verdict") == "NO-BID"),
        "conditional": sum(1 for t in tenders if t.get("verdict") == "CONDITIONAL"),
        "review": sum(1 for t in tenders if t.get("verdict") == "REVIEW"),
        "analysed": sum(1 for t in tenders if t.get("bid_no_bid_done")),
        "deadline_today": sum(1 for t in tenders if days_left(t.get("deadline", "")) == 0),
        "deadline_3days": sum(1 for t in tenders if 0 < days_left(t.get("deadline", "")) <= 3),
        "has_boq": sum(1 for t in tenders if t.get("boq")),
    }, "tenders": sorted(tenders, key=lambda t: days_left(t.get("deadline", "999")))}

@app.get("/ops/daily-report")
def ops_daily_report():
    summary = _compute_ops_summary()
    return {"status": "success", "summary": summary}

def _compute_ops_summary() -> dict:
    db = load_db()
    tenders = list(db.get("tenders", {}).values())
    now = datetime.now()
    day_ago = now - timedelta(days=1)
    today_new = 0
    urgent = 0
    no_docs = 0
    pending_analysis = 0
    corrigendum = 0
    for t in tenders:
        created = str(t.get("created_at", "") or t.get("updated_at", "") or "")
        try:
            if created:
                ts = datetime.fromisoformat(created.replace("Z", "+00:00").replace("+00:00", ""))
                if ts >= day_ago:
                    today_new += 1
        except Exception:
            pass
        dl = days_left(t.get("deadline", ""))
        if 0 <= dl <= 3:
            urgent += 1
        if not t.get("docs_available") and not t.get("t247_doc_hash"):
            no_docs += 1
        if not t.get("bid_no_bid_done"):
            pending_analysis += 1
        if t.get("has_corrigendum"):
            corrigendum += 1
    top_urgent = sorted(
        [t for t in tenders if 0 <= days_left(t.get("deadline", "")) <= 3],
        key=lambda t: days_left(t.get("deadline", "")),
    )[:5]
    return {
        "total_tenders": len(tenders),
        "new_last_24h": today_new,
        "urgent_deadlines_3d": urgent,
        "no_docs_yet": no_docs,
        "pending_analysis": pending_analysis,
        "corrigendum_flagged": corrigendum,
        "top_urgent": [
            {
                "t247_id": str(t.get("t247_id", "")),
                "brief": str(t.get("brief", ""))[:120],
                "deadline": t.get("deadline", ""),
                "days_left": days_left(t.get("deadline", "")),
                "verdict": t.get("verdict", "REVIEW"),
            }
            for t in top_urgent
        ],
    }

def _build_daily_digest() -> dict:
    s = _compute_ops_summary()
    today = datetime.now().strftime("%d %b %Y")
    subject = f"Daily Tender Digest | {today} | Total {s['total_tenders']} | Urgent {s['urgent_deadlines_3d']}"
    urgent_lines = []
    for t in s.get("top_urgent", []):
        urgent_lines.append(
            f"- {t.get('t247_id','')} | {t.get('brief','')} | D-{t.get('days_left','?')} | {t.get('verdict','REVIEW')}"
        )
    if not urgent_lines:
        urgent_lines = ["- No urgent tenders in next 3 days"]
    email_body = "\n".join([
        f"Daily Tender Digest - {today}",
        "",
        f"Total tenders: {s['total_tenders']}",
        f"New in last 24h: {s['new_last_24h']}",
        f"Urgent deadlines (<=3d): {s['urgent_deadlines_3d']}",
        f"No docs yet: {s['no_docs_yet']}",
        f"Pending analysis: {s['pending_analysis']}",
        f"Corrigendum flagged: {s['corrigendum_flagged']}",
        "",
        "Top urgent tenders:",
        *urgent_lines,
        "",
        "Action plan:",
        "1) Download missing docs",
        "2) Complete bid/no-bid review for pending tenders",
        "3) Prioritize D-0 and D-1 submissions",
    ])
    whatsapp_text = (
        f"Daily Digest ({today})\n"
        f"Total:{s['total_tenders']} | New24h:{s['new_last_24h']} | Urgent<=3d:{s['urgent_deadlines_3d']}\n"
        f"NoDocs:{s['no_docs_yet']} | PendingAnalysis:{s['pending_analysis']} | Corrigendum:{s['corrigendum_flagged']}\n"
        + "\n".join([f"* {u}" for u in urgent_lines[:3]])
    )
    digest = {
        "generated_at": datetime.now().isoformat(),
        "subject": subject,
        "email_body": email_body,
        "whatsapp_text": whatsapp_text,
        "summary": s,
    }
    with _digest_lock:
        _digest_state["last_generated_at"] = digest["generated_at"]
        _digest_state["last_generated_date"] = datetime.now().strftime("%Y-%m-%d")
        _digest_state["status"] = "success"
        _digest_state["error"] = ""
    try:
        (OUTPUT_DIR / "daily_digest_latest.json").write_text(json.dumps(digest, indent=2), encoding="utf-8")
        (OUTPUT_DIR / "daily_digest_latest.txt").write_text(
            f"SUBJECT: {subject}\n\nEMAIL:\n{email_body}\n\nWHATSAPP:\n{whatsapp_text}\n",
            encoding="utf-8",
        )
    except Exception:
        pass
    return digest

@app.get("/tenders")
def get_all_tenders():
    return {"tenders": list(load_db()["tenders"].values())}

# ══ TENDER OPS ══════════════════════════════════════════════════════════════
@app.post("/prebid-queries")
def get_prebid_queries_post(data: dict = Body(...)):
    return {"queries": generate_prebid_queries(data)}

@app.get("/prebid-queries/{t247_id}")
def get_saved_prebid_queries(t247_id: str):
    return {"queries": get_tender(t247_id).get("prebid_queries", [])}

@app.post("/tender/{t247_id}/generate-prebid-letter")
async def generate_prebid_letter(t247_id: str):
    """FINAL pre-bid query letter (pre-bid-queries skill rules). Runs the AI synchronously —
    the Bid Skills page uses the background-job version (/skills/prebid/{id})."""
    tender = get_tender(t247_id)
    if not tender:
        raise HTTPException(404, "Tender not found. Analyse tender first.")
    try:
        out = await asyncio.to_thread(_skill_call, "prebid", t247_id, tender, lambda m: None)
    except Exception as e:
        raise HTTPException(503, f"Pre-bid letter not generated: {e}")
    return {"status": "success", "filename": out["filename"], "query_count": out.get("queries", 0),
            "download_url": f"/download/{out['filename']}", "doc_b64": base64.b64encode(out["data"]).decode()}


@app.post("/tender/{t247_id}/analyze-compliance")
def analyze_compliance(t247_id: str):
    """
    Basic compliance scanner (rule-based) to avoid UI failures.
    """
    tender = get_tender(t247_id)
    if not tender:
        raise HTTPException(404, "Tender not found")

    text = " ".join([
        str(tender.get("tender_name", "")),
        str(tender.get("reason", "")),
        str(tender.get("emd_exemption", "")),
        str(tender.get("jv_allowed", "")),
    ]).lower()
    issues = []
    if "not allowed" in text and ("consortium" in text or "joint venture" in text):
        issues.append({
            "clause_no": "JV/Consortium",
            "issue_type": "Restriction",
            "severity": "MEDIUM",
            "what_law_says": "Verify consortium restrictions and bid as single entity if required.",
        })
    if "emd" in text and "exempt" not in text and "msme" in text:
        issues.append({
            "clause_no": "EMD",
            "issue_type": "MSME exemption unclear",
            "severity": "LOW",
            "what_law_says": "Seek written clarification on MSME EMD exemption applicability.",
        })

    return {
        "status": "success",
        "violations_found": len(issues),
        "analysis": {"clause_violations": issues},
    }

@app.post("/tender/{t247_id}/status")
def update_status(t247_id: str, data: dict = Body(...)):
    t = get_tender(t247_id)
    t.update(data)
    save_tender(t247_id, t)
    return {"status": "saved"}

@app.get("/tender/{t247_id}")
def get_tender_detail(t247_id: str):
    t = get_tender(t247_id)
    if not t:
        raise HTTPException(404, f"Tender {t247_id} not found")
    return t

@app.post("/tender/{t247_id}/reanalyse")
def reanalyse_tender(t247_id: str):
    """Re-run AI analysis using saved raw text from DB."""
    tender = get_tender(t247_id)
    if not tender:
        raise HTTPException(404, "Tender not found")

    saved_text = tender.get("raw_text", "")
    if not saved_text or len(str(saved_text).strip()) < 100:
        raise HTTPException(400, "No saved document text found. Upload and analyse again.")

    prebid_flag = bool(tender.get("prebid_passed", False))
    # analyze_with_gemini auto-falls back to rule_analyzer when no keys present
    ai_result = analyze_with_gemini(saved_text, prebid_flag)
    if "error" in ai_result:
        raise HTTPException(502, ai_result.get("error", "Analysis failed"))

    merged = merge_results(tender, ai_result, prebid_flag)
    merged["bid_no_bid_done"] = True
    if merged.get("overall_verdict"):
        merged["verdict"] = normalize_verdict(merged["overall_verdict"])
        merged["verdict_label"] = merged["overall_verdict"].get("verdict", "")
    merged["analysed_at"] = datetime.now().isoformat()
    merged["raw_text"] = saved_text
    save_tender(t247_id, merged)

    return {
        "status": "success",
        "t247_id": t247_id,
        "verdict": merged.get("verdict", "REVIEW"),
        "tender_data": merged,
    }

@app.get("/tender-quickview/{t247_id}")
def tender_quickview(t247_id: str):
    t = get_tender(t247_id)
    if not t:
        raise HTTPException(404, "Not found")
    return t

@app.post("/tender/{t247_id}/skip")
def skip_tender(t247_id: str, data: dict = Body(...)):
    db = load_db()
    t = db["tenders"].get(t247_id, {})
    t.update({"status": "Not Interested", "skip_reason": data.get("reason", "Not interested"), "skipped_at": datetime.now().isoformat()})
    db["tenders"][t247_id] = t
    save_db(db)
    return {"status": "skipped"}

@app.post("/tender/{t247_id}/restore")
def restore_tender(t247_id: str):
    db = load_db()
    t = db["tenders"].get(t247_id, {})
    t["status"] = "Identified"
    t.pop("skip_reason", None)
    t.pop("skipped_at", None)
    db["tenders"][t247_id] = t
    save_db(db)
    return {"status": "restored"}

@app.get("/tender/{t247_id}/excel-snapshot")
def tender_excel_snapshot(t247_id: str):
    """Return structured snapshot from T247 Excel data — zero API cost, instant."""
    t = get_tender(t247_id)
    if not t:
        raise HTTPException(404, "Tender not found — run T247 sync first")
    snap = {
        "t247_id": t247_id,
        "source": "excel_db",
        "brief": t.get("brief", ""),
        "org_name": t.get("org_name", ""),
        "ref_no": t.get("ref_no", ""),
        "location": t.get("location", ""),
        "estimated_cost_cr": t.get("estimated_cost_cr", ""),
        "emd": t.get("emd", ""),
        "doc_fee": t.get("doc_fee", ""),
        "deadline": t.get("deadline", ""),
        "days_left": t.get("days_left", 999),
        "deadline_status": t.get("deadline_status", ""),
        "bid_opening_date": t.get("bid_opening_date", ""),
        "bid_validity": t.get("bid_validity", ""),
        "contract_period": t.get("contract_period", ""),
        "msme_exemption": t.get("msme_exemption", ""),
        "startup_exemption": t.get("startup_exemption", ""),
        "turnover_required": t.get("turnover_required", ""),
        "experience_years": t.get("experience_years", ""),
        "similar_category": t.get("similar_category", ""),
        "evaluation_method": t.get("evaluation_method", ""),
        "pbg_percentage": t.get("pbg_percentage", ""),
        "eligibility": t.get("eligibility", ""),
        "checklist": t.get("checklist", ""),
        "verdict": t.get("verdict", ""),
        "reason": t.get("reason", ""),
        "auto_scored": t.get("auto_scored", False),
        "is_gem": t.get("is_gem", False),
        "has_corrigendum": t.get("has_corrigendum", False),
        "bid_no_bid_done": t.get("bid_no_bid_done", False),
        "imported_at": t.get("imported_at", ""),
    }
    return snap

@app.post("/tender/{t247_id}/reclassify")
def reclassify_tender(t247_id: str):
    from excel_processor import classify_tender
    db = load_db()
    t = db["tenders"].get(t247_id, {})
    if not t:
        raise HTTPException(404, "Not found")
    if t.get("manual_verdict"):
        return {"status": "skipped", "verdict": t["verdict"], "reason": "Manual verdict locked"}
    r = classify_tender(t.get("brief", ""), t.get("estimated_cost", 0), t.get("eligibility", ""), t.get("checklist", ""))
    t.update({"verdict": r["verdict"], "verdict_color": r["verdict_color"], "reason": r["reason"]})
    db["tenders"][t247_id] = t
    save_db(db)
    return {"status": "reclassified", "verdict": r["verdict"], "reason": r["reason"]}

@app.post("/tender/{t247_id}/set-verdict")
def set_verdict_manual(t247_id: str, payload: dict):
    """Human override — lock verdict so AI reclassify cannot change it."""
    verdict = (payload.get("verdict") or "").upper().strip()
    if verdict not in ("BID", "NO-BID", "CONDITIONAL", "REVIEW"):
        raise HTTPException(400, "verdict must be BID / NO-BID / CONDITIONAL / REVIEW")
    db = load_db()
    t = db["tenders"].get(t247_id)
    if not t:
        raise HTTPException(404, "Tender not found")
    t["verdict"] = verdict
    if payload.get("_clear_manual"):
        t.pop("manual_verdict", None)
        t.pop("manual_verdict_note", None)
    else:
        t["manual_verdict"] = True
        t["manual_verdict_note"] = (payload.get("note") or "").strip()[:200]
    db["tenders"][t247_id] = t
    save_db(db)
    # save_db already persists to disk (Drive sync is handled inside save_db)
    return {"status": "ok", "verdict": verdict, "manual_verdict": not payload.get("_clear_manual")}

@app.post("/reclassify-all")
def reclassify_all():
    from excel_processor import classify_tender
    db = load_db()
    counts = {}
    for tid, t in db["tenders"].items():
        if t.get("bid_no_bid_done") or t.get("manual_verdict"):
            continue
        r = classify_tender(t.get("brief", ""), t.get("estimated_cost", 0), t.get("eligibility", ""), t.get("checklist", ""))
        t.update({"verdict": r["verdict"], "verdict_color": r["verdict_color"], "reason": r["reason"]})
        counts[r["verdict"]] = counts.get(r["verdict"], 0) + 1
    save_db(db)
    return {"status": "done", "reclassified": sum(counts.values()), "breakdown": counts}

# ══ PROCESS FILES ════════════════════════════════════════════════════════════
@app.post("/process")
async def process_zip(background_tasks: BackgroundTasks, file: UploadFile = File(...), t247_id: str = ""):
    return await process_files(background_tasks=background_tasks, files=[file], t247_id=t247_id, no_ai=False)

@app.post("/process-files")
async def process_files(
    background_tasks: BackgroundTasks,
    files: List[UploadFile] = File(...),
    t247_id: str = "",
    no_ai: bool = Form(False),
):
    if not files:
        raise HTTPException(400, "No files uploaded")

    # Read files into memory immediately (before background task)
    file_contents = []
    for upload in files:
        content = await upload.read()
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"File {upload.filename} too large (max 50MB)")
        # basename only — an upload name like "../../x" must never escape the temp folder
        safe_name = re.sub(r"[^\w.\- ()]", "_", Path(upload.filename or "upload").name)[:120] or "upload"
        file_contents.append((safe_name, content))

    job_id = str(uuid.uuid4())[:12]
    import time
    _set_job(
        job_id,
        status="running",
        progress="Starting…",
        result=None,
        error=None,
        t247_id=t247_id,
        started_at=time.time(),
        no_ai=no_ai,
    )
    background_tasks.add_task(_run_analysis_job, job_id, file_contents, t247_id, no_ai)
    return {"job_id": job_id, "status": "running"}


@app.get("/analyse-status/{job_id}")
def analyse_status(job_id: str):
    import time as _time
    job = _get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found")
    # Auto-fail jobs stuck > 12 minutes (Gemini timeout / server restart)
    if job.get("status") == "running" and job.get("started_at"):
        elapsed = _time.time() - job["started_at"]
        if elapsed > 720:
            _set_job(job_id, status="error", error=f"Analysis timed out after {int(elapsed//60)}min. The server may have restarted. Please re-upload and try again.")
            return _get_job(job_id)
    return job


def _run_analysis_job(job_id: str, file_contents: list, t247_id: str, no_ai: bool = False):
    """Runs in background thread — full analysis pipeline.
    Acquires a JobSlot so Render stays within RAM ceiling while
    multiple tenders are analyzed concurrently."""
    slot_held = False
    if API_POOL_AVAILABLE:
        try:
            slots = get_slots()
            _set_job(job_id, progress=f"Queued (active={slots.snapshot()['active']}/{slots.max})…")
            if slots.acquire(timeout=900.0):
                slot_held = True
            else:
                _set_job(job_id, status="error", error="Analyst queue busy — try again in a minute.")
                return
        except Exception:
            slot_held = False
    tmp_dir = tempfile.mkdtemp(prefix="tender_", dir=str(TEMP_DIR))
    job_ok = False
    try:
        extract_dir = Path(tmp_dir) / "extracted"
        extract_dir.mkdir()

        _set_job(job_id, progress="Extracting documents…", step=0)
        for fname, content in file_contents:
            dest = Path(tmp_dir) / fname
            dest.write_bytes(content)
            if dest.suffix.lower() == ".zip":
                with zipfile.ZipFile(dest, "r") as zf:
                    zf.extractall(extract_dir)
                extract_all_zips(extract_dir)
            else:
                shutil.copy2(dest, extract_dir / fname)
        file_names = [fc[0] for fc in file_contents]
        # keep the original tender documents (vault → Drive); tagged with the job, re-tagged once the tender ID is known
        _vault_ids = []
        for _n, _b in file_contents:
            try:
                _vault_ids.append(_vault_add(_n, _b, "tender-rfp", "application/octet-stream", t247_id=f"job:{job_id}")["id"])
            except Exception as _ve:
                print(f"RFP vault save failed: {_ve}")
        del file_contents  # free PDF bytes — already on disk

        doc_files = []
        for ext in ["*.pdf", "*.docx", "*.doc", "*.txt", "*.html", "*.htm", "*.xlsx", "*.xls"]:
            doc_files.extend(extract_dir.rglob(ext))
        seen, unique = set(), []
        for f in doc_files:
            if f.name not in seen:
                seen.add(f.name)
                unique.append(f)
        doc_files = unique

        if not doc_files:
            _set_job(job_id, status="error", error="No readable documents found in uploaded files.")
            return

        corr = [f for f in doc_files if any(k in f.name.lower() for k in ["corrigendum","addendum","amendment","corr_","addend","revised","rectification"])]
        main_files = [f for f in doc_files if f not in corr]

        _set_job(job_id, progress="Reading documents…", step=1)
        extractor = TenderExtractor()
        tender_data = extractor.process_documents(main_files if main_files else doc_files)

        if corr:
            cd = TenderExtractor().process_documents(corr)
            for field in ["bid_submission_date","bid_opening_date","bid_start_date","prebid_query_date","estimated_cost","emd","tender_fee"]:
                val = cd.get(field, "")
                if val and val not in ["—","Refer document","Not specified",""]:
                    tender_data[field] = val
            tender_data["has_corrigendum"] = True
            tender_data["corrigendum_files"] = [f.name for f in corr]

        # ── EXCEL-FIRST: pre-seed from T247 DB (no API cost) ──────────────────
        if t247_id:
            _db_snap = get_tender(t247_id)
            if _db_snap:
                _BLANK = {"", "—", "Refer document", "Not specified", None}
                _excel_map = {
                    "org_name":          _db_snap.get("org_name", ""),
                    "location":          _db_snap.get("location", ""),
                    "emd":               _db_snap.get("emd", ""),
                    "tender_fee":        _db_snap.get("doc_fee", ""),
                    "bid_submission_date": _db_snap.get("deadline", ""),
                    "bid_opening_date":  _db_snap.get("bid_opening_date", ""),
                    "contract_period":   _db_snap.get("contract_period", ""),
                    "msme_exemption":    _db_snap.get("msme_exemption", ""),
                    "turnover_required": _db_snap.get("turnover_required", ""),
                    "experience_years":  _db_snap.get("experience_years", ""),
                    "similar_category":  _db_snap.get("similar_category", ""),
                    "evaluation_method": _db_snap.get("evaluation_method", ""),
                    "pbg_percentage":    _db_snap.get("pbg_percentage", ""),
                }
                for _k, _v in _excel_map.items():
                    if _v and _v not in _BLANK and tender_data.get(_k, "") in _BLANK:
                        tender_data[_k] = str(_v)
                # Pre-seed eligibility text for rule-based PQ parsing
                if _db_snap.get("eligibility") and not tender_data.get("_excel_eligibility"):
                    tender_data["_excel_eligibility"] = _db_snap["eligibility"]
                if _db_snap.get("checklist") and not tender_data.get("_excel_checklist"):
                    tender_data["_excel_checklist"] = _db_snap["checklist"]
                # Estimated cost (Excel stores in Cr; extractor uses raw string)
                if _db_snap.get("estimated_cost_cr") and tender_data.get("estimated_cost", "") in _BLANK:
                    tender_data["estimated_cost"] = f"Rs. {_db_snap['estimated_cost_cr']} Cr"
                tender_data["excel_pre_seeded"] = True
        # ── END EXCEL-FIRST ────────────────────────────────────────────────────

        # Free extractor objects before building text corpus
        import gc as _gc; _gc.collect()

        _set_job(job_id, progress="Reading full text…", step=1)
        all_text = ""
        MAX_CORPUS = 200_000  # ~200KB — Render 512MB hard limit; Gemini needs far less
        for f in sorted(doc_files, key=lambda x: (0 if any(k in x.name.lower() for k in ["rfp","nit","tender","bid"]) else 1 if any(k in x.name.lower() for k in ["corrigendum","addendum"]) else 2)):
            if len(all_text) >= MAX_CORPUS:
                break
            t = read_document(f)
            if t and t.strip():
                remaining = MAX_CORPUS - len(all_text)
                all_text += f"\n\n=== FILE: {f.name} ===\n{t[:remaining]}"
        # Free doc file handles from memory before AI pipeline
        del doc_files

        config = load_config()
        api_key = "" if no_ai else config.get("gemini_api_key", "")
        ai_used = False
        passed = prebid_passed(tender_data.get("prebid_query_date", ""))

        # ── TABLE QUALITY GATE ─────────────────────────────────────────────────
        # If rule-based table extractor got ≥75% of structured tables (PQ+TQ+payment+schedule),
        # skip AI entirely for extraction — only run AI for assessment + scope + verdict.
        # This saves ~60% of Gemini tokens on well-structured PDFs.
        _tq_quality = tender_data.get("_table_extraction_quality", 0)
        _has_pq = bool(tender_data.get("pq_criteria"))
        _has_tq = bool(tender_data.get("tq_criteria"))
        if _tq_quality >= 75 and _has_pq:
            _set_job(job_id, progress=f"✓ Tables extracted rule-based ({_tq_quality}% quality) — AI will enrich scope+verdict only", step=2)
            import logging as _tlog
            _tlog.getLogger(__name__).info(f"[job={job_id}] Table quality {_tq_quality}% — reduced AI prompt")
        # ── END TABLE QUALITY GATE ─────────────────────────────────────────────

        if api_key and all_text.strip():
            import time as _time_seg
            _seg_start_times = {}
            _set_job(job_id, progress="AI pipeline starting (parallel 9 segments)…", step=2)
            _STAGE_STEP = {
                "snapshot": 1, "corrig": 1,
                "scope": 2, "pq": 3, "tq": 4, "workshed": 4,
                "payment": 5, "assessment": 6, "prebid": 7, "checklist": 7,
            }
            _STAGE_LABEL = {
                "snapshot": "Snapshot — dates, EMD, cost",
                "corrig": "Corrigendum check",
                "scope": "Scope of Work",
                "pq": "PQ / Eligibility Criteria",
                "tq": "TQ / Marking Criteria",
                "workshed": "Work Schedule",
                "payment": "Payment Schedule",
                "assessment": "Bid/No-Bid Assessment",
                "prebid": "Pre-bid Queries",
                "checklist": "Submission Checklist",
            }
            def _seg_progress(stage, done, total, seg_output=None):
                try:
                    s = _STAGE_STEP.get(stage, 2)
                    elapsed = round(_time_seg.time() - _seg_start_times.get(stage, _time_seg.time()), 1)
                    label = _STAGE_LABEL.get(stage, stage)
                    count_hint = ""
                    seg_save = {}
                    if seg_output:
                        pq = seg_output.get("pq_criteria", [])
                        tq = seg_output.get("tq_criteria", [])
                        scope = seg_output.get("scope_sections", seg_output.get("scope_items", []))
                        if pq: count_hint = f" — {len(pq)} criteria"
                        elif tq: count_hint = f" — {len(tq)} criteria"
                        elif scope: count_hint = f" — {len(scope)} sections"
                        seg_save = {stage: seg_output}
                    _set_job(
                        job_id,
                        progress=f"✓ {label}{count_hint} ({elapsed}s)",
                        step=s,
                        segments=seg_save,
                        seg_log={stage: {"label": label, "elapsed": elapsed,
                                         "count": count_hint.strip(" —"), "done": True}},
                    )
                except Exception:
                    pass
            ai_result = {"error": "timeout"}

            # Ticker thread — updates progress every 8s so frontend shows elapsed time
            import threading as _threading
            _ai_done_evt = _threading.Event()
            _ai_start_t = _time_seg.time()
            def _ai_ticker():
                _models = list(GEMINI_MODELS) or ["gemini"]
                _mi = 0
                while not _ai_done_evt.wait(timeout=8):
                    _el = int(_time_seg.time() - _ai_start_t)
                    _mod = _models[_mi % len(_models)]
                    _set_job(job_id,
                             progress=f"🤖 AI reading tender… ({_el}s) — {_mod}",
                             step=3)
                    _mi += 1
            _ticker = _threading.Thread(target=_ai_ticker, daemon=True)
            _ticker.start()

            # Inner progress callback — fires once with full result to populate stream panels
            def _ai_done_cb(stage, done, total, seg_output=None):
                if stage == "done" and seg_output:
                    _ai_done_evt.set()  # stop ticker before setting higher steps
                    import time as _t2
                    _now = _t2.time()
                    # Fire segment callbacks so live panels populate
                    pq = seg_output.get("pq_criteria", [])
                    tq = seg_output.get("tq_criteria", [])
                    scope = seg_output.get("scope_items", [])
                    payment = seg_output.get("payment_terms", [])
                    snap = {k: seg_output.get(k) for k in [
                        "tender_no","org_name","estimated_cost","emd",
                        "bid_submission_date","bid_opening_date","prebid_meeting",
                        "tender_fee","contract_period","location"
                    ] if seg_output.get(k)}
                    elapsed = round(_t2.time() - _ai_start_t, 1)
                    if snap:
                        _set_job(job_id,
                                 progress=f"✓ Snapshot — dates, EMD, cost ({elapsed}s)",
                                 step=3,
                                 segments={"snapshot": snap},
                                 seg_log={"snapshot": {"label":"Snapshot — dates, EMD, cost",
                                                        "elapsed":elapsed,"count":"","done":True}})
                    if pq:
                        _set_job(job_id,
                                 progress=f"✓ PQ / Eligibility Criteria — {len(pq)} criteria ({elapsed}s)",
                                 step=4,
                                 segments={"pq": {"pq_criteria": pq}},
                                 seg_log={"pq": {"label":"PQ / Eligibility Criteria",
                                                  "elapsed":elapsed,"count":f"{len(pq)} criteria","done":True}})
                    if tq:
                        _set_job(job_id,
                                 progress=f"✓ TQ / Marking Criteria — {len(tq)} criteria ({elapsed}s)",
                                 step=5,
                                 segments={"tq": {"tq_criteria": tq}},
                                 seg_log={"tq": {"label":"TQ / Marking Criteria",
                                                  "elapsed":elapsed,"count":f"{len(tq)} criteria","done":True}})
                    if scope:
                        _set_job(job_id,
                                 progress=f"✓ Scope of Work — {len(scope)} items ({elapsed}s)",
                                 step=5,
                                 segments={"scope": {"scope_items": scope}},
                                 seg_log={"scope": {"label":"Scope of Work",
                                                     "elapsed":elapsed,"count":f"{len(scope)} items","done":True}})
                    if payment:
                        _set_job(job_id,
                                 progress=f"✓ Payment Schedule — {len(payment)} milestones ({elapsed}s)",
                                 step=5,
                                 segments={"payment": {"payment_terms": payment}},
                                 seg_log={"payment": {"label":"Payment Schedule",
                                                       "elapsed":elapsed,"count":f"{len(payment)} milestones","done":True}})

            # Skip PQ/TQ/payment extraction when rule engine already got them at ≥75% quality
            _lean_prompt = _tq_quality >= 75 and _has_pq

            try:
                import concurrent.futures as _cf
                with _cf.ThreadPoolExecutor(max_workers=1) as _ex:
                    _fut = _ex.submit(analyze_with_gemini, all_text, passed, _ai_done_cb, _lean_prompt)
                    ai_result = _fut.result(timeout=420)  # 7 min hard cap (Render kills at 10min)
            except _cf.TimeoutError:
                ai_result = {"error": "AI analysis timed out after 7 minutes — quota may be exhausted"}
                _set_job(job_id, progress="AI timed out — returning basic extraction…")
            except Exception as _ai_exc:
                ai_result = {"error": str(_ai_exc)}
            finally:
                _ai_done_evt.set()  # stop ticker thread

            try:
                in_tok = len(all_text) // 4
                record_token_usage(in_tok, 2000)
            except Exception:
                pass
            if "error" not in ai_result:
                tender_data = merge_results(tender_data, ai_result, passed)
                ai_used = ai_result.get("analysis_mode") != "rule_based"
                if not ai_used:
                    tender_data["analysis_mode"] = "rule_based"
                    tender_data["ai_warning"] = ai_result.get("_fallback_reason", "AI unavailable — rule-based analysis used")
            else:
                err_msg = ai_result.get("error", "AI error")
                import logging as _log
                _log.getLogger(__name__).error(f"AI FAILED job={job_id}: {err_msg}")
                if "429" in err_msg or "quota" in err_msg.lower():
                    warn = ("Gemini quota exhausted. All API keys hit their daily limit. "
                            "Add a fresh key from aistudio.google.com or wait until tomorrow.")
                elif "timeout" in err_msg.lower():
                    warn = "AI analysis timed out (7 min). Try again — large PDFs can be slow."
                elif "invalid JSON" in err_msg or "JSONDecodeError" in err_msg:
                    warn = ("AI returned malformed JSON — response may have been cut off. "
                            "This usually means the tender is very large. Try again.")
                elif "No Gemini API key" in err_msg or not api_key:
                    warn = "Gemini API key not configured. Go to Settings to add your key from aistudio.google.com."
                else:
                    warn = f"AI error: {err_msg[:200]}"
                tender_data["ai_warning"] = warn
                _set_job(job_id, progress=f"AI unavailable: {err_msg[:80]}")
        elif not api_key and not no_ai:
            # No key + user wanted AI → run rule-based as fallback
            _set_job(job_id, progress="No API key — running rule-based analysis…", step=3)
            try:
                from rule_analyzer import analyze_with_rules
                rule_result = analyze_with_rules(all_text, passed)
                tender_data = merge_results(tender_data, rule_result, passed)
                tender_data["analysis_mode"] = "rule_based"
                tender_data["ai_warning"] = "No Gemini/Groq API key configured — rule-based analysis used instead. Add a key in Settings for full AI analysis."
                _set_job(job_id, progress="Rule analysis complete", step=6)
            except Exception as _re:
                tender_data["ai_warning"] = f"No API key configured and rule-based fallback failed: {_re}"
        elif no_ai:
            # User explicitly chose No-AI mode → run rule_analyzer directly
            _set_job(job_id, progress="Running rule-based bid/no-bid analysis…", step=3)
            try:
                from rule_analyzer import analyze_with_rules
                rule_result = analyze_with_rules(all_text, passed)
                tender_data = merge_results(tender_data, rule_result, passed)
                tender_data["analysis_mode"] = "rule_based"
                tender_data["ai_warning"] = ""
                tender_data["analysis_note"] = "Rule-based analysis — zero API cost. Bid/No-Bid verdict, PQ criteria, pre-bid queries generated from document text using keyword matching and Nascent eligibility rules."
                _set_job(job_id, progress="Rule analysis complete", step=6)
            except Exception as _re:
                tender_data["ai_warning"] = f"Rule-based analysis error: {_re}"
                tender_data["analysis_mode"] = "no_ai"

        raw_text_preview = all_text[:5000]   # chatbot only needs first 5K — was 20K
        # every analysis gets a DB record — tenders uploaded without a T247 ID used to be lost
        if not t247_id:
            _key = re.sub(r"[^\w\-]", "_", str(tender_data.get("tender_no") or ""))[:40].strip("_")
            t247_id = ("A-" + _key) if _key and _key not in ("_", "—") else f"A-{job_id}"
            _set_job(job_id, t247_id=t247_id)
        try:
            _v = _load_vault()
            for _it in _v:
                if _it.get("id") in _vault_ids:
                    _it["t247_id"] = str(t247_id)
            _save_vault(_v)
        except Exception as _ve:
            print(f"RFP vault re-tag failed: {_ve}")
        _log_activity(t247_id, "Tender documents analysed: " + ", ".join(file_names)[:300])
        try:
            from skills import textstore
            textstore.save(t247_id, all_text)   # full RFP text for the Bid Skills
        except Exception as _tse:
            print(f"text store failed: {_tse}")
        del all_text  # free corpus memory before eligibility check
        _gc.collect()  # pdfplumber + corpus strings — release before eligibility check
        _set_job(job_id, progress="Checking eligibility…", step=6)
        checker = NascentChecker()
        if not tender_data.get("overall_verdict"):
            tender_data["pq_criteria"] = checker.check_all(tender_data.get("pq_criteria", []))
            tender_data["tq_criteria"] = checker.check_all(tender_data.get("tq_criteria", []))
            tender_data["overall_verdict"] = checker.get_overall_verdict(tender_data["pq_criteria"] + tender_data["tq_criteria"])

        _set_job(job_id, progress="Generating Word report…", step=8)
        output_filename = ""
        doc_b64 = ""
        try:
            import base64
            output_filename, out_path = _analysis_report({**tender_data, "t247_id": t247_id})
            # Read back as base64 so frontend can download directly (Render disk is ephemeral)
            with open(out_path, "rb") as docf:
                doc_b64 = base64.b64encode(docf.read()).decode("utf-8")
        except Exception as doc_err:
            tender_data["doc_warning"] = f"Word report failed: {str(doc_err)[:100]}"

        if t247_id:
            _set_job(job_id, progress="Saving to database…")
            db_record = get_tender(t247_id)
            db_record.update({
                "t247_id": t247_id,
                "tender_no": tender_data.get("tender_no"),
                "org_name": tender_data.get("org_name"),
                "tender_name": tender_data.get("tender_name"),
                "bid_submission_date": tender_data.get("bid_submission_date"),
                "emd": tender_data.get("emd"),
                "estimated_cost": tender_data.get("estimated_cost"),
                "verdict": normalize_verdict(tender_data.get("overall_verdict") or {}),
                "verdict_label": (tender_data.get("overall_verdict") or {}).get("verdict", ""),
                "verdict_color": (tender_data.get("overall_verdict") or {}).get("color", ""),
                "bid_no_bid_done": True,
                "report_file": output_filename,
                "analysed_at": datetime.now().isoformat(),
                "has_corrigendum": tender_data.get("has_corrigendum", False),
                "ai_used": ai_used,
                "scope_items": tender_data.get("scope_items", []),
                "contract_period": tender_data.get("contract_period", ""),
                "pq_criteria": tender_data.get("pq_criteria", []),
                "tq_criteria": tender_data.get("tq_criteria", []),
                "payment_terms": tender_data.get("payment_terms", []),
                "notes": tender_data.get("notes", []),
                "overall_verdict": tender_data.get("overall_verdict", {}),
                "prebid_queries": tender_data.get("prebid_queries", []),
                "raw_text": raw_text_preview,   # 5K preview for chatbot only
                "prebid_passed": passed,
                "scope_sections": tender_data.get("scope_sections", []),
                "tq_total_marks": tender_data.get("tq_total_marks"),
                "tq_nascent_estimated_total": tender_data.get("tq_nascent_estimated_total"),
                "submission_checklist": tender_data.get("submission_checklist", []),
                "work_schedule": tender_data.get("work_schedule", []),
                "table_extraction_quality": tender_data.get("_table_extraction_quality", 0),
            })
            save_tender(t247_id, db_record)

        _set_job(job_id,
            status="done",
            progress="Complete",
            result={
                "status": "success",
                "t247_id": t247_id,
                "ai_used": ai_used,
                "has_corrigendum": tender_data.get("has_corrigendum", False),
                "files_processed": file_names,
                "tender_data": tender_data,
                "download_file": output_filename,
                "doc_b64": doc_b64,
                "doc_filename": output_filename,
                "table_extraction_quality": tender_data.get("_table_extraction_quality", 0),
            }
        )
        job_ok = True

    except Exception as e:
        import traceback
        _set_job(job_id, status="error", error=str(e), traceback=traceback.format_exc())
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
        if slot_held and API_POOL_AVAILABLE:
            try:
                get_slots().release(job_ok)
            except Exception:
                pass



# ══ GENERATE DOCS ════════════════════════════════════════════════════════════
@app.post("/generate-docs/{t247_id}")
async def generate_docs(t247_id: str):
    """Forms & annexures package (bid-forms skill rules)."""
    tender = get_tender(t247_id)
    if not tender:
        raise HTTPException(404, "Tender not found. Analyse the tender first.")
    try:
        out = await asyncio.to_thread(_skill_call, "forms", t247_id, tender, lambda m: None)
    except Exception as e:
        raise HTTPException(503, f"Forms not generated: {e}")
    b64 = base64.b64encode(out["data"]).decode()
    return {"status": "success", "doc_count": 1, "zip_b64": "", "zip_filename": "",
            "files": [{"name": "Forms & Annexures", "filename": out["filename"], "b64": b64,
                       "mime": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}]}


@app.post("/generate-technical-proposal/{t247_id}")
async def generate_technical_proposal(t247_id: str):
    """Technical proposal + TQ self-score (bid-proposal skill rules)."""
    tender = get_tender(t247_id)
    if not tender:
        raise HTTPException(404, "Tender not found")
    try:
        out = await asyncio.to_thread(_skill_call, "proposal", t247_id, tender, lambda m: None)
    except Exception as e:
        raise HTTPException(503, f"Technical proposal not generated: {e}")
    return {"status": "success", "filename": out["filename"], "doc_b64": base64.b64encode(out["data"]).decode(),
            "self_score": out.get("score")}

# alias used by frontend

@app.post("/generate-tech-proposal/{t247_id}")
async def generate_tech_proposal_short(t247_id: str):
    return await generate_technical_proposal(t247_id)

@app.post("/tender/{t247_id}/technical-proposal")
async def generate_technical_proposal_alias(t247_id: str):
    return await generate_technical_proposal(t247_id)

@app.post("/merge-submission-pdf/{t247_id}")
def merge_submission_pdf(t247_id: str):
    tender = get_tender(t247_id)
    if not tender:
        raise HTTPException(404, "Tender not found")
    if not PDF_MERGE_AVAILABLE:
        raise HTTPException(500, "pdf_merger not available")

    safe_no = re.sub(r'[^\w\-]', '_', str(tender.get("tender_no", t247_id)))[:30]
    pkg_dir = OUTPUT_DIR / f"SubmissionPackage_{safe_no}"
    source_dirs = [pkg_dir, OUTPUT_DIR]
    source_dirs = [d for d in source_dirs if d.exists()]
    if not source_dirs:
        raise HTTPException(400, "No generated documents found. Generate docs first.")

    merged = merge_submission_package(
        t247_id=t247_id,
        tender_data=tender,
        source_dirs=source_dirs,
        output_dir=OUTPUT_DIR,
        include_cover=True,
    )
    if merged.get("status") != "success":
        errs = merged.get("errors", ["Merge failed"])
        # Return a non-5xx response so UI can show a friendly message instead of hard failure.
        return {
            "status": "unavailable",
            "message": "Merged PDF could not be generated in this environment.",
            "errors": errs,
        }

    fname = merged.get("filename")
    return {
        "status": "success",
        "filename": fname,
        "download_url": f"/download/{fname}" if fname else "",
        "page_count": merged.get("page_count", 0),
        "file_count": merged.get("file_count", 0),
    }

@app.post("/tender/{t247_id}/merge-pdf")
def merge_submission_pdf_alias(t247_id: str):
    return merge_submission_pdf(t247_id)

@app.post("/tender/{t247_id}/draft/generate")
def generate_tender_draft(t247_id: str, data: dict = Body(default={})):
    tender = get_tender(t247_id)
    if not tender:
        raise HTTPException(404, "Tender not found")
    doc_type = _safe_doc_type(data.get("doc_type", "analysis"))
    content = _build_tender_draft(tender, doc_type)
    path = _draft_path(t247_id, doc_type)
    path.write_text(content, encoding="utf-8")
    return {"status": "success", "t247_id": t247_id, "doc_type": doc_type, "filename": path.name, "content": content}

@app.get("/tender/{t247_id}/draft")
def get_tender_draft(t247_id: str, doc_type: str = "analysis"):
    doc_type = _safe_doc_type(doc_type)
    path = _draft_path(t247_id, doc_type)
    if not path.exists():
        tender = get_tender(t247_id)
        if not tender:
            raise HTTPException(404, "Tender not found")
        content = _build_tender_draft(tender, doc_type)
        path.write_text(content, encoding="utf-8")
    return {"status": "success", "t247_id": t247_id, "doc_type": doc_type, "filename": path.name, "content": path.read_text(encoding="utf-8")}

@app.post("/tender/{t247_id}/draft/save")
def save_tender_draft(t247_id: str, data: dict = Body(...)):
    content = str(data.get("content", ""))
    doc_type = _safe_doc_type(data.get("doc_type", "analysis"))
    if not content.strip():
        raise HTTPException(400, "Draft content is empty")
    path = _draft_path(t247_id, doc_type)
    path.write_text(content, encoding="utf-8")
    return {"status": "saved", "filename": path.name, "size_kb": round(path.stat().st_size / 1024, 1)}

@app.post("/tender/{t247_id}/draft/chat-edit")
def chat_edit_tender_draft(t247_id: str, data: dict = Body(...)):
    instruction = str(data.get("instruction", "")).strip()
    doc_type = _safe_doc_type(data.get("doc_type", "analysis"))
    content = str(data.get("content", "")).strip()
    if not instruction:
        raise HTTPException(400, "Edit instruction is required")
    if not content:
        draft = get_tender_draft(t247_id, doc_type)
        content = draft.get("content", "")

    cfg = load_config()
    keys = get_all_api_keys()
    if not keys:
        raise HTTPException(400, "No AI API key configured in Settings")

    prompt = (
        "You are an expert tender document editor.\n"
        "Rewrite the draft as per the user's instruction.\n"
        "Keep factual details intact unless user asks to change.\n"
        "Return only updated draft text.\n\n"
        f"USER INSTRUCTION:\n{instruction}\n\n"
        f"CURRENT DRAFT:\n{content}"
    )

    edited = None
    for key in keys:
        try:
            out = call_gemini(prompt, key)
            if out and len(out.strip()) > 10:
                edited = out.strip()
                break
        except Exception:
            continue
    if not edited:
        raise HTTPException(503, "AI edit unavailable right now (quota or API issue)")

    path = _draft_path(t247_id, doc_type)
    path.write_text(edited, encoding="utf-8")
    return {"status": "success", "t247_id": t247_id, "doc_type": doc_type, "filename": path.name, "content": edited}

@app.get("/tender/{t247_id}/draft/download")
def download_tender_draft(t247_id: str, doc_type: str = "analysis"):
    doc_type = _safe_doc_type(doc_type)
    path = _draft_path(t247_id, doc_type)
    if not path.exists():
        raise HTTPException(404, "Draft not found")
    return FileResponse(str(path), filename=path.name, media_type="text/markdown")

def _analysis_report(tender_data: dict):
    """Quick Bid/No-Bid report straight after analysis — same house format as the full skill form
    (client-only banner, RFP tables, tracker row), built from the analysis at zero AI cost."""
    from skills import bnb as _bnb
    from skills.docstyle import tender_key
    data = _bnb.build_docx(_bnb.from_analysis(tender_data), tender_data)
    fname = f"BidNoBid_{tender_key(tender_data)}.docx"
    path = OUTPUT_DIR / fname
    path.write_bytes(data)
    return fname, str(path)


# ══ BID SKILLS (ported from Parthav's Claude skills) ══════════════════════════
SKILL_OUT = OUTPUT_DIR / "skill_out"
SKILL_OUT.mkdir(exist_ok=True, parents=True)
SKILL_NAMES = {"bnb": "Bid/No-Bid Form", "prebid": "Pre-Bid Query Letter", "forms": "Forms & Annexures",
               "proposal": "Technical Proposal", "final-check": "Final Check"}


def _skill_call(name: str, tid: str, tender: dict, progress, files=None) -> dict:
    """Run one skill and persist its result on the tender. Returns the skill's output dict."""
    from skills import bnb as _bnb, prebid as _pb, forms as _fm, proposal as _tp, finalcheck as _fc
    bnb_json = (tender.get("bnb_form") or {})
    if name == "bnb":
        out = _bnb.run(tid, tender, progress)
        d = out["json"]
        with _db_lock:
            db = load_db()
            t = db["tenders"].get(str(tid), tender)
            t["bnb_form"] = {k: d.get(k) for k in ("decision", "pbq", "tq", "pq", "tracker", "tracker_remarks", "bid_mode", "client", "short_name")}
            t["bnb_mail_date"] = datetime.now().strftime("%d-%m-%Y")
            if not t.get("manual_verdict"):
                t["verdict"] = out["verdict"]
                t["reason"] = (d.get("decision") or {}).get("verdict_line", t.get("reason", ""))
            db["tenders"][str(tid)] = t
            save_db(db)
    elif name == "prebid":
        out = _pb.run(tid, tender, progress, bnb_json)
        with _db_lock:
            db = load_db()
            t = db["tenders"].get(str(tid), tender)
            t["prebid_queries"] = [{"query_no": f"Q{i}", "clause_ref": q.get("ref", ""), "rfp_text": q.get("content", ""),
                                    "query": "\n".join(q.get("clarify", []) or [])}
                                   for i, q in enumerate(out["json"].get("queries", []), 1)]
            db["tenders"][str(tid)] = t
            save_db(db)
    elif name == "forms":
        out = _fm.run(tid, tender, progress)
    elif name == "proposal":
        out = _tp.run(tid, tender, progress, bnb_json)
    elif name == "final-check":
        out = _fc.run(tid, tender, files or [], progress)
    else:
        raise ValueError(f"unknown skill {name}")
    # keep a copy on disk for the /download route (Render disk is temporary — the UI also gets base64)
    try:
        (OUTPUT_DIR / out["filename"]).write_bytes(out["data"])
        for x in out.get("extra_files", []):
            (OUTPUT_DIR / x["filename"]).write_bytes(x["data"])
    except Exception:
        pass
    # keep every generated document with the tender (vault → Google Drive, survives restarts)
    docx = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    for f in [{"filename": out["filename"], "data": out["data"]}] + list(out.get("extra_files", [])):
        try:
            _vault_add(f["filename"], f["data"], "tender-doc", docx, t247_id=str(tid), skill=name)
        except Exception as e:
            print(f"vault save failed for {f['filename']}: {e}")
    _log_activity(tid, f"{SKILL_NAMES.get(name, name)} built: {out['filename']}")
    return out


def _run_skill_job(job_id: str, name: str, tid: str, files=None):
    tender = get_tender(tid)
    try:
        if not tender:
            raise RuntimeError("Tender not found — analyse it first")
        out = _skill_call(name, tid, tender, lambda m: _set_job(job_id, progress=m), files)
        docs = [{"filename": out["filename"]}] + [{"filename": x["filename"]} for x in out.get("extra_files", [])]
        (SKILL_OUT / f"{job_id}.0").write_bytes(out["data"])
        for i, x in enumerate(out.get("extra_files", []), 1):
            (SKILL_OUT / f"{job_id}.{i}").write_bytes(x["data"])
        summary = {k: v for k, v in out.items() if k not in ("data", "json", "extra_files")}
        _set_job(job_id, status="done", progress="Complete", result={"skill": name, "files": docs, "summary": summary})
    except Exception as e:
        import traceback
        _set_job(job_id, status="error", error=str(e)[:500], traceback=traceback.format_exc()[-1500:])


@app.post("/skills/final-check/{t247_id}")
async def skill_final_check(t247_id: str, background_tasks: BackgroundTasks, files: List[UploadFile] = File(...)):
    """Read-only final check of the finished bid package (upload PDFs / DOCX / XLSX / ZIP)."""
    if not get_tender(t247_id):
        raise HTTPException(404, "Tender not found — analyse the RFP first")
    pack = []
    for f in files:
        b = await f.read()
        if len(b) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, f"{f.filename} is larger than 50 MB")
        pack.append((Path(f.filename or "file").name, b))
    job_id = "sk" + uuid.uuid4().hex[:10]
    _set_job(job_id, status="running", progress="Queued…", started_at=_time.time(), skill="final-check", t247_id=t247_id)
    background_tasks.add_task(_run_skill_job, job_id, "final-check", t247_id, pack)
    return {"job_id": job_id, "status": "running"}


@app.post("/skills/{name}/{t247_id}")
def skill_start(name: str, t247_id: str, background_tasks: BackgroundTasks):
    if name not in ("bnb", "prebid", "forms", "proposal"):
        raise HTTPException(404, "Unknown skill")
    if not get_tender(t247_id):
        raise HTTPException(404, "Tender not found — analyse it first")
    job_id = "sk" + uuid.uuid4().hex[:10]
    _set_job(job_id, status="running", progress="Queued…", started_at=_time.time(), skill=name, t247_id=t247_id)
    background_tasks.add_task(_run_skill_job, job_id, name, t247_id)
    return {"job_id": job_id, "status": "running"}


@app.get("/skills/status/{job_id}")
def skill_status(job_id: str):
    job = _get_job(job_id)
    if not job:
        raise HTTPException(404, "Job not found (the server may have restarted — run it again)")
    if job.get("status") == "running" and _time.time() - float(job.get("started_at") or 0) > 900:
        _set_job(job_id, status="error", error="Timed out after 15 minutes — the server may have restarted. Run it again.")
        job = _get_job(job_id)
    return job


@app.get("/skills/file/{job_id}/{idx}")
def skill_file(job_id: str, idx: int):
    from fastapi.responses import Response
    job = _get_job(job_id)
    files = ((job or {}).get("result") or {}).get("files", [])
    safe = re.sub(r"[^\w]", "", job_id)
    p = SKILL_OUT / f"{safe}.{int(idx)}"
    if idx >= len(files) or not p.exists():
        raise HTTPException(404, "File no longer available — run the skill again")
    fn = files[idx]["filename"]
    mime = ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" if fn.endswith(".xlsx")
            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    return Response(content=p.read_bytes(), media_type=mime, headers={"Content-Disposition": f'attachment; filename="{fn}"'})


@app.get("/skills/tenders")
def skill_tender_list(q: str = "", limit: int = 60):
    """Tenders that can use the skills (have full text or an analysis), newest analysis first."""
    from skills import textstore
    q = q.lower().strip()
    out = []
    for tid, t in load_db().get("tenders", {}).items():
        has_text = textstore.path_for(tid).exists()
        if not (has_text or t.get("bid_no_bid_done")):
            continue
        blob = f"{tid} {t.get('tender_no','')} {t.get('brief','')} {t.get('tender_name','')} {t.get('org_name','')}".lower()
        if q and q not in blob:
            continue
        out.append({"t247_id": tid, "tender_no": t.get("tender_no", ""), "title": (t.get("tender_name") or t.get("brief") or "")[:120],
                    "org": t.get("org_name", ""), "verdict": t.get("verdict", ""), "deadline": t.get("bid_submission_date") or t.get("deadline", ""),
                    "has_full_text": has_text, "has_bnb": bool(t.get("bnb_form")), "analysed_at": t.get("analysed_at", "")})
    out.sort(key=lambda x: x.get("analysed_at", ""), reverse=True)
    return {"tenders": out[:max(1, min(limit, 300))]}


@app.get("/skills/excel/register")
def skill_excel_register(verdict: str = "", search: str = ""):
    from fastapi.responses import Response
    from skills.excel import tender_register
    ts = list(load_db()["tenders"].values())
    if verdict and verdict != "ALL":
        ts = [t for t in ts if t.get("verdict") == verdict]
    if search:
        s_ = search.lower()
        ts = [t for t in ts if s_ in f"{t.get('t247_id','')} {t.get('ref_no','')} {t.get('brief','')} {t.get('org_name','')}".lower()]
    data = tender_register(ts)
    fn = f"Tender_Register_{datetime.now().strftime('%d%b%y_%H%M')}.xlsx"
    return Response(content=data, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{fn}"'})


@app.get("/skills/excel/bnb-tracker")
def skill_excel_bnb_tracker(ids: str = ""):
    """BNB-Status rows (19 columns, sheet order) for the given tender IDs (comma separated) or all with a BNB form."""
    from fastapi.responses import Response
    from skills.excel import bnb_tracker_rows, tracker_row_from_tender
    db = load_db()["tenders"]
    want = [i.strip() for i in ids.split(",") if i.strip()] or [k for k, t in db.items() if t.get("bnb_form")]
    rows = [tracker_row_from_tender({**db[i], "t247_id": i}) for i in want if i in db]
    if not rows:
        raise HTTPException(404, "No tenders with a Bid/No-Bid form yet")
    fn = f"BNB_Status_Rows_{datetime.now().strftime('%d%b%y')}.xlsx"
    return Response(content=bnb_tracker_rows(rows), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{fn}"'})


# ══ DOWNLOAD ─────────────────────────────────────────────────────────────────
@app.get("/download/{filename}")
def download_file(filename: str):
    # FIX: Path traversal guard — resolve and assert inside OUTPUT_DIR
    fp = (OUTPUT_DIR / Path(filename).name).resolve()
    output_resolved = OUTPUT_DIR.resolve()
    if not str(fp).startswith(str(output_resolved)):
        raise HTTPException(400, "Invalid filename")
    if not fp.exists():
        raise HTTPException(404, "File not found")
    return FileResponse(
        path=str(fp),
        filename=fp.name,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    )

@app.get("/reports")
def list_reports():
    return [{"filename": f.name, "size_kb": round(f.stat().st_size / 1024, 1),
             "created": datetime.fromtimestamp(f.stat().st_mtime).strftime("%d %b %Y %H:%M")}
            for f in sorted(OUTPUT_DIR.glob("BidNoBid_*.docx"), key=lambda f: f.stat().st_mtime, reverse=True)[:100]]

@app.get("/reports-list")
def reports_list():
    try:
        db = load_db()
        reports = []
        for fname in sorted(OUTPUT_DIR.glob("BidNoBid_*.docx"), reverse=True):
            tender = next((t for tid, t in db["tenders"].items() if tid in fname.stem or (t.get("tender_no", "") and t.get("tender_no", "").replace("/", "_") in fname.stem)), None)
            reports.append({
                "filename": fname.name,
                "created": datetime.fromtimestamp(fname.stat().st_mtime).strftime("%d-%b-%Y %H:%M"),
                "size_kb": round(fname.stat().st_size / 1024, 1),
                "t247_id": tender.get("t247_id", "—") if tender else "—",
                "tender_name": tender.get("brief", "")[:60] if tender else fname.stem[:60],
                "org": tender.get("org_name", "—") if tender else "—",
                "verdict": tender.get("verdict", "—") if tender else "—",
            })
        return {"reports": reports}
    except Exception as e:
        return {"reports": [], "error": str(e)}

# ══ CONFIG (admin-guarded) ════════════════════════════════════════════════════
@app.get("/config-full")
@app.get("/config")
def get_config_route(request: Request):
    check_admin(request)
    config = load_config()
    key = config.get("gemini_api_key", "")
    keys = config.get("gemini_api_keys", [])
    # Ensure primary key is first in list
    if key and key not in keys:
        keys = [key] + keys
    groq_key = config.get("groq_api_key", "")
    # raw key values only for the admin token; team sessions get previews
    if (request.headers.get("X-Admin-Token", "") or request.query_params.get("token", "")) != ADMIN_TOKEN or not ADMIN_TOKEN:
        _mask = lambda k: (k[:6] + "…" + k[-4:]) if k else ""
        key, keys, groq_key = _mask(key), [_mask(k) for k in keys], _mask(groq_key)
    return {
        "gemini_api_key_set": bool(key),
        "gemini_api_key": key,
        "gemini_api_key_preview": (key[:8] + "..." + key[-4:]) if key else "",
        "gemini_api_keys": keys,
        "gemini_api_key_2": keys[1] if len(keys) > 1 else "",
        "gemini_api_key_3": keys[2] if len(keys) > 2 else "",
        "gemini_api_key_4": keys[3] if len(keys) > 3 else "",
        "gemini_api_key_5": keys[4] if len(keys) > 4 else "",
        "gemini_api_key_6": keys[5] if len(keys) > 5 else "",
        "groq_api_key": groq_key,
        "daily_digest_enabled": bool(config.get("daily_digest_enabled", True)),
        "daily_digest_hour": int(config.get("daily_digest_hour", 9) or 9),
        "daily_digest_minute": int(config.get("daily_digest_minute", 0) or 0),
    }

@app.post("/config")
def update_config_route(request: Request, data: dict = Body(...)):
    check_admin(request)
    config = load_config()
    if data.get("gemini_api_key"):
        config["gemini_api_key"] = data["gemini_api_key"]
    if data.get("gemini_api_keys"):
        keys = [k.strip() for k in data["gemini_api_keys"] if k and k.strip()]
        config["gemini_api_keys"] = keys
        if keys:
            config["gemini_api_key"] = keys[0]
    # Also accept individual key fields from UI (key1/key2/key3/key4)
    ui_keys = []
    for field in ["gemini_api_key", "gemini_api_key_2", "gemini_api_key_3", "gemini_api_key_4", "gemini_api_key_5", "gemini_api_key_6"]:
        v = str(data.get(field, "") or "").strip()
        if v and len(v) > 20:
            ui_keys.append(v)
    if ui_keys and not data.get("gemini_api_keys"):
        config["gemini_api_key"] = ui_keys[0]
        config["gemini_api_keys"] = ui_keys
    if data.get("groq_api_key"):
        config["groq_api_key"] = data["groq_api_key"].strip()
    if "daily_digest_enabled" in data:
        config["daily_digest_enabled"] = bool(data.get("daily_digest_enabled"))
    if "daily_digest_hour" in data:
        try:
            config["daily_digest_hour"] = max(0, min(23, int(data.get("daily_digest_hour") or 9)))
        except Exception:
            pass
    if "daily_digest_minute" in data:
        try:
            config["daily_digest_minute"] = max(0, min(59, int(data.get("daily_digest_minute") or 0)))
        except Exception:
            pass
    save_config(config)
    return {"status": "saved"}

# ══ PROFILE ══════════════════════════════════════════════════════════════════
@app.get("/profile")
def get_profile():
    from nascent_checker import load_profile
    import company as _company
    profile = load_profile()
    profile.setdefault("company", {})["years_in_operation"] = _company.years_in_operation()
    sig = profile["company"].get("signatory") or {}
    if sig and not profile.get("authorised_signatory"):
        profile["authorised_signatory"] = sig
    projects = profile.get("projects", []) or []
    if not profile.get("project_tabs"):
        grouped = {}
        for p in projects:
            tab = str((p or {}).get("tab", "General") or "General").strip() or "General"
            grouped.setdefault(tab, []).append(p)
        profile["project_tabs"] = [{"name": name, "projects": items} for name, items in grouped.items()] or [{"name": "General", "projects": []}]
    return profile

@app.post("/profile")
def update_profile(data: dict = Body(...)):
    project_tabs = data.get("project_tabs", []) or []
    if project_tabs:
        flat_projects = []
        for tab in project_tabs:
            tab_name = str((tab or {}).get("name", "General")).strip() or "General"
            for p in (tab or {}).get("projects", []) or []:
                if isinstance(p, dict):
                    item = dict(p)
                    item["tab"] = tab_name
                    flat_projects.append(item)
        data["projects"] = flat_projects

    try:
        data["_rev"] = int(json.loads(PROFILE_PATH.read_text(encoding="utf-8")).get("_rev", 0)) + 1
    except Exception:
        data["_rev"] = int(data.get("_rev", 0) or 0) + 1
    payload = json.dumps(data, indent=2, ensure_ascii=False)
    payload_bytes = payload.encode("utf-8")

    # Write to all locations
    repo_path = BASE_DIR / "nascent_profile.json"
    try:
        repo_path.write_text(payload, encoding="utf-8")
    except Exception as e:
        print(f"⚠️ repo profile write failed: {e}")

    runtime_dir = Path(os.environ.get("BIDNOBID_RUNTIME_DIR", "/tmp/bid-nobid"))
    runtime_dir.mkdir(parents=True, exist_ok=True)
    runtime_path = runtime_dir / "nascent_profile.json"
    try:
        runtime_path.write_text(payload, encoding="utf-8")
    except Exception as e:
        print(f"⚠️ runtime profile write failed: {e}")

    # Drive backup — this is the ONLY one that survives redeploy
    drive_saved = False
    try:
        if drive_available():
            prof_tmp = OUTPUT_DIR / "nascent_profile.json"
            OUTPUT_DIR.mkdir(exist_ok=True, parents=True)
            prof_tmp.write_bytes(payload_bytes)
            drive_saved = save_to_drive(prof_tmp, filename="nascent_profile.json")
            if drive_saved:
                print("✅ Profile saved to Drive")
            else:
                print("⚠️ Profile Drive save failed")
    except Exception as e:
        print(f"⚠️ Profile Drive backup failed: {e}")

    try:
        from excel_processor import invalidate_rules_cache
        invalidate_rules_cache()
    except (ImportError, AttributeError):
        pass

    return {"status": "saved", "drive_synced": drive_saved}


@app.post("/profile/import-excel")
async def import_profile_excel(file: UploadFile = File(...)):
    """Parse an Excel file and extract company profile data (projects, company info)."""
    if not file.filename.lower().endswith((".xlsx", ".xls")):
        raise HTTPException(400, "Only .xlsx / .xls files accepted")
    try:
        import openpyxl
    except ImportError:
        raise HTTPException(500, "openpyxl not installed — cannot read Excel")

    content = await file.read()
    tmp = TEMP_DIR / f"profile_import_{uuid.uuid4().hex}.xlsx"
    try:
        tmp.write_bytes(content)
        wb = openpyxl.load_workbook(tmp, data_only=True)
    except Exception as e:
        raise HTTPException(400, f"Cannot open Excel: {e}")
    finally:
        try: tmp.unlink()
        except Exception: pass

    projects = []
    company_updates = {}

    # Look for project data in any sheet
    PROJECT_COLS = {
        "title": ["title","project","project name","name","work","description","tender name"],
        "client": ["client","department","dept","owner","organisation","org","authority","ministry"],
        "sector": ["sector","domain","type","category","technology","area"],
        "value_cr": ["value","amount","cost","cr","crore","contract value","₹ cr","value (cr)"],
        "year": ["year","fy","financial year","completion","awarded"],
    }
    for sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
        rows = list(ws.iter_rows(values_only=True))
        if not rows: continue

        # Find header row (first row with >2 non-empty cells)
        header_row_idx = None
        for idx, row in enumerate(rows[:10]):
            non_empty = [c for c in row if c is not None and str(c).strip()]
            if len(non_empty) >= 2:
                header_row_idx = idx
                break
        if header_row_idx is None: continue

        headers = [str(h).strip().lower() if h else "" for h in rows[header_row_idx]]

        # Map columns
        col_map = {}
        for field, aliases in PROJECT_COLS.items():
            for i, h in enumerate(headers):
                if any(a in h for a in aliases):
                    col_map[field] = i
                    break

        # If we found at least title + client or title + value, treat as project sheet
        if "title" not in col_map:
            continue

        for row in rows[header_row_idx + 1:]:
            if not any(c for c in row if c is not None):
                continue
            def cell(field):
                idx = col_map.get(field)
                return str(row[idx]).strip() if idx is not None and row[idx] is not None else ""

            title = cell("title")
            if not title or title.lower() in ("none","nan","—","-",""):
                continue
            val_raw = cell("value_cr")
            try: val_cr = float(re.sub(r"[^\d.]", "", val_raw)) if val_raw else 0.0
            except Exception: val_cr = 0.0

            projects.append({
                "title": title,
                "client": cell("client"),
                "sector": cell("sector"),
                "value_cr": val_cr,
                "year": cell("year"),
            })

    # Deduplicate by title
    seen_titles = set()
    unique_projects = []
    for p in projects:
        key = p["title"].lower().strip()
        if key not in seen_titles:
            seen_titles.add(key)
            unique_projects.append(p)

    return {
        "status": "ok",
        "sheets_scanned": len(wb.sheetnames),
        "projects": unique_projects,
        "company": company_updates if company_updates else None,
        "message": f"Found {len(unique_projects)} projects across {len(wb.sheetnames)} sheets",
    }


# ══ BOQ ══════════════════════════════════════════════════════════════════════
@app.get("/boq/constants")
def boq_constants():
    return get_boq_constants()

@app.get("/boq/{t247_id}")
def get_boq(t247_id: str):
    tender = get_tender(t247_id)
    if not tender:
        raise HTTPException(404, "Tender not found")
    boq = tender.get("boq")
    name = tender.get("tender_name") or tender.get("brief", "")
    if boq:
        return {"t247_id": t247_id, "tender_name": name, "boq": boq, "source": "saved"}
    items = extract_boq_from_scope(tender)
    return {"t247_id": t247_id, "tender_name": name, "boq": {"items": items, "margin_pct": 15.0, "gst_pct": 18.0}, "source": "auto"}

@app.post("/boq/{t247_id}")
def save_boq(t247_id: str, data: dict = Body(...)):
    tender = get_tender(t247_id)
    if not tender:
        raise HTTPException(404, "Tender not found")
    result = calculate_boq_totals(data.get("items", []), float(data.get("margin_pct", 15)), float(data.get("gst_pct", 18)))
    tender["boq"] = {**result, "margin_pct": data.get("margin_pct", 15), "gst_pct": data.get("gst_pct", 18), "saved_at": datetime.now().isoformat()}
    save_tender(t247_id, tender)
    return {"status": "saved", "totals": result}

@app.post("/boq/{t247_id}/regenerate")
def regenerate_boq(t247_id: str):
    tender = get_tender(t247_id)
    if not tender:
        raise HTTPException(404, "Tender not found")
    return {"t247_id": t247_id, "boq": {"items": extract_boq_from_scope(tender), "margin_pct": 15.0, "gst_pct": 18.0}, "source": "regenerated"}

# ══ CHECKLIST ════════════════════════════════════════════════════════════════
@app.get("/checklist/{t247_id}")
def get_checklist(t247_id: str):
    db = load_db()
    t = db["tenders"].get(t247_id, {})
    if "doc_checklist" in t:
        return {"checklist": t["doc_checklist"], "t247_id": t247_id}
    return {"checklist": generate_doc_checklist(t), "t247_id": t247_id}

@app.post("/checklist/{t247_id}")
def save_checklist(t247_id: str, data: dict = Body(...)):
    db = load_db()
    t = db["tenders"].get(t247_id, {})
    t["doc_checklist"] = data.get("checklist", [])
    pct = round(sum(1 for d in t["doc_checklist"] if d.get("done")) / max(len(t["doc_checklist"]), 1) * 100)
    t["checklist_pct"] = pct
    db["tenders"][t247_id] = t
    save_db(db)
    return {"status": "saved", "completion_pct": pct}

@app.post("/checklist/{t247_id}/item")
def toggle_checklist_item(t247_id: str, data: dict = Body(...)):
    db = load_db()
    t = db["tenders"].get(t247_id, {})
    cl = t.get("doc_checklist", [])
    for item in cl:
        if str(item.get("id")) == str(data.get("id")):
            item["done"] = data.get("done", False)
            break
    t["doc_checklist"] = cl
    pct = round(sum(1 for d in cl if d.get("done")) / max(len(cl), 1) * 100)
    t["checklist_pct"] = pct
    db["tenders"][t247_id] = t
    save_db(db)
    return {"status": "saved", "completion_pct": pct}

# ══ PIPELINE / ANALYTICS ═════════════════════════════════════════════════════
@app.get("/alerts")
def get_alerts():
    return {"alerts": get_deadline_alerts()}

@app.get("/pipeline")
def get_pipeline():
    return {"stages": get_pipeline_stats(), "stage_list": PIPELINE_STAGES, "stage_colors": STAGE_COLORS}

@app.get("/win-loss")
def get_win_loss():
    return get_win_loss_stats()

@app.get("/analytics/win-loss")
def get_win_loss_alias():
    return get_win_loss_stats()

@app.get("/analytics")
def get_analytics_alias():
    return get_win_loss_stats()

@app.post("/tender/{t247_id}/stage")
def update_stage(t247_id: str, data: dict = Body(...)):
    db = load_db()
    t = db["tenders"].get(t247_id, {})
    if "status" in data: t["status"] = data["status"]
    if "notes" in data: t["notes_internal"] = data["notes"]
    if "outcome_value" in data: t["outcome_value"] = data["outcome_value"]
    if "outcome_notes" in data: t["outcome_notes"] = data["outcome_notes"]
    t["status_updated_at"] = datetime.now().isoformat()
    db["tenders"][t247_id] = t
    save_db(db)
    return {"status": "saved", "new_stage": t.get("status")}

@app.post("/bid-result/{t247_id}")
@app.post("/tender/{t247_id}/bid-result")
def save_bid_result(t247_id: str, data: dict = Body(...)):
    db = load_db()
    t = db["tenders"].get(t247_id, {})
    t.update({"outcome": data.get("outcome", ""), "outcome_value": data.get("value", ""),
              "outcome_competitor": data.get("competitor", ""), "outcome_notes": data.get("notes", ""),
              "outcome_date": datetime.now().isoformat()})
    if data.get("outcome") == "Won": t["status"] = "Won"
    elif data.get("outcome") == "Lost": t["status"] = "Lost"
    db["tenders"][t247_id] = t
    save_db(db)
    return {"status": "saved"}

@app.post("/bid-result")
def save_bid_result_without_path(data: dict = Body(...)):
    t247_id = str(data.get("t247_id", "")).strip()
    if not t247_id:
        raise HTTPException(400, "t247_id is required")
    return save_bid_result(t247_id, data)

# ══ PRE-BID ══════════════════════════════════════════════════════════════════
@app.post("/prebid-sent/{t247_id}")
def mark_prebid_sent(t247_id: str, data: dict = Body(...)):
    db = load_db()
    t = db["tenders"].get(t247_id, {})
    t.update({"prebid_sent": True, "prebid_sent_at": datetime.now().isoformat(),
              "prebid_sent_to": data.get("email", ""), "status": "Pre-bid Sent",
              "status_updated_at": datetime.now().isoformat()})
    db["tenders"][t247_id] = t
    save_db(db)
    return {"status": "saved"}

# ══ CHAT ════════════════════════════════════════════════════════════════════
@app.post("/chat")
def chat(data: dict = Body(...)):
    message = data.get("message", "").strip()
    if not message:
        raise HTTPException(400, "Empty message")
    return process_message(message, load_history())

@app.get("/chat/history")
def get_chat_history():
    return {"history": load_history()}

@app.delete("/chat/history")
def clear_chat_history():
    h = OUTPUT_DIR / "chat_history.json"
    if h.exists():
        h.unlink()
    return {"status": "cleared"}

# ══ SKIPPED ═════════════════════════════════════════════════════════════════
@app.get("/skipped")
def get_skipped():
    db = load_db()
    return {"skipped": [t for t in db["tenders"].values() if t.get("status") == "Not Interested"]}

@app.get("/skipped-tenders")
def get_skipped_alias():
    db = load_db()
    return {"tenders": [t for t in db["tenders"].values() if t.get("status") == "Not Interested"]}

# ══ DRIVE (admin-guarded) ════════════════════════════════════════════════════
@app.post("/sync-drive")
def sync_drive(request: Request):
    check_admin(request)
    if not drive_available():
        return JSONResponse({"status": "error", "message": "Google Drive not connected"}, status_code=400)
    try:
        db = load_db()
        ok = save_to_drive(DB_FILE)
        if ok:
            return {"status": "ok", "message": f"Synced {len(db.get('tenders', {}))} tenders to Drive"}
        return JSONResponse({"status": "error", "message": "Sync failed"}, status_code=500)
    except Exception as e:
        return JSONResponse({"status": "error", "message": str(e)}, status_code=500)

@app.post("/sync-sheets")
def sync_sheets(request: Request):
    return sync_drive(request)

@app.get("/drive-status")
def drive_status():
    db = load_db()
    return {"drive_connected": drive_available(),
            "tenders_in_memory": len(db.get("tenders", {})),
            "db_file_exists": DB_FILE.exists(),
            "db_size_kb": round(DB_FILE.stat().st_size / 1024) if DB_FILE.exists() else 0}

@app.get("/letterhead/status")
def letterhead_status():
    lh_docx = OUTPUT_DIR / "letterhead.docx"
    return {
        "has_letterhead": lh_docx.exists(),
        "filename": lh_docx.name if lh_docx.exists() else "",
        "size_kb": round(lh_docx.stat().st_size / 1024, 1) if lh_docx.exists() else 0,
    }

@app.get("/letterhead-status")
def letterhead_status_alias():
    return letterhead_status()

@app.post("/letterhead/upload")
async def upload_letterhead(file: UploadFile = File(...)):
    if not (file.filename or "").lower().endswith(".docx"):
        raise HTTPException(400, "Upload a .docx file for letterhead template")
    content = await file.read()
    if not content:
        raise HTTPException(400, "Empty file")
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File too large (max 50MB)")
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    dest = OUTPUT_DIR / "letterhead.docx"
    dest.write_bytes(content)
    import persist
    persist.backup(dest)
    return {"status": "ok", "filename": dest.name, "size_kb": round(dest.stat().st_size / 1024, 1)}

@app.post("/upload-letterhead")
async def upload_letterhead_alias(file: UploadFile = File(...)):
    return await upload_letterhead(file)

@app.post("/upload-db")
async def upload_db(request: Request, file: UploadFile = File(...)):
    check_admin(request)
    try:
        content = await file.read()
        if len(content) > MAX_UPLOAD_BYTES:
            raise HTTPException(413, "File too large")
        data = json.loads(content)
        count = len(data.get("tenders", {}))
        if count == 0:
            raise HTTPException(400, "File has 0 tenders")
        DB_FILE.write_bytes(content)
        drive_ok = save_to_drive(DB_FILE) if drive_available() else False
        return {"status": "ok", "tenders": count, "drive_saved": drive_ok}
    except json.JSONDecodeError:
        raise HTTPException(400, "Invalid JSON file")

# ══ EXPORT ══════════════════════════════════════════════════════════════════
@app.get("/export-tenders")
def export_tenders(verdict: str = "", search: str = ""):
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment
        db = load_db()
        tenders = list(db["tenders"].values())
        if verdict and verdict != "ALL":
            tenders = [t for t in tenders if t.get("verdict") == verdict]
        if search:
            s = search.lower()
            tenders = [t for t in tenders if any(s in str(t.get(f, "")).lower() for f in ["t247_id","ref_no","brief","org_name","location","verdict"])]
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = "Tenders"
        headers = ["Sr.","T247 ID","Reference No.","Brief","Organization","Location","Cost (Cr)","EMD","Doc Fee","MSME Exempt","Deadline","Days Left","Verdict","Stage","Analysed","BOQ","Checklist %","Reason"]
        col_widths = [5,12,25,45,30,20,10,12,10,12,14,10,14,18,10,8,12,35]
        hdr_fill = PatternFill("solid", fgColor="1E2A3B")
        hdr_font = Font(bold=True, color="FFFFFF", size=11)
        for ci, (hdr, w) in enumerate(zip(headers, col_widths), 1):
            cell = ws.cell(row=1, column=ci, value=hdr)
            cell.font = hdr_font
            cell.fill = hdr_fill
            cell.alignment = Alignment(horizontal="center", vertical="center")
            ws.column_dimensions[cell.column_letter].width = w
        ws.row_dimensions[1].height = 30
        vc = {"BID": "E2EFDA", "CONDITIONAL": "FFF2CC", "NO-BID": "FCE4D6", "REVIEW": "DEEAF1"}
        def dl(t):
            try:
                s = t.get("deadline", "")
                for fmt in ["%d-%m-%Y", "%d/%m/%Y"]:
                    try:
                        return (datetime.strptime(s.split()[0], fmt).date() - date.today()).days
                    except Exception:
                        continue
            except Exception:
                pass
            return 999
        for ri, t in enumerate(sorted(tenders, key=dl), 2):
            days = dl(t)
            v = t.get("verdict", "")
            rf = PatternFill("solid", fgColor=vc.get(v, "FFFFFF"))
            vals = [ri-1, t.get("t247_id",""), t.get("ref_no",""), t.get("brief",""), t.get("org_name",""), t.get("location",""),
                    t.get("estimated_cost_cr",""), t.get("emd",""), t.get("doc_fee",""), t.get("msme_exemption",""),
                    t.get("deadline",""), days if days < 999 else "—", v, t.get("status","Identified"),
                    "Yes" if t.get("bid_no_bid_done") else "No", "Yes" if t.get("boq") else "No",
                    str(t.get("checklist_pct","0")) + "%", t.get("reason","")[:100]]
            for ci, val in enumerate(vals, 1):
                cell = ws.cell(row=ri, column=ci, value=val)
                cell.fill = rf
                cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.freeze_panes = "A2"
        fname = f"Tenders_Export_{datetime.now().strftime('%d%m%Y_%H%M')}.xlsx"
        fpath = OUTPUT_DIR / fname
        wb.save(str(fpath))
        return FileResponse(str(fpath), filename=fname, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    except Exception as e:
        raise HTTPException(500, f"Export failed: {str(e)}")

# ══ OFFLINE MODE STATUS (public — no admin guard) ════════════════════════════
@app.get("/api/mode")
def get_api_mode():
    """Public endpoint — tells frontend if AI key is configured (no key value exposed)."""
    cfg = load_config()
    has_key = bool(get_all_api_keys())   # env GEMINI_API_KEY(S) or keys saved in Settings
    has_groq = bool(cfg.get("groq_api_key","").strip() or os.environ.get("GROQ_API_KEY", ""))
    return {
        "has_gemini_key": has_key,
        "has_groq_key": has_groq,
        "offline_mode": not has_key and not has_groq,
        "analysis_mode": "ai" if has_key else "rule_based",
        "gemini_api_key": "***configured***" if has_key else "",
    }


# ══ API KEY USAGE MAP ════════════════════════════════════════════════════════
@app.get("/api/key-usage-map")
def api_key_usage_map():
    """Returns complete map of which features use Gemini API keys and when."""
    return {
        "summary": "Gemini API keys are ONLY used for manual user-triggered actions. All background auto-tasks are rule-based (zero API cost).",
        "auto_background_no_api": [
            {"name": "Drive Backup", "schedule": "Every 5 min", "endpoint": "/_internal/drive-sync", "api": False, "note": "Saves DB JSON to Google Drive. No AI."},
            {"name": "Daily Digest", "schedule": "Daily at configured hour", "endpoint": "/_internal/daily-digest", "api": False, "note": "Builds email/WhatsApp digest from DB stats. No AI."},
        ],
        "manual_uses_api": [
            {"name": "Analyse Tender (upload RFP)", "endpoint": "POST /process-files", "trigger": "User uploads PDF/DOCX", "api": True, "note": "Main Gemini call — PQ/TQ/risk/scope extraction from document text. Excel data pre-seeded first (cost, org, EMD, deadline) to reduce AI workload."},
            {"name": "Re-analyse Tender", "endpoint": "POST /tender/{id}/reanalyse", "trigger": "User clicks Re-analyse", "api": True, "note": "Same as above but on saved raw text."},
            {"name": "Bid Assistant Chat", "endpoint": "POST /chat", "trigger": "User sends message in chat panel", "api": True, "note": "Conversational AI about tender."},
            {"name": "Doc Editor AI Edit", "endpoint": "POST /tender/{id}/draft/chat-edit", "trigger": "User uses AI edit in Doc Editor", "api": True, "note": "Gemini edits draft sections."},
            {"name": "Self-Diagnose", "endpoint": "POST /self-diagnose", "trigger": "User clicks Self-Diagnose in Settings", "api": True, "note": "AI explains system errors."},
            {"name": "Test API Keys", "endpoint": "GET /test-ai-keys", "trigger": "User clicks Test in Settings", "api": True, "note": "Tiny 5-token ping per key to check health."},
            {"name": "Quick AI Test", "endpoint": "GET /test-ai", "trigger": "Settings / manual URL", "api": True, "note": "Legacy single-key test."},
        ],
        "zero_api_endpoints": [
            "GET /tenders", "GET /tender-quickview/{id}", "GET /tender/{id}/excel-snapshot",
            "POST /tender/{id}/skip", "POST /tender/{id}/restore", "POST /tender/{id}/reclassify",
            "POST /tender/{id}/set-verdict", "GET /ops/daily-digest", "POST /import-excel",
            "GET /prebid-queries/{id}", "GET /profile", "POST /profile",
            "POST /sync-excel-latest", "GET /api/key-usage-map",
        ],
        "excel_first_note": "Since v6.3: /process-files pre-seeds org, cost, EMD, deadline, turnover, experience, checklist from T247 Excel DB before calling AI. AI only fills what Excel doesn't have, reducing token usage per analysis.",
    }

# ══ TEST ════════════════════════════════════════════════════════════════════
@app.get("/test-ai")
def test_ai():
    """Quick single-key test (legacy)."""
    from ai_analyzer import get_api_key, call_gemini
    key = get_api_key()
    if not key:
        return {"status": "error", "message": "No API key configured"}
    try:
        result = call_gemini('Return this exact JSON: {"status":"ok"}', key, max_tokens=50, timeout=25)
        return {"status": "success", "gemini_response": result[:80]}
    except Exception as e:
        return {"status": "error", "error": str(e)[:200]}


@app.get("/test-ai-keys")
def test_ai_keys():
    """Ping every configured key with a tiny 5-token call.
    Returns live status per key — working / rate_limited / invalid / no_key."""
    import urllib.request, urllib.error, json as _json, time as _t
    from ai_analyzer import get_all_api_keys, GEMINI_MODELS, _is_key_cooling, _key_cooldown, _key_hash, _time_module

    PING_PROMPT = 'Reply with exactly: {"ok":true}'
    TEST_MODEL  = GEMINI_MODELS[0]   # first model in the active list

    keys = get_all_api_keys()
    if not keys:
        return {"keys": [], "summary": "No keys configured"}

    results = []
    for idx, key in enumerate(keys):
        masked = key[:8] + "…" + key[-4:]
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{TEST_MODEL}:generateContent"
        payload = _json.dumps({
            "contents": [{"parts": [{"text": PING_PROMPT}]}],
            "generationConfig": {"temperature": 0, "maxOutputTokens": 20}
        }).encode()
        req = urllib.request.Request(
            url, data=payload,
            headers={"Content-Type": "application/json", "x-goog-api-key": key}, method="POST"
        )
        # Check cooldown first — don't waste a ping on a cooling key
        cooling = _is_key_cooling(key)
        if cooling:
            h = _key_hash(key)
            remaining = max(0, int(_key_cooldown.get(h, 0) - _time_module.time()))
            results.append({
                "key_no": idx + 1,
                "masked": masked,
                "status": "in_cooldown",
                "error": f"All models 429 — cooling for {remaining//60}m {remaining%60}s more",
                "color": "amber",
            })
            continue

        t0 = _t.time()
        try:
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = _json.loads(resp.read())
                ms = int((_t.time() - t0) * 1000)
                results.append({
                    "key_no": idx + 1,
                    "masked": masked,
                    "status": "working",
                    "model": TEST_MODEL,
                    "latency_ms": ms,
                    "color": "green",
                })
        except urllib.error.HTTPError as e:
            ms = int((_t.time() - t0) * 1000)
            body = e.read().decode("utf-8", errors="ignore")[:120]
            if e.code == 429:
                status, color = "rate_limited", "amber"
            elif e.code in [400, 403]:
                status, color = "invalid_key", "red"
            elif e.code == 404:
                status, color = "model_unavailable", "amber"
            else:
                status, color = f"error_{e.code}", "red"
            results.append({
                "key_no": idx + 1,
                "masked": masked,
                "status": status,
                "error": body,
                "latency_ms": ms,
                "color": color,
            })
        except Exception as e:
            results.append({
                "key_no": idx + 1,
                "masked": masked,
                "status": "unreachable",
                "error": str(e)[:120],
                "color": "red",
            })

    working = sum(1 for r in results if r["status"] == "working")
    limited = sum(1 for r in results if r["status"] == "rate_limited")
    cooling = sum(1 for r in results if r["status"] == "in_cooldown")
    return {
        "keys": results,
        "total": len(results),
        "working": working,
        "rate_limited": limited,
        "in_cooldown": cooling,
        "summary": f"{working}/{len(results)} keys working"
            + (f", {limited} rate-limited" if limited else "")
            + (f", {cooling} in cooldown (60-min auto-reset)" if cooling else ""),
        "note": "Each ping uses ~5 Gemini tokens. Cooling keys skipped — they exhausted all models."
    }

def _auto_score_tender_v1(tender: dict) -> dict:
    """Rule-based bid/no-bid scoring from Nascent profile."""
    try:
        from nascent_checker import load_profile
        profile = load_profile() or {}
    except Exception:
        profile = {}

    rules = profile.get("bid_rules", {}) or {}
    preferred = [str(x).lower() for x in (rules.get("preferred_sectors", []) or []) if str(x).strip()]
    do_not_bid = [str(x).lower() for x in (rules.get("do_not_bid", []) or []) if str(x).strip()]
    conditional = [str(x).lower() for x in (rules.get("conditional", []) or []) if str(x).strip()]
    min_v = float(rules.get("min_project_value_cr", 0) or 0)
    max_v = float(rules.get("max_project_value_cr", 0) or 0)

    text_blob = " ".join([
        str(tender.get("brief", "") or ""),
        str(tender.get("org_name", "") or ""),
        str(tender.get("eligibility", "") or ""),
    ]).lower()
    value = float(tender.get("estimated_cost_cr", 0) or 0)
    score = 50
    reasons = []

    pref_hits = [k for k in preferred if k and k in text_blob]
    if pref_hits:
        score += min(25, len(pref_hits) * 8)
        reasons.append(f"sector match: {', '.join(pref_hits[:3])}")

    dnb_hits = [k for k in do_not_bid if k and k in text_blob]
    if dnb_hits:
        score -= min(40, len(dnb_hits) * 15)
        reasons.append(f"do-not-bid hit: {', '.join(dnb_hits[:3])}")

    cond_hits = [k for k in conditional if k and k in text_blob]
    if cond_hits:
        score -= min(15, len(cond_hits) * 6)
        reasons.append(f"conditional hit: {', '.join(cond_hits[:3])}")

    if value:
        if min_v and value < min_v:
            score -= 12
            reasons.append(f"value below min ({value} < {min_v} Cr)")
        if max_v and value > max_v:
            score -= 10
            reasons.append(f"value above max ({value} > {max_v} Cr)")

    score = max(0, min(100, int(round(score))))
    if score >= 65:
        verdict = "BID"
    elif score >= 45:
        verdict = "CONDITIONAL"
    else:
        verdict = "NO-BID"

    tender["win_probability"] = score
    tender["verdict"] = verdict
    tender["auto_scored"] = True
    tender["auto_scored_at"] = datetime.now().isoformat()
    tender["reason"] = "; ".join(reasons[:4]) or "Rule-based profile fit scoring"
    return tender

def _run_daily_digest_scheduler():
    """Generate email/whatsapp style digest daily at configured time."""
    _time.sleep(45)
    while not _bg_stop.is_set():
        try:
            cfg = load_config()
            enabled = bool(cfg.get("daily_digest_enabled", True))
            hour = int(cfg.get("daily_digest_hour", 9) or 9)
            minute = int(cfg.get("daily_digest_minute", 0) or 0)
            hour = max(0, min(23, hour))
            minute = max(0, min(59, minute))
            now = datetime.now()
            today_key = now.strftime("%Y-%m-%d")
            should_run = enabled and now.hour == hour and now.minute == minute
            already_done = _digest_state.get("last_generated_date") == today_key
            if should_run and not already_done:
                _build_daily_digest()
        except Exception as e:
            with _digest_lock:
                _digest_state["status"] = "error"
                _digest_state["error"] = str(e)
        _bg_stop.wait(55)

@app.post("/ops/daily-digest/generate")
def generate_daily_digest():
    try:
        digest = _build_daily_digest()
        return {"status": "success", **digest}
    except Exception as e:
        raise HTTPException(500, f"Digest generation failed: {e}")

@app.get("/ops/daily-digest")
def get_daily_digest():
    p = OUTPUT_DIR / "daily_digest_latest.json"
    if p.exists():
        try:
            data = json.loads(p.read_text(encoding="utf-8"))
            return {"status": "success", **data, "scheduler": dict(_digest_state)}
        except Exception:
            pass
    digest = _build_daily_digest()
    return {"status": "success", **digest, "scheduler": dict(_digest_state)}

@app.get("/ops/daily-digest.txt")
def download_daily_digest_text():
    p = OUTPUT_DIR / "daily_digest_latest.txt"
    if not p.exists():
        _build_daily_digest()
    return FileResponse(
        path=str(p),
        filename=f"daily_digest_{datetime.now().strftime('%Y%m%d')}.txt",
        media_type="text/plain",
    )

# ── TENDER UPDATE (alias for status) ─────────────────────────
@app.post("/tender/{t247_id}/update")
def update_tender_fields(t247_id: str, body: dict = Body(...)):
    with db_lock:
        db = load_db()
        t = db["tenders"].get(str(t247_id))
        if not t:
            raise HTTPException(404, "Tender not found")
        allowed = {"verdict","reason","status","notes","notes_internal","pipeline_stage",
                   "outcome","outcome_value","outcome_competitor","outcome_notes"}
        for k, v in body.items():
            if k in allowed:
                t[k] = v
        t["updated_at"] = datetime.now().isoformat()
        db["tenders"][str(t247_id)] = t
        save_db(db)
    return {"status": "ok", "t247_id": t247_id}


# ── VAULT (company documents) — one file per document, backed up to Drive ────
_VAULT_FILE = OUTPUT_DIR / "vault_index.json"
_VAULT_DIR = OUTPUT_DIR / "vault"
_vault_lock = threading.Lock()


def _vault_path(fid: str) -> Path:
    return _VAULT_DIR / f"{re.sub(r'[^0-9a-f-]', '', fid)}.bin"


def _load_vault() -> list:
    import persist
    with _vault_lock:
        persist.restore(_VAULT_FILE)
        try:
            items = json.loads(_VAULT_FILE.read_text(encoding="utf-8")) if _VAULT_FILE.exists() else []
        except Exception:
            items = []
        # one-time migration: old index kept the whole file as base64 inside the JSON
        moved = False
        for it in items:
            if it.get("b64"):
                _VAULT_DIR.mkdir(parents=True, exist_ok=True)
                _vault_path(it["id"]).write_bytes(base64.b64decode(it.pop("b64")))
                persist.backup(_vault_path(it["id"]), f"vault_{it['id']}.bin")
                moved = True
        if moved:
            _VAULT_FILE.write_text(json.dumps(items, indent=2), encoding="utf-8")
        return items


def _save_vault(vault: list):
    import persist
    with _vault_lock:
        _VAULT_FILE.parent.mkdir(exist_ok=True, parents=True)
        _VAULT_FILE.write_text(json.dumps([{k: v for k, v in f.items() if k != "b64"} for f in vault], indent=2), encoding="utf-8")
    persist.backup(_VAULT_FILE)


def _vault_add(name: str, data: bytes, category: str, mime: str, **extra) -> dict:
    import persist
    entry = {"id": str(uuid.uuid4()), "name": Path(name or "file").name, "category": category, "size": len(data),
             "uploaded_at": datetime.now().isoformat(), "mime": mime or "application/octet-stream", **extra}
    _VAULT_DIR.mkdir(parents=True, exist_ok=True)
    _vault_path(entry["id"]).write_bytes(data)
    persist.backup(_vault_path(entry["id"]), f"vault_{entry['id']}.bin")
    vault = _load_vault()
    vault.append(entry)
    _save_vault(vault)
    return entry


def _vault_bytes(fid: str) -> bytes:
    import persist
    p = _vault_path(fid)
    persist.restore(p, f"vault_{fid}.bin")
    return p.read_bytes() if p.exists() else b""


@app.get("/vault/list")
def vault_list(category: str = "", t247_id: str = ""):
    files = _load_vault()
    if category:
        files = [f for f in files if f.get("category") == category]
    if t247_id:
        files = [f for f in files if str(f.get("t247_id", "")) == str(t247_id)]
    return {"files": files}


@app.post("/vault/upload")
async def vault_upload(file: UploadFile = File(...), category: str = "general", t247_id: str = ""):
    data = await file.read()
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File too large (max 50MB)")
    extra = {"t247_id": t247_id} if t247_id else {}
    entry = await asyncio.to_thread(_vault_add, file.filename, data, category, file.content_type, **extra)
    return {"status": "ok", "file": entry}


@app.delete("/vault/delete/{file_id}")
def vault_delete(file_id: str):
    vault = _load_vault()
    before = len(vault)
    vault = [f for f in vault if f.get("id") != file_id]
    _save_vault(vault)
    try:
        _vault_path(file_id).unlink(missing_ok=True)
    except Exception:
        pass
    return {"status": "ok", "deleted": before - len(vault)}


@app.get("/vault/download/{file_id}")
def vault_download(file_id: str):
    from fastapi.responses import Response
    f = next((x for x in _load_vault() if x.get("id") == file_id), None)
    data = _vault_bytes(file_id) if f else b""
    if not f or not data:
        raise HTTPException(404, "File not found")
    return Response(content=data, media_type=f.get("mime", "application/octet-stream"),
                    headers={"Content-Disposition": f'attachment; filename="{f["name"]}"'})


# ── POST-AWARD MILESTONES ─────────────────────────────────────
@app.get("/post-award/{t247_id}/milestones")
def get_milestones(t247_id: str):
    with db_lock:
        db = load_db()
        t = db["tenders"].get(str(t247_id), {})
    return {"milestones": t.get("milestones", []), "invoices": t.get("invoices", [])}

@app.get("/milestones/{t247_id}")
def get_milestones_alias(t247_id: str):
    return get_milestones(t247_id)

@app.post("/post-award/{t247_id}/milestones")
def add_milestone(t247_id: str, body: dict = Body(...)):
    with db_lock:
        db = load_db()
        t = db["tenders"].get(str(t247_id))
        if not t:
            raise HTTPException(404, "Tender not found")
        ms = t.get("milestones", [])
        new_ms = {
            "id": str(uuid.uuid4())[:8],
            "name": body.get("name", "Milestone"),
            "due_date": body.get("due_date", ""),
            "value_pct": body.get("value_pct", 0),
            "status": body.get("status", "Pending"),
            "notes": body.get("notes", ""),
            "created_at": datetime.now().isoformat(),
        }
        ms.append(new_ms)
        t["milestones"] = ms
        db["tenders"][str(t247_id)] = t
        save_db(db)
    return {"status": "ok", "milestone": new_ms}

@app.post("/post-award/{t247_id}/milestones/setup")
def setup_milestones(t247_id: str, body: dict = Body(...)):
    with db_lock:
        db = load_db()
        t = db["tenders"].get(str(t247_id))
        if not t:
            raise HTTPException(404, "Tender not found")
        t["milestones"] = body.get("milestones", [])
        db["tenders"][str(t247_id)] = t
        save_db(db)
    return {"status": "ok", "count": len(t["milestones"])}

@app.post("/milestones/{t247_id}/setup")
def setup_milestones_alias(t247_id: str, body: dict = Body(default={})):
    return setup_milestones(t247_id, {"milestones": body.get("milestones", [])})

@app.patch("/post-award/{t247_id}/milestones/{mid}")
def update_milestone(t247_id: str, mid: str, body: dict = Body(...)):
    with db_lock:
        db = load_db()
        t = db["tenders"].get(str(t247_id))
        if not t:
            raise HTTPException(404, "Tender not found")
        for ms in t.get("milestones", []):
            if ms.get("id") == mid:
                ms.update({k: v for k, v in body.items()})
                ms["updated_at"] = datetime.now().isoformat()
                break
        db["tenders"][str(t247_id)] = t
        save_db(db)
    return {"status": "ok"}

@app.post("/milestones/{t247_id}/{mid}/done")
def mark_milestone_done_alias(t247_id: str, mid: str):
    return update_milestone(t247_id, mid, {"status": "Done"})

@app.post("/post-award/{t247_id}/invoice")
def add_invoice(t247_id: str, body: dict = Body(...)):
    with db_lock:
        db = load_db()
        t = db["tenders"].get(str(t247_id))
        if not t:
            raise HTTPException(404, "Tender not found")
        invoices = t.get("invoices", [])
        inv = {
            "id": str(uuid.uuid4())[:8],
            "invoice_no": body.get("invoice_no", ""),
            "amount": body.get("amount", 0),
            "date": body.get("date", ""),
            "status": body.get("status", "Raised"),
            "milestone_id": body.get("milestone_id", ""),
            "created_at": datetime.now().isoformat(),
        }
        invoices.append(inv)
        t["invoices"] = invoices
        db["tenders"][str(t247_id)] = t
        save_db(db)
    return {"status": "ok", "invoice": inv}

@app.post("/tender/{t247_id}/invoice")
def add_invoice_alias(t247_id: str, body: dict = Body(...)):
    return add_invoice(t247_id, body)

@app.post("/post-award/{t247_id}/{doc_type}")
def post_award_doc(t247_id: str, doc_type: str, body: dict = Body(...)):
    """Generic post-award doc save (amc, extension, etc.)"""
    with db_lock:
        db = load_db()
        t = db["tenders"].get(str(t247_id))
        if not t:
            raise HTTPException(404, "Tender not found")
        t[f"pa_{doc_type}"] = body
        t[f"pa_{doc_type}_updated"] = datetime.now().isoformat()
        db["tenders"][str(t247_id)] = t
        save_db(db)
    return {"status": "ok", "type": doc_type}

@app.post("/tender/{t247_id}/letter/{doc_type}")
def post_award_doc_alias(t247_id: str, doc_type: str, body: dict = Body(default={})):
    if not body:
        body = {"generated_at": datetime.now().isoformat()}
    return post_award_doc(t247_id, doc_type, body)


# ══════════════════════════════════════════════════════════════════════════════
# v8.1 — DOC PREVIEW + AI-EDIT + LOCAL DOWNLOAD + VERSIONS + RISK + COMPLIANCE
# ══════════════════════════════════════════════════════════════════════════════

def _locate_tender_docx(t247_id: str) -> Path:
    """Find latest BidNoBid_*.docx for given tender id; fallback to report_file field."""
    tender = get_tender(t247_id) or {}
    rf = tender.get("report_file")
    if rf:
        p = (OUTPUT_DIR / Path(rf).name)
        if p.exists():
            return p
    candidates = list(OUTPUT_DIR.glob(f"BidNoBid_*{t247_id}*.docx"))
    if not candidates:
        candidates = sorted(OUTPUT_DIR.glob("BidNoBid_*.docx"),
                            key=lambda f: f.stat().st_mtime, reverse=True)
        if tender.get("tender_no"):
            tn = re.sub(r'[^\w\-]', '_', str(tender.get("tender_no")))[:50]
            matched = [p for p in candidates if tn in p.stem]
            if matched:
                return matched[0]
    if candidates:
        return candidates[0]
    raise HTTPException(404, f"No report found for {t247_id}. Run Analyse first.")


@app.get("/tender/{t247_id}/doc-html")
def tender_doc_html(t247_id: str):
    """Render current report docx as HTML for in-browser preview."""
    if not DOC_EDITOR_AVAILABLE:
        raise HTTPException(500, "doc_editor not available")
    docx_path = _locate_tender_docx(t247_id)
    html = doc_editor.docx_to_html(docx_path)
    return {"status": "ok", "html": html, "filename": docx_path.name,
            "modified": datetime.fromtimestamp(docx_path.stat().st_mtime).isoformat(),
            "size_kb": round(docx_path.stat().st_size / 1024, 1)}


@app.post("/tender/{t247_id}/ai-edit")
def tender_ai_edit(t247_id: str, body: dict = Body(...)):
    """Apply chatbot instruction to current doc HTML. Returns edited HTML (not saved)."""
    if not DOC_EDITOR_AVAILABLE:
        raise HTTPException(500, "doc_editor not available")
    html = (body.get("html") or "").strip()
    instruction = (body.get("instruction") or "").strip()
    if not instruction:
        raise HTTPException(400, "instruction required")
    if not html:
        docx_path = _locate_tender_docx(t247_id)
        html = doc_editor.docx_to_html(docx_path)
    result = doc_editor.ai_edit_html(html, instruction)
    if "error" in result:
        raise HTTPException(502, result["error"])
    return {"status": "ok", "html": result["html"], "chars": result["chars"]}


@app.post("/tender/{t247_id}/doc-save")
def tender_doc_save(t247_id: str, body: dict = Body(...)):
    """Save HTML back to docx. Creates a version snapshot first."""
    if not DOC_EDITOR_AVAILABLE:
        raise HTTPException(500, "doc_editor not available")
    html = body.get("html") or ""
    note = body.get("note") or "manual edit"
    if len(html) < 20:
        raise HTTPException(400, "HTML content empty")
    docx_path = _locate_tender_docx(t247_id)
    try:
        doc_editor.snapshot_version(docx_path, note="auto-snapshot before save")
    except Exception as e:
        print(f"[doc-save] snapshot skipped: {e}")
    try:
        doc_editor.html_to_docx(html, docx_path)
    except Exception as e:
        raise HTTPException(500, f"Save failed: {e}")
    import base64
    b64 = base64.b64encode(docx_path.read_bytes()).decode()
    return {"status": "ok", "filename": docx_path.name,
            "size_kb": round(docx_path.stat().st_size / 1024, 1),
            "doc_b64": b64, "note": note,
            "saved_at": datetime.now().isoformat()}


@app.get("/tender/{t247_id}/analysis-doc-download")
def tender_doc_download_local(t247_id: str):
    """Download analysis report — regenerates from saved tender data if file not on disk."""
    try:
        docx_path = _locate_tender_docx(t247_id)
        return FileResponse(
            path=str(docx_path),
            filename=docx_path.name,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    except HTTPException:
        pass
    tender = get_tender(t247_id)
    if not tender:
        raise HTTPException(404, "Tender not found — run Analyse first.")
    if not tender.get("bid_no_bid_done"):
        raise HTTPException(404, "No analysis found for this tender — run Analyse first.")
    try:
        fname, out_path = _analysis_report({**tender, "t247_id": t247_id})
        return FileResponse(
            path=out_path,
            filename=fname,
            media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document"
        )
    except Exception as e:
        raise HTTPException(500, f"Report regeneration failed: {str(e)[:200]}")


@app.get("/tender/{t247_id}/doc-versions")
def tender_doc_versions(t247_id: str):
    if not DOC_EDITOR_AVAILABLE:
        raise HTTPException(500, "doc_editor not available")
    docx_path = _locate_tender_docx(t247_id)
    return {"status": "ok", "filename": docx_path.name,
            "versions": doc_editor.list_versions(docx_path)}


@app.post("/tender/{t247_id}/doc-restore/{version_id}")
def tender_doc_restore(t247_id: str, version_id: str):
    if not DOC_EDITOR_AVAILABLE:
        raise HTTPException(500, "doc_editor not available")
    docx_path = _locate_tender_docx(t247_id)
    result = doc_editor.restore_version(docx_path, version_id)
    if "error" in result:
        raise HTTPException(404, result["error"])
    return {"status": "ok", **result}


@app.get("/tender/{t247_id}/risk-score")
def tender_risk_score(t247_id: str):
    if not DOC_EDITOR_AVAILABLE:
        raise HTTPException(500, "doc_editor not available")
    tender = get_tender(t247_id)
    if not tender:
        raise HTTPException(404, "Tender not found")
    return {"status": "ok", **doc_editor.compute_risk_score(tender)}


@app.get("/tender/{t247_id}/compliance-matrix")
def tender_compliance_matrix(t247_id: str):
    if not DOC_EDITOR_AVAILABLE:
        raise HTTPException(500, "doc_editor not available")
    tender = get_tender(t247_id)
    if not tender:
        raise HTTPException(404, "Tender not found")
    matrix = doc_editor.build_compliance_matrix(tender)
    covered = sum(1 for m in matrix if m.get("color") == "GREEN")
    partial = sum(1 for m in matrix if m.get("color") == "AMBER")
    gap     = sum(1 for m in matrix if m.get("color") == "RED")
    return {"status": "ok", "total": len(matrix), "covered": covered,
            "partial": partial, "gap": gap, "matrix": matrix}


@app.get("/platform/api-pool-stats")
def api_pool_stats():
    """Observability for key-pool + analyst slots."""
    if not API_POOL_AVAILABLE:
        return {"status": "unavailable"}
    try:
        refresh_pool()
        return {
            "status": "ok",
            "slots": get_slots().snapshot(),
            "keys": get_pool().stats(),
        }
    except Exception as e:
        return {"status": "error", "error": str(e)}


@app.get("/platform/analyst-capacity")
def analyst_capacity():
    """Quick sanity check — how many analysts can run today?"""
    if not API_POOL_AVAILABLE:
        return {"status": "unavailable", "hint": "core.api_pool import failed"}
    refresh_pool()
    stats = get_pool().stats()
    slots = get_slots().snapshot()
    total_rpd = sum(max(0, 1400 - s.get("rpd_used", 0)) for s in stats)  # 1400 cap per key
    per_tender_calls = 9  # 9 segments
    max_today = max(0, int(total_rpd / per_tender_calls))
    return {
        "status": "ok",
        "api_keys_configured": len(stats),
        "concurrent_slots": slots.get("max"),
        "active_now": slots.get("active"),
        "completed_today": slots.get("completed_today"),
        "theoretical_daily_capacity": max_today,
        "recommendation": "Add more GEMINI_API_KEY_2..5 env vars to increase throughput"
            if len(stats) < 3 else "Capacity is sufficient for 10+ tenders/day.",
    }


# ── URL compatibility aliases ────────────────────────────────────────────────

@app.post("/merge-pdf/{t247_id}")
def merge_pdf_url_alias(t247_id: str):
    """Frontend calls /merge-pdf/{id} — route to /tender/{id}/merge-pdf"""
    return merge_submission_pdf(t247_id)

@app.get("/risk-scan/{t247_id}")
def risk_scan_url_alias(t247_id: str):
    """Frontend calls /risk-scan/{id} — route to /tender/{id}/risk-score"""
    return tender_risk_score(t247_id)

@app.post("/setup-milestones/{t247_id}")
def setup_milestones_url_alias(t247_id: str, body: dict = Body(default={})):
    """Frontend calls /setup-milestones/{id} — route to /milestones/{id}/setup"""
    return setup_milestones_alias(t247_id, body)

@app.post("/restore-tender/{t247_id}")
def restore_tender_url_alias(t247_id: str):
    """Frontend calls /restore-tender/{id} — route to /tender/{id}/restore"""
    return restore_tender(t247_id)

@app.post("/generate-letter/{doc_type}")
def generate_letter_url_alias(doc_type: str, t247_id: str = ""):
    """Frontend calls /generate-letter/{type}?t247_id={id} — route to /tender/{id}/letter/{type}"""
    if not t247_id:
        raise HTTPException(400, "t247_id required")
    body = {"generated_at": datetime.now().isoformat()}
    return post_award_doc(t247_id, doc_type, body)

@app.post("/generate-invoice")
def generate_invoice_wrapper(body: dict = Body(...)):
    """Frontend calls /generate-invoice with {t247_id, description, amount} in body"""
    t247_id = body.get("t247_id", "")
    if not t247_id:
        raise HTTPException(400, "t247_id required")
    return add_invoice(t247_id, body)

@app.get("/boq-search")
def boq_search(q: str = ""):
    """Search BOQ items across all tenders by keyword"""
    q_lower = q.lower().strip()
    if len(q_lower) < 2:
        return {"results": []}
    db = load_db()
    results = []
    seen = set()
    for tid, tender in db.get("tenders", {}).items():
        boq = tender.get("boq", {})
        for item in boq.get("items", []):
            name = str(item.get("item", item.get("name", ""))).lower()
            if q_lower in name:
                key = name
                if key not in seen:
                    seen.add(key)
                    results.append({
                        "item": item.get("item", item.get("name", "")),
                        "category": item.get("category", ""),
                        "unit": item.get("unit", ""),
                        "min_price": item.get("unit_cost", item.get("min_price", "")),
                        "max_price": item.get("max_price", ""),
                        "avg_price": item.get("unit_cost", item.get("avg_price", "")),
                        "last_updated": tender.get("last_analysed", ""),
                    })
                    if len(results) >= 50:
                        break
        if len(results) >= 50:
            break
    return {"results": results}

# ══ FULL ANALYTICS ═══════════════════════════════════════════════════════════
@app.get("/analytics/full")
def get_full_analytics():
    """Comprehensive analytics: sector, state, value range, monthly trend, win rate."""
    from collections import defaultdict, Counter
    db = load_db()
    tenders = list(db.get("tenders", {}).values())
    today_d = datetime.now().date()
    verdict_dist: Counter = Counter()
    state_dist: Counter = Counter()
    sector_dist = defaultdict(lambda: {"total": 0, "bid": 0, "won": 0, "cr": 0.0})
    vrange = {"<1Cr": 0, "1-5Cr": 0, "5-25Cr": 0, "25-100Cr": 0, ">100Cr": 0}
    monthly: Counter = Counter()
    won = lost = submitted = awaiting = 0
    cr_won = cr_pipeline = cr_submitted = 0.0
    competitors: Counter = Counter()

    SECTOR_KW = [
        ("GIS/Geospatial", ["gis","geospatial","geographic information","cadastral","mapping solution","remote sensing","survey and mapping"]),
        ("Smart City", ["smart city","smart cities","intelligent city","city surveillance","iccc"]),
        ("eGovernance", ["e-governance","egov","digital governance","e-gov","citizen portal","government portal","nic","diksha","digi"]),
        ("Mobile App", ["mobile app","android app","ios app","mobile application","flutter"]),
        ("Web Portal", ["web portal","web application","website","online portal","web-based"]),
        ("ERP/Software", ["erp","enterprise resource","software development","it project","application development"]),
        ("Data/Analytics", ["data analytics","dashboard","business intelligence","data platform","analytics portal"]),
        ("Survey/Mapping", ["survey","field data","drone survey","lidar","topographic","photogrammetry"]),
        ("IT Infrastructure", ["server","networking","datacenter","cloud hosting","noc","it infrastructure"]),
    ]

    for t in tenders:
        brief = (t.get("brief", "") or "").lower()
        loc = str(t.get("location", "") or "").strip()
        v = str(t.get("verdict", "") or "").upper()
        if v.startswith("{"):
            try: v = json.loads(v).get("verdict", "") or ""
            except Exception: v = ""
        status = str(t.get("status", "") or "")
        outcome = str(t.get("outcome", "") or "").lower()
        val = float(t.get("estimated_cost_cr", 0) or 0)
        imp = str(t.get("imported_at", "") or "")

        verdict_dist[v or "UNKNOWN"] += 1
        state = loc.split(",")[-1].strip() if "," in loc else loc
        if state: state_dist[state] += 1

        if val < 1: vrange["<1Cr"] += 1
        elif val < 5: vrange["1-5Cr"] += 1
        elif val < 25: vrange["5-25Cr"] += 1
        elif val < 100: vrange["25-100Cr"] += 1
        else: vrange[">100Cr"] += 1

        if imp and len(imp) >= 7:
            monthly[imp[:7]] += 1

        if outcome == "won":
            won += 1; cr_won += val
        elif outcome == "lost":
            lost += 1
        elif status in ("Submitted", "Under Evaluation"):
            submitted += 1; cr_submitted += val
        elif status not in ("Won", "Lost", "No-Bid", "Skipped") and v in ("BID", "CONDITIONAL"):
            cr_pipeline += val

        comp = str(t.get("outcome_competitor", "") or "").strip()
        if comp: competitors[comp] += 1

        assigned = False
        for sector, kws in SECTOR_KW:
            if any(kw in brief for kw in kws):
                sector_dist[sector]["total"] += 1
                if v in ("BID", "CONDITIONAL"): sector_dist[sector]["bid"] += 1
                if outcome == "won": sector_dist[sector]["won"] += 1
                sector_dist[sector]["cr"] = round(sector_dist[sector]["cr"] + val, 2)
                assigned = True; break
        if not assigned:
            sector_dist["Other"]["total"] += 1

    total_done = won + lost
    win_rate = round(won / total_done * 100, 1) if total_done else 0
    sorted_monthly = dict(sorted(monthly.items())[-13:])

    return {
        "total": len(tenders),
        "verdict_distribution": dict(verdict_dist),
        "state_distribution": dict(state_dist.most_common(20)),
        "sector_breakdown": {k: v for k, v in sector_dist.items() if v["total"] > 0},
        "value_range_distribution": vrange,
        "monthly_imports": sorted_monthly,
        "win_stats": {
            "won": won, "lost": lost, "submitted": submitted,
            "win_rate_pct": win_rate,
            "cr_won": round(cr_won, 2),
            "cr_pipeline": round(cr_pipeline, 2),
            "cr_submitted": round(cr_submitted, 2),
        },
        "top_competitors": dict(competitors.most_common(10)),
        "gem_count": sum(1 for t in tenders if t.get("is_gem")),
    }

# ══ COMPLIANCE ALERTS ════════════════════════════════════════════════════════
@app.get("/compliance/alerts")
def get_compliance_alerts():
    """All cert / POA / doc expiry alerts from profile."""
    try:
        profile = json.loads(Path(PROFILE_PATH).read_text(encoding="utf-8"))
    except Exception:
        profile = {}
    today_d = datetime.now().date()
    alerts = []

    def _check(name: str, date_str: str, category: str, warn_days: int = 90):
        if not str(date_str or "").strip(): return
        for fmt in ["%d-%b-%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%b %Y", "%B %Y"]:
            try:
                exp = datetime.strptime(str(date_str).strip().replace("'", ""), fmt).date()
                dl = (exp - today_d).days
                urgency = "CRITICAL" if dl <= 30 else "WARNING" if dl <= warn_days else "OK"
                alerts.append({"item": name, "category": category, "expiry": str(exp), "days_left": dl, "urgency": urgency})
                return
            except Exception: continue

    co = profile.get("company", {}) or {}
    certs = profile.get("certifications", {}) or {}
    fin = profile.get("finance", {}) or {}

    # POA
    poa = str(co.get("poa_validity", "") or "")
    if poa and "-" in poa:
        _check(f"POA — {(co.get('signatory') or {}).get('name', 'Authorised signatory')}", poa.split("-")[-1].strip(), "Authorization", 120)

    # Certificates
    for key, label in [("cmmi","CMMI Level 3"), ("iso_9001","ISO 9001:2015"),
                        ("iso_27001","ISO 27001:2022"), ("iso_20000","ISO 20000-1:2018")]:
        c = certs.get(key) or {}
        if isinstance(c, dict) and c.get("valid_to"):
            _check(f"{label} Certificate", c["valid_to"], "Certification", 90)

    # Udyam annual self-declaration
    yr = today_d.year
    yr_end = datetime(yr, 3, 31).date()
    if yr_end < today_d: yr_end = datetime(yr + 1, 3, 31).date()
    dl_ud = (yr_end - today_d).days
    alerts.append({"item": "Udyam Annual Self-Declaration", "category": "MSME",
                   "expiry": str(yr_end), "days_left": dl_ud,
                   "urgency": "CRITICAL" if dl_ud <= 30 else "WARNING" if dl_ud <= 90 else "OK",
                   "note": "Annual self-declaration required at Udyam portal before year-end"})

    # CA certificate / Solvency (if present)
    if fin.get("ca_udin_2024_25"):
        alerts.append({"item": "CA Solvency Certificate (2024-25)", "category": "Financial",
                       "expiry": "2026-03-31", "days_left": (datetime(2026, 3, 31).date() - today_d).days,
                       "urgency": "WARNING", "note": "Renew annually from CA"})

    # EMD-related: check pending tenders with upcoming deadlines
    try:
        deadline_alerts = get_deadline_alerts()
        urgent_emd = [a for a in deadline_alerts if a.get("emd") and a.get("days_left", 999) <= 5]
        for ua in urgent_emd[:5]:
            alerts.append({"item": f"EMD/BG — {ua.get('t247_id','')} {ua.get('brief','')[:40]}",
                           "category": "Tender", "expiry": ua.get("deadline",""),
                           "days_left": ua.get("days_left", 0), "urgency": "CRITICAL"})
    except Exception: pass

    order = {"CRITICAL": 0, "WARNING": 1, "OK": 2}
    alerts.sort(key=lambda x: (order.get(x.get("urgency","OK"), 3), x.get("days_left", 999)))
    return {
        "alerts": alerts,
        "critical": sum(1 for a in alerts if a.get("urgency") == "CRITICAL"),
        "warnings": sum(1 for a in alerts if a.get("urgency") == "WARNING"),
        "ok": sum(1 for a in alerts if a.get("urgency") == "OK"),
    }

# ══ CONSORTIUM MANAGEMENT ════════════════════════════════════════════════════
CONSORTIUM_FILE = OUTPUT_DIR / "consortium.json"

def _load_consortium() -> dict:
    __import__("persist").restore(CONSORTIUM_FILE)
    if CONSORTIUM_FILE.exists():
        try: return json.loads(CONSORTIUM_FILE.read_text(encoding="utf-8"))
        except Exception: pass
    return {"partners": [], "jvs": []}

def _save_consortium(data: dict):
    import persist
    CONSORTIUM_FILE.write_text(json.dumps(data, indent=2, default=str), encoding="utf-8")
    persist.backup(CONSORTIUM_FILE)

@app.get("/consortium")
def get_consortium():
    return _load_consortium()

@app.post("/consortium/partner")
def add_consortium_partner(data: dict = Body(...)):
    c = _load_consortium()
    p = {"id": str(uuid.uuid4())[:8], "name": data.get("name",""), "type": data.get("type","Associate"),
         "pan": data.get("pan",""), "gstin": data.get("gstin",""), "turnover_cr": data.get("turnover_cr",0),
         "employees": data.get("employees",0), "experience": data.get("experience",""),
         "certifications": data.get("certifications",""), "state": data.get("state",""),
         "contact_name": data.get("contact_name",""), "contact_email": data.get("contact_email",""),
         "contact_phone": data.get("contact_phone",""), "added_at": datetime.now().isoformat()}
    c["partners"].append(p)
    _save_consortium(c)
    return {"status": "added", "partner": p}

@app.put("/consortium/partner/{pid}")
def update_consortium_partner(pid: str, data: dict = Body(...)):
    c = _load_consortium()
    for p in c["partners"]:
        if p.get("id") == pid:
            p.update({k: v for k, v in data.items() if k != "id"})
            break
    _save_consortium(c)
    return {"status": "updated"}

@app.delete("/consortium/partner/{pid}")
def delete_consortium_partner(pid: str):
    c = _load_consortium()
    c["partners"] = [p for p in c["partners"] if p.get("id") != pid]
    _save_consortium(c)
    return {"status": "deleted"}

@app.post("/consortium/jv")
def create_jv(data: dict = Body(...)):
    c = _load_consortium()
    jv = {"id": str(uuid.uuid4())[:8], "tender_id": data.get("tender_id",""),
          "jv_name": data.get("jv_name",""), "lead_firm": data.get("lead_firm","Nascent Info Technologies Pvt. Ltd."),
          "partners": data.get("partners",[]), "nascent_share_pct": data.get("nascent_share_pct",51),
          "jv_value_cr": data.get("jv_value_cr",0), "status": "Draft",
          "notes": data.get("notes",""), "created_at": datetime.now().isoformat()}
    c["jvs"].append(jv)
    _save_consortium(c)
    return {"status": "created", "jv": jv}

@app.delete("/consortium/jv/{jvid}")
def delete_jv(jvid: str):
    c = _load_consortium()
    c["jvs"] = [j for j in c["jvs"] if j.get("id") != jvid]
    _save_consortium(c)
    return {"status": "deleted"}

# ══ PORTAL LINKS ═════════════════════════════════════════════════════════════
@app.get("/portals")
def get_portal_links():
    """All Indian procurement portals with metadata."""
    return {"portals": [
        {"name":"GeM — Government eMarketplace","url":"https://gem.gov.in","type":"Central","tag":"PRIMARY","desc":"Central Govt marketplace — Bids, Custom Bids, Reverse Auction","icon":"🏛"},
        {"name":"CPPP eProcure","url":"https://eprocure.gov.in/eprocure/app","type":"Central","tag":"PRIMARY","desc":"Central Public Procurement Portal — NIT / RFP downloads","icon":"📋"},
        {"name":"NIC eProcurement","url":"https://eprocurement.gov.in","type":"Central","tag":"PORTAL","desc":"NIC eProcurement gateway — 30+ state portals connected","icon":"🔗"},
        {"name":"Tender247","url":"https://www.tender247.com","type":"Aggregator","tag":"MANUAL","desc":"Download the Excel export and upload it via Import Excel","icon":"⚡"},
        {"name":"BidAssist","url":"https://www.bidassist.com","type":"Aggregator","tag":"ALT","desc":"Cross-validation aggregator — compare missed tenders","icon":"🔍"},
        {"name":"TenderTiger","url":"https://www.tendertiger.com","type":"Aggregator","tag":"ALT","desc":"Alternative aggregator with email alerts","icon":"🐯"},
        {"name":"GeM Seller Dashboard","url":"https://seller.gem.gov.in","type":"GeM","tag":"OPS","desc":"Nascent seller catalog, bid submissions, order management","icon":"🛒"},
        {"name":"NSIC Tenders","url":"https://www.nsic.co.in/Tender.aspx","type":"MSME","tag":"MSME","desc":"NSIC Rate Contracts — MSME reserved items","icon":"🏭"},
        {"name":"MSME Sambandh","url":"https://msme.gov.in/msme-sambandh","type":"MSME","tag":"MSME","desc":"25% MSME procurement mandate compliance tracker","icon":"📊"},
        {"name":"Udyam Registration","url":"https://udyamregistration.gov.in","type":"MSME","tag":"COMPLIANCE","desc":"Annual self-declaration, cert download, verify status","icon":"📜"},
        {"name":"Smart Cities Mission Tenders","url":"https://smartcities.gov.in/tenders","type":"Sector","tag":"TARGET","desc":"Smart City SPV tenders — Nascent's core domain","icon":"🏙"},
        {"name":"MeitY Tenders","url":"https://www.meity.gov.in/tenders-public-notices","type":"Sector","tag":"TARGET","desc":"Ministry of Electronics & IT — IT/GIS/eGov projects","icon":"💻"},
        {"name":"NIC Tenders","url":"https://www.nic.in/tenders","type":"Sector","tag":"TARGET","desc":"NIC digitization and eGovernance projects","icon":"🖥"},
        {"name":"Gujarat eProcurement","url":"https://tender.nprocure.com","type":"State","tag":"STATE","desc":"Gujarat state tenders — primary market state","icon":"🏛"},
        {"name":"Maharashtra Mahatenders","url":"https://mahatenders.gov.in","type":"State","tag":"STATE","desc":"Maharashtra state portal — PCMC, NMMC, state depts","icon":"🏛"},
        {"name":"Rajasthan eProcurement","url":"https://eproc.rajasthan.gov.in","type":"State","tag":"STATE","desc":"Rajasthan state tender portal","icon":"🏛"},
        {"name":"UP eProcurement","url":"https://etender.up.nic.in","type":"State","tag":"STATE","desc":"Uttar Pradesh state tender portal","icon":"🏛"},
        {"name":"GFR 2017 (PDF)","url":"https://doe.gov.in/sites/default/files/GFR2017.pdf","type":"Reference","tag":"LAW","desc":"General Financial Rules — key procurement law","icon":"📖"},
        {"name":"DPIIT MSME Circular","url":"https://dipp.gov.in","type":"Reference","tag":"LAW","desc":"DPIIT MSME startup procurement policy","icon":"📑"},
        {"name":"CVC Procurement Guidelines","url":"https://cvc.gov.in","type":"Reference","tag":"LAW","desc":"CVC guidelines on transparency, tech neutrality","icon":"⚖"},
    ]}

# ══ TENDER ACTIVITY LOG ═══════════════════════════════════════════════════════
@app.get("/tender/{t247_id}/activity")
def get_activity_log(t247_id: str):
    t = get_tender(t247_id)
    return {"log": t.get("activity_log", []), "t247_id": t247_id}

@app.post("/tender/{t247_id}/activity")
def add_activity(t247_id: str, data: dict = Body(...)):
    db = load_db()
    t = db.get("tenders", {}).get(t247_id)
    if not t: raise HTTPException(404, "Tender not found")
    log = t.get("activity_log", [])
    entry = {"ts": datetime.now().isoformat(), "user": data.get("user","Team"),
             "type": data.get("type","note"), "note": data.get("note","")[:500]}
    log.append(entry)
    t["activity_log"] = log[-100:]
    db["tenders"][t247_id] = t
    save_db(db)
    return {"status": "saved", "entry": entry}

# ══ GEM MODULE ═══════════════════════════════════════════════════════════════
@app.get("/gem/tenders")
def get_gem_tenders():
    db = load_db()
    gem = [t for t in db.get("tenders", {}).values() if t.get("is_gem")]
    bid_count = sum(1 for t in gem if t.get("verdict","").upper() in ("BID","CONDITIONAL"))
    total_cr = round(sum(float(t.get("estimated_cost_cr",0) or 0) for t in gem), 2)
    return {"tenders": gem, "total": len(gem), "bid_count": bid_count, "total_cr": total_cr}

# ══ FINANCIAL PIPELINE ═══════════════════════════════════════════════════════
@app.get("/analytics/financial-pipeline")
def get_financial_pipeline():
    db = load_db()
    tenders = list(db.get("tenders", {}).values())
    def _grp(lst): return {"count": len(lst), "value_cr": round(sum(float(t.get("estimated_cost_cr",0) or 0) for t in lst),2)}
    won   = [t for t in tenders if t.get("outcome","").lower()=="won" or t.get("status","")=="Won"]
    sub   = [t for t in tenders if t.get("status","") in ("Submitted","Under Evaluation")]
    pipe  = [t for t in tenders if t.get("verdict","").upper() in ("BID","CONDITIONAL") and t.get("status","") not in ("Submitted","Won","Lost","No-Bid","Skipped","Not Interested")]
    nobid = [t for t in tenders if t.get("verdict","").upper()=="NO-BID" or t.get("status","")=="No-Bid"]
    return {
        "order_book": _grp(won),
        "submitted_awaiting": _grp(sub),
        "active_pipeline": _grp(pipe),
        "excluded_no_bid": _grp(nobid),
        "total_opportunities_cr": round(sum(float(t.get("estimated_cost_cr",0) or 0) for t in pipe+sub), 2),
        "won_list": [{"t247_id":t.get("t247_id"),"brief":t.get("brief","")[:60],"value_cr":t.get("estimated_cost_cr",0),"won_at":t.get("outcome_date","")} for t in won[-10:]],
        "submitted_list": [{"t247_id":t.get("t247_id"),"brief":t.get("brief","")[:60],"value_cr":t.get("estimated_cost_cr",0),"deadline":t.get("deadline","")} for t in sub],
    }

# ══ COMPETITOR INTELLIGENCE ═══════════════════════════════════════════════════
@app.get("/analytics/competitors")
def get_competitor_intel():
    from collections import Counter, defaultdict
    db = load_db()
    tenders = list(db.get("tenders", {}).values())
    comp_stats = defaultdict(lambda: {"encounters": 0, "we_won": 0, "they_won": 0, "tenders": []})
    for t in tenders:
        comp = str(t.get("outcome_competitor","") or "").strip()
        if not comp: continue
        cs = comp_stats[comp]
        cs["encounters"] += 1
        outcome = str(t.get("outcome","") or "").lower()
        if outcome == "won": cs["we_won"] += 1
        elif outcome == "lost": cs["they_won"] += 1
        cs["tenders"].append({"t247_id": t.get("t247_id"), "brief": t.get("brief","")[:50], "outcome": outcome})
    result = []
    for name, data in sorted(comp_stats.items(), key=lambda x: -x[1]["encounters"]):
        result.append({"competitor": name, **data, "win_rate_vs": round(data["we_won"]/data["encounters"]*100,0) if data["encounters"] else 0})
    return {"competitors": result, "total_tracked": len(result)}

# ══ SECTOR & STATE ANALYTICS ══════════════════════════════════════════════════
@app.get("/analytics/sector")
def get_sector_analytics():
    r = get_full_analytics()
    return {"sector_breakdown": r["sector_breakdown"], "verdict_distribution": r["verdict_distribution"]}

@app.get("/analytics/state")
def get_state_analytics():
    r = get_full_analytics()
    return {"state_distribution": r["state_distribution"]}

# ══ MULTI-PORTAL STATUS ═══════════════════════════════════════════════════════
@app.get("/portals/sync-status")
def get_portal_sync_status():
    """Status of all portal integrations."""
    cfg = load_config()
    return {
        "portals": [
            {"name": "Tender247", "status": "manual_import", "url": "https://www.tender247.com", "auto": False},
            {"name": "GeM Portal", "status": "manual_link", "url": "https://gem.gov.in", "auto": False},
            {"name": "CPPP eProcure", "status": "manual_link", "url": "https://eprocure.gov.in", "auto": False},
            {"name": "NIC eProcurement", "status": "manual_link", "url": "https://eprocurement.gov.in", "auto": False},
        ],
        "note": "All portals: download the tender Excel / documents and upload them here (Import Excel / Analyse)."
    }

# ══ CORRIGENDUM SCAN ══════════════════════════════════════════════════════════
@app.get("/corrigendum/scan")
def corrigendum_scan():
    """All tenders flagged with corrigendum."""
    db = load_db()
    tenders = list(db.get("tenders", {}).values())
    corr = [t for t in tenders if t.get("has_corrigendum") or (t.get("corrigendum_count") or 0) > 0]
    corr_brief = [t for t in tenders if "corrigendum" in str(t.get("brief","")).lower() or "addendum" in str(t.get("brief","")).lower()]
    merged = {t.get("t247_id"): t for t in corr + corr_brief}.values()
    return {"corrigendum_tenders": list(merged), "total": len(list(merged))}

# ══ TENDER WATCHLIST ══════════════════════════════════════════════════════════
WATCHLIST_FILE = OUTPUT_DIR / "watchlist.json"

def _load_watchlist() -> list:
    __import__("persist").restore(WATCHLIST_FILE)
    if WATCHLIST_FILE.exists():
        try: return json.loads(WATCHLIST_FILE.read_text(encoding="utf-8"))
        except Exception: pass
    return []

@app.get("/watchlist")
def get_watchlist():
    ids = _load_watchlist()
    db = load_db()
    tenders = [db["tenders"][i] for i in ids if i in db.get("tenders",{})]
    return {"watchlist": tenders, "ids": ids}

@app.post("/watchlist/add")
def add_to_watchlist(data: dict = Body(...)):
    tid = str(data.get("t247_id","")).strip()
    if not tid: raise HTTPException(400, "t247_id required")
    ids = _load_watchlist()
    if tid not in ids: ids.append(tid)
    WATCHLIST_FILE.write_text(json.dumps(ids), encoding="utf-8")
    __import__("persist").backup(WATCHLIST_FILE)
    return {"status": "added", "total": len(ids)}

@app.post("/watchlist/remove")
def remove_from_watchlist(data: dict = Body(...)):
    tid = str(data.get("t247_id","")).strip()
    ids = [i for i in _load_watchlist() if i != tid]
    WATCHLIST_FILE.write_text(json.dumps(ids), encoding="utf-8")
    __import__("persist").backup(WATCHLIST_FILE)
    return {"status": "removed", "total": len(ids)}

# ══ DASHBOARD SUMMARY (enhanced) ══════════════════════════════════════════════
@app.get("/dashboard/summary")
def get_dashboard_summary():
    """One-call comprehensive summary for dashboard."""
    db = load_db()
    tenders = list(db.get("tenders", {}).values())
    today_d = datetime.now().date()
    total = len(tenders)
    bid = sum(1 for t in tenders if t.get("verdict","").upper()=="BID")
    cond = sum(1 for t in tenders if t.get("verdict","").upper()=="CONDITIONAL")
    no_bid = sum(1 for t in tenders if t.get("verdict","").upper()=="NO-BID")
    review = sum(1 for t in tenders if t.get("verdict","").upper() in ("","REVIEW","UNKNOWN"))
    analysed = sum(1 for t in tenders if t.get("bid_no_bid_done"))
    gem_count = sum(1 for t in tenders if t.get("is_gem"))
    corr_count = sum(1 for t in tenders if t.get("has_corrigendum") or (t.get("corrigendum_count") or 0) > 0)
    won_count = sum(1 for t in tenders if t.get("outcome","").lower()=="won" or t.get("status","")=="Won")
    urgent_count = sum(1 for t in tenders if 0 <= int(t.get("days_left",999) or 999) <= 3 and t.get("verdict","").upper() in ("BID","CONDITIONAL"))
    pipeline_cr = round(sum(float(t.get("estimated_cost_cr",0) or 0) for t in tenders if t.get("verdict","").upper() in ("BID","CONDITIONAL") and t.get("status","") not in ("Won","Lost","Skipped","Not Interested")), 2)

    # compliance check
    comp_alerts = 0
    try:
        comp_data = get_compliance_alerts()
        comp_alerts = comp_data.get("critical", 0) + comp_data.get("warnings", 0)
    except Exception: pass

    return {
        "total": total, "bid": bid, "conditional": cond, "no_bid": no_bid, "review": review,
        "analysed": analysed, "gem_count": gem_count, "corrigendum": corr_count,
        "won": won_count, "urgent": urgent_count, "pipeline_cr": pipeline_cr,
        "compliance_alerts": comp_alerts,
    }
