"""
excel.py — presentable Excel outputs (excel-presentable rules): navy title banner + header, Arial,
borders, wrapped text with fitted row heights, colour-filled verdict / status cells, bold money,
freeze panes, A4 landscape print setup. Items never joined with ';' or '|'.
"""
import io
from datetime import date, datetime
from typing import Dict, List

from openpyxl import Workbook

import company
from skills import common
from skills.bnb import TRACKER_COLS
from skills.xlstyle import banner, finish, fit_rows, header, put, status

VERDICT_FILL = {"BID": "green", "CONDITIONAL": "amber", "NO-BID": "red", "REVIEW": "blue"}


def _clean(v) -> str:
    from skills.docstyle import split_items
    return "\n".join(split_items(v)) if v not in (None, "") else ""


def _sheet_date(s) -> str:
    d = common.parse_date(str(s or ""))
    return d.strftime("%d %B %Y") if d else str(s or "")


def tender_register(tenders: List[Dict], title: str = "Tender Register") -> bytes:
    cols = ["Sr.", "T247 ID", "Tender No. / Ref", "Tender Title", "Organisation", "Location", "Value (Rs. Cr)", "EMD",
            "Doc Fee", "MSME Exemption", "Deadline", "Days Left", "Verdict", "Stage", "Analysed", "Reason"]
    widths = [5, 12, 22, 48, 30, 18, 11, 12, 10, 14, 15, 9, 14, 16, 10, 45]
    wb = Workbook(); ws = wb.active; ws.title = "Tenders"
    banner(ws, 1, f"{company.name()} — {title}", len(cols), "title")
    banner(ws, 2, f"Generated {date.today().strftime('%d %B %Y')} · {len(tenders)} tenders", len(cols), "sub")
    header(ws, 3, cols, widths)
    r = 4
    for i, t in enumerate(sorted(tenders, key=lambda x: common.days_left(x.get("deadline", "")) if common.days_left(x.get("deadline", "")) is not None else 9999), 1):
        dl = common.days_left(t.get("deadline", ""))
        v = str(t.get("verdict", "") or "REVIEW")
        vals = [i, t.get("t247_id", ""), t.get("ref_no") or t.get("tender_no", ""), _clean(t.get("brief") or t.get("tender_name", "")),
                _clean(t.get("org_name", "")), t.get("location", ""), t.get("estimated_cost_cr", ""), t.get("emd", ""),
                t.get("doc_fee", ""), t.get("msme_exemption", ""), _sheet_date(t.get("deadline", "")),
                "" if dl is None else dl, v, t.get("status", "Identified"), "Yes" if t.get("bid_no_bid_done") else "No",
                _clean(t.get("reason", ""))[:300]]
        for c, val in enumerate(vals, 1):
            if c == 13:
                put(ws, r, c, val, bold=True, fill=VERDICT_FILL.get(v, "white"), h="center")
            elif c == 7:
                put(ws, r, c, val, bold=True, color="1F4E9F", h="right")
            elif c == 12 and dl is not None and dl <= 3:
                put(ws, r, c, val, bold=True, color="9C0006", fill="red", h="center")
            elif c == 15:
                status(ws, r, c, val)
            else:
                put(ws, r, c, val)
        r += 1
    fit_rows(ws, 4, r - 1, widths)
    finish(ws, 3, len(cols), landscape=True, filt=True, freeze_col=4)
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()


def bnb_tracker_rows(rows: List[List]) -> bytes:
    """BNB-Status sheet: 19 columns exactly, row per tender — copy straight into the BNB workbook."""
    widths = [14, 14, 22, 16, 45, 14, 16, 9, 14, 9, 12, 12, 14, 12, 14, 14, 14, 16, 60]
    wb = Workbook(); ws = wb.active; ws.title = "BNB-Status"
    header(ws, 1, TRACKER_COLS, widths, height=42)
    for r, row in enumerate(rows, 2):
        for c, val in enumerate(row, 1):
            if c == 19:
                v = str(val)
                kind = "NO-BID" if v.startswith("NO-BID") else "CONDITIONAL" if v.startswith("CONDITIONAL") else "BID" if v.startswith("BID") else ""
                put(ws, r, c, v, bold=bool(kind), fill=VERDICT_FILL.get(kind))
            elif c in (15, 16, 17):
                put(ws, r, c, val, bold=True, color="1F4E9F")
            elif c == 14:
                status(ws, r, c, val)
            else:
                put(ws, r, c, val)
    fit_rows(ws, 2, max(2, len(rows) + 1), widths)
    finish(ws, 1, len(TRACKER_COLS), landscape=True)
    buf = io.BytesIO(); wb.save(buf); return buf.getvalue()


def tracker_row_from_tender(t: Dict) -> List:
    bnb = t.get("bnb_form") or {}
    tr = bnb.get("tracker", {}) or {}
    dl = common.days_left(tr.get("deadline") or t.get("deadline", ""))
    dl2 = common.days_left(tr.get("preBidDate") or t.get("prebid_meeting", ""))
    remarks = bnb.get("tracker_remarks") or f"{t.get('verdict', 'REVIEW')} — {str(t.get('reason', ''))[:120]}"
    return [_sheet_date(t.get("bnb_mail_date") or date.today()), tr.get("tenderId") or t.get("t247_id", ""),
            tr.get("referenceNo") or t.get("ref_no") or t.get("tender_no", ""), tr.get("portal") or t.get("portal", ""),
            tr.get("title") or t.get("brief") or t.get("tender_name", ""), _sheet_date(tr.get("publishedDate", "")),
            _sheet_date(tr.get("deadline") or t.get("deadline", "")), "" if dl is None else dl,
            _sheet_date(tr.get("preBidDate", "")), "" if dl2 is None else dl2,
            "Yes" if t.get("prebid_sent_heads") else "", "Yes" if t.get("prebid_sent") else "", "",
            tr.get("emdExemption") or ("Yes" if str(t.get("msme_exemption", "")).lower().startswith("y") else ""),
            tr.get("emdAmount") or t.get("emd", ""), tr.get("processingFee") or t.get("doc_fee", ""),
            tr.get("tenderAmount") or t.get("estimated_cost", "") or "Not Mention", tr.get("jv") or t.get("jv_allowed", ""),
            str(remarks).replace(";", ",").replace("|", ",")[:160]]
