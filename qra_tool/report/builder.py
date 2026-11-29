"""Build a new study report from a previous report of the same company format.

The previous report keeps everything that is common between studies (cover layout, logos, header/footer,
styles, methodology text, criteria tables, standard figures). The builder:
  1. replaces the study identity (title, project names, dates, document number) everywhere incl. headers,
  2. removes sections that are not in the scope of the new study,
  3. rewrites the scope-of-work list,
  4. refills result tables recognised by their caption with the new results,
  5. replaces study figures (contours, curves...) with the new images, or leaves a highlighted placeholder,
  6. highlights every remaining paragraph that still mentions the previous study, and tables carried over,
  7. asks Word to refresh table of contents, lists of figures/tables and page numbers on opening.
Everything the engineer must still complete is highlighted in yellow and listed in the build log.
"""
import os
import re
from dataclasses import dataclass, field

from docx import Document
from docx.shared import Emu
from docx.text.paragraph import Paragraph
from docx.oxml.ns import qn

from . import docx_ops as X
from .word import fill_template_table

# caption keywords -> table key filled by the builder
TABLE_RULES = [
    (r'leak frequenc|release frequenc', 'leak'),
    (r'worst.?case', 'worst'),
    (r'lsir values|location specific', 'lsir'),
    (r'irpa for each|individual risk per annum for', 'irpa'),
    (r'pll for each|potential loss of life for', 'pll'),
    (r'frequency of exceeding|exceedance frequenc', 'exceedance'),
    (r'sources? of ignition', 'ignition_sources'),
    (r'isolat\w* section', 'sections'),
]
# tables that are study specific but not computed -> highlighted for review
TABLE_REVIEW = r'manning|information need|ignition probabilit|valve room|recommendation|parts count|stream|inventor'
# figure captions that are study specific (results / layouts) -> replaced or placeholder
FIGURE_STUDY = (r'contour|footprint|side view|lsir|f-?n curve|exceedance|dispersion|cloud|layout|plot plan|location|'
                r'map|risk ranking|obstruct|ignition source|population')
FIGURE_STANDARD = r'process|event tree|decay|pulse|multi-energy|criteria|tolerab|methodolog|bow ?tie|probit'


def table_key(title):
    t = title.lower()
    for rx, key in TABLE_RULES:
        if re.search(rx, t):
            return key
    return 'review' if re.search(TABLE_REVIEW, t) else 'standard'


def figure_kind(title):
    t = title.lower()
    if re.search(FIGURE_STANDARD, t) and not re.search(r'contour|exceedance|lsir', t):
        return 'standard'
    return 'study' if re.search(FIGURE_STUDY, t) else 'standard'


@dataclass
class BuildInput:
    base_report: str
    out_path: str
    replace_map: list = field(default_factory=list)          # [(old, new)]
    old_terms: list = field(default_factory=list)            # words identifying the previous study
    remove_headings: list = field(default_factory=list)      # heading texts to remove (scope)
    scope_items: list = field(default_factory=list)          # new scope-of-work list
    objectives: list = field(default_factory=list)           # new objectives list (empty = keep)
    tables: dict = field(default_factory=dict)               # key -> {'rows': [...]} or for worst: {'dispersion':row,...}
    figures: dict = field(default_factory=dict)              # 'Figure N' or caption text -> image path
    figure_keep: list = field(default_factory=list)          # study figures to keep as they are (caption text)


def inspect_report(path):
    """Describe a previous report: outline, captions, tables/figures classification, identity suggestions."""
    d = Document(path)
    caps = X.captions(d)
    tables, figures = [], []
    for c in caps:
        if c['kind'] == 'Table':
            tables.append({'number': c['number'], 'title': c['title'], 'key': table_key(c['title'])})
        else:
            if X.figure_paragraphs_before(c['element']):
                figures.append({'number': c['number'], 'title': c['title'], 'text': c['text'],
                                'kind': figure_kind(c['title'])})
    outline = [{'level': h['level'], 'text': h['text']} for h in X.outline(d) if h['text']]
    return {'outline': outline, 'tables': tables, 'figures': figures, 'identity': suggest_identity(d)}


