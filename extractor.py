"""
TenderExtractor v3
Priority order for text extraction:
  1. HTML file in ZIP  → parsed for portal/snapshot fields (most reliable)
  2. Searchable PDF    → pdfplumber / PyPDF2
  3. Scanned PDF       → OCR via ocr_engine.py (pytesseract)
  4. DOCX              → python-docx
  5. XLSX              → openpyxl (for BOQ / schedule data)
  6. TXT / HTM         → plain read

Snapshot fields extracted from HTML portal data first,
then supplemented/overridden by RFP document content.
"""

import re, logging
from pathlib import Path

logger = logging.getLogger(__name__)


# ── FILE READERS ───────────────────────────────────────────────

def read_html(path: Path) -> tuple[str, dict]:
    """
    Read HTML file. Returns (plain_text, portal_fields_dict).
    portal_fields_dict contains structured snapshot data parsed from
    the T247/eproc portal HTML (labels + values).
    """
    try:
        from bs4 import BeautifulSoup
        html = path.read_text(encoding="utf-8", errors="ignore")
        soup = BeautifulSoup(html, "lxml")

        # Remove scripts and styles
        for tag in soup(["script", "style"]):
            tag.decompose()

        # Extract plain text
        plain_text = soup.get_text(separator="\n", strip=True)

        # Parse portal field pairs (label → value) from table cells
        portal_fields = {}
        tables = soup.find_all("table")
        for table in tables:
            rows = table.find_all("tr")
            for row in rows:
                cells = row.find_all(["td", "th"])
                if len(cells) >= 2:
                    for i in range(0, len(cells) - 1, 2):
                        label = cells[i].get_text(strip=True)
                        value = cells[i + 1].get_text(strip=True)
                        if label and value and len(label) < 120:
                            portal_fields[label.lower()] = value

        # Also parse label+value divs (Bootstrap/Angular portal style)
        label_els = soup.find_all(class_=re.compile(r'label|font-bold|field-label', re.I))
        for el in label_els:
            label = el.get_text(strip=True)
            sibling = el.find_next_sibling()
            if sibling:
                value = sibling.get_text(strip=True)
                if label and value and len(label) < 120:
                    portal_fields[label.lower()] = value

        return plain_text, portal_fields

    except Exception as e:
        logger.warning(f"HTML read failed for {path.name}: {e}")
        try:
            return path.read_text(encoding="utf-8", errors="ignore"), {}
        except Exception:
            return "", {}


def read_pdf(path: Path, max_chars: int = 80_000) -> str:
    """Read PDF — memory-safe: caps at max_chars, PyPDF2 primary (lighter than pdfplumber).
    80K chars per file; main.py MAX_CORPUS=200K caps total across all files."""
    text = ""

    # PyPDF2 primary — lighter memory footprint than pdfplumber
    try:
        from PyPDF2 import PdfReader
        reader = PdfReader(str(path))
        parts = []
        for page in reader.pages:
            if sum(len(p) for p in parts) >= max_chars:
                break
            t = page.extract_text()
            if t:
                parts.append(t)
        text = "\n\n".join(parts)
        del reader, parts
    except Exception as e:
        logger.debug(f"PyPDF2 failed for {path.name}: {e}")

    # pdfplumber fallback only if PyPDF2 gave nothing
    if not text or len(text.strip()) < 100:
        try:
            import pdfplumber
            parts = []
            with pdfplumber.open(str(path)) as pdf:
                for page in pdf.pages:
                    if sum(len(p) for p in parts) >= max_chars:
                        break
                    t = page.extract_text()
                    if t:
                        parts.append(t)
            text = "\n\n".join(parts)
            del parts
        except Exception as e:
            logger.debug(f"pdfplumber failed for {path.name}: {e}")

    return text[:max_chars]




def read_docx(path: Path) -> str:
    try:
        from docx import Document
        doc = Document(str(path))
        parts = []
        for para in doc.paragraphs:
            if para.text.strip():
                parts.append(para.text)
        for table in doc.tables:
            for row in table.rows:
                row_text = " | ".join(
                    cell.text.strip() for cell in row.cells if cell.text.strip()
                )
                if row_text:
                    parts.append(row_text)
        return "\n".join(parts)
    except Exception as e:
        logger.warning(f"DOCX read failed for {path.name}: {e}")
        return ""


def read_xlsx(path: Path) -> str:
    ext = path.suffix.lower()
    # Old .xls format — use xlrd
    if ext == ".xls":
        try:
            import xlrd
            wb = xlrd.open_workbook(str(path))
            parts = []
            for sheet in wb.sheets():
                parts.append(f"=== Sheet: {sheet.name} ===")
                for rx in range(sheet.nrows):
                    row_text = " | ".join(str(sheet.cell_value(rx, cx)) for cx in range(sheet.ncols) if str(sheet.cell_value(rx, cx)).strip())
                    if row_text:
                        parts.append(row_text)
            return "\n".join(parts)
        except Exception as e:
            msg = str(e).lower()
            if "encrypted" in msg or "password" in msg:
                logger.info(f"XLS skipped (encrypted/password-protected): {path.name}")
            else:
                logger.warning(f"XLS read failed for {path.name}: {e}")
            return ""
    # Modern .xlsx format — use openpyxl
    try:
        import openpyxl
        wb = openpyxl.load_workbook(str(path), data_only=True)
        parts = []
        for sheet in wb.worksheets:
            parts.append(f"=== Sheet: {sheet.title} ===")
            for row in sheet.iter_rows(values_only=True):
                row_text = " | ".join(str(v) for v in row if v is not None and str(v).strip())
                if row_text:
                    parts.append(row_text)
        return "\n".join(parts)
    except Exception as e:
        msg = str(e).lower()
        if "encrypted" in msg or "password" in msg:
            logger.info(f"XLSX skipped (encrypted/password-protected): {path.name}")
        else:
            logger.warning(f"XLSX read failed for {path.name}: {e}")
        return ""


