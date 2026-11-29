"""Full tender text per tender (the DB only keeps a 5K preview).
Saved gzip-compressed under data/tender_text/ and backed up to Google Drive when connected,
so the skills can work on the whole RFP without re-uploading it."""
import gzip
import re
from pathlib import Path

DIR = Path(__file__).resolve().parent.parent / "data" / "tender_text"
DIR.mkdir(parents=True, exist_ok=True)


def _safe(tid: str) -> str:
    return re.sub(r"[^\w\-]", "_", str(tid))[:60] or "unknown"


def path_for(tid: str) -> Path:
    return DIR / f"{_safe(tid)}.txt.gz"


def save(tid: str, text: str) -> None:
    if not tid or not text:
        return
    p = path_for(tid)
    p.write_bytes(gzip.compress(text.encode("utf-8")))
    try:
        from gdrive_sync import is_available, save_to_drive
        if is_available():
            save_to_drive(p, filename=f"tender_text_{p.name}", content_bytes=p.read_bytes())
    except Exception:
        pass


def load(tid: str) -> str:
    p = path_for(tid)
    if not p.exists():
        try:
            from gdrive_sync import is_available, load_from_drive_bytes
            if is_available():
                b = load_from_drive_bytes(f"tender_text_{p.name}")
                if b:
                    p.write_bytes(b)
        except Exception:
            pass
    if p.exists():
        try:
            return gzip.decompress(p.read_bytes()).decode("utf-8", "ignore")
        except Exception:
            return ""
    return ""
