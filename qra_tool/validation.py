"""Automatic QA checks for a QRA / FERA study (model, inputs, results and the Word report).

Every finding has a severity (ERROR / WARNING / INFO), a check id, the item concerned, a message and the
guideline reference, so the list can be attached to the study file as a QA record.
"""
import re
from collections import defaultdict
from dataclasses import dataclass, asdict

from .risk import criteria as C


@dataclass
class Finding:
    severity: str
    check: str
    item: str
    message: str
    reference: str = ''

    def as_row(self):
        return asdict(self)


def _rel(a, b):
    return abs(a - b) / max(abs(a), abs(b), 1e-30)


# ----------------------------------------------------------------------------- model checks (psux)
def check_weather(P):
    out = []
    ws = [w for w in P.weathers() if w['selected']]
    if len(ws) < C.MIN_WEATHER_CATEGORIES:
        out.append(Finding('ERROR', 'W01', 'Weather', f'Only {len(ws)} weather categories selected; at least '
                           f'{C.MIN_WEATHER_CATEGORIES} required.', 'EGPC-PSM-GL-008 8.6.3'))
    for w in ws:
        m = re.search(r'(\d+(?:\.\d+)?)\s*/\s*([A-G])', w['name'] or '')
        if not m:
            continue
        speed, stab = float(m.group(1)), m.group(2)
        if w['wind_speed_ms'] is not None and abs(speed - w['wind_speed_ms']) > 1e-6:
            out.append(Finding('WARNING', 'W02', w['name'], f"Weather is named '{w['name']}' but its wind speed is "
                               f"{w['wind_speed_ms']:g} m/s. Results tables will show the name, the model uses "
                               f"{w['wind_speed_ms']:g} m/s; align name, assumption register and model.",
                               'Consistency (assumption register vs model)'))
        if w['stability'] and w['stability'] != stab:
            out.append(Finding('WARNING', 'W03', w['name'], f"Weather name says stability {stab} but model uses "
                               f"{w['stability']}.", 'Consistency'))
    return out


def check_effect_levels(P):
    out = []
    rad, ovp = P.effect_levels()
    miss = [x for x in C.REQUIRED_RADIATION_KW_M2 if not any(abs(x - r) < 1e-3 for r in rad)]
    if miss:
        out.append(Finding('WARNING', 'L01', 'Radiation levels',
                           f"Study radiation levels {rad} kW/m2; required reporting levels missing: {miss} kW/m2.",
                           'EGPC-PSM-GL-008 8.4.2.1 / GL-009 8.4.5.1'))
    mbar = [round(o * 1000, 1) for o in ovp]
    for ref, req in (('EGPC-PSM-GL-008 8.4.2.7', C.REQUIRED_OVERPRESSURE_MBAR_GL008),
                     ('EGPC-PSM-GL-009 8.4.5.3', C.REQUIRED_OVERPRESSURE_MBAR_GL009)):
        miss = [x for x in req if not any(abs(x - m) < 0.5 for m in mbar)]
        if miss:
            out.append(Finding('WARNING', 'L02', 'Overpressure levels',
                               f'Study overpressure levels {mbar} mbar; required levels missing: {miss} mbar.', ref))
    return out


_CAT_WORDS = [('Small', ('small', 'minor')), ('Medium', ('medium', 'mediem')), ('Large', ('large', 'major')),
              ('Rupture', ('fbr', 'rupture', 'full bore'))]


def check_hole_sizes(P):
    out, seen = [], set()
    for r in P.scenario_table():
        name, hole = r['Scenario'].lower(), r['Hole [mm]']
        key = (r['Section'], r['Scenario'])
        if hole is None or key in seen:
            continue
        seen.add(key)
        cat = next((c for c, words in _CAT_WORDS if any(w in name for w in words)), None)
        if cat is None:
            continue
        lo, hi = C.HOLE_SIZE_CATEGORIES_MM[cat]
        if cat == 'Rupture':
            ok = hole > lo
        else:
            ok = lo <= hole <= hi
        if not ok:
            out.append(Finding('WARNING', 'H01', f"{r['Section']} / {r['Scenario']}",
                               f'Hole {hole:g} mm is outside the {cat} range {lo}-{hi or "full bore"} mm.',
                               'EGPC-PSM-GL-008 8.3 (hole size categories)'))
        if 'mediem' in name:
            out.append(Finding('INFO', 'T01', f"{r['Section']} / {r['Scenario']}", 'Spelling: "Mediem" in scenario name.'))
    return out