def read_document(path: Path) -> str:
    """Read any supported document type. Returns plain text."""
    ext = path.suffix.lower()
    if ext == ".pdf":
        return read_pdf(path)
    elif ext in (".docx", ".doc"):
        return read_docx(path)
    elif ext in (".xlsx", ".xls"):
        return read_xlsx(path)
    elif ext in (".html", ".htm"):
        text, _ = read_html(path)
        return text
    elif ext == ".txt":
        try:
            return path.read_text(encoding="utf-8", errors="ignore")
        except Exception:
            return ""
    return ""


# ── PORTAL HTML FIELD MAPPER ───────────────────────────────────

def extract_portal_snapshot(portal_fields: dict) -> dict:
    """
    Map T247/eproc portal HTML label→value pairs to snapshot fields.
    These are the fields typically in the portal header / critical data sheet.
    The field names below are normalised (lowercase) label fragments.
    """
    snap = {}

    def find(keywords: list) -> str:
        for kw in keywords:
            for label, value in portal_fields.items():
                if kw in label and value and value.strip() not in ("—", "", "N/A", "null"):
                    return value.strip()
        return ""

    snap["tender_no"]          = find(["tender reference no", "nit no", "tender no", "ref no"])
    snap["tender_id"]          = find(["system tender no", "tender id", "bid no"])
    snap["org_name"]           = find(["organization hierarchy", "organization", "organisation", "dept name"])
    snap["tender_name"]        = find(["detailed description", "nit", "title", "description"])
    snap["tender_type"]        = find(["category", "bid type", "tender type", "form of contract"])
    snap["portal"]             = find(["portal", "website", "url", "submission url", "bid submit"])
    snap["bid_start_date"]     = find(["bid submission start date", "start date", "publish date", "publishing date"])
    snap["bid_submission_date"]= find(["bid submission due date", "bid submission end date", "last date", "closing date", "end date"])
    snap["bid_opening_date"]   = find(["bid open date", "technical bid opening", "opening date"])
    snap["prebid_meeting"]     = find(["pre-bid meeting", "pre bid", "prebid", "pre bid discussion"])
    snap["prebid_query_date"]  = find(["last date.*clarification", "written queries", "query deadline", "clarification"])
    snap["estimated_cost"]     = find(["estimated value", "estimated cost", "project value", "nit value"])
    snap["tender_fee"]         = find(["non-refundable tender fee", "tender fee", "document fee", "bid fee"])
    snap["processing_fee"]     = find(["processing fee"])
    snap["emd"]                = find(["earnest money deposit", "emd", "bid security"])
    snap["offer_validity"]     = find(["offer validity", "bid validity", "validity"])
    snap["mode_of_selection"]  = find(["evaluation method", "mode of selection", "method of evaluation", "qcbs"])
    snap["no_of_covers"]       = find(["bid parts", "covers", "envelopes", "no of covers"])
    snap["contact"]            = find(["contact person", "tender issuing authority", "contact"])
    snap["location"]           = find(["location", "place", "state"])

    # Remove empty fields
    return {k: v for k, v in snap.items() if v}


# ── REGEX-BASED FIELD EXTRACTION FROM RFP TEXT ─────────────────

def _find(text: str, patterns: list, flags=re.IGNORECASE) -> str:
    for pat in patterns:
        try:
            m = re.search(pat, text, flags)
            if m:
                # Try group(1) first, fall back to group(0) if no capture group
                try:
                    val = m.group(1).strip()
                except IndexError:
                    val = m.group(0).strip()
                if val and val not in ("—", "") and len(val) < 500:
                    return val
        except re.error:
            continue
    return ""


