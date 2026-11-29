"""Low-level Word (OOXML) operations used to turn a previous report into a new one."""
import copy
import re

from docx.oxml import OxmlElement
from docx.oxml.ns import qn

W_P, W_TBL, W_R, W_T = qn('w:p'), qn('w:tbl'), qn('w:r'), qn('w:t')
CAPTION_RE = re.compile(r'^\s*(Figure|Table)\s+(\d+)\s*[:.\-–]?\s*(.*)$', re.I)


def p_text(p_el):
    return ''.join(t.text or '' for t in p_el.iter(W_T))


def p_style(p_el):
    s = p_el.find('.//' + qn('w:pStyle'))
    return s.get(qn('w:val')) if s is not None else ''


_ENUM = re.compile(r'^\s*(?:(?:[IVXLC]+|[A-Z])[.)]\s*|\d+(?:\.\d+)*(?:[.)\-]\s*|\s+))')


def clean_heading(text):
    """'A.Objectives' / 'II. METHODOLOGY' / '3.2 Results' -> heading text without its numbering."""
    return _ENUM.sub('', text or '', count=1).strip()


def heading_level(p_el):
    m = re.match(r'heading\s*(\d)', p_style(p_el), re.I)
    return int(m.group(1)) if m else None


def has_drawing(el):
    return el.find('.//' + qn('w:drawing')) is not None or el.find('.//' + qn('w:pict')) is not None


def all_paragraph_parts(doc):
    """Every paragraph element in body (incl. tables), headers and footers."""
    parts, seen_parts = [doc.element.body], []
    for s in doc.sections:
        for hf in (s.header, s.footer, s.first_page_header, s.first_page_footer, s.even_page_header, s.even_page_footer):
            try:
                if hf is None or hf.is_linked_to_previous:
                    continue
                part = hf.part                      # header/footer parts can be shared between sections
                if any(part is q for q in seen_parts):
                    continue
                seen_parts.append(part)
                parts.append(hf._element)
            except Exception:
                pass
    for part in parts:
        yield from list(part.iter(W_P))


# ----------------------------------------------------------------------------- text
def replace_in_paragraph(p_el, old, new):
    """Replace `old` by `new` in a paragraph even when the text is split over several runs.
    Formatting of the run where the match starts is kept."""
    runs = [r for r in p_el.iter(W_R) if r.find(W_T) is not None]
    texts = [''.join(t.text or '' for t in r.findall(W_T)) for r in runs]
    full = ''.join(texts)
    if old not in full:
        return 0
    count = 0
    while True:
        full = ''.join(texts)
        i = full.find(old)
        if i < 0:
            break
        # locate runs covering [i, i+len(old))
        pos = 0
        spans = []
        for k, t in enumerate(texts):
            spans.append((pos, pos + len(t)))
            pos += len(t)
        j = i + len(old)
        hit = [k for k, (a, b) in enumerate(spans) if b > i and a < j]
        if not hit:
            break
        k0, k1 = hit[0], hit[-1]
        a0 = spans[k0][0]
        b1 = spans[k1][1]
        merged = full[a0:i] + new + full[j:b1]
        texts[k0] = merged
        for k in range(k0 + 1, k1 + 1):
            texts[k] = ''
        count += 1
        if new and old in new:
            break
    for r, t in zip(runs, texts):
        ts = r.findall(W_T)
        ts[0].text = t
        ts[0].set(qn('xml:space'), 'preserve')
        for extra in ts[1:]:
            extra.text = ''
    return count


def replace_everywhere(doc, mapping):
    """mapping: list of (old, new). Returns {old: count}."""
    counts = {o: 0 for o, _ in mapping}
    pairs = [(o, n) for o, n in mapping if o and o != n]
    squeeze = lambda t: re.sub(r'\s+', '', t)
    paras = list(all_paragraph_parts(doc))
    for p in paras:
        txt = p_text(p)
        for o, n in pairs:
            if o in txt:
                counts[o] += replace_in_paragraph(p, o, n)
                txt = p_text(p)
    # fallback: same text but different spacing / line breaks -> whole paragraph replaced
    for o, n in pairs:
        if counts[o]:
            continue
        so = squeeze(o)
        for p in paras:
            if so and squeeze(p_text(p)) == so:
                set_paragraph_text(p, n)
                counts[o] += 1
    return counts


