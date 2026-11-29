"""Appendices A (assumption register), B (isolatable sections), C (parts count) and D (release frequency).

With a previous appendix as template, the company layout is kept and its tables are rebuilt (any number of
section columns); otherwise a document in the built-in style is produced.
"""
import re

from docx import Document
from docx.enum.text import WD_COLOR_INDEX

from ..data import iogp
from . import docx_ops as X
from .tables import HOLE_CATEGORIES, leak_frequencies
from .word import (new_document, add_heading, add_table, rebuild_table, fmt_sci)

HOLE_LABELS = {'Small': 'Minor Leak', 'Medium': 'Medium Leak', 'Large': 'Large Leak', 'Rupture': 'Catastrophic Rupture'}

# IOGP 434-01 equipment -> name used in the parts count appendix, and whether the size is a pipe size (inch)
PART_NAMES = [
    ('Compressors: centrifugal', 'Centrifugal compressor', False), ('Compressors: reciprocating', 'Reciprocating compressor', False),
    ('Filters', 'Filter', False), ('Flanged joints', 'Flange', True),
    ('Heat exchangers: air-cooled', 'Fin fan heat exchanger', False), ('Heat exchangers: plate', 'Plate heat exchanger', False),
    ('Heat exchangers: S&T shell side HC', 'Shell side heat exchanger', False),
    ('Heat exchangers: S&T tube side HC', 'Tube side heat exchanger', False), ('Pig traps', 'Pig trap', False),
    ('Steel process pipes', 'Process pipe [m]', True), ('Pumps: centrifugal', 'Centrifugal pump', False),
    ('Pumps: reciprocating', 'Reciprocating pump', False), ('Instrument connections', 'Small bore fittings', True),
    ('Actuated valves', 'Actuated valves', True), ('Manual valves', 'Manual valves', True),
    ('Process (pressure) vessels', 'Process vessel', False), ('Pressure vessels (other)', 'Pressure vessel (other)', False),
    ('Degassers', 'Degassers', False), ('Expanders', 'Expander', False), ('Xmas trees', 'Xmas Tree', False),
    ('Turbines', 'Turbines', False), ('Pipeline ESDVs', 'Pipeline ESDVs', False), ('SSIV assemblies', 'SSIV assembly', False),
    ('Flexible piping', 'Flexible piping [m]', True),
]
GAS_BANDS = [(0, 5, '< 5"'), (5, 11, '5"≤ Pipeline <11"'), (11, 17, '11"≤ Pipeline <17"'), (17, 23, '17"≤ Pipeline <23"'),
             (23, 29, '23"≤ Pipeline <29"'), (29, 35, '29"≤ Pipeline <35"'), (35, 41, '35"≤ Pipeline <41"'),
             (41, 47, '41"≤ Pipeline <47"'), (47, 1e9, 'Pipeline ≥47"')]
OIL_BANDS = [(0, 8, '< 8"'), (8, 12, '8"≤ Pipeline <12"'), (12, 16, '12"≤ Pipeline <16"'), (16, 24, '16"≤ Pipeline <24"'),
             (24, 30, '24"≤ Pipeline <30"'), (30, 1e9, 'Pipeline ≥30"')]


def _g(v):
    return '' if v in (None, '', 0) else f'{v:g}'


def _short(s):
    return s.get('description') or s.get('report_name') or s.get('psux_name')


def _tables_or_none(template, n):
    if not template:
        return None
    d = Document(template)
    return d if len(d.tables) >= n else None


def _shell(company, landscape, rmap, title):
    from . import shell as SH
    doc = SH.shell(company, landscape=landscape, replace_map=rmap)
    SH.add_title(doc, title, 1)
    return doc, SH


def _save(doc, out, replace_map):
    if replace_map:
        X.replace_everywhere(doc, replace_map)
    X.set_update_fields_on_open(doc)
    doc.save(out)