def extract_snapshot_from_text(text: str) -> dict:
    """Extract snapshot fields from RFP text using regex patterns."""
    snap = {}

    snap["tender_no"] = _find(text, [
        r'(?:Tender|NIT)\s+(?:No|Number|Ref)\.?\s*[:\-]?\s*([A-Z0-9/_\-\.]{4,40})',
        r'(?:Reference\s+No\.?|Ref\.?\s*No\.?)\s*[:\-]\s*([A-Z0-9/_\-\.]{4,40})',
        r'(?:Tender\s+Notice\s+No\.?)\s*[:\-]?\s*([A-Z0-9/_\-\.]{4,40})',
    ])

    snap["org_name"] = _find(text, [
        r'(?:Government of|Govt\.? of)\s+([A-Za-z\s]{5,60})\n',
        r'(?:Department|Ministry|Authority|Corporation|Board|Commission)\s+of\s+([A-Za-z\s,]{5,80})',
        r'(?:Issued by|Issuing Authority)\s*[:\-]\s*([A-Za-z\s,\.]{10,100})',
    ])

    snap["tender_name"] = _find(text, [
        r'(?:Request for Proposal|RFP)\s*(?:for|:)?\s*(.{20,200}?)(?:\n|$)',
        r'(?:Tender for|NIT for|Bid for)\s*:?\s*(.{20,200}?)(?:\n|$)',
        r'(?:Supply|Implementation|Development|Design)\s+(?:of|for)\s+(.{20,200}?)(?:\n|$)',
    ])

    snap["bid_submission_date"] = _find(text, [
        r'(?:Bid\s+Submission\s+(?:End\s+)?(?:Date|Deadline)|Last\s+Date\s+(?:of|for)\s+(?:Submission|Bid))\s*[:\-]?\s*([0-9]{1,2}[/\-\.][0-9]{1,2}[/\-\.][0-9]{2,4}(?:\s*[\,\s]+\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?)?)',
        r'(?:Submission\s+Due\s+Date)\s*[:\-]?\s*([0-9\-/\.:\s]+(?:AM|PM)?)',
    ])

    snap["bid_opening_date"] = _find(text, [
        r'(?:Technical\s+Bid\s+Opening|Bid\s+Opening\s+Date)\s*[:\-]?\s*([0-9]{1,2}[/\-\.][0-9]{1,2}[/\-\.][0-9]{2,4}(?:\s*[\,\s]+\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?)?)',
    ])

    snap["bid_start_date"] = _find(text, [
        r'(?:Bid\s+Submission\s+Start|Bid\s+Availability|Publishing\s+Date)\s*[:\-]?\s*([0-9]{1,2}[/\-\.][0-9]{1,2}[/\-\.][0-9]{2,4}(?:\s*[\,\s]+\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?)?)',
    ])

    snap["prebid_query_date"] = _find(text, [
        r'(?:Last\s+Date\s+(?:and\s+Time\s+)?(?:for|of)\s+(?:Submission\s+of\s+)?(?:written\s+)?(?:queries?|clarification|pre.bid))\s*[:\-]?\s*([0-9]{1,2}[/\-\.][0-9]{1,2}[/\-\.][0-9]{2,4}(?:\s*[\,\s]+\d{1,2}:\d{2}\s*(?:AM|PM|am|pm)?)?)',
        r'(?:Pre.bid\s+[Qq]uery\s+[Dd]eadline|Query\s+Submission\s+Date)\s*[:\-]?\s*([0-9]{1,2}[/\-\.][0-9]{1,2}[/\-\.][0-9]{2,4})',
    ])

    snap["prebid_meeting"] = _find(text, [
        r'(?:Pre.Bid\s+(?:Meeting|Conference|Discussion))\s*[:\-]?\s*(.{20,200}?)(?:\n|$)',
    ])

    snap["estimated_cost"] = _find(text, [
        r'(?:Estimated\s+(?:Cost|Value)|NIT\s+Value|Project\s+(?:Cost|Value))\s*[:\-]?\s*((?:Rs\.?|INR|₹)\s*[\d,\.]+(?:\s*(?:Crore|Lakh|Lac|CR|L))?)',
        r'(?:Estimated\s+Cost)\s*[:\-]\s*([\d,\.]+)',
    ])

    snap["tender_fee"] = _find(text, [
        r'(?:Non.refundable\s+(?:Tender|Bid|Document)\s+Fee|Tender\s+Fee|Document\s+Fee|Bid\s+Fee)\s*[:\-]?\s*((?:Rs\.?|INR|₹)?\s*[\d,\.]+(?:[/\-]\s*)?(?:\s*\+\s*GST)?(?:\s*only)?)',
        r'(?:Tender\s+Document\s+(?:Fee|Cost))\s*[:\-]?\s*((?:Rs\.?|INR)?\s*[\d,]+)',
    ])

    snap["processing_fee"] = _find(text, [
        r'(?:Processing\s+Fee)\s*[:\-]?\s*((?:Rs\.?|INR|₹)?\s*[\d,\.]+)',
    ])

    snap["emd"] = _find(text, [
        r'(?:Earnest\s+Money\s+Deposit|EMD|Bid\s+Security|Bid\s+Guarantee)\s*[:\-]?\s*((?:Rs\.?|INR|₹)?\s*[\d,\.]+(?:\s*(?:Crore|Lakh|Lac|CR|L|/-|only))?)',
        r'(?:EMD\s+Amount)\s*[:\-]?\s*((?:Rs\.?|INR)?\s*[\d,\.]+)',
    ])

    snap["emd_exemption"] = _find(text, [
        r'(?:EMD\s+Exemption|Exemption\s+from\s+EMD)\s*[:\-]?\s*(.{20,300}?)(?:\n|$)',
        r'(?:MSME|Startup)\s*(?:are|is)?\s*(?:exempt|exempted)\s+from\s+(EMD[^\n]{0,100})',
    ])

    snap["performance_security"] = _find(text, [
        r'(?:Performance\s+(?:Bank\s+)?(?:Guarantee|Security|Bond)|PBG)\s*[:\-]?\s*(.{10,200}?)(?:\n|$)',
        r'(\d+(?:\.\d+)?%?\s+of\s+(?:contract|awarded|project)\s+value)',
    ])

    snap["contract_period"] = _find(text, [
        r'(?:Period\s+of\s+(?:Work|Contract|Agreement)|Contract\s+Duration|Project\s+Duration)\s*[:\-]?\s*(.{10,200}?)(?:\n|$)',
        r'(?:Completion\s+Period|Duration)\s*[:\-]\s*(.{5,100}?)(?:\n|$)',
    ])

    snap["bid_validity"] = _find(text, [
        r'(?:Bid\s+Validity|Offer\s+Validity|Valid(?:ity)?\s+(?:Period|for\s+acceptance))\s*[:\-]?\s*(.{5,100}?)(?:\n|$)',
        r'(\d+\s+days?\s+(?:from|after|of))',
    ])

    snap["contact"] = _find(text, [
        r'(?:Contact\s+(?:Person|Officer|for\s+queries)|For\s+(?:any|technical)\s+queries?\s+(?:contact|please\s+contact))\s*[:\-]?\s*(.{20,300}?)(?:\n\n|$)',
    ])

    snap["portal"] = _find(text, [
        r'(https?://(?:eproc|eprocure|etender|gem|portal|tender)\S+)',
        r'(?:bids?\s+must\s+be\s+submitted\s+(?:through|via|on|at))\s+(https?://\S+)',
        r'(https?://[a-zA-Z0-9\-\.]+\.(?:gov|nic|in|org)\S*)',
    ])

    snap["jv_allowed"] = _find(text, [
        r'(?:JV|Joint\s+Venture|Consortium)\s*(?:is|are)?\s*((?:not\s+)?(?:allowed|permitted|acceptable))[^\n]{0,100}',
        r'(?:joint\s+venture|consortium)\s*[:\-]?\s*(.{20,200}?)(?:\n|$)',
    ])

    snap["mode_of_selection"] = _find(text, [
        r'(?:Method\s+of\s+(?:Tender\s+)?Evaluation|Mode\s+of\s+Selection|Evaluation\s+Method)\s*[:\-]?\s*((?:L1|QCBS|LCS|QBS|FBS|CQS|Open|Single)[^\n]{0,60})',
    ])

    snap["post_implementation"] = _find(text, [
        r'(?:O&M|AMC|CAMC|Operation\s+and\s+Maintenance|Annual\s+Maintenance)\s+(?:period|for)\s*[:\-]?\s*(.{5,100}?)(?:\n|$)',
    ])

    snap["location"] = _find(text, [
        r'(?:Project\s+Location|Place\s+of\s+Work|Location)\s*[:\-]\s*([A-Za-z\s,]+(?:\n|$))',
    ])

    return {k: v for k, v in snap.items() if v and len(v.strip()) > 2}