def check_identical_sections(P, tol=0.01):
    """Sections with identical inputs must give identical results (e.g. two identical loading arms)."""
    out = []
    secs = [s for s in P.sections() if s['diameter_inch']]
    groups = defaultdict(list)
    for s in secs:
        groups[(round(s['pressure_barg'] or 0, 3), round(s['temperature_C'] or 0, 2), round(s['diameter_inch'], 3),
                round(s['length_m'] or 0, 1))].append(s['name'])
    exp = defaultdict(dict)
    for r in P.explosion_rows():
        exp[r['Section']][(r['Scenario'].lower(), r['Weather'])] = r['Maximum distance [m]']
    fl = defaultdict(dict)
    for r in P.radiation_rows('jet'):
        fl[r['Section']][(r['Scenario'].lower(), r['Weather'])] = [r['size']] + r['distances_m']
    for names in groups.values():
        if len(names) < 2:
            continue
        a = names[0]
        for b in names[1:]:
            for label, store in (('explosion distances', exp), ('jet fire results', fl)):
                for k in set(store[a]) | set(store[b]):
                    va, vb = store[a].get(k), store[b].get(k)
                    if va is None or vb is None:
                        out.append(Finding('WARNING', 'S01', f'{a} vs {b} / {k[0]} / {k[1]}',
                                           f'Identical sections but {label} exist for only one of them.', 'Model consistency'))
                        continue
                    if any(x is not None and y is not None and _rel(x, y) > tol for x, y in zip(va, vb)):
                        f4 = lambda v: '[' + ', '.join('-' if x is None else f'{x:.4g}' for x in v) + ']'
                        out.append(Finding('WARNING', 'S02', f'{a} vs {b} / {k[0]} / {k[1]}',
                                           f'Sections with identical inputs give different {label}: {f4(va)} m vs '
                                           f'{f4(vb)} m - check the model (location, length, settings).', 'Model consistency'))
    return out


def check_calculation_warnings(P):
    out = []
    n = sum(1 for r in P.scenario_table() if r['Warnings'])
    if n:
        out.append(Finding('INFO', 'M01', 'Consequence runs', f'{n} runs have SAFETI calculation warnings; review them in SAFETI.'))
    no_rate = [f"{r['Section']}/{r['Scenario']}/{r['Weather']}" for r in P.scenario_table() if not r['Release rate [kg/s]']]
    if no_rate:
        out.append(Finding('ERROR', 'M02', ', '.join(no_rate[:5]), f'{len(no_rate)} runs without discharge results.'))
    return out


# ----------------------------------------------------------------------------- input / mapping checks
def check_mapping(P, sections, workers, rrp_data):
    out = []
    psux_secs = {s['name'] for s in P.sections()}
    mapped = {s['psux_name'] for s in sections}
    for s in sorted(psux_secs - mapped):
        out.append(Finding('WARNING', 'N01', s, 'Section exists in the SAFETI model but not in the input workbook '
                           '(it will appear with its SAFETI name).'))
    for s in sorted(mapped - psux_secs):
        out.append(Finding('INFO', 'N02', s, 'Section in the input workbook not found in the SAFETI model '
                           '(frequency-only section or typo).'))
    if rrp_data is not None:
        model_rrps = set(P.risk_ranking_points())
        for name in rrp_data:
            if model_rrps and name not in model_rrps:
                out.append(Finding('INFO', 'N04', name, 'RRP in the risk export is not in this SAFETI model '
                                   '(export may come from another model version).'))
    return out