# ------------------------------------------------------------------------------------------------ B
def appendix_b(sections, out, template=None, profile=None, replace_map=None, company=None):
    secs = [s for s in sections if s.get('basis') != 'none' or s.get('include', True)]
    rows = [[s.get('report_name') or s.get('psux_name'), s.get('description') or ''] for s in secs]
    doc = _tables_or_none(template, 1)
    if doc:
        rebuild_table(doc.tables[0], [['Isolatable Section Name', 'Description']], rows, first_col_weight=0.6, alternate=False)
        _save(doc, out, replace_map)
        return 'template'
    if company:
        doc, SH = _shell(company, False, replace_map, 'APPENDIX B: ISOLATABLE SECTIONS')
        SH.add_table(doc, [['Isolatable Section Name', 'Description']], rows, alternate=False, weights=[1, 1.8])
        _save(doc, out, None)
        return 'company template'
    doc = new_document(landscape=False, title='APPENDIX B: ISOLATABLE SECTIONS', footer='APPENDIX B: ISOLATABLE SECTIONS',
                       profile=profile)
    add_table(doc, ['Isolatable Section Name', 'Description'], rows)
    _save(doc, out, None)
    return 'built-in'


# ------------------------------------------------------------------------------------------------ C
def _pipeline_matrix(sections):
    pipes = [s for s in sections if s.get('basis') in ('pipeline', 'both') and s.get('diameter_inch') and s.get('length_km')]
    head = [['Equipment type', 'Pipeline size (inch)'] + ['Pipeline Length KM'] * len(pipes),
            ['Equipment type', 'Pipeline size (inch)'] + [_short(s) for s in pipes]]
    body = []
    for label, bands, fluid in (('Onshore Gas Pipeline', GAS_BANDS, 'gas'), ('Onshore Oil Pipeline', OIL_BANDS, 'oil')):
        for lo, hi, name in bands:
            row = [label, name]
            for s in pipes:
                d = float(s['diameter_inch'])
                row.append(_g(round(float(s['length_km']), 4)) if (s.get('fluid') or 'gas') == fluid and lo <= d < hi else '')
            body.append(row)
    return head, body, pipes


def _process_matrix(sections, parts):
    procs = [s for s in sections if s.get('basis') in ('process', 'both')]
    keyset = lambda s: {s.get('psux_name'), s.get('report_name')}
    head = [['Equipment type', 'Equipment size'] + ['Equipment count'] * len(procs),
            ['Equipment type', 'Equipment size'] + [_short(s) for s in procs]]
    body = []
    for iogp_name, label, by_size in PART_NAMES:
        items = [p for p in parts if p['equipment'] == iogp_name]
        sizes = sorted({p['size_mm'] for p in items})
        if not sizes:
            sizes = [None]
        for size in sizes:
            if size is None:
                size_txt = ''
            elif by_size:
                size_txt = f'{size / 25.4:.3g}"'
            else:
                size_txt = 'Inlet 50mm to 150mm' if size <= 150 else 'Inlet > 150mm'
            row = [label, size_txt]
            for s in procs:
                n = sum(p['count'] for p in items if p['size_mm'] == size and p['section'] in keyset(s))
                row.append(_g(n))
            body.append(row)
    return head, body, procs


def appendix_c(sections, parts, out, template=None, profile=None, replace_map=None, only_used=False, company=None):
    head1, body1, pipes = _pipeline_matrix(sections)
    head2, body2, procs = _process_matrix(sections, parts)
    if only_used:
        body2 = [r for r in body2 if any(r[2:])]
    doc = _tables_or_none(template, 2)
    if doc:
        if pipes:
            rebuild_table(doc.tables[0], head1, body1, first_col_weight=1.6, alternate=False)
        if procs:
            rebuild_table(doc.tables[1], head2, body2, first_col_weight=1.6, alternate=False)
        _save(doc, out, replace_map)
        return 'template'
    if company:
        doc, SH = _shell(company, True, replace_map, 'APPENDIX C: PARTS COUNT')
        if pipes:
            SH.add_title(doc, 'Pipelines (IOGP 434-04) - length per size category [km]', 2)
            SH.add_table(doc, head1, body1, alternate=False)
        if procs:
            SH.add_title(doc, 'Process equipment (IOGP 434-01) - number of items', 2)
            SH.add_table(doc, head2, body2, alternate=False)
        _save(doc, out, None)
        return 'company template'
    doc = new_document(title='APPENDIX C: PARTS COUNT', footer='APPENDIX C: PARTS COUNT', profile=profile)
    if pipes:
        add_heading(doc, 'Pipelines (IOGP 434-04)', 'Length per pipeline size category [km]')
        add_table(doc, head1[1], body1)
    if procs:
        add_heading(doc, 'Process equipment (IOGP 434-01)', 'Number of items per isolatable section')
        add_table(doc, head2[1], body2)
    _save(doc, out, None)
    return 'built-in'