# ── TABLE EXTRACTION (pdfplumber) ─────────────────────────────
# Finds structured tables in any RFP PDF — no AI needed.
# Each table is classified by scanning its header row/column for known keywords.
# Outputs are in the same format as AI results → UI renders them identically.

def _clean_cell(v) -> str:
    """Strip None, whitespace, newlines from a table cell value."""
    if v is None:
        return ""
    return re.sub(r'\s+', ' ', str(v)).strip()


def _classify_table(headers: list) -> str:
    """
    Given a list of column header strings, return the table type:
    pq | tq | payment | schedule | scope | unknown
    """
    h = " ".join(headers).lower()

    # PQ / Eligibility — look for criteria + status columns
    pq_signals = ["eligib", "pre-qualif", "pre qualif", "pq", "criteria",
                  "requirement", "qualifying", "condition"]
    if sum(1 for s in pq_signals if s in h) >= 1 and len(headers) >= 2:
        # Confirm it's not a TQ (marks column would make it TQ)
        if not any(x in h for x in ["mark", "score", "weightage", "weight"]):
            return "pq"

    # TQ / Technical Evaluation — has marks/score column
    tq_signals = ["mark", "score", "weightage", "weight", "technical", "evaluation criteria",
                  "parameter", "maximum mark", "total mark"]
    if sum(1 for s in tq_signals if s in h) >= 1:
        return "tq"

    # Payment Schedule — milestone + percentage/amount
    pay_signals = ["payment", "milestone", "installment", "instalment",
                   "tranche", "stage", "% of", "percent"]
    if sum(1 for s in pay_signals if s in h) >= 1:
        return "payment"

    # Work Schedule / Deliverables timeline
    sched_signals = ["schedule", "timeline", "activity", "task", "deliverable",
                     "phase", "week", "month", "completion", "duration"]
    if sum(1 for s in sched_signals if s in h) >= 2:
        return "schedule"

    # Scope / BOQ — item description + quantity/unit
    scope_signals = ["scope", "boq", "bill of quantity", "item", "description",
                     "quantity", "unit", "specification"]
    if sum(1 for s in scope_signals if s in h) >= 2:
        return "scope"

    return "unknown"


