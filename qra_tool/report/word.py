"""Word output.

Two modes:
  * template mode - an appendix from a previous study is used as template: its tables are refilled
    (header row texts replaced, body rows rebuilt from the template's own row formatting), so header/footer,
    logos, fonts and table look stay exactly as the company format.
  * built-in mode - a new landscape document with SAFETI report table styling.
"""
import copy

from docx import Document
from docx.enum.section import WD_ORIENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

HEADER_FILL = '009FDA'
ALT_FILL = 'E5E5E5'
FONT = 'Verdana'


def fmt(x, sig=6, missing='Not reached'):
    """SAFETI-like number formatting (6 significant figures by default)."""
    if x is None:
        return missing
    if isinstance(x, str):
        return x
    if isinstance(x, (list, tuple)):
        return [fmt(v, sig, missing) for v in x]
    if x != 0 and (abs(x) < 1e-3 or abs(x) >= 1e7):
        return f'{x:.2E}'
    return f'{x:.{sig}g}'


def fmt_sci(x, digits=2):
    return '' if x is None else f'{x:.{digits}E}'


def suppress_repeats(rows, ncols=3):
    """Blank repeated leading columns (Path / Scenario / Weather) hierarchically, as SAFETI reports do."""
    out, prev = [], None
    for r in rows:
        shown = list(r)
        if prev is not None:
            for c in range(min(ncols, len(r))):
                if r[c] == prev[c]:
                    shown[c] = ''
                else:
                    break
        out.append(shown)
        prev = r
    return out


# ----------------------------------------------------------------------------- template mode
def _set_cell_xml(tc, value, rpr_proto):
    ps = tc.findall(qn('w:p'))
    p = ps[0]
    for extra in ps[1:]:
        tc.remove(extra)
    for r in p.findall(qn('w:r')):
        p.remove(r)
    lines = value if isinstance(value, (list, tuple)) else [value]
    for i, line in enumerate(lines):
        r = OxmlElement('w:r')
        if rpr_proto is not None:
            r.append(copy.deepcopy(rpr_proto))
        if i:
            r.append(OxmlElement('w:br'))
        t = OxmlElement('w:t')
        t.set(qn('xml:space'), 'preserve')
        t.text = '' if line is None else str(line)
        r.append(t)
        p.append(r)


def _first_rpr(trs):
    for tr in trs:
        for r in tr.iter(qn('w:r')):
            rpr = r.find(qn('w:rPr'))
            if rpr is not None:
                return copy.deepcopy(rpr)
    return None


def fill_template_table(table, headers, rows, header_rows=1):
    """Rebuild the body of `table` with `rows` (list of lists; list cell = multi-line) keeping formatting."""
    trs = table._tbl.findall(qn('w:tr'))
    head, body = trs[:header_rows], trs[header_rows:]
    if headers:
        hcells = head[-1].findall(qn('w:tc'))
        hrpr = _first_rpr([head[-1]])
        for tc, h in zip(hcells, headers):
            _set_cell_xml(tc, h, hrpr)
    if not body:
        raise ValueError('template table has no body row to copy formatting from')
    protos = [copy.deepcopy(body[0]), copy.deepcopy(body[1] if len(body) > 1 else body[0])]
    rpr = _first_rpr(body)
    for tr in body:
        table._tbl.remove(tr)
    ncols = len(protos[0].findall(qn('w:tc')))
    for i, values in enumerate(rows):
        tr = copy.deepcopy(protos[i % 2])
        tcs = tr.findall(qn('w:tc'))
        vals = list(values) + [''] * (ncols - len(values))
        for tc, v in zip(tcs, vals):
            _set_cell_xml(tc, v, rpr)
        table._tbl.append(tr)


# ----------------------------------------------------------------------------- built-in mode
def _shade(cell, fill):
    tcpr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement('w:shd')
    shd.set(qn('w:val'), 'clear')
    shd.set(qn('w:color'), 'auto')
    shd.set(qn('w:fill'), fill)
    tcpr.append(shd)


