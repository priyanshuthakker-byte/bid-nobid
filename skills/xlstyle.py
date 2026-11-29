"""xlstyle.py — Nascent house style for presentable, accurate Excel files (openpyxl).
Import:  import sys; sys.path.insert(0, '<skill>/scripts'); from xlstyle import *
Main helpers
  banner(ws, row, text, ncols, kind)      merged title / sub-title / info / note row
  header(ws, row, cols, widths)           navy header row, white bold, centred, wrapped, borders
  rich(runs, size)                        CellRichText from [(text, flag)] — flags below
  put(ws, r, c, value, **style)           write a cell with font / fill / align / border in one call
  fit_rows(ws, first, last, widths)       estimate row heights for wrapped text (Excel has no auto-fit on open)
  finish(ws, header_row, ncols, landscape) freeze panes, autofilter, print titles, fit-to-width, margins
  legend(ws, row, items, ncols)           colour legend line(s)
Run flags (same as the Word builders):
  0 plain · 1 ask (bold blue) · 2 existing RFP text (dark grey) · 3 suggested text (bold teal)
  4 bold label · 5 key / problem phrase (bold dark red) · 6 positive (bold green) · 7 note (grey italic)
  8 guideline (blue italic) · 9 bold navy
"""
import math
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.cell.rich_text import CellRichText, TextBlock
from openpyxl.cell.text import InlineFont
from openpyxl.utils import get_column_letter

FONT = 'Arial'
NAVY, GOLD, BLUE, TEAL, RED, GREEN, GREY = '1F3864', 'BF8F00', '1F4E9F', '1F5F7A', '9C0006', '276221', '595959'
FILL = {'navy': NAVY, 'gold': 'FFF2CC', 'amber': 'FFEB9C', 'green': 'C6EFCE', 'red': 'FFC7CE', 'grey': 'F2F2F2',
        'blue': 'DDEBF7', 'teal': 'E2F0F4', 'white': 'FFFFFF', 'optional': 'FFF2CC'}
thin = Side(style='thin', color='A6A6A6'); med = Side(style='medium', color=NAVY)
BORDER = Border(left=thin, right=thin, top=thin, bottom=thin)
STATUS = {'met': ('C6EFCE', GREEN), 'yes': ('C6EFCE', GREEN), 'ready': ('C6EFCE', GREEN), 'available': ('C6EFCE', GREEN),
          'conditional': ('FFEB9C', '9C5700'), 'to arrange': ('FFEB9C', '9C5700'), 'partly': ('FFEB9C', '9C5700'),
          'not met': ('FFC7CE', RED), 'no': ('FFC7CE', RED), 'not available': ('FFC7CE', RED), 'rejected': ('FFC7CE', RED),
          'info': ('E7E6E6', '404040'), 'n.a.': ('E7E6E6', '404040')}
_FL = {0: {}, 1: dict(b=True, color=BLUE), 2: dict(color='404040'), 3: dict(b=True, color=TEAL), 4: dict(b=True),
       5: dict(b=True, color=RED), 6: dict(b=True, color=GREEN), 7: dict(i=True, color='7F7F7F'), 8: dict(i=True, color=BLUE),
       9: dict(b=True, color=NAVY)}

def rich(runs, size=9):
    """runs: list of (text, flag) or plain str. Returns CellRichText (or str if no formatting)."""
    if isinstance(runs, str): return runs
    out = CellRichText()
    for r in runs:
        t, f = (r, 0) if isinstance(r, str) else (r[0], r[1] if len(r) > 1 else 0)
        o = _FL.get(f, {})
        out.append(TextBlock(InlineFont(rFont=FONT, sz=size, b=o.get('b'), i=o.get('i'), color=o.get('color', '000000')), str(t)))
    return out

def plain(runs):
    return runs if isinstance(runs, str) else ''.join(r if isinstance(r, str) else str(r[0]) for r in runs)

def put(ws, r, c, v, size=9, bold=False, color='000000', fill=None, h='left', v_='top', wrap=True, border=True, italic=False, fmt=None):
    cell = ws.cell(row=r, column=c, value=v)
    if not isinstance(v, CellRichText):
        cell.font = Font(name=FONT, size=size, bold=bold, italic=italic, color=color)
    cell.alignment = Alignment(horizontal=h, vertical=v_, wrap_text=wrap)
    if fill: cell.fill = PatternFill('solid', fgColor=FILL.get(fill, fill))
    if border: cell.border = BORDER
    if fmt: cell.number_format = fmt
    return cell