def suggest_identity(doc):
    """Texts that usually carry the study identity: header/footer lines, cover title lines, dates, doc number."""
    found = []

    def add(kind, text):
        text = ' '.join(text.split())
        if text and len(text) > 3 and all(text != f['text'] for f in found):
            found.append({'kind': kind, 'text': text})
    for s in doc.sections:
        for part in (s.header, s.first_page_header, s.footer, s.first_page_footer):
            try:
                if part.is_linked_to_previous:
                    continue
                for p in part._element.iter(X.W_P):
                    t = X.p_text(p).strip()
                    if re.match(r'^Date\s*:', t):
                        add('date', re.sub(r'^Date\s*:\s*', '', t))
                    elif t and not re.match(r'^(Page|Prepared)', t):
                        add('header/footer', t)
            except Exception:
                pass
    for p in list(doc.element.body.iter(X.W_P))[:120]:            # cover page area
        t = X.p_text(p).strip()
        if 8 < len(t) < 120 and (t.isupper() or re.search(r'\bREV(\.|ISION)?\s*\d', t, re.I) or '/' in t and '-' in t):
            add('cover', t)
    months = r'(January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{4}'
    for p in list(doc.element.body.iter(X.W_P))[:200]:
        for m in re.finditer(months, X.p_text(p)):
            add('date', m.group(0))
    return found


def _fill_rows(tbl_el, rows):
    from docx.table import Table
    t = Table(tbl_el, None)
    n = X.header_row_count(tbl_el)
    ncols = len(tbl_el.findall(qn('w:tr'))[-1].findall(qn('w:tc')))
    fitted = [(list(r) + [''] * ncols)[:ncols] for r in rows]
    fill_template_table(t, None, fitted, header_rows=n)


def _fill_worst(caption_el, data, log):
    """Table(s) following the worst-case caption: recognised by their header (UFL / radiation / overpressure)."""
    el, done = caption_el.getnext(), 0
    while el is not None:
        if el.tag == X.W_P and (X.heading_level(el) or X.CAPTION_RE.match(X.p_text(el).strip())):
            break
        if el.tag == X.W_TBL:
            hdr = ' '.join(X.p_text(tc) for tc in el.findall(qn('w:tr'))[0].findall(qn('w:tc'))).lower()
            key = 'dispersion' if 'ufl' in hdr or 'lfl' in hdr else 'overpressure' if 'overpressure' in hdr or 'bar' in hdr \
                else 'radiation' if 'kw' in hdr or 'intensity' in hdr or 'radiation' in hdr else None
            if key and data.get(key):
                _fill_rows(el, [data[key]])
                done += 1
        el = el.getnext()
    return done


def _rewrite_list(doc, heading_rx, new_items, label, log):
    """Replace the bulleted / numbered list under the first heading matching heading_rx (format kept)."""
    for h in X.outline(doc):
        if not re.search(heading_rx, h['text'].strip(), re.I):
            continue
        items, el = [], h['element'].getnext()
        while el is not None and not (el.tag == X.W_P and X.heading_level(el)):
            is_list = el.tag == X.W_P and (el.find('.//' + qn('w:numPr')) is not None or
                                           'list' in X.p_style(el).lower())
            if is_list and X.p_text(el).strip():
                items.append(el)
            elif items and el.tag == X.W_P and X.p_text(el).strip():
                break
            el = el.getnext()
        if not items:
            log(f'  ! no list found under the "{h["text"]}" heading - {label} not rewritten')
            return False
        proto = items[0]
        for text in new_items:
            new = X.clone(proto)
            X.set_paragraph_text(new, text)
            proto.addprevious(new)
        for it in items:
            it.getparent().remove(it)
        log(f'  {label} list rewritten ({len(new_items)} items)')
        return True
    log(f'  ! no "{label}" heading found')
    return False


def _put_picture(doc, p_el, image, width_emu):
    X.remove_drawings(p_el)
    para = Paragraph(p_el, doc._body)        # parent gives access to the document part (image storage)
    run = para.add_run()
    run.add_picture(image, width=Emu(width_emu))


def _extent(p_el):
    ext = p_el.find('.//{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}extent')
    return int(ext.get('cx')) if ext is not None else None