def _write(cell, value, bold=False, color=None, size=8):
    cell.text = ''
    p = cell.paragraphs[0]
    p.paragraph_format.space_after = Pt(0)
    lines = value if isinstance(value, (list, tuple)) else [value]
    for i, line in enumerate(lines):
        run = p.add_run('' if line is None else str(line))
        run.font.name = FONT
        run.font.size = Pt(size)
        run.bold = bold
        if color:
            run.font.color.rgb = RGBColor.from_string(color)
        if i < len(lines) - 1:
            run.add_break()


def _field(paragraph, instr):
    fld = OxmlElement('w:fldSimple')
    fld.set(qn('w:instr'), instr)
    r = OxmlElement('w:r')
    t = OxmlElement('w:t')
    t.text = '1'
    r.append(t)
    fld.append(r)
    paragraph._p.append(fld)


def add_branded_header(section, profile):
    """Company style header: logos, page x of y, date and the study title line."""
    import os
    hdr = section.header
    hdr.is_linked_to_previous = False
    width = section.page_width - section.left_margin - section.right_margin
    t = hdr.add_table(rows=2, cols=3, width=width)
    t.style = 'Table Grid'
    logos = [profile.get('consultant_logo'), profile.get('client_logo')]
    for i, logo in enumerate(logos):
        cell = t.cell(0, i)
        if logo and os.path.exists(logo):
            cell.paragraphs[0].add_run().add_picture(logo, height=Cm(1.3))
        else:
            _write(cell, profile.get('consultant' if i == 0 else 'client') or '', bold=True, size=8)
    c = t.cell(0, 2)
    c.text = ''
    p = c.paragraphs[0]
    r = p.add_run('Page: ')
    r.font.size = Pt(8)
    _field(p, 'PAGE')
    p.add_run(' of ').font.size = Pt(8)
    _field(p, 'NUMPAGES')
    p2 = c.add_paragraph()
    r2 = p2.add_run('Date: ' + (profile.get('date') or ''))
    r2.font.size = Pt(8)
    title = t.cell(1, 0).merge(t.cell(1, 2))
    _write(title, profile.get('project_title') or '', bold=True, size=8)
    for row in t.rows:
        for cell in row.cells:
            for par in cell.paragraphs:
                par.paragraph_format.space_after = Pt(0)


def new_document(landscape=True, title=None, footer=None, profile=None):
    doc = Document()
    sec = doc.sections[0]
    if landscape:
        sec.orientation = WD_ORIENT.LANDSCAPE
        sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
    for m in ('left_margin', 'right_margin', 'top_margin', 'bottom_margin'):
        setattr(sec, m, Cm(1.5))
    st = doc.styles['Normal']
    st.font.name = FONT
    st.font.size = Pt(9)
    if title:
        h = doc.add_paragraph()
        r = h.add_run(title)
        r.bold = True
        r.font.size = Pt(14)
        r.font.color.rgb = RGBColor.from_string(HEADER_FILL)
    if footer:
        sec.footer.paragraphs[0].text = footer
    if profile:
        add_branded_header(sec, profile)
    return doc


def add_heading(doc, text, sub=None):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.bold = True
    r.font.size = Pt(11)
    r.font.color.rgb = RGBColor.from_string(HEADER_FILL)
    if sub:
        for line in (sub if isinstance(sub, (list, tuple)) else [sub]):
            q = doc.add_paragraph()
            q.paragraph_format.space_after = Pt(0)
            rr = q.add_run(line)
            rr.font.size = Pt(8)
            rr.italic = True


def add_table(doc, headers, rows, col_widths_cm=None, font_size=8):
    t = doc.add_table(rows=1, cols=len(headers))
    t.autofit = True
    for c, h in zip(t.rows[0].cells, headers):
        _write(c, h, bold=True, color='FFFFFF', size=font_size)
        _shade(c, HEADER_FILL)
    tr_pr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement('w:tblHeader')
    th.set(qn('w:val'), 'true')
    tr_pr.append(th)
    for i, row in enumerate(rows):
        cells = t.add_row().cells
        for c, v in zip(cells, row):
            _write(c, v, size=font_size)
            if i % 2:
                _shade(c, ALT_FILL)
    if col_widths_cm:
        for row in t.rows:
            for c, w in zip(row.cells, col_widths_cm):
                c.width = Cm(w)
    doc.add_paragraph()
    return t
