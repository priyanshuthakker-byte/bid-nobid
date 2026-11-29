# Bid/No-Bid System — Nascent Info Technologies

FastAPI tender analysis app with Nascent's bid skills built in (runs on free Gemini keys).


## v8 — new screens, team login, data that survives restarts

- **New app at `/`** with 7 screens: Today, Tenders, Tender workspace (Overview · Documents · Bid/No-Bid · Pre-bid · Forms & Proposal · Final Check · Activity), Tracker, Results, Company, Settings. The old interface stays at **`/classic`**.
- **Login is optional**: the app is open by default; each person can type their name (no password) so the activity log shows who did what. To require a password later, set `TEAM_PASSWORD` on Render.
- **Company profile** is edited directly on the Company screen (registration, finance, certificates, people, projects); averages are recalculated and the file is backed up to Drive.
- **Bid assistant** (💬 Ask) is available on every screen.
- **Survives restarts**: settings, vault documents, uploaded RFPs, built documents, partners, watchlist, letterhead and the activity log are copied to the Google Drive folder and restored on start (`persist.py`).
- **No more freezes**: AI routes run in worker threads; Gemini calls time out; less busy model first.
- **Closed tenders are archived automatically** — hidden from lists, never deleted (filter "Archived" to see them).
- JSON API for the screens: `/api/v2/*` (`api_v2.py`).

## What changed (29-Nov-2026)

- **Tender247 connection removed** (login, 3-hourly auto-sync, document download, Settings screens). It stored the T247
  password in plain text, turned off TLS checks and had stopped working on Render. Tender247 / GeM / any portal Excel
  exports still import through **Dashboard → Import Excel**; the T247 ID field is kept (file-name rule).
- **Analysis works again:** `ai_analyzer.py` matched to `main.py` (the 11-Jun upload broke every AI call), crash at the end of
  every analysis fixed (`file_contents`), `/process` fixed, Gemini models updated (1.5 / 2.0 were shut down on
  1-Jun-2026 — override with env `GEMINI_MODELS`), one verdict vocabulary (BID / CONDITIONAL / NO-BID / REVIEW).
- **Eligibility checker fixed:** "company … turnover Rs 50 Cr" and "CMMI Level 5" were marked Met; "registered" matched GIS;
  "3 criteria" read as Rs 3 Cr. Rule-based mode no longer drops the RFP's PQ rows.
- **Company profile = single source of truth** (`nascent_profile.json`, read through `company.py`): letterhead address,
  Bank of India, CA-certified turnover, net worth, signatory, contacts, 52 staff with category split, ISO 42001,
  full experience statements (PCSCL, JuMC, VMC) and open CONFIRM items. Hardcoded facts removed from every module.
- **Bid Skills page** (`skills/`): the Claude skills ported to the app —
  Bid/No-Bid Form · Pre-Bid Query Letter (FINAL) · Forms & Annexures · Technical Proposal + TQ self-score ·
  Final Check (read-only) · presentable Excel (Tender Register, BNB-Status rows). Every document passes the
  `doc_lint` quality gate (retired address, leavers, emoji, ";" / "|" separators, placeholders).
- Full RFP text is now saved per tender (`data/tender_text/`, backed up to Drive) so the skills read the whole RFP.
- CI fixed (the workflow file started with pasted text and never ran); preflight now imports every module;
  `tests/` covers the fixes plus an end-to-end run; smoke test no longer writes a fake tender into the live DB.

## Bid Skills — how to use

1. **Analyse Tender** → upload the RFP + all corrigenda (ZIP or files). This saves the full text.
2. **Bid Skills** → pick the tender → run a skill. Each runs in the background (1–5 min) and gives a Word / Excel download.
3. Run **Bid/No-Bid Form** first — the pre-bid letter and proposal reuse its PBQ markers and TQ table.
4. **Final Check**: upload the finished bid package; the report lists blockers / fixes and the SHA-256 proof record.

Without a working Gemini key the Bid/No-Bid Form and Forms fall back to rule-based output (clearly marked);
the pre-bid letter, proposal and final check need the AI.

## Quick Start (Local)

1. Install Python 3.11+.
2. Install dependencies:

```bash
python -m pip install -r requirements.txt
```

