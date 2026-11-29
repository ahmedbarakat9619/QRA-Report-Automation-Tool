"""Fill a table of any company template by reading its column headers.

Each table kind has a list of records (dicts). For every column the header text (and the caption, for context such
as 'LSIR' / 'Outdoor') is matched against field rules; unknown columns are left empty and reported.
"""
import re

from docx.oxml.ns import qn

from . import docx_ops as X
from .word import fill_template_table

_DATA = re.compile(r'^\s*[-+]?(\d|\.\d)')

# (regex on the column header (lower case), field). First match wins. {m} = measure from caption (lsir/irpa/pll)
FIELD_RULES = [
    (r'^\s*(no\.?|#|s\.?\s*n\.?|sr\.?)\s*$', 'no'),
    (r'occupational|non.?hydrocarbon', None),
    (r'pll.*out', 'pll_out'), (r'pll.*in', 'pll_in'), (r'pll.*tot|tot.*pll|^\s*pll\s*$', 'pll_total'),
    (r'irpa.*out', 'irpa_out'), (r'irpa.*in', 'irpa_in'), (r'irpa.*tot|tot.*irpa|process irpa|^\s*irpa\s*$', 'irpa_total'),
    (r'lsir.*out', 'lsir_out'), (r'lsir.*in', 'lsir_in'), (r'lsir.*tot|tot.*lsir|^\s*lsir\s*$', 'lsir_total'),
    (r'manning|population|persons|no\. of (people|persons)|headcount', 'manning'),
    (r'hours', 'hours'), (r'days', 'days'), (r'exposure|occupancy', 'exposure'),
    (r'criteri|alarp|acceptab|tolerab|risk level|region', 'criteria'),
    (r'jet', 'ev_jet'), (r'pool', 'ev_pool'), (r'flash', 'ev_flash'), (r'explos|overpressure|vce', 'ev_explosion'),
    (r'fireball|fire ball|bleve', 'ev_fireball'), (r'toxic', 'ev_toxic'),
    (r'small|minor', 'small'), (r'medium', 'medium'), (r'large', 'large'), (r'ruptur|catastroph|fbr|full.?bore', 'rupture'),
    (r'frequen.*exceed|exceed', 'frequency'),
    (r'pressure', 'pressure'), (r'temperature', 'temperature'), (r'stream|fluid|material|phase', 'fluid'),
    (r'diameter|size', 'diameter'), (r'length', 'length'), (r'flow', 'flow'), (r'inventory|hold.?up|volume', 'inventory'),
    (r'descript', 'description'),
    (r'outdoor', '{m}_out'), (r'indoor', '{m}_in'), (r'total', '{m}_total'),
    (r'worker|group|location|building|receptor|name|area|section|is\s*no|source|point|rrp', 'name'),
]


def header_rows(tbl_el, names=()):
    """Number of leading header rows: rows before the first row holding data (a number or a known name)."""
    names = {re.sub(r'\W', '', n.lower()) for n in names if n}
    rows = tbl_el.findall(qn('w:tr'))
    for i, tr in enumerate(rows[:4]):
        cells = [X.p_text(tc).strip() for tc in tr.findall(qn('w:tc'))]
        if any(_DATA.match(c) for c in cells[1:]) or (cells and re.sub(r'\W', '', cells[0].lower()) in names):
            return max(i, 1)
    return X.header_row_count(tbl_el)


def column_labels(tbl_el, n_head):
    rows = tbl_el.findall(qn('w:tr'))[:n_head]
    grid = []
    for tr in rows:
        line = []
        for tc in tr.findall(qn('w:tc')):
            span = tc.find('.//' + qn('w:gridSpan'))
            line += [X.p_text(tc).strip()] * (int(span.get(qn('w:val'))) if span is not None else 1)
        grid.append(line)
    ncol = max(len(r) for r in grid)
    labels = []
    for j in range(ncol):
        parts = [r[j] for r in grid if j < len(r) and r[j]]
        labels.append(' '.join(dict.fromkeys(parts)))
    last = rows[-1].findall(qn('w:tc'))
    return labels, len(last)


def map_columns(labels, caption):
    cap = caption.lower()
    measure = 'pll' if 'pll' in cap or 'loss of life' in cap else 'irpa' if 'irpa' in cap or 'per annum' in cap else 'lsir'
    out = []
    for lab in labels:
        t = ' '.join(lab.lower().split())
        field = None
        for rx, f in FIELD_RULES:
            if re.search(rx, t):
                field = f.replace('{m}', measure) if f else None
                break
        out.append(field)
    return out


def fill_by_headers(tbl_el, caption, records, fmt=None, log=print):
    """Rebuild the body of a template table from records, mapping columns by their headers.
    Returns (filled, unmapped column labels)."""
    from docx.table import Table
    names = [r.get('name', '') for r in records]
    n_head = header_rows(tbl_el, names)
    labels, ncols_last = column_labels(tbl_el, n_head)
    fields = map_columns(labels, caption)
    if not any(f and f not in ('no', 'name') for f in fields):
        return False, labels
    fmt = fmt or (lambda k, v: v)
    rows = []
    for i, rec in enumerate(records, 1):
        row = []
        for f in fields:
            if f == 'no':
                row.append(str(i))
            elif f is None or rec.get(f) is None:
                row.append('')
            else:
                row.append(fmt(f, rec[f]))
        rows.append(row)
    fill_template_table(Table(tbl_el, None), None, rows, header_rows=n_head)
    unmapped = [l for l, f in zip(labels, fields) if f is None and l]
    return True, unmapped