def check_manning(P, workers):
    """Manning of the worker groups vs the persons of the SAFETI populations with the same name."""
    from .project import match_population
    pops = {p['name']: p['persons'] for p in P.populations() if p.get('persons')}
    out = []
    for w in workers:
        m = match_population(w.get('work_group'), pops) or match_population(w.get('rrp'), pops)
        if m and w.get('manning') is not None and abs(float(w['manning']) - pops[m]) > 0.01:
            out.append(Finding('INFO', 'N05', w.get('work_group') or '', f"Manning {w['manning']:g} differs from the "
                               f"SAFETI population '{m}' ({pops[m]:g} persons) - societal risk uses the SAFETI value.",
                               'Model consistency'))
    return out


def check_people_risk(irpa_rows):
    out = []
    for r in irpa_rows:
        if 'error' in r:
            out.append(Finding('ERROR', 'N03', r['Work group'], 'Worker group not calculated: ' + r['error'] + '.',
                               'People risk page'))
            continue
        if r['Criteria'] == 'Intolerable':
            out.append(Finding('ERROR', 'R01', r['Work group'], f"IRPA {r['IRPA total']:.2E}/yr is intolerable.",
                               'EGPC-PSM-GL-008 Annex E'))
        elif r['Criteria'] == 'ALARP':
            out.append(Finding('WARNING', 'R02', r['Work group'], f"IRPA {r['IRPA total']:.2E}/yr is in the ALARP "
                               'region: ALARP demonstration (CBA/ICAF) required.', 'EGPC-PSM-GL-010 8.6'))
    return out


def check_exceedance(rows):
    return [Finding('WARNING', 'R03', f"{r['RRP']} / {r['Effect level']}",
                    f"Exceedance frequency {r['Exceedance frequency [/yr]']:.2E}/yr >= criterion {r['Criterion [/yr]']:.0E}/yr "
                    f"({r['Building type']}).", 'EGPC-PSM-GL-009 8.8.2.3')
            for r in rows if r['Result'] == 'Exceeds criterion']


# ----------------------------------------------------------------------------- Word report checks
_SCI = re.compile(r'(?<![\w.])(\d+(?:\.\d+)?)\s*[Ee]\s*([+-]?)\s*(\d+)(?![\w.])')


def _docx_texts(path):
    """Paragraph texts, tables (as lists of cell texts) and the caption ('Table n ...') preceding each table."""
    from docx import Document
    from docx.oxml.ns import qn
    d = Document(path)
    paras = [p.text for p in d.paragraphs]
    tables, captions, last = [], [], ''
    tmap = {t._tbl: t for t in d.tables}
    for el in d.element.body.iterchildren():
        if el.tag == qn('w:p'):
            txt = ''.join(x.text or '' for x in el.iter(qn('w:t'))).strip()
            if re.match(r'(Table|TABLE)\s+\d+', txt):
                last = txt
        elif el.tag == qn('w:tbl') and el in tmap:
            tables.append([[c.text for c in row.cells] for row in tmap[el].rows])
            captions.append(last or f'Table #{len(tables)}')
            last = ''
    for sec in d.sections:
        for part in (sec.header, sec.footer):
            paras += [p.text for p in part.paragraphs]
    return paras, tables, captions


def check_report_text(report_docx, forbidden_words=()):
    out = []
    paras, tables, caps = _docx_texts(report_docx)
    cells = [(ti, ri, c) for ti, t in enumerate(tables) for ri, row in enumerate(t) for c in row]
    for ti, ri, c in cells:
        for m in _SCI.finditer(c):
            if m.group(2) == '' and int(m.group(3)) > 0 and float(m.group(1)) < 10:
                out.append(Finding('WARNING', 'D01', f'{caps[ti][:60]}, row {ri + 1}', f"'{m.group(0)}' has a positive "
                                   'exponent - probably a missing minus sign (frequency/risk values are < 1).', 'Report typo'))
    text = '\n'.join(paras + [c for _, _, c in cells]).lower()
    for w in forbidden_words:
        if w and re.search(r'(?<![a-z0-9])' + re.escape(w.lower()) + r'(?![a-z0-9])', text):
            out.append(Finding('ERROR', 'D02', w, f"Text '{w}' found in the report (name from another project?).", 'Report typo'))
    return out