def _score_pq_row(criterion_text: str) -> dict:
    """
    Rule-based Nascent eligibility check for a single PQ criterion.
    Returns {status, remark}. Falls back to REVIEW if uncertain.
    """
    t = criterion_text.lower()

    # Hard disqualifiers
    if re.search(r'cert.in', t) and not re.search(r'sub.contract|consortium|can\s+be', t):
        return {"status": "NOT-MET", "remark": "CERT-In empanelment required — Nascent not empanelled"}
    if re.search(r'\bsap\b.*partner|oracle.*partner|esri.*authoris', t):
        return {"status": "NOT-MET", "remark": "OEM partner authorization required — Nascent is not a partner"}
    if re.search(r'civil|construction|road|bridge|building\s+work', t):
        return {"status": "NOT-MET", "remark": "Civil/construction work — outside Nascent scope"}

    # Turnover
    cr_match = re.search(r'(?:turnover|annual turnover).*?(?:rs\.?|inr|₹)?\s*([\d,\.]+)\s*(?:cr|crore|lakh)?', t)
    if cr_match:
        try:
            raw = cr_match.group(1).replace(",", "")
            val = float(raw)
            # If value looks like lakhs (< 100), convert to crore
            if val < 100 and "lakh" not in t:
                val = val  # treat as crore already (most tenders state in Cr)
            if "lakh" in t:
                val = val / 100  # convert lakh to crore
            if val > 20:
                return {"status": "NOT-MET", "remark": f"Turnover Rs.{val:.1f}Cr required — Nascent avg Rs.17.60Cr (2yr), Rs.17.18Cr (3yr)"}
            elif val > 17.18:
                return {"status": "CONDITIONAL", "remark": f"Turnover Rs.{val:.1f}Cr — MSME relaxation query needed (MSME Policy 2012)"}
            else:
                return {"status": "MET", "remark": f"Nascent avg turnover Rs.17.60Cr (2yr) — meets Rs.{val:.1f}Cr requirement"}
        except (ValueError, AttributeError):
            pass

    # MSME
    if re.search(r'\bmsme\b', t):
        if re.search(r'regist|certif|udyam', t):
            return {"status": "MET", "remark": "Nascent MSME registered — UDYAM-GJ-01-0007420"}

    # CMMI
    if re.search(r'cmmi', t):
        lvl = re.search(r'level\s*(\d)', t)
        if lvl and int(lvl.group(1)) <= 3:
            return {"status": "MET", "remark": "Nascent CMMI DEV Level 3 — Valid Dec 2026"}
        elif lvl and int(lvl.group(1)) > 3:
            return {"status": "NOT-MET", "remark": f"CMMI Level {lvl.group(1)} required — Nascent holds Level 3 only"}
        return {"status": "MET", "remark": "Nascent CMMI DEV Level 3 — Valid Dec 2026"}

    # ISO
    if re.search(r'iso\s*9001', t):
        return {"status": "MET", "remark": "Nascent ISO 9001:2015 — Valid Sep 2028"}
    if re.search(r'iso.?iec?\s*27001', t):
        return {"status": "MET", "remark": "Nascent ISO/IEC 27001:2022 — Valid Sep 2028"}
    if re.search(r'iso.?iec?\s*20000', t):
        return {"status": "MET", "remark": "Nascent ISO/IEC 20000-1:2018 — Valid Sep 2028"}

    # Company age / incorporation
    if re.search(r'(?:incorporated|registered|years?\s+old|years?\s+in\s+operation)', t):
        yr = re.search(r'(\d+)\s*years?', t)
        if yr:
            req = int(yr.group(1))
            if req <= 19:
                return {"status": "MET", "remark": f"Nascent incorporated 2006 — {2026 - 2006} years in operation"}
            else:
                return {"status": "CONDITIONAL", "remark": f"{req} years required — Nascent is 19 years old, query if rounding applies"}

    # Employee count
    emp_match = re.search(r'(?:employee|staff|manpower|resource).*?(\d+)', t)
    if emp_match:
        try:
            req = int(emp_match.group(1))
            if req <= 67:
                return {"status": "MET", "remark": f"Nascent has 67 employees — meets {req} requirement"}
            else:
                return {"status": "CONDITIONAL", "remark": f"{req} employees required — Nascent has 67, raise pre-bid query (GFR 2017 Rule 144)"}
        except ValueError:
            pass

    # Net worth / solvency
    if re.search(r'net.?worth|solvenc', t):
        cr_m = re.search(r'(?:rs\.?|inr|₹)?\s*([\d,\.]+)\s*(?:cr|crore)?', t)
        if cr_m:
            try:
                req = float(cr_m.group(1).replace(",", ""))
                if req <= 26.09:
                    return {"status": "MET", "remark": f"Nascent net worth Rs.26.09Cr — meets Rs.{req:.2f}Cr requirement"}
                else:
                    return {"status": "NOT-MET", "remark": f"Net worth Rs.{req:.2f}Cr required — Nascent Rs.26.09Cr"}
            except ValueError:
                pass

    # Experience / similar work
    if re.search(r'(?:similar\s+work|similar\s+project|past\s+experience|executed.*project)', t):
        val_m = re.search(r'(?:rs\.?|inr|₹)?\s*([\d,\.]+)\s*(?:cr|crore|lakh)?', t)
        if val_m:
            try:
                val = float(val_m.group(1).replace(",", ""))
                if "lakh" in t:
                    val = val / 100
                if val <= 61.19:
                    return {"status": "MET", "remark": f"Nascent has projects up to Rs.61.19Cr (Pimpri consortium) — can show Rs.{val:.2f}Cr experience"}
                else:
                    return {"status": "CONDITIONAL", "remark": f"Rs.{val:.2f}Cr single project required — verify if consortium experience accepted"}
            except ValueError:
                pass
        return {"status": "MET", "remark": "Nascent has 9 completed/ongoing GIS+eGov projects — experience likely matches"}

    # GIS / tech domain match
    if re.search(r'\bgis\b|geospatial|web\s*gis|mobile\s*gis|geoserver|postgis', t):
        return {"status": "MET", "remark": "Core Nascent domain — strong match"}

    return {"status": "REVIEW", "remark": "AI analysis recommended to verify against full tender clause"}


