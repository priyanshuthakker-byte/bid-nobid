"""
persist.py — keep small data files alive across Render restarts.

Render's free disk is wiped on every restart / redeploy. Every file registered here is copied to the
Google Drive folder (GDRIVE_FOLDER_ID) in the background when it changes, and restored on startup.
Large per-item files (vault documents, generated bid documents, RFP texts) are backed up the same way
and restored lazily the first time they are asked for.
"""
import threading
from pathlib import Path

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"

# local path → Drive file name (restored at startup)
TRACKED = {
    BASE / "config.json": "app_config.json",
    DATA / "consortium.json": "consortium.json",
    DATA / "watchlist.json": "watchlist.json",
    DATA / "letterhead.docx": "letterhead.docx",
    DATA / "vault_index.json": "vault_index.json",
    DATA / "custom_guidelines.json": "custom_guidelines.json",
    DATA / "users_activity.json": "users_activity.json",
}

_lock = threading.Lock()


def _drive():
    try:
        import gdrive_sync
        return gdrive_sync if gdrive_sync.is_available() else None
    except Exception:
        return None


def backup(path, drive_name: str = None, wait: bool = False):
    """Copy one local file to Drive (background thread unless wait=True)."""
    path = Path(path)
    name = drive_name or TRACKED.get(path) or path.name

    def _go():
        g = _drive()
        if not g or not path.exists():
            return
        try:
            with _lock:
                g.save_to_drive(path, filename=name, content_bytes=path.read_bytes())
        except Exception as e:
            print(f"persist: backup of {name} failed: {e}")
    if wait:
        _go()
    else:
        threading.Thread(target=_go, daemon=True, name=f"persist-{name}").start()


def restore(path, drive_name: str = None) -> bool:
    """Bring one file back from Drive if it is missing locally."""
    path = Path(path)
    if path.exists():
        return True
    g = _drive()
    if not g:
        return False
    try:
        data = g.load_from_drive_bytes(drive_name or TRACKED.get(path) or path.name)
        if data:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            return True
    except Exception as e:
        print(f"persist: restore of {path.name} failed: {e}")
    return False


def restore_all():
    restored = [p.name for p in TRACKED if not p.exists() and restore(p)]
    if restored:
        print(f"persist: restored from Drive — {', '.join(restored)}")
    return restored