def highlight_paragraph(p_el, color='yellow'):
    for r in p_el.iter(W_R):
        rpr = r.find(qn('w:rPr'))
        if rpr is None:
            rpr = OxmlElement('w:rPr')
            r.insert(0, rpr)
        for old in rpr.findall(qn('w:highlight')):
            rpr.remove(old)
        h = OxmlElement('w:highlight')
        h.set(qn('w:val'), color)
        rpr.append(h)


def make_placeholder(text, bold=True, color='yellow', style=None):
    """A highlighted paragraph used where the engineer still has to add something."""
    p = OxmlElement('w:p')
    if style:
        ppr = OxmlElement('w:pPr')
        ps = OxmlElement('w:pStyle')
        ps.set(qn('w:val'), style)
        ppr.append(ps)
        p.append(ppr)
    r = OxmlElement('w:r')
    rpr = OxmlElement('w:rPr')
    if bold:
        rpr.append(OxmlElement('w:b'))
    h = OxmlElement('w:highlight')
    h.set(qn('w:val'), color)
    rpr.append(h)
    r.append(rpr)
    t = OxmlElement('w:t')
    t.set(qn('xml:space'), 'preserve')
    t.text = text
    r.append(t)
    p.append(r)
    return p


def set_paragraph_text(p_el, text):
    runs = [r for r in p_el.iter(W_R) if r.find(W_T) is not None]
    if not runs:
        r = OxmlElement('w:r')
        t = OxmlElement('w:t')
        r.append(t)
        p_el.append(r)
        runs = [r]
    for i, r in enumerate(runs):
        ts = r.findall(W_T)
        ts[0].text = text if i == 0 else ''
        ts[0].set(qn('xml:space'), 'preserve')
        for extra in ts[1:]:
            extra.text = ''


# ----------------------------------------------------------------------------- structure
def body_blocks(doc):
    return [el for el in doc.element.body.iterchildren() if el.tag in (W_P, W_TBL)]


def outline(doc):
    """Headings of the body: list of dicts {index, level, text, element}."""
    out = []
    for i, el in enumerate(body_blocks(doc)):
        if el.tag == W_P:
            lv = heading_level(el)
            if lv:
                out.append({'index': i, 'level': lv, 'text': p_text(el).strip(), 'element': el})
    return out


def remove_section(doc, heading_el):
    """Remove a heading and everything until the next heading of the same or higher level.
    Section breaks (paragraphs holding w:sectPr) are kept to preserve page layout."""
    lv = heading_level(heading_el)
    el = heading_el
    removed = 0
    while el is not None:
        nxt = el.getnext()
        if el is not heading_el and el.tag == W_P and heading_level(el) and heading_level(el) <= lv:
            break
        if el.tag == qn('w:sectPr'):
            break
        if el.tag == W_P and el.find('.//' + qn('w:sectPr')) is not None:
            for child in list(el):
                if child.tag != qn('w:pPr'):
                    el.remove(child)
        else:
            el.getparent().remove(el)
            removed += 1
        el = nxt
    return removed


def captions(doc):
    """Caption paragraphs of the body: list of dicts {kind, number, title, element, index}."""
    out = []
    blocks = body_blocks(doc)
    for i, el in enumerate(blocks):
        if el.tag != W_P:
            continue
        txt = p_text(el).strip()
        m = CAPTION_RE.match(txt)
        if not m or len(txt) > 250:
            continue
        style = p_style(el).lower()
        title = m.group(3).strip()
        # skip list-of-figures / TOC entries, references ("Figure 30", "Table 15 above summarizes ...")
        # and sentences that merely start with a figure number ("Figure 21 LSIR ... could be concluded:")
        if 'tableoffigures' in style.replace(' ', '') or style.startswith('toc'):
            continue
        if not title or title[0].islower() or title.endswith(':'):
            continue
        out.append({'kind': m.group(1).title(), 'number': int(m.group(2)), 'title': m.group(3).strip(),
                    'text': txt, 'element': el, 'index': i})
    return out


def table_after(caption_el, max_gap=2):
    """Table under a caption; one short sub-title line between caption and table is allowed."""
    el, gap, texts = caption_el.getnext(), 0, 0
    while el is not None and gap <= max_gap + 1:
        if el.tag == W_TBL:
            return el
        if el.tag == W_P:
            t = p_text(el).strip()
            if heading_level(el) or CAPTION_RE.match(t) or has_drawing(el):
                return None
            if t:
                texts += 1
                if texts > 1 or len(t) > 90:
                    return None
        el, gap = el.getnext(), gap + 1
    return None


