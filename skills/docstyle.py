"""
docstyle.py — Nascent Word house style for every document the skills build (python-docx).

Rich lines: a cell / paragraph line is either a plain string or {"k": kind, "t": text}.
Kinds (same meaning as the bid-no-bid-v2 builder):
  ok    green bold with a tick          — proof that a criterion is met
  risk  red bold                        — not met / risk / working that fails
  key   bold, yellow highlight          — must-see fact, condition to fulfil
  asm   grey italic                     — assumption
  corr  orange bold                     — changed by a corrigendum
  hit   green bold "(Nascent)"          — the TQ slab Nascent reaches
  b     bold
  pbq   bold blue "> PBQ-nn"            — pre-bid query marker
House rules applied everywhere: items never joined with ";" or "|" (split onto new lines),
list markers a) b) (i) 1. start on a new line, no emoji (they print as boxes on govt PCs).
"""
import io
import re
from datetime import date
from pathlib import Path
from typing import Any, Iterable, List

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

import company

ROOT = Path(__file__).resolve().parent.parent
LOGO = ROOT / "assets" / "logo.png"
LETTERHEAD = ROOT / "data" / "letterhead.docx"

NAVY, GOLD, GREEN, RED, ORANGE, GREY, BLUE = "1F3864", "BF8F00", "1E7B34", "C00000", "C55A11", "7F7F7F", "1F4E9F"
FILL = {"navy": "1F3864", "gold": "FFF2CC", "green": "C6EFCE", "red": "FFC7CE", "amber": "FFEB9C",
        "grey": "D9D9D9", "light": "F2F2F2", "blue": "DDEBF7"}
FONT = "Arial"

EMOJI = re.compile("[\U0001F300-\U0001FAFF☀-⛿✀-✒✔-✖✘-➿️]")
_MARKER = re.compile(r"\s+(?=(?:\(?[a-z]\)|\([ivx]+\)|[ivx]+\)|\d{1,2}\.)\s)")


# ── text hygiene ──────────────────────────────────────────────
def clean(text: Any) -> str:
    s = "" if text is None else str(text)
    s = EMOJI.sub("", s)
    for old in company.co().get("address_retired", []) or []:
        if old and old in s:
            s = s.replace(old, "")
    return s.strip()


def split_items(text: Any) -> List[str]:
    """House rule: never ';' or '|' as separators, and list markers start on a new line."""
    s = clean(text)
    if not s:
        return []
    s = re.sub(r"\s*[;|]\s*(?=\S)", "\n", s)
    s = _MARKER.sub("\n", s)
    return [ln.strip() for ln in s.split("\n") if ln.strip()]


def as_lines(v: Any) -> List[Any]:
    """Normalise a value into rich lines."""
    if v is None:
        return []
    if isinstance(v, dict) and ("t" in v or "k" in v):
        out = split_items(v.get("t", ""))
        return [{"k": v.get("k", ""), "t": out[0]}] + out[1:] if out else []
    if isinstance(v, (list, tuple)):
        out = []
        for x in v:
            out.extend(as_lines(x))
        return out
    return split_items(v)


# ── low level ─────────────────────────────────────────────────
def shade(cell, hex_fill: str):
    tcPr = cell._tc.get_or_add_tcPr()
    for old in tcPr.findall(qn("w:shd")):
        tcPr.remove(old)
    sh = OxmlElement("w:shd")
    sh.set(qn("w:val"), "clear"); sh.set(qn("w:color"), "auto"); sh.set(qn("w:fill"), FILL.get(hex_fill, hex_fill))
    tcPr.append(sh)


def _run(p, text, bold=False, italic=False, color=None, size=9.5, highlight=False):
    r = p.add_run(text)
    r.font.name = FONT
    r._element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    r.font.size = Pt(size)
    r.bold, r.italic = bold, italic
    if color:
        r.font.color.rgb = RGBColor.from_string(color)
    if highlight:
        r.font.highlight_color = WD_COLOR_INDEX.YELLOW
    return r