# ------------------------------------------------------------------------------------------------ D
def _freq_table(rows):
    sid = lambda name: re.match(r'\S+', name).group(0) if name else ''
    head = [['Isolatable Section'] + [r['Description'] or r['Section'] for r in rows],
            [''] + [sid(r['Section']) for r in rows]]
    body = [[HOLE_LABELS[c]] + [fmt_sci(r[c]) for r in rows] for c in HOLE_CATEGORIES]
    body.append(['Total'] + [fmt_sci(r['Total']) for r in rows])
    return head, body


def appendix_d(sections, parts, out, period='2006-2015', template=None, profile=None, replace_map=None, company=None):
    leak, _ = leak_frequencies(sections, parts, period)
    by = {r['Section']: r for r in leak}
    pipe_rows = [by[s['report_name']] for s in sections if s.get('basis') in ('pipeline',) and s.get('report_name') in by]
    proc_rows = [by[s['report_name']] for s in sections if s.get('basis') in ('process', 'both')
                 and s.get('report_name') in by]
    groups = [g for g in (pipe_rows, proc_rows) if g]
    doc = _tables_or_none(template, 1)
    if doc:
        for t, rows in zip(doc.tables, groups):
            rebuild_table(t, *_freq_table(rows), first_col_weight=1.4, alternate=False)
        for t in doc.tables[len(groups):]:
            t._tbl.getparent().remove(t._tbl)
        _save(doc, out, replace_map)
        return 'template'
    if company:
        doc, SH = _shell(company, True, replace_map, 'APPENDIX D: RELEASE FREQUENCY')
        for title, rows in (('Pipelines (IOGP 434-04)', pipe_rows), (f'Process equipment (IOGP 434-01, {period})', proc_rows)):
            if rows:
                SH.add_title(doc, title + ' - release frequency per year', 2)
                SH.add_table(doc, *_freq_table(rows), first_col_weight=1.4, alternate=False)
        _save(doc, out, None)
        return 'company template'
    doc = new_document(title='APPENDIX D: RELEASE FREQUENCY', footer='APPENDIX D: RELEASE FREQUENCY', profile=profile)
    for title, rows in (('Pipelines (IOGP 434-04)', pipe_rows), (f'Process equipment (IOGP 434-01, {period})', proc_rows)):
        if rows:
            head, body = _freq_table(rows)
            add_heading(doc, title, 'Release frequency per year')
            add_table(doc, head[0], [head[1]] + body)
    _save(doc, out, None)
    return 'built-in'


# ------------------------------------------------------------------------------------------------ A
STUDY_TOPICS = {   # topic keyword -> what makes it study specific
    'composition': 'stream composition of this study',
    'manning': 'manning / building population of this study',
    'building no': 'building list and manning of this study',
    'representative process': 'operating conditions of this study',
    'meteorolog': 'weather data of this study',
    'isolatable': 'isolatable sections of this study',
    'release location': 'release locations of this study',
}


def model_facts(P, project, U=None):
    """Study data that the assumption register must state, from the SAFETI model and the project."""
    facts = {}
    if P is not None:
        facts['meteorolog'] = ['Weather categories modelled: ' + '; '.join(
            f"{w['name']} (wind {w['wind_speed_ms']:g} m/s, stability {w['stability'] or '-'})" for w in P.weathers())]
        cond = []
        for s in P.sections():
            if s['pressure_barg'] is not None:
                name = next((x.get('report_name') for x in project.sections if x.get('psux_name') == s['name']), s['name'])
                cond.append(f"{name}: {s['pressure_barg']:.1f} barg, {s['temperature_C']:.0f} °C"
                            + (f", ID {s['diameter_inch']:.1f} in" if s['diameter_inch'] else ''))
        facts['representative process'] = ['Operating conditions used in the model: ' + '; '.join(cond)] if cond else []
        rad, ovp = P.effect_levels()
        facts['impact assessment'] = [f"Radiation levels reported: {', '.join(f'{x:g}' for x in rad)} kW/m2; overpressure "
                                      f"levels: {', '.join(f'{x * 1000:g}' for x in ovp)} mbar."]
        facts['software'] = [f'DNV SAFETI (study file schema {P.schema_version}).']
    facts['leak frequenc'] = [f"Process release frequencies: IOGP 434-01 ({project.settings.get('iogp_period', '2006-2015')} "
                              'data); pipeline frequencies and hole size distribution: IOGP 434-04.']
    secs = [s for s in project.sections if s.get('basis') != 'none']
    facts['isolatable'] = ['Isolatable sections of this study: ' + '; '.join(
        f"{s.get('report_name')} - {s.get('description') or ''}".strip(' -') for s in secs)] if secs else []
    return facts