def build_report(bi: BuildInput, log=print):
    doc = Document(bi.base_report)
    todo = []                                    # items the engineer still has to complete

    # 1. identity --------------------------------------------------------------------------------------------
    counts = X.replace_everywhere(doc, [(o, n) for o, n in bi.replace_map if o])
    for o, c in counts.items():
        log(f'  replaced "{o[:50]}" x{c}' if c else f'  ! text not found: "{o[:60]}"')

    # 2. scope: remove sections -----------------------------------------------------------------------------
    norm = lambda s: re.sub(r'\s+', ' ', s).strip().lower()
    remove = {norm(h) for h in bi.remove_headings}
    for h in X.outline(doc):
        if norm(h['text']) in remove and h['element'].getparent() is not None:
            n = X.remove_section(doc, h['element'])
            log(f'  removed section "{h["text"]}" ({n} blocks) - not in scope')

    # 3. scope-of-work and objectives lists --------------------------------------------------------------
    if bi.scope_items:
        _rewrite_list(doc, r'scope of (the )?work|^scope$', bi.scope_items, 'scope of work', log)
    if bi.objectives:
        _rewrite_list(doc, r'^objectives?$|objectives of the study|study objectives', bi.objectives, 'objectives', log)

    # 4. tables ----------------------------------------------------------------------------------------------
    for c in X.captions(doc):
        if c['kind'] != 'Table':
            continue
        key = table_key(c['title'])
        if key == 'worst':
            n = _fill_worst(c['element'], bi.tables.get('worst', {}), log)
            log(f'  Table {c["number"]} {c["title"][:40]}: {n} worst-case table(s) filled')
            if not n:
                todo.append(f'Table {c["number"]} {c["title"]}')
            continue
        tbl = X.table_after(c['element'])
        if tbl is None:
            continue
        if key == 'exceedance' and bi.tables.get('exceedance_by_level'):
            m = re.search(r'(\d+(?:\.\d+)?)\s*kw', c['title'], re.I)
            lv = next((k for k in bi.tables['exceedance_by_level'] if m and re.search(
                r'(?<![\d.])' + re.escape(m.group(1)) + r'\s*kw', k, re.I)), None)
            if lv:
                bi.tables['exceedance'] = bi.tables['exceedance_by_level'][lv]
        if key in bi.tables and bi.tables[key]:
            _fill_rows(tbl, bi.tables[key])
            log(f'  Table {c["number"]} {c["title"][:50]}: filled with {len(bi.tables[key])} rows')
        elif key != 'standard':
            note = X.make_placeholder(f'[REVIEW: table carried over from the previous study - update "{c["title"]}"]',
                                      bold=False)
            tbl.addnext(note)
            X.highlight_paragraph(c['element'])
            todo.append(f'Table {c["number"]} {c["title"]}')

    # 5. figures ---------------------------------------------------------------------------------------------
    sec = doc.sections[0]
    max_w = int(sec.page_width - sec.left_margin - sec.right_margin)
    keep = {norm(k) for k in bi.figure_keep}
    for c in X.captions(doc):
        if c['kind'] != 'Figure':
            continue
        pics = X.figure_paragraphs_before(c['element'])
        if not pics or figure_kind(c['title']) != 'study' or norm(c['text']) in keep:
            continue
        img = bi.figures.get(c['text']) or bi.figures.get(f'Figure {c["number"]}') or bi.figures.get(c['title'])
        width = min(_extent(pics[0]) or max_w, max_w)
        for p in pics[1:]:
            X.remove_drawings(p)
        if img and os.path.exists(img):
            _put_picture(doc, pics[0], img, width)
            log(f'  Figure {c["number"]} {c["title"][:50]}: new image {os.path.basename(img)}')
        else:
            X.remove_drawings(pics[0])
            pics[0].append(X.make_placeholder(f'[INSERT FIGURE: {c["text"]}]').find(X.W_R))
            todo.append(f'Figure {c["number"]} {c["title"]}')

    # 5b. pictures without a caption after the first chapter (e.g. a results screenshot inside a text paragraph)
    handled = set()
    for c in X.captions(doc):
        if c['kind'] == 'Figure':
            for p in X.figure_paragraphs_before(c['element']):
                handled.add(p)
    started, last_heading = False, ''
    for el in list(doc.element.body.iterchildren()):
        if el.tag == X.W_P and X.heading_level(el):
            started = started or X.heading_level(el) == 1
            last_heading = X.p_text(el).strip() or last_heading
        if not started or el.tag != X.W_P or not X.has_drawing(el) or el in handled:
            continue
        el.addnext(X.make_placeholder('[REVIEW: picture without caption carried over from the previous study - '
                                      'replace or delete]', bold=False))
        todo.append(f'Picture without caption in section "{last_heading}"')

    # 6. remaining references to the previous study -----------------------------------------------------------
    terms = [t for t in bi.old_terms if t.strip()]
    if terms:
        rx = re.compile(r'(?<![A-Za-z0-9])(' + '|'.join(re.escape(t) for t in terms) + r')(?![A-Za-z0-9])', re.I)
        n = 0
        for p in doc.element.body.iter(X.W_P):
            if rx.search(X.p_text(p)):
                X.highlight_paragraph(p)
                n += 1
        if n:
            log(f'  {n} paragraphs still mention the previous study ({", ".join(terms)}) - highlighted')
            todo.append(f'{n} highlighted paragraphs mentioning {", ".join(terms)}')

    X.set_update_fields_on_open(doc)
    doc.save(bi.out_path)
    log(f'Report -> {os.path.basename(bi.out_path)}; {len(todo)} items to complete (highlighted in yellow)')
    return todo