MAX_PLUMBER_PAGES = 30   # pdfplumber uses 10-20 MB per page on complex PDFs;
MAX_PLUMBER_FILE_MB = 8  # skip entirely for files bigger than this — too risky on 512MB Render

def extract_tables_from_pdf(pdf_path: Path) -> dict:
    """
    Extract tables from a PDF using pdfplumber (first 30 pages only).
    Classify each table (PQ/TQ/payment/schedule/scope).
    Apply Nascent rule-based scoring to PQ rows.
    Returns dict with lists ready for direct UI rendering.
    """
    result = {
        "pq_criteria": [],
        "tq_criteria": [],
        "payment_terms": [],
        "work_schedule": [],
        "scope_items": [],
        "raw_tables": [],   # all unclassified tables kept for debugging
        "notes": [],
        "quality_score": 0, # 0-100 — how much was extracted rule-based
    }

    # Guard: skip large files — pdfplumber on a big PDF eats 300+ MB on Render
    try:
        file_mb = pdf_path.stat().st_size / 1_048_576
        if file_mb > MAX_PLUMBER_FILE_MB:
            result["notes"].append(
                f"Table extraction skipped — file too large ({file_mb:.1f} MB > {MAX_PLUMBER_FILE_MB} MB limit)"
            )
            return result
    except Exception:
        pass

    try:
        import pdfplumber
    except ImportError:
        result["notes"].append("pdfplumber not installed — table extraction skipped")
        return result

    try:
        import gc
        extracted_count = 0
        classified_count = 0

        with pdfplumber.open(str(pdf_path)) as pdf:
            total_pages = len(pdf.pages)
            pages_to_scan = pdf.pages[:MAX_PLUMBER_PAGES]
            if total_pages > MAX_PLUMBER_PAGES:
                result["notes"].append(
                    f"Scanned first {MAX_PLUMBER_PAGES} of {total_pages} pages for tables"
                )
            for page_no, page in enumerate(pages_to_scan, 1):
                try:
                    tables = page.extract_tables({
                        "vertical_strategy": "lines",
                        "horizontal_strategy": "lines",
                        "snap_tolerance": 5,
                        "join_tolerance": 3,
                        "edge_min_length": 10,
                        "min_words_vertical": 1,
                        "min_words_horizontal": 1,
                    })
                    if not tables:
                        # Try text-only strategy for borderless tables
                        tables = page.extract_tables({
                            "vertical_strategy": "text",
                            "horizontal_strategy": "text",
                            "snap_tolerance": 5,
                        })

                    for tbl in (tables or []):
                        if not tbl or len(tbl) < 2:
                            continue
                        # Clean all cells
                        rows = [[_clean_cell(c) for c in row] for row in tbl]
                        # Skip near-empty tables
                        non_empty = sum(1 for row in rows for c in row if c)
                        if non_empty < 4:
                            continue

                        extracted_count += 1
                        # Header = first non-empty row
                        header_row = rows[0]
                        data_rows = rows[1:]

                        table_type = _classify_table(header_row)

                        if table_type == "pq":
                            classified_count += 1
                            for i, row in enumerate(data_rows):
                                if not any(c for c in row):
                                    continue
                                # Find the criterion text — longest non-empty cell
                                cells = [c for c in row if c]
                                if not cells:
                                    continue
                                criterion = max(cells, key=len)
                                if len(criterion) < 10:
                                    continue
                                # Map columns to fields using header hints
                                sr = row[0] if row[0] else str(i + 1)
                                clause = ""
                                docs = ""
                                for hi, hdr in enumerate(header_row):
                                    hd = hdr.lower()
                                    if hi < len(row) and row[hi]:
                                        if any(x in hd for x in ["clause", "ref", "section", "para"]):
                                            clause = row[hi]
                                        elif any(x in hd for x in ["document", "proof", "evidence", "required doc"]):
                                            docs = row[hi]
                                # Score this row against Nascent profile
                                score = _score_pq_row(criterion)
                                result["pq_criteria"].append({
                                    "sl_no": sr,
                                    "clause_ref": clause or f"p.{page_no}",
                                    "criteria": criterion,
                                    "documents_required": docs or "As per tender",
                                    "nascent_status": score["status"],
                                    "nascent_remark": score["remark"],
                                    "_source": "table_extract",
                                })

                        elif table_type == "tq":
                            classified_count += 1
                            total_marks = 0
                            for i, row in enumerate(data_rows):
                                if not any(c for c in row):
                                    continue
                                cells = [c for c in row if c]
                                if not cells:
                                    continue
                                # Map columns
                                param = ""
                                marks = ""
                                nascent_score = ""
                                weightage = ""
                                for hi, hdr in enumerate(header_row):
                                    hd = hdr.lower()
                                    if hi < len(row) and row[hi]:
                                        if any(x in hd for x in ["parameter", "criteria", "item", "description"]):
                                            param = row[hi]
                                        elif any(x in hd for x in ["max", "total", "marks", "score"]) and not any(x in hd for x in ["bid", "vendor"]):
                                            marks = row[hi]
                                        elif any(x in hd for x in ["weight", "weightage", "%"]):
                                            weightage = row[hi]
                                if not param:
                                    param = max(cells, key=len) if cells else ""
                                if not param or len(param) < 5:
                                    continue
                                # Try to parse marks
                                try:
                                    m = re.search(r'(\d+)', marks or "")
                                    if m:
                                        total_marks += int(m.group(1))
                                except Exception:
                                    pass
                                result["tq_criteria"].append({
                                    "sl_no": str(i + 1),
                                    "criteria": param,
                                    "max_marks": marks or weightage or "—",
                                    "nascent_estimated": nascent_score or "AI needed",
                                    "nascent_status": "REVIEW",
                                    "nascent_remark": "Upload tender document for AI TQ scoring",
                                    "_source": "table_extract",
                                })
                            if total_marks > 0 and result["tq_criteria"]:
                                result["tq_criteria"].append({
                                    "sl_no": "TOTAL",
                                    "criteria": "TOTAL MARKS",
                                    "max_marks": str(total_marks),
                                    "nascent_estimated": "—",
                                    "nascent_status": "REVIEW",
                                    "nascent_remark": "",
                                    "_source": "table_extract",
                                })

                        elif table_type == "payment":
                            classified_count += 1
                            for i, row in enumerate(data_rows):
                                if not any(c for c in row):
                                    continue
                                cells = [c for c in row if c]
                                if not cells:
                                    continue
                                milestone = ""
                                pct = ""
                                amount = ""
                                condition = ""
                                for hi, hdr in enumerate(header_row):
                                    hd = hdr.lower()
                                    if hi < len(row) and row[hi]:
                                        if any(x in hd for x in ["milestone", "stage", "event", "activity", "description"]):
                                            milestone = row[hi]
                                        elif any(x in hd for x in ["%", "percent", "percentage"]):
                                            pct = row[hi]
                                        elif any(x in hd for x in ["amount", "value", "rs", "inr"]):
                                            amount = row[hi]
                                        elif any(x in hd for x in ["condition", "remark", "note"]):
                                            condition = row[hi]
                                if not milestone:
                                    milestone = cells[0] if cells else ""
                                if not milestone or len(milestone) < 3:
                                    continue
                                result["payment_terms"].append({
                                    "milestone": milestone,
                                    "percentage": pct or "—",
                                    "amount": amount or "—",
                                    "condition": condition or "",
                                    "_source": "table_extract",
                                })

                        elif table_type == "schedule":
                            classified_count += 1
                            for i, row in enumerate(data_rows):
                                if not any(c for c in row):
                                    continue
                                cells = [c for c in row if c]
                                if not cells:
                                    continue
                                activity = max(cells, key=len) if cells else ""
                                if len(activity) < 5:
                                    continue
                                duration = ""
                                timeline = ""
                                for hi, hdr in enumerate(header_row):
                                    hd = hdr.lower()
                                    if hi < len(row) and row[hi]:
                                        if any(x in hd for x in ["duration", "week", "month", "days", "time"]):
                                            duration = row[hi]
                                        elif any(x in hd for x in ["start", "end", "date", "deadline"]):
                                            timeline = row[hi]
                                result["work_schedule"].append({
                                    "activity": activity,
                                    "duration": duration or "—",
                                    "timeline": timeline or "—",
                                    "sl_no": str(i + 1),
                                    "_source": "table_extract",
                                })

                        elif table_type == "unknown" and len(rows) >= 3:
                            # Keep as raw for notes
                            result["raw_tables"].append({
                                "page": page_no,
                                "headers": header_row,
                                "rows": data_rows[:10],  # first 10 rows only
                            })

                except Exception as page_err:
                    logger.debug(f"[TableExtract] Page {page_no} error: {page_err}")
                    continue

        # Quality score — proportion of key table types found
        found = sum([
            bool(result["pq_criteria"]),
            bool(result["tq_criteria"]),
            bool(result["payment_terms"]),
            bool(result["work_schedule"]),
        ])
        result["quality_score"] = found * 25  # 0, 25, 50, 75, 100

        if extracted_count > 0:
            logger.info(
                f"[TableExtract] {pdf_path.name}: "
                f"{extracted_count} tables found, {classified_count} classified, "
                f"PQ={len(result['pq_criteria'])}, TQ={len(result['tq_criteria'])}, "
                f"Pay={len(result['payment_terms'])}, Sched={len(result['work_schedule'])}, "
                f"quality={result['quality_score']}%"
            )
        else:
            logger.info(f"[TableExtract] {pdf_path.name}: No tables detected (likely scanned PDF — AI will handle)")
            result["notes"].append("No structured tables detected in PDF — likely scanned or image-based. AI extraction recommended.")

    except Exception as e:
        logger.warning(f"[TableExtract] Failed for {pdf_path.name}: {e}")
        result["notes"].append(f"Table extraction error: {str(e)[:100]}")
    finally:
        # pdfplumber holds large internal caches — force release
        try:
            gc.collect()
        except Exception:
            pass

    return result