def appendix_a(P, project, out, template=None, profile=None, replace_map=None, old_terms=(), log=print, company=None):
    facts = model_facts(P, project)
    todo = []
    if template:
        doc = Document(template)
        if replace_map:
            X.replace_everywhere(doc, replace_map)
        for t in doc.tables:
            title = ' '.join(t.rows[0].cells[0].text.split()).lower()
            body_cell = t.rows[1].cells[0] if len(t.rows) > 1 else t.rows[0].cells[0]
            for key, lines in facts.items():
                if key in title and lines:
                    for line in lines:
                        p = body_cell.add_paragraph()
                        r = p.add_run('[MODEL DATA] ' + line)
                        r.font.highlight_color = WD_COLOR_INDEX.BRIGHT_GREEN     # generated from the study data
            for key, why in STUDY_TOPICS.items():
                if key in title:
                    note = X.make_placeholder(f'[REVIEW: {why} - check / update this topic]', bold=False)
                    body_cell._tc.append(note)
                    todo.append(f'Appendix A - {title[:50]}')
                    break
        terms = [x for x in old_terms if x.strip()]
        if terms:
            rx = re.compile(r'(?<![A-Za-z0-9])(' + '|'.join(re.escape(x) for x in terms) + r')(?![A-Za-z0-9])', re.I)
            for p in doc.element.body.iter(X.W_P):
                if rx.search(X.p_text(p)):
                    X.highlight_paragraph(p)
        X.set_update_fields_on_open(doc)
        doc.save(out)
        return 'template', todo
    # built-in register (company look when a company template is given)
    if company:
        doc, SH = _shell(company, False, replace_map, 'APPENDIX A: QRA & FERA ASSUMPTION REGISTER')
    else:
        SH = None
        doc = new_document(landscape=False, title='APPENDIX A: QRA & FERA ASSUMPTION REGISTER',
                           footer='APPENDIX A: ASSUMPTION REGISTER', profile=profile)
    hz = {}
    if P is not None:
        try:
            from ..scope import model_hazards
            hz = model_hazards(P)
        except Exception:
            hz = {}
    outcomes = [n for k, n in (('jet', 'jet fire'), ('flash', 'flash fire'), ('explosion', 'vapour cloud explosion'),
                               ('fireball', 'fireball'), ('pool', 'pool fire'), ('toxic', 'toxic dispersion'))
                if hz.get(k)]
    tbc = '[TO BE COMPLETED]'
    rows = [   # one row per topic of EGPC-PSM-GL-008 / GL-009 clause 8.2
        ['Failure case definition', 'Hole sizes per EGPC-PSM-GL-008 8.3: small 1-10 mm, medium 10-50 mm, large '
                                    '50-150 mm, rupture > 150 mm (full bore); representative hole per category.',
         'EGPC-PSM-GL-008 8.3'],
        ['Parts count / isolatable sections', '; '.join(facts.get('isolatable', [])) or tbc,
         'P&IDs, IOGP 434-01'],
        ['Release location and orientation', 'Releases located at the equipment of each isolatable section, '
                                             'horizontal in the wind direction at 1 m elevation unless stated. '
                                             '[CONFIRM]', 'EGPC-PSM-GL-008 8.2'],
        ['Material composition', 'Stream composition per heat and material balance: ' + tbc, 'Project data'],
        ['Discharge modelling', 'Release rate and duration from the SAFETI discharge models with the isolatable '
                                'inventory; isolation / ESD time: ' + tbc, 'DNV SAFETI'],
        ['Physical effects / potential outcomes', ('Outcomes modelled: ' + ', '.join(outcomes) + '.') if outcomes
         else tbc, 'EGPC-PSM-GL-008 Annex A'],
        ['Impact assessment criteria', ' '.join(facts.get('impact assessment', [])) + ' Probit functions for thermal '
                                       'radiation and IOGP 434-14 overpressure vulnerability.',
         'IOGP 434-14, EGPC-PSM-GL-008 Annex B'],
        ['Height of interest for consequence results', 'Effects on people at 1 m above ground; building ingress at '
                                                       'the opening heights (2 m / 3 m when unknown). [CONFIRM]',
         'EGPC-PSM-GL-008 8.4.3'],
        ['Indoor / outdoor vulnerability', 'SAFETI indoor and outdoor vulnerability parameters for people. [CONFIRM]',
         'IOGP 434-14'],
        ['Representative process parameters', ' '.join(facts.get('representative process', [])) or tbc,
         'Project data'],
        ['Leak frequencies and hole sizes', ' '.join(facts['leak frequenc']), 'IOGP 434-01, 434-04'],
        ['Event trees', 'SAFETI event trees: immediate / delayed ignition, jet / pool fire, flash fire and explosion '
                        'branches.', 'EGPC-PSM-GL-008 Annex C'],
        ['Ignition probability', 'IOGP 434-06 ignition probability look-up correlations; on-site ignition sources '
                                 'with probability 1 when inside the flammable cloud.', 'IOGP 434-06'],
        ['Explosion modelling (congestion, VCE)', 'Congested regions and explosion model (Multi-Energy / BST) '
                                                  'with confinement assumptions: ' + tbc, 'EGPC-PSM-GL-009'],
        ['Manning distribution', tbc + ' building list, shifts and manning per work group.', 'Client data'],
        ['Meteorological data', ' '.join(facts.get('meteorolog', [])) + ' Probabilities per wind direction: ' + tbc,
         'EGPC-PSM-GL-008 8.6.3'],
        ['Modification factors / judgemental assumptions', 'No management / modification factors applied to the '
                                                           'generic frequencies. [CONFIRM]', 'EGPC-PSM-GL-008 8.2'],
        ['Risk calculation', 'SAFETI risk grid; LSIR at the risk ranking points, IRPA = LSIR x exposure, '
                             'PLL = IRPA x manning.', 'EGPC-PSM-GL-008 8.7'],
        ['Risk acceptance criteria', 'Individual risk: workers 1E-3/yr, public 1E-4/yr, broadly acceptable 1E-6/yr; '
                                     'F-N lines F = 2E-4 / 2E-6 at N = 50, slope -1. FERA exceedance 1E-4/yr (onsite '
                                     'buildings, PFP/AFP, EER), 1E-5/yr accommodation, 1E-6/yr public.',
         'EGPC-PSM-GL-008 Annex E, GL-009 8.7'],
        ['Vulnerability of plant / structures', 'Escalation and impairment thresholds (e.g. 37.5 kW/m2 for PFP/AFP, '
                                                'overpressure on structures).', 'IOGP 434-15, EGPC-PSM-GL-009 8.8'],
        ['ALARP', 'ICAF bands 0.1 / 1 / 10 MUS$.', 'EGPC-PSM-GL-010 Table 6'],
        ['Sensitivity analysis', 'Not required by the scope unless stated. [CONFIRM]', 'EGPC-PSM-GL-008 8.2'],
        ['Study deliverables', 'QRA / FERA report with Appendices A (assumptions), B (isolatable sections), '
                               'C (parts count), D (release frequency), E (dispersion), F (thermal radiation), '
                               'G (explosion).', 'EGPC-PSM-GL-008 8.10'],
        ['Software name / version / licence', ' '.join(facts.get('software', ['DNV SAFETI'])) +
         ' Version / licence: ' + tbc, '-'],
        ['References', 'EGPC-PSM-GL-008, GL-009, GL-010; IOGP 434-01, 434-04, 434-06, 434-14.', '-'],
    ]
    if SH:
        SH.add_table(doc, [['Topic', 'Assumption', 'Reference']], rows, alternate=False, weights=[1, 3.2, 1.2])
    else:
        add_table(doc, ['Topic', 'Assumption', 'Reference'], rows)
    todo += [f'Appendix A - {r[0]}' for r in rows if 'TO BE COMPLETED' in r[1] or 'CONFIRM' in r[1]]
    doc.save(out)
    return ('company template' if SH else 'built-in'), todo