def write_line(p, line, size=9.5, default_bold=False):
    if isinstance(line, dict):
        k, t = line.get("k", ""), clean(line.get("t", ""))
    else:
        k, t = "", clean(line)
    if k == "ok":
        _run(p, "✓ " + t, bold=True, color=GREEN, size=size)
    elif k == "risk":
        _run(p, t, bold=True, color=RED, size=size)
    elif k == "key":
        _run(p, t, bold=True, size=size, highlight=True)
    elif k == "asm":
        _run(p, t, italic=True, color=GREY, size=size)
    elif k == "corr":
        _run(p, t, bold=True, color=ORANGE, size=size)
    elif k == "hit":
        _run(p, t + " (Nascent)", bold=True, color=GREEN, size=size)
    elif k == "pbq":
        _run(p, "> " + t, bold=True, color=BLUE, size=size)
    elif k == "b":
        _run(p, t, bold=True, size=size)
    else:
        _run(p, t, bold=default_bold, size=size)


def para(container, lines, size=9.5, bold=False, align=None, space_after=3, style=None):
    """Write each rich line as its own paragraph. Returns the last paragraph."""
    p = None
    for ln in as_lines(lines) or [""]:
        p = container.add_paragraph(style=style) if style else container.add_paragraph()
        p.paragraph_format.space_after = Pt(space_after)
        p.paragraph_format.space_before = Pt(0)
        if align:
            p.alignment = align
        write_line(p, ln, size=size, default_bold=bold)
    return p


def cell_write(cell, lines, size=9, bold=False, fill=None, align=None, color=None):
    cell.text = ""
    first = True
    for ln in as_lines(lines) or [""]:
        p = cell.paragraphs[0] if first else cell.add_paragraph()
        first = False
        p.paragraph_format.space_after = Pt(1)
        if align:
            p.alignment = align
        if color and not isinstance(ln, dict):
            _run(p, clean(ln), bold=bold, color=color, size=size)
        else:
            write_line(p, ln, size=size, default_bold=bold)
    if fill:
        shade(cell, fill)


def heading(doc, text, level=1, number=None):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10 if level == 1 else 6)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    label = f"{number}. {text}" if number else text
    _run(p, label, bold=True, color=NAVY, size=12 if level == 1 else 10.5)
    if level == 1:
        pPr = p._p.get_or_add_pPr()
        bdr = OxmlElement("w:pBdr"); bot = OxmlElement("w:bottom")
        for a, v in (("w:val", "single"), ("w:sz", "6"), ("w:space", "1"), ("w:color", NAVY)):
            bot.set(qn(a), v)
        bdr.append(bot); pPr.append(bdr)
    return p


def _repeat_header(row):
    trPr = row._tr.get_or_add_trPr()
    h = OxmlElement("w:tblHeader"); h.set(qn("w:val"), "true"); trPr.append(h)


def table(doc, headers: List[str], rows: Iterable[List[Any]], widths_cm: List[float] = None,
          header_fill="navy", header_color="FFFFFF", size=8.5, status_col: int = None):
    """Grid table. Each cell value may be rich lines. status_col gets Met / Conditional / Not Met fill."""
    rows = list(rows)
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(headers):
        c = t.rows[0].cells[i]
        cell_write(c, h, size=size, bold=True, fill=header_fill, color=header_color, align=WD_ALIGN_PARAGRAPH.CENTER)
    _repeat_header(t.rows[0])
    for r in rows:
        cells = t.add_row().cells
        for i in range(len(headers)):
            v = r[i] if i < len(r) else ""
            cell_write(cells[i], v, size=size)
            if status_col is not None and i == status_col:
                s = str(v if not isinstance(v, dict) else v.get("t", "")).lower()
                fill = "red" if "not met" in s else "amber" if ("conditional" in s or "partly" in s or "review" in s) else "green" if ("met" in s or "compliant" in s) else None
                if fill:
                    shade(cells[i], fill)
    if widths_cm:
        for row in t.rows:
            for i, w in enumerate(widths_cm[:len(headers)]):
                row.cells[i].width = Cm(w)
    return t