# ── MAIN EXTRACTOR CLASS ───────────────────────────────────────

class TenderExtractor:

    def process_documents(self, doc_files: list) -> dict:
        """
        Process a list of document files and return merged snapshot data.
        HTML is parsed first for portal fields. PDF/DOCX supplement the rest.
        """
        result = {
            "tender_no": "—", "tender_id": "—", "org_name": "—",
            "tender_name": "—", "portal": "—", "tender_type": "—",
            "bid_start_date": "—", "bid_submission_date": "—",
            "bid_opening_date": "—", "commercial_opening_date": "—",
            "prebid_meeting": "Not specified", "prebid_query_date": "Not specified",
            "estimated_cost": "Not specified", "tender_fee": "—",
            "processing_fee": "—", "emd": "—", "emd_exemption": "—",
            "performance_security": "As per tender",
            "contract_period": "—", "bid_validity": "—",
            "post_implementation": "—", "mode_of_selection": "—",
            "no_of_covers": "—", "jv_allowed": "Not specified",
            "technology_mandatory": "—", "location": "—", "contact": "—",
            "files_processed": [],
            "pq_criteria": [], "tq_criteria": [], "scope_items": [],
            "payment_terms": [], "work_schedule": [], "notes": [],
            "_table_extraction_quality": 0,
        }

        # Separate HTML files from document files
        html_files = [f for f in doc_files if Path(f).suffix.lower() in (".html", ".htm")]
        non_html = [f for f in doc_files if Path(f).suffix.lower() not in (".html", ".htm")]

        portal_snapshot = {}

        # ── STEP 1: Parse HTML for portal/snapshot fields ──────
        for hf in html_files:
            hf = Path(hf)
            logger.info(f"[Extractor] Parsing HTML portal data: {hf.name}")
            try:
                _, portal_fields = read_html(hf)
                if portal_fields:
                    snap = extract_portal_snapshot(portal_fields)
                    portal_snapshot.update(snap)
                    result["files_processed"].append(hf.name)
                    logger.info(f"[Extractor] HTML gave {len(snap)} portal fields")
            except Exception as e:
                logger.warning(f"[Extractor] HTML parse failed: {e}")

        # Apply portal snapshot to result (highest priority for these fields)
        PORTAL_PRIORITY_FIELDS = [
            "tender_no", "tender_id", "org_name", "tender_name", "portal",
            "tender_type", "bid_start_date", "bid_submission_date",
            "bid_opening_date", "prebid_meeting", "prebid_query_date",
            "estimated_cost", "tender_fee", "processing_fee", "emd",
            "offer_validity", "mode_of_selection", "no_of_covers",
            "contact", "location",
        ]
        for field in PORTAL_PRIORITY_FIELDS:
            if portal_snapshot.get(field):
                result[field] = portal_snapshot[field]

        # ── STEP 2: Extract text from PDFs / DOCX ─────────────
        for doc in non_html:
            doc = Path(doc)
            try:
                text = read_document(doc)
                if text and text.strip():
                    result["files_processed"].append(doc.name)
                    # Extract snapshot fields from RFP text
                    rfp_snap = extract_snapshot_from_text(text)
                    # Only fill in fields not already populated by portal HTML
                    EMPTY = {"—", "Not specified", "", "As per tender", None}
                    for field, value in rfp_snap.items():
                        if str(result.get(field, "")).strip() in EMPTY and value:
                            result[field] = value
                    logger.info(f"[Extractor] {doc.name}: {len(text)} chars, {len(rfp_snap)} fields extracted")
            except Exception as e:
                logger.warning(f"[Extractor] Failed to read {doc.name}: {e}")

        # ── STEP 3: Table extraction from PDFs (pdfplumber) ────
        # Finds ANY table in the RFP — classifies by headers — replicates exactly.
        # Populates: pq_criteria, tq_criteria, payment_terms, work_schedule, scope_items
        # Zero API cost. AI only called for what this misses.
        pdf_files = [Path(f) for f in non_html if Path(f).suffix.lower() == ".pdf"]
        for pdf in pdf_files:
            try:
                tables = extract_tables_from_pdf(pdf)
                # Merge — only fill if not already populated
                if tables.get("pq_criteria") and not result["pq_criteria"]:
                    result["pq_criteria"] = tables["pq_criteria"]
                    logger.info(f"[Extractor] Tables: {len(result['pq_criteria'])} PQ rows from {pdf.name}")
                if tables.get("tq_criteria") and not result["tq_criteria"]:
                    result["tq_criteria"] = tables["tq_criteria"]
                    logger.info(f"[Extractor] Tables: {len(result['tq_criteria'])} TQ rows from {pdf.name}")
                if tables.get("payment_terms") and not result["payment_terms"]:
                    result["payment_terms"] = tables["payment_terms"]
                    logger.info(f"[Extractor] Tables: {len(result['payment_terms'])} payment rows from {pdf.name}")
                if tables.get("work_schedule") and not result.get("work_schedule"):
                    result["work_schedule"] = tables["work_schedule"]
                    logger.info(f"[Extractor] Tables: {len(result['work_schedule'])} schedule rows from {pdf.name}")
                if tables.get("scope_items") and not result["scope_items"]:
                    result["scope_items"] = tables["scope_items"]
                # Notes from extractor
                result["notes"].extend(tables.get("notes", []))
                # Quality score — tells AI how much was already extracted
                result["_table_extraction_quality"] = tables.get("quality_score", 0)
            except Exception as e:
                logger.warning(f"[Extractor] Table extraction failed for {pdf.name}: {e}")

        return result