def _numbers(text):
    vals = []
    for m in _SCI.finditer(text):
        vals.append(float(f"{m.group(1)}e{m.group(2)}{m.group(3)}"))
    return vals


def check_report_values(report_docx, computed, tol=0.03):
    """Compare numbers in report table rows against computed values for the same RRP / work group.

    computed: {name: [values...]} e.g. LSIR, IRPA, PLL and exceedance frequencies per RRP / work group.
    """
    out = []
    norm = lambda s: re.sub(r'[^a-z0-9]', '', s.lower())
    keys = {norm(k): (k, v) for k, v in computed.items()}
    _, tables, caps = _docx_texts(report_docx)
    for ti, t in enumerate(tables):
        header = ' '.join(' '.join(r) for r in t[:2]).lower()
        if not any(k in header for k in ('lsir', 'irpa', 'pll', 'exceed', 'frequency of exceeding')):
            continue
        for ri, row in enumerate(t):
            k = keys.get(norm(row[0]))
            if not k:
                continue
            name, vals = k
            for cell in dict.fromkeys(row[1:]):
                for x in _numbers(cell):
                    if x == 0:
                        continue
                    if not any(v and _rel(x, v) <= tol for v in vals):
                        out.append(Finding('WARNING', 'D03', f'{caps[ti][:60]} / {name}',
                                           f'Report value {x:.3E} is not reproduced by the SAFETI results '
                                           f'(computed values: {", ".join(f"{v:.2E}" for v in vals if v)}).', 'Cross-check'))
    return out


def _fill_down(rows, ncols=3):
    """A blank leading cell means 'same as the row above' in that column (SAFETI report convention)."""
    out, ctx = [], [''] * ncols
    for r in rows:
        r = list(r)
        for c in range(ncols):
            if r[c]:
                ctx[c] = r[c]
        out.append(tuple(ctx) + tuple(r[ncols:]))
    return out


def _key(t):
    return tuple(re.sub(r'[^a-z0-9]', '', str(x).lower()) for x in t)


def compare_previous_appendix(old_docx, spec, exact=1e-4):
    """Revision comparison: values of a previous appendix vs this model, row by row (Path/Scenario/Weather)."""
    from docx import Document
    import statistics
    out = []
    d = Document(old_docx)
    _, tables = spec
    for i, (title, _, _, rows) in enumerate(tables):
        if i >= len(d.tables):
            break
        new = {_key(r[:3]): r[3:] for r in _fill_down(rows)}
        old_rows = _fill_down([[' '.join(c.text.split()) for c in r.cells] for r in d.tables[i].rows[1:]])
        matched, same, diffs, missing = 0, 0, [], []
        for r in old_rows:
            n = new.get(_key(r[:3]))
            if n is None:
                missing.append(' / '.join(r[:3]))
                continue
            matched += 1
            ov = [float(x) for c in r[3:] for x in re.findall(r'-?\d+\.?\d*(?:[eE][+-]?\d+)?', c)]
            nv = [float(x) for c in n for x in re.findall(r'-?\d+\.?\d*(?:[eE][+-]?\d+)?',
                                                          ' '.join(c) if isinstance(c, list) else str(c))]
            rel = [_rel(a, b) for a, b in zip(ov, nv) if a or b]
            if len(ov) == len(nv) and all(x <= exact for x in rel):
                same += 1
            elif rel:
                diffs.append(max(rel))
        msg = f'{same}/{len(old_rows)} rows identical to the previous appendix'
        if diffs:
            msg += (f'; {len(diffs)} rows differ (median max-deviation {100 * statistics.median(diffs):.1f}%, '
                    f'largest {100 * max(diffs):.1f}%)')
        if missing:
            msg += f'; {len(missing)} rows not found in this model (e.g. {missing[0]})'
        out.append(Finding('INFO' if same == len(old_rows) else 'WARNING', 'V01', title, msg, 'Revision comparison'))
    return out