def banner(ws, row, text, ncols, kind='title', height=None):
    """kind: title (navy, white 14 bold) · sub (light blue, navy bold 10) · info (white, 9) · note (gold, dark-red italic 9)"""
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=ncols)
    st = {'title': dict(size=14, bold=True, color='FFFFFF', fill='navy', h='center', h_=30),
          'sub': dict(size=10, bold=True, color=NAVY, fill='blue', h='center', h_=36),
          'info': dict(size=9, bold=False, color='000000', fill=None, h='left', h_=30),
          'note': dict(size=9, bold=True, color=RED, fill='gold', h='left', h_=30)}[kind]
    for c in range(1, ncols + 1):
        cell = ws.cell(row=row, column=c)
        if st['fill']: cell.fill = PatternFill('solid', fgColor=FILL[st['fill']])
        cell.border = BORDER
    c = ws.cell(row=row, column=1, value=text)
    if not isinstance(text, CellRichText):
        c.font = Font(name=FONT, size=st['size'], bold=st['bold'], color=st['color'], italic=(kind == 'note'))
    c.alignment = Alignment(horizontal=st['h'], vertical='center', wrap_text=True)
    ws.row_dimensions[row].height = height or st['h_']

def header(ws, row, cols, widths=None, height=36):
    for i, h in enumerate(cols, 1):
        put(ws, row, i, h, size=10, bold=True, color='FFFFFF', fill='navy', h='center', v_='center')
        if widths: ws.column_dimensions[get_column_letter(i)].width = widths[i - 1]
    ws.row_dimensions[row].height = height

def status(ws, r, c, text, size=9):
    """Colour-filled status cell (Met / Not Met / Conditional / Ready / To Arrange …)."""
    k = str(text).strip().lower(); f, col = STATUS.get(k, STATUS.get(k.split(' (')[0], ('FFFFFF', '000000')))
    return put(ws, r, c, text, size=size, bold=True, color=col, fill=f, h='center', v_='center')

def legend(ws, row, items, ncols):
    """items: [(fill_hex_or_key, label)] → one merged line of coloured labels via rich text + first-cell fills."""
    txt = rich([(lab + '     ', 4) for _, lab in items], 9)
    banner(ws, row, txt, ncols, 'info', height=20)

def _lines(text, width_chars):
    n = 0
    for para in str(text).split('\n'):
        n += max(1, math.ceil(len(para) / max(1, width_chars)))
    return n

def fit_rows(ws, first, last, widths, size=9, min_h=18, max_h=409):
    """Estimate row heights so wrapped text is fully visible (Excel does not auto-fit rows written by openpyxl)."""
    lh = size * 1.35
    for r in range(first, last + 1):
        best = 1
        for c, w in enumerate(widths, 1):
            v = ws.cell(row=r, column=c).value
            if v is None: continue
            t = ''.join(str(x.text if hasattr(x, 'text') else x) for x in v) if isinstance(v, CellRichText) else str(v)
            best = max(best, _lines(t, w * 1.4 * 9 / size))
        ws.row_dimensions[r].height = min(max_h, max(min_h, best * lh + 6))

def finish(ws, header_row, ncols, landscape=True, filt=False, freeze_col=1):
    ws.freeze_panes = ws.cell(row=header_row + 1, column=freeze_col)
    if filt: ws.auto_filter.ref = f"A{header_row}:{get_column_letter(ncols)}{ws.max_row}"
    ws.print_title_rows = f'{header_row}:{header_row}'
    ws.page_setup.orientation = 'landscape' if landscape else 'portrait'
    ws.page_setup.paperSize = ws.PAPERSIZE_A4
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.page_setup.fitToWidth = 1; ws.page_setup.fitToHeight = 0
    ws.page_margins.left = ws.page_margins.right = 0.4; ws.page_margins.top = ws.page_margins.bottom = 0.5
    ws.sheet_view.showGridLines = False
    ws.oddFooter.right.text = 'Page &P of &N'; ws.oddFooter.right.size = 8
