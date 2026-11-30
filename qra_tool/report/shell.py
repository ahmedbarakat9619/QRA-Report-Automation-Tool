"""Company 'shell' documents: the look of a company report (page setup, header / footer, logos, styles and the
table formatting) without its content. Used for appendices and report tables when no specific appendix
template exists but a company report template is given."""
import copy
import re

from docx import Document
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.table import Table

from . import docx_ops as X
from .word import rebuild_table

_HF = ('headerReference', 'footerReference')


def _pick_table(doc):
    """A results-like table of the template whose formatting is reused for generated tables."""
    best, score = None, -1
    for c in X.captions(doc):
        if c['kind'] != 'Table':
            continue
        t = X.table_after(c['element'], 2)
        if t is None:
            continue
        rows = t.findall(qn('w:tr'))
        ncol = max(len(r.findall(qn('w:tc'))) for r in rows) if rows else 0
        sc = (3 if re.search(r'lsir|irpa|pll|frequenc|release', c['title'], re.I) else 0) + min(ncol, 6) + min(len(rows), 6)
        if sc > score:
            best, score = t, sc
    if best is None:                                  # captions below tables / no captions: largest table
        tbls = list(doc.element.body.iter(qn('w:tbl')))
        best = max(tbls, key=lambda t: len(t.findall(qn('w:tr'))), default=None)
    return copy.deepcopy(best) if best is not None else None


def shell(template, landscape=False, replace_map=None):
    """New document = template with its body removed, keeping one section of the requested orientation."""
    doc = Document(template)
    proto_tbl = _pick_table(doc)
    sects = [s for s in doc.sections]
    first = sects[0]._sectPr
    want = next((s for s in sects if (s.page_width > s.page_height) == landscape), sects[0])
    sp = copy.deepcopy(want._sectPr)
    # header / footer references: take them from the first section when the chosen one inherits them
    for tag in _HF:
        if not sp.findall(qn(f'w:{tag}')):
            for ref in first.findall(qn(f'w:{tag}')):
                sp.insert(0, copy.deepcopy(ref))
    for tp in sp.findall(qn('w:titlePg')):          # same header on every page (no cover page variant)
        sp.remove(tp)
    body = doc.element.body
    for el in list(body):
        body.remove(el)
    body.append(sp)
    for rid, rel in list(doc.part.rels.items()):          # drop the pictures of the removed body (size)
        if rel.reltype.endswith('/image') and not rel.is_external:
            try:
                doc.part.drop_rel(rid)
            except Exception:
                pass
    if replace_map:
        X.replace_everywhere(doc, replace_map)
    doc._qra_table_proto = proto_tbl
    return doc


def add_title(doc, text, level=1):
    style = f'Heading {level}'
    try:
        p = doc.add_paragraph(text, style=style)
    except KeyError:
        p = doc.add_paragraph()
        r = p.add_run(text)
        r.bold = True
    return p


def add_note(doc, text):
    p = doc.add_paragraph()
    r = p.add_run(text)
    r.italic = True
    return p


def styled_table(doc, proto, header_rows, body_rows, before_el, first_col_weight=1.6, alternate=True, weights=None):
    """Table with the formatting of `proto` (a w:tbl of the template), inserted before `before_el`, fitted to the
    page text width with no indent."""
    tbl = copy.deepcopy(proto)
    before_el.addprevious(tbl)
    sec = doc.sections[-1]
    width = int((sec.page_width - sec.left_margin - sec.right_margin) / 635)       # EMU -> twips
    tblpr = tbl.find(qn('w:tblPr'))
    for tag in ('w:tblW', 'w:tblInd', 'w:jc'):
        for el in tblpr.findall(qn(tag)):
            tblpr.remove(el)
    tw = OxmlElement('w:tblW')
    tw.set(qn('w:w'), str(width))
    tw.set(qn('w:type'), 'dxa')
    ind = OxmlElement('w:tblInd')
    ind.set(qn('w:w'), '0')
    ind.set(qn('w:type'), 'dxa')
    tblpr.append(tw)
    tblpr.append(ind)
    for p in list(tbl.iter(qn('w:ind'))):                                          # cell paragraph indents
        p.getparent().remove(p)
    t = Table(tbl, doc._body)
    rebuild_table(t, header_rows, body_rows, first_col_weight=first_col_weight, alternate=alternate,
                  total_width=width, weights=weights)
    return t


def add_table(doc, header_rows, body_rows, first_col_weight=1.6, alternate=True, weights=None):
    """Table with the template's table formatting (falls back to the built-in style)."""
    proto = getattr(doc, '_qra_table_proto', None)
    if proto is None:
        from .word import add_table as plain
        return plain(doc, header_rows[-1], body_rows)
    sect = doc.element.body.find(qn('w:sectPr'))
    t = styled_table(doc, proto, header_rows, body_rows, sect, first_col_weight, alternate, weights)
    sect.addprevious(OxmlElement('w:p'))
    return t
