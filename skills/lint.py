"""
lint.py — quality gate for every generated .docx / .xlsx (port of nascent-core doc_lint.py).
Company data comes from nascent_profile.json, so leavers / retired address stay current.
"""
import html
import re
import zipfile
from pathlib import Path
from typing import Dict, List

import company

ERR = [
    (r"\[object Object\]|\[objec", "Broken page-number / field code ('[object Object]')"),
    (r"\bundefined\b|\bNaN\b", "Script leftover ('undefined' / 'NaN')"),
    (r"ð[\x80-\xbf]|â€|Ã[\x80-\xbf]", "Mojibake — emoji / quote decoded wrongly"),
    (r"Lorem ipsum|XXXX|\{\{|\}\}", "Template placeholder left in text"),
]
WARN = [
    (r"\bCONFIRM\b|\[CONFIRM", "Open CONFIRM item — resolve before submission"),
    (r"\bTBD\b|\bTBC\b|to be decided", "TBD / TBC left in text"),
    (r"CMMI", "CMMI cited — certificate expires 19-Dec-2026; check bid validity / attach renewal"),
    (r"Nascent Infotech\b|Nascent Info Tech\b|NascentInfo\b", "Company name variant — use the full registered name"),
]
EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-⛿✀-✒✔-✖✘-➿]")


def _txt(xml: str) -> str:
    xml = re.sub(r"</w:p>|</w:tc>", "<w:t>\n</w:t>", xml)
    return html.unescape("".join(re.findall(r"<w:t(?:\s[^>]*)?>([^<]*)</w:t>", xml)))


def _docx(data: bytes):
    import io
    z = zipfile.ZipFile(io.BytesIO(data))
    texts, cells = [], []
    for n in z.namelist():
        if re.match(r"word/(document|header\d*|footer\d*)\.xml$", n):
            x = z.read(n).decode("utf8", "replace")
            texts.append(_txt(x))
            if n == "word/document.xml":
                cells += [_txt(tc) for tc in re.findall(r"<w:tc>.*?</w:tc>", x, flags=re.S)]
    return "\n".join(texts), cells


def _xlsx(data: bytes):
    import io
    z = zipfile.ZipFile(io.BytesIO(data))
    t = ""
    for n in z.namelist():
        if n.startswith("xl/sharedStrings") or n.startswith("xl/worksheets/sheet"):
            t += html.unescape(" ".join(re.findall(r"<t[^>]*>([^<]*)</t>", z.read(n).decode("utf8", "replace")))) + "\n"
    return t, []


def lint_bytes(data: bytes, name: str, client: str = None, forbid: List[str] = None) -> Dict:
    text, cells = _docx(data) if name.lower().endswith(".docx") else _xlsx(data)
    return lint_text(text, name, cells, client, forbid)


def lint_text(text: str, name: str, cells: List[str] = None, client: str = None, forbid: List[str] = None) -> Dict:
    out = {"file": name, "errors": [], "warnings": [], "to_fill": []}
    for rx, msg in ERR:
        for m in set(re.findall(rx, text)):
            out["errors"].append(f"{msg}: '{m}'")
    for old in company.co().get("address_retired", []) or []:
        if old and old in text:
            out["errors"].append(f"Retired Nascent address / PIN present: '{old}'")
    if EMOJI.search(text):
        out["errors"].append("Emoji in document (prints as boxes on govt PCs / portals)")
    for rx, msg in WARN:
        if re.search(rx, text):
            out["warnings"].append(msg)
    for c in cells or []:
        if re.search(r"\S\s*;\s*\S", c) and len(c) < 600 and not re.search(r"&\w+;", c):
            out["warnings"].append(f"';' used as separator inside a cell: '{c[:70]}...'")
        if " | " in c:
            out["warnings"].append(f"'|' used as separator inside a cell: '{c[:70]}...'")
    for person in (company.profile().get("employees") or {}).get("left_nascent", []):
        last = person.replace("Dr. ", "")
        if last and last in text:
            out["errors"].append(f"Person who has left Nascent is named: {person}")
    for e in (company.profile().get("contacts") or {}).get("never_cc", []):
        if e in text:
            out["errors"].append(f"Bouncing e-mail address present: {e}")
    if client and client.split(",")[0].strip().lower()[:25] not in text.lower():
        out["warnings"].append(f"Client name '{client[:40]}' not found — check the document belongs to this tender")
    for f in forbid or []:
        if f and f.lower() in text.lower():
            out["errors"].append(f"Leftover from another bid: '{f}'")
    blanks = re.findall(r"_{5,}|==[^=]{2,60}==|\[Affix[^\]]*\]", text)
    if blanks:
        out["to_fill"].append(f"{len(blanks)} signature / stamp / blank fields to complete by hand")
    out["verdict"] = "FAIL" if out["errors"] else ("CHECK" if out["warnings"] else "PASS")
    return out