def kv_table(doc, rows: List[List[Any]], key_rows: Iterable[int] = (), widths_cm=(5.5, 12.0), size=9):
    """Two-column label | value table; key_rows get a gold label cell."""
    t = doc.add_table(rows=0, cols=2)
    t.style = "Table Grid"
    keys = set(key_rows)
    for i, (k, v) in enumerate(rows):
        cells = t.add_row().cells
        cell_write(cells[0], k, size=size, bold=True, fill="gold" if i in keys else "light")
        cell_write(cells[1], v, size=size)
    for row in t.rows:
        row.cells[0].width, row.cells[1].width = Cm(widths_cm[0]), Cm(widths_cm[1])
    return t


# ── page setup ────────────────────────────────────────────────
def _a4(section, landscape=False):
    w, h = Cm(21.0), Cm(29.7)
    section.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
    section.page_width, section.page_height = (h, w) if landscape else (w, h)
    section.left_margin = section.right_margin = Cm(1.6)
    section.top_margin = Cm(1.8); section.bottom_margin = Cm(1.6)


def new_section(doc, landscape: bool):
    from docx.enum.section import WD_SECTION
    s = doc.add_section(WD_SECTION.NEW_PAGE)
    _a4(s, landscape)
    return s


def _page_number(paragraph, prefix=""):
    if prefix:
        _run(paragraph, prefix, size=7.5, color=GREY)
    r = paragraph.add_run()
    for tag, txt in (("begin", None), (None, "PAGE"), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar"); el.set(qn("w:fldCharType"), tag)
        else:
            el = OxmlElement("w:instrText"); el.set(qn("xml:space"), "preserve"); el.text = txt
        r._r.append(el)
    r.font.size = Pt(7.5)


def new_document(letterhead=False, footer_text="", landscape=False):
    """Blank A4 document. letterhead=True uses the uploaded data/letterhead.docx when present,
    otherwise draws the Nascent letterhead (logo + name + address + IDs) in the page header."""
    if letterhead and LETTERHEAD.exists():
        doc = Document(str(LETTERHEAD))
        body = doc.element.body
        for el in list(body):
            if el.tag != qn("w:sectPr"):
                body.remove(el)
        return doc
    doc = Document()
    st = doc.styles["Normal"]; st.font.name = FONT; st.font.size = Pt(9.5)
    st.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
    s = doc.sections[0]
    _a4(s, landscape)
    if letterhead:
        hdr = s.header
        p = hdr.paragraphs[0]
        if LOGO.exists():
            p.add_run().add_picture(str(LOGO), height=Cm(1.1))
        lines = company.letterhead_lines()
        p2 = hdr.add_paragraph(); p2.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        _run(p2, lines[0], bold=True, color=NAVY, size=11)
        for ln in lines[1:]:
            q = hdr.add_paragraph(); q.alignment = WD_ALIGN_PARAGRAPH.RIGHT
            q.paragraph_format.space_after = Pt(0)
            _run(q, ln, size=7.5, color="404040")
    fp = s.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _page_number(fp, prefix=(footer_text + "  |  Page ") if footer_text else "Page ")
    return doc


def to_bytes(doc) -> bytes:
    buf = io.BytesIO(); doc.save(buf); return buf.getvalue()


# ── naming (nascent-core Tender Key rule) ─────────────────────
def _slug(s: str, n=30) -> str:
    return re.sub(r"_+", "_", re.sub(r"[^\w\-]", "_", clean(s)))[:n].strip("_") or "x"


def tender_key(tender: dict, with_t247=True) -> str:
    tno = _slug(tender.get("tender_no") or tender.get("ref_no") or "", 40)
    tid = str(tender.get("t247_id") or "").strip()
    parts = [tno] if tno and tno != "x" else []
    if with_t247 and tid and not tid.startswith("A-"):
        parts.append(f"T247-{_slug(tid, 20)}")
    return "_".join(parts) or _slug(tid or "Tender")


def file_name(tender: dict, kind: str, extra: str = "", ext="docx", with_t247=True) -> str:
    auth = _slug((tender.get("org_short") or tender.get("org_name") or "Authority").split(",")[0], 18)
    short = _slug(tender.get("short_name") or tender.get("tender_name") or tender.get("brief") or "", 24)
    bits = [tender_key(tender, with_t247), kind, auth, short] + ([extra] if extra else []) + [date.today().strftime("%d%b%y")]
    return "_".join(b for b in bits if b) + f".{ext}"
