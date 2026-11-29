"""
money.py — EMD, tender fee, bank guarantee and security deposit tracker, kept on each tender (tender["money"]).

Entry: {id, type, amount, mode, ref_no, bank, paid_on, valid_till, status, refund_on, notes, updated_by, updated_at}
Types   : EMD · Tender fee · Processing fee · Performance BG · Security deposit · Other
Status  : To pay · Paid · Exempted · Refund due · Refunded · Forfeited · Released · Adjusted
Automatic steps (never overwrite what a person entered):
  - stage → Submitted : EMD and tender fee entries created from the tender's amounts ("Paid", or "Exempted" for MSE)
  - stage → Lost / Not Interested / No-Bid after paying : EMD becomes "Refund due"
  - stage → Won       : a "Performance BG — To pay" entry is added; EMD stays until adjusted / refunded
"""
import re
import uuid
from datetime import date, datetime
from typing import Dict, List

TYPES = ["EMD", "Tender fee", "Processing fee", "Performance BG", "Security deposit", "Other"]
STATUSES = ["To pay", "Paid", "Exempted", "Refund due", "Refunded", "Forfeited", "Released", "Adjusted"]
BLOCKED = {"Paid"}                      # money out and still with the client (refundable types)
REFUNDABLE = {"EMD", "Performance BG", "Security deposit"}


def amount(v) -> float:
    try:
        return float(re.sub(r"[^\d.]", "", str(v)) or 0)
    except Exception:
        return 0.0


def parse_date(s):
    from skills.common import parse_date as _p
    return _p(s)


def _exempt(t: Dict) -> bool:
    v = str(t.get("msme_exemption") or t.get("msme_exempt") or "").strip().lower()
    return v in ("yes", "y", "true", "exempted", "allowed") or v.startswith("yes")


def new_entry(**kw) -> Dict:
    e = {"id": uuid.uuid4().hex[:10], "type": "EMD", "amount": 0, "mode": "", "ref_no": "", "bank": "", "paid_on": "",
         "valid_till": "", "status": "To pay", "refund_on": "", "notes": ""}
    e.update({k: v for k, v in kw.items() if v is not None})
    e["amount"] = amount(e.get("amount"))
    e["updated_at"] = datetime.now().isoformat(timespec="seconds")
    return e


def on_stage_change(t: Dict, stage: str, user: str = "") -> List[str]:
    """Automatic entries when a tender moves stage. Returns what was done (for the activity log)."""
    m = t.setdefault("money", [])
    done = []
    has = lambda typ: next((e for e in m if e.get("type") == typ), None)
    if stage == "Submitted":
        if not has("EMD"):
            emd = amount(t.get("emd"))
            if _exempt(t):
                m.append(new_entry(type="EMD", amount=emd, status="Exempted", notes="MSE exemption (check NIT)", updated_by=user))
                done.append("EMD marked exempted (MSE)")
            elif emd:
                m.append(new_entry(type="EMD", amount=emd, status="Paid", paid_on=date.today().strftime("%d-%m-%Y"),
                                   notes="Created on submission — check date, add mode / ref no.",
                                   updated_by=user))
                done.append(f"EMD Rs {emd:,.0f} recorded as paid")
        if not has("Tender fee"):
            fee = amount(t.get("doc_fee") or t.get("tender_fee"))
            if fee:
                m.append(new_entry(type="Tender fee", amount=fee, status="Paid", paid_on=date.today().strftime("%d-%m-%Y"),
                                   notes="Created on submission — check date", updated_by=user))
                done.append(f"Tender fee Rs {fee:,.0f} recorded")
    if stage in ("Lost", "Not Interested", "No-Bid"):
        for e in m:
            if e.get("type") == "EMD" and e.get("status") == "Paid":
                e["status"] = "Refund due"
                e["updated_at"] = datetime.now().isoformat(timespec="seconds")
                done.append("EMD now refund due")
    if stage == "Won" and not has("Performance BG"):
        m.append(new_entry(type="Performance BG", status="To pay", notes="Amount and validity as per LoA / contract", updated_by=user))
        done.append("Performance BG added to submit")
    return done


def alerts_for(e: Dict, t: Dict) -> List[str]:
    out = []
    today = date.today()
    vt = parse_date(e.get("valid_till"))
    if vt and e.get("status") in ("Paid", "To pay") and e.get("type") in ("EMD", "Performance BG", "Security deposit"):
        d = (vt - today).days
        if d < 0:
            out.append(f"validity expired {-d} days ago")
        elif d <= 30:
            out.append(f"validity ends in {d} days — extend or release")
    if e.get("status") == "Refund due":
        since = None
        for k in ("outcome_date", "status_updated_at"):
            try:
                since = datetime.fromisoformat(str(t.get(k) or "")[:19]).date()
                break
            except Exception:
                continue
        out.append("refund pending" + (f" {(today - since).days} days" if since else "") + " — follow up with the client")
    if e.get("status") == "To pay":
        dl = parse_date(t.get("deadline"))
        if dl and 0 <= (dl - today).days <= 3:
            out.append(f"to pay before bid due ({dl.strftime('%d-%m-%Y')})")
    return out