3. Set environment variables (minimum):
   - `GEMINI_API_KEY`

4. Run API:

```bash
python -m uvicorn main:app --host 0.0.0.0 --port 10000
```

5. Open:
   - [http://localhost:10000](http://localhost:10000)
   - Health: [http://localhost:10000/healthz](http://localhost:10000/healthz)

## Render Deployment

This repo already contains `render.yaml` with:

- Build: `pip install -r requirements.txt`
- Start: `uvicorn main:app --host 0.0.0.0 --port 10000`
- Health check: `/healthz`

Set these in Render Dashboard:

- Required:
  - `GEMINI_API_KEY` (add `GEMINI_API_KEY_2` … `_9` for rotation)
  - `ADMIN_TOKEN`
- Only if Postgres is used:
  - `DATABASE_URL`, `JWT_SECRET` (never leave the default)
- Recommended:
  - `ALLOWED_ORIGIN`
  - `GEMINI_MODELS` (comma list, only to override the default model order)
- Optional:
  - `GDRIVE_CREDENTIALS`
  - `GDRIVE_FOLDER_ID`
  - `GROQ_API_KEY`

## Notes on Optional Features

- **Google Drive sync**: optional. If not configured, app still runs normally.
- **PDF merge**: if LibreOffice/unoconv is not present, API returns `status=unavailable` with a clear message instead of crashing.
- **Tender247**: no live connection (removed). Import the Excel export instead.

## Key API Endpoints

- `GET /healthz`
- `GET /health/deep`
- `POST /auth/bootstrap-admin`
- `POST /auth/login`
- `GET /auth/me`
- `POST /work-items`
- `GET /work-items/{id}`
- `POST /platform/sync-json-to-postgres`
- `GET /platform/tenders`
- `GET /platform/sources`
- `POST /platform/sources`
- `POST /platform/ingestion/run`
- `POST /platform/ingestion/preview`
- `GET /platform/ingested`
- `POST /platform/clauses/index`
- `GET /platform/clauses`
- `POST /process-files` (analysis job)
- `GET /analyse-status/{job_id}`
- `POST /generate-docs/{t247_id}`
- `POST /tender/{t247_id}/technical-proposal` (UI alias)
- `POST /tender/{t247_id}/merge-pdf` (UI alias)

## Troubleshooting

- `No API key` / AI failures: verify `GEMINI_API_KEY` in Render env.
- `PDF merge unavailable`: install LibreOffice in host image, or use generated DOCX package.
- Data not persistent after redeploy: configure Drive sync (`GDRIVE_CREDENTIALS`, `GDRIVE_FOLDER_ID`).

## First-Time Postgres Setup

1. Attach Render Postgres and set `DATABASE_URL`.
2. Deploy.
3. Bootstrap admin user:
   - `POST /auth/bootstrap-admin` with `{ "username": "...", "password": "..." }`
4. Login:
   - `POST /auth/login` to get bearer token.
5. Migrate existing JSON tenders:
   - `POST /platform/sync-json-to-postgres` with bearer token.

## Ingestion + Clause Intelligence (Phase-2)

1. Create/Update source:
   - `POST /platform/sources`
   - Example body:
     - `{ "name": "cpptest", "source_type": "json_api", "base_url": "https://example.com/tenders.json", "is_active": true }`
2. Run ingestion job:
   - `POST /platform/ingestion/run` with `{ "source_name": "cpptest" }`
2a. Optional dry-run preview:
   - `POST /platform/ingestion/preview` with:
     - `{ "source_type": "cppp_feed", "endpoint": "..." }`
     - `{ "source_type": "state_portal_table", "endpoint": "..." }`
3. Check work item:
   - `GET /work-items/{id}`
4. View ingested records:
   - `GET /platform/ingested`
5. Build clause evidence index:
   - `POST /platform/clauses/index` with `{ "source_record_id": 1 }` or `{ "t247_id": "..." }`
6. Query evidence:
   - `GET /platform/clauses?clause_type=emd`

### Supported source_type values

- `json_api`: JSON array/items endpoint
- `cppp_feed`: CPPP-style RSS/Atom/XML (falls back to HTML parser)
- `state_portal_table`: generic HTML table listing parser