def figure_paragraphs_before(caption_el, max_back=3):
    """Paragraphs holding the picture(s) of a figure, directly above its caption (or inside it)."""
    out = []
    if has_drawing(caption_el):
        out.append(caption_el)
    el, back = caption_el.getprevious(), 0
    while el is not None and back < max_back:
        if el.tag != W_P or heading_level(el):
            break
        if has_drawing(el):
            out.insert(0, el)
        elif p_text(el).strip():
            break
        el, back = el.getprevious(), back + 1
    return out


def remove_drawings(p_el):
    for r in list(p_el.iter(W_R)):
        if r.find(qn('w:drawing')) is not None or r.find(qn('w:pict')) is not None:
            r.getparent().remove(r)


def header_row_count(tbl_el):
    rows = tbl_el.findall(qn('w:tr'))
    n = 0
    for tr in rows:
        trpr = tr.find(qn('w:trPr'))
        if trpr is not None and trpr.find(qn('w:tblHeader')) is not None:
            n += 1
        else:
            break
    if n:
        return n
    # vertically merged header cells continue on the next row
    if len(rows) > 2:
        first = rows[1].find(qn('w:tc'))
        if first is not None:
            vm = first.find('.//' + qn('w:vMerge'))
            if vm is not None and vm.get(qn('w:val')) in (None, 'continue'):
                return 2
    return 1


def set_update_fields_on_open(doc):
    """Ask Word to refresh TOC / list of figures / list of tables / page numbers when the file is opened."""
    settings = doc.settings.element
    el = settings.find(qn('w:updateFields'))
    if el is None:
        el = OxmlElement('w:updateFields')
        settings.append(el)
    el.set(qn('w:val'), 'true')


def clone(el):
    return copy.deepcopy(el)


def table_convention(doc):
    """'above' if table captions are placed above their tables (usual), 'below' otherwise."""
    above = below = 0
    for c in captions(doc):
        if c['kind'] != 'Table':
            continue
        above += table_after(c['element'], 2) is not None
        el = c['element'].getprevious()
        while el is not None and el.tag == W_P and not p_text(el).strip():
            el = el.getprevious()
        below += el is not None and el.tag == W_TBL
    return 'below' if below > above else 'above'


def table_near(caption_el, max_gap=3, convention='above'):
    """Table belonging to a caption, following the document convention (caption above or below the table)."""
    if convention == 'above':
        return table_after(caption_el, max_gap)
    el, gap = caption_el.getprevious(), 0
    while el is not None and gap <= max_gap:
        if el.tag == W_TBL:
            return el
        if el.tag == W_P and (p_text(el).strip() or heading_level(el)):
            return None
        el, gap = el.getprevious(), gap + 1
    return None


def figure_paragraphs_after(caption_el, max_ahead=4):
    """Picture paragraphs directly below a caption (caption-above-figure convention)."""
    out, el, n = [], caption_el.getnext(), 0
    while el is not None and n < max_ahead:
        if el.tag != W_P or heading_level(el) or CAPTION_RE.match(p_text(el).strip()):
            break
        if has_drawing(el):
            out.append(el)
        elif p_text(el).strip() and out:
            break
        el, n = el.getnext(), n + 1
    return out


def caption_convention(doc):
    """'below' if figure captions are under their pictures (most documents), 'above' otherwise."""
    above = below = 0
    for c in captions(doc):
        if c['kind'] != 'Figure':
            continue
        prev, nxt = c['element'].getprevious(), c['element'].getnext()
        while prev is not None and prev.tag == W_P and not p_text(prev).strip() and not has_drawing(prev):
            prev = prev.getprevious()
        while nxt is not None and nxt.tag == W_P and not p_text(nxt).strip() and not has_drawing(nxt):
            nxt = nxt.getnext()
        below += prev is not None and prev.tag == W_P and has_drawing(prev)
        above += nxt is not None and nxt.tag == W_P and has_drawing(nxt)
    return 'above' if above > below else 'below'


def figure_paragraphs(caption_el, convention='below'):
    if convention == 'above':
        return figure_paragraphs_after(caption_el) or figure_paragraphs_before(caption_el)
    return figure_paragraphs_before(caption_el) or figure_paragraphs_after(caption_el)
