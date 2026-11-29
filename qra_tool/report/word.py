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


# ----------------------------------------------------------------------------- rebuild with any grid
def _cell_width(tc, w):
    tcpr = tc.find(qn('w:tcPr'))
    if tcpr is None:
        tcpr = OxmlElement('w:tcPr')
        tc.insert(0, tcpr)
    for old in tcpr.findall(qn('w:tcW')) + tcpr.findall(qn('w:gridSpan')) + tcpr.findall(qn('w:vMerge')) + \
            tcpr.findall(qn('w:hMerge')):
        tcpr.remove(old)
    tw = OxmlElement('w:tcW')
    tw.set(qn('w:w'), str(int(w)))
    tw.set(qn('w:type'), 'dxa')
    tcpr.insert(0, tw)
    return tcpr


def rebuild_table(table, header_rows, body_rows, first_col_weight=2.0, alternate=True, total_width=None, weights=None):
    """Rebuild `table` with any number of columns, reusing its header / body cell formatting.

    header_rows: list of rows (list of str); equal neighbours in a header row are merged horizontally and equal
    cells in the same column of consecutive header rows vertically. body_rows: list of rows (str or list = lines).
    """
    tbl = table._tbl
    trs = tbl.findall(qn('w:tr'))
    n_head_old = 1
    for i, tr in enumerate(trs):
        trpr = tr.find(qn('w:trPr'))
        if trpr is not None and trpr.find(qn('w:tblHeader')) is not None:
            n_head_old = i + 1
    head_tr = trs[0]
    body_trs = trs[n_head_old:] or trs[-1:]
    head_tc = copy.deepcopy(head_tr.findall(qn('w:tc'))[-1])
    second = body_trs[1] if alternate and len(body_trs) > 1 else body_trs[0]
    body_tcs = [copy.deepcopy(body_trs[0].findall(qn('w:tc'))[-1]), copy.deepcopy(second.findall(qn('w:tc'))[-1])]
    first_tcs = [copy.deepcopy(body_trs[0].findall(qn('w:tc'))[0]), copy.deepcopy(second.findall(qn('w:tc'))[0])]
    if not alternate:
        body_trs = body_trs[:1]
    rpr_head, rpr_body = _first_rpr([head_tr]), _first_rpr(body_trs)
    grid = tbl.find(qn('w:tblGrid'))
    total = total_width or sum(int(g.get(qn('w:w')) or 0) for g in grid.findall(qn('w:gridCol'))) or 9000
    ncols = max(len(r) for r in header_rows + body_rows)
    weights = list(weights) if weights and len(weights) == ncols else [first_col_weight] + [1.0] * (ncols - 1)
    widths = [total * w / sum(weights) for w in weights]
    for g in grid.findall(qn('w:gridCol')):
        grid.remove(g)
    for w in widths:
        gc = OxmlElement('w:gridCol')
        gc.set(qn('w:w'), str(int(w)))
        grid.append(gc)
    for tr in trs:
        tbl.remove(tr)

    def make_row(proto_tr, cells, tc_protos, rpr, spans=None, vmerge=None):
        tr = copy.deepcopy(proto_tr)
        for tc in tr.findall(qn('w:tc')):
            tr.remove(tc)
        j = 0
        while j < len(cells):
            span = spans[j] if spans else 1
            tc = copy.deepcopy(tc_protos[min(j, len(tc_protos) - 1)])
            tcpr = _cell_width(tc, sum(widths[j:j + span]))
            if span > 1:
                gs = OxmlElement('w:gridSpan')
                gs.set(qn('w:val'), str(span))
                tcpr.append(gs)
            if vmerge and vmerge[j]:
                vm = OxmlElement('w:vMerge')
                if vmerge[j] == 'restart':
                    vm.set(qn('w:val'), 'restart')
                tcpr.append(vm)
            _set_cell_xml(tc, '' if vmerge and vmerge[j] == 'continue' else cells[j], rpr)
            tr.append(tc)
            j += span
        return tr

    nh = len(header_rows)
    rows = [list(r) + [''] * (ncols - len(r)) for r in header_rows]
    for i, r in enumerate(rows):
        spans, j = [1] * ncols, 0
        while j < ncols:
            k = j
            while k + 1 < ncols and r[k + 1] == r[j] and r[j]:
                k += 1
            spans[j] = k - j + 1
            for m in range(j + 1, k + 1):
                spans[m] = 0
            j = k + 1
        vmerge = [None] * ncols
        for j in range(ncols):
            above = i > 0 and rows[i - 1][j] == r[j] and r[j]
            below = i + 1 < nh and rows[i + 1][j] == r[j] and r[j]
            vmerge[j] = 'continue' if above else 'restart' if below else None
        cells = [r[j] for j in range(ncols) if spans[j]]
        sp = [spans[j] for j in range(ncols) if spans[j]]
        vm = [vmerge[j] for j in range(ncols) if spans[j]]
        tr = make_row(head_tr, cells, [head_tc], rpr_head, sp, vm)
        trpr = tr.find(qn('w:trPr'))
        if trpr is None:
            trpr = OxmlElement('w:trPr')
            tr.insert(0, trpr)
        if trpr.find(qn('w:tblHeader')) is None:
            trpr.append(OxmlElement('w:tblHeader'))
        tbl.append(tr)
    for i, r in enumerate(body_rows):
        r = list(r) + [''] * (ncols - len(r))
        tr = make_row(body_trs[i % len(body_trs)] if body_trs else head_tr, r,
                      [first_tcs[i % 2]] + [body_tcs[i % 2]] * (ncols - 1), rpr_body)
        trpr = tr.find(qn('w:trPr'))
        if trpr is not None:
            for th in trpr.findall(qn('w:tblHeader')):
                trpr.remove(th)
        tbl.append(tr)
