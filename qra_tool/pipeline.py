"""Study engine: compute results from a Project, then write every deliverable.

compute(project)  -> Results (used by the GUI for live tables, charts and QA)
generate(project) -> appendices, report tables, data workbook, charts and the full report
run(...)          -> command-line entry using the Excel input workbook
"""
import glob
import os
import re
from dataclasses import dataclass, field
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from . import __version__, validation as V
from .project import Project
from .report import tables as T
from .report.appendices import SectionMap, appendix_specs, write_appendix
from .report.word import new_document, add_heading, add_table, fmt_sci, fmt
from .risk.alarp import cba_table
from .safeti.psux import Psux
from .safeti.rrp_report import parse_rrp_report

SEV_FILL = {'ERROR': 'F8CBAD', 'WARNING': 'FFE699', 'INFO': 'DDEBF7'}
IMG_EXT = ('.png', '.jpg', '.jpeg', '.bmp', '.gif', '.tif', '.tiff')


@dataclass
class Results:
    P: object = None
    rrp: dict = None
    smap: object = None
    specs: dict = field(default_factory=dict)
    disp: list = field(default_factory=list)
    jet: list = field(default_factory=list)
    exp: list = field(default_factory=list)
    worst: dict = field(default_factory=dict)
    leak: list = field(default_factory=list)
    leak_detail: list = field(default_factory=list)
    people: list = field(default_factory=list)
    exceed: list = field(default_factory=list)
    contrib: list = field(default_factory=list)
    cba: list = field(default_factory=list)
    findings: list = field(default_factory=list)
    understanding: object = None
    lsir: dict = field(default_factory=dict)           # LSIR per location (export + entered)
    narrative: dict = field(default_factory=dict)      # expert draft text: discussion, conclusions, recommendations
    checklist: list = field(default_factory=list)      # guideline compliance review of the report


_CACHE = {}


def load_model(path):
    key = ('psux', path, os.path.getmtime(path))
    if key not in _CACHE:
        _CACHE[key] = Psux(path)
    return _CACHE[key]


def load_rrp(path):
    key = ('rrp', path, os.path.getmtime(path))
    if key not in _CACHE:
        _CACHE[key] = parse_rrp_report(path)
    return _CACHE[key]


def _worst(disp, jet, exp, smap):
    """Worst-case rows in the layout of the usual report table (dispersion / radiation / overpressure)."""
    out = {}
    d = [r for r in disp if r.get('Distance to LFL [m]')]
    if d:
        r = max(d, key=lambda r: r['Distance to LFL [m]'])
        out['dispersion'] = [smap.name(r['Section']), r['Scenario'], r['Weather'], fmt(r['Distance to UFL [m]']),
                             fmt(r['Distance to LFL [m]']), fmt(r['Distance to LFL fraction [m]'])]
    j = [r for r in jet if r['distances_m'] and r['distances_m'][0]]
    if j:
        r = max(j, key=lambda r: r['distances_m'][0])
        out['radiation'] = [f"{smap.name(r['Section'])} {r['Scenario']}", r['Weather']] + [fmt(x) for x in r['distances_m']]
    e = [r for r in exp if r['Maximum distance [m]'] and r['Maximum distance [m]'][0]]
    if e:
        r = max(e, key=lambda r: r['Maximum distance [m]'][0])
        out['overpressure'] = [smap.name(r['Section']), r['Scenario'], r['Weather'],
                               [fmt(x) for x in r['Overpressure [bar]']], [fmt(x) for x in r['Maximum distance [m]']]]
    return out


def compute(project: Project, log=print):
    R = Results()
    inp = project.inputs()
    paths = project.paths
    R.smap = SectionMap(inp['sections'])
    if paths.get('psux') and os.path.exists(paths['psux']):
        R.P = load_model(paths['psux'])
        R.specs = appendix_specs(R.P, R.smap)
        R.disp = R.smap.apply(R.P.dispersion_rows())
        R.jet = R.smap.apply(R.P.radiation_rows('jet'))
        R.exp = R.smap.apply(R.P.explosion_rows())
        R.worst = _worst(R.disp, R.jet, R.exp, R.smap)
    if paths.get('rrp_export') and os.path.exists(paths['rrp_export']):
        R.rrp = load_rrp(paths['rrp_export'])
    R.leak, R.leak_detail = T.leak_frequencies(inp['sections'], inp['parts'],
                                               inp['settings'].get('IOGP 434-01 period') or '2006-2015')
    R.lsir = T.lsir_table(R.rrp, inp['manual_lsir'])
    if inp['workers']:
        R.people = T.people_risk(R.rrp, inp['workers'], inp['manual_lsir'])
    if R.rrp:
        R.exceed = T.exceedance_table(R.rrp, inp['rrp_types'])
        R.contrib = T.major_contributors(R.rrp)
    R.cba = cba_table(inp['rrm']) if inp['rrm'] else []

    f = []
    if R.P:
        f += V.check_weather(R.P) + V.check_effect_levels(R.P) + V.check_hole_sizes(R.P)
        f += V.check_identical_sections(R.P) + V.check_calculation_warnings(R.P)
        f += V.check_mapping(R.P, inp['sections'], inp['workers'], R.rrp)
        f += V.check_manning(R.P, inp['workers'])
    f += V.check_people_risk(R.people) + V.check_exceedance(R.exceed)
    from .scope import understand_project
    from .knowledge.engine import check_against_model
    R.understanding = understand_project(project, R.P)
    f += check_against_model(R.understanding, R.P, inp['sections'], project.workers, inp['rrp_types'], inp['rrm'],
                             Finding=V.Finding)
    for r in R.leak:
        if not r['Total']:
            f.append(V.Finding('WARNING', 'F01', r['Section'], 'Leak frequency is zero: no pipeline size/length or parts '
                               'count given for this section.'))
    R.findings = f
    R.narrative = expert_text(R, project)
    return R


def expert_text(R, project):
    """Draft results discussion / conclusions / recommendations / action plan from the offline expert."""
    from .knowledge import narrative as N
    try:
        recs = N.recommendations(R, project, R.understanding, limit=project.report.get('max_recommendations', 12))
        return {'discussion': N.results_discussion(R, project), 'conclusions': N.conclusions(R, project),
                'recommendations': recs, 'action_plan': N.action_plan(recs, 'design' if 'phase.new' in set(
                    getattr(R.understanding, 'facts', []) or []) else 'operation'),
                'alarp_needed': N.alarp_needed(R, project)}
    except Exception as e:                       # the draft text must never stop the calculation
        return {'error': str(e)}


def study_type(project, R=None):
    U = getattr(R, 'understanding', None)
    return project.scope.get('study_type_override') or getattr(U, 'study_type', None) or 'QRA + FERA'


def compliance_review(project, R, report_docx, appendix_files=None):
    """Guideline compliance checklist of a report (EGPC-PSM-GL-008/009/010) -> rows; also stored in R.checklist."""
    from .knowledge import reviewer as RV
    reg = next((f for f in (appendix_files or []) if re.search(r'appendix a\b', os.path.basename(f), re.I)), None)
    R.checklist = RV.checklist(report_docx, study_type(project, R), R, project, appendix_files, reg)
    return R.checklist


def report_check(project, R, report_docx, appendix_files=None):
    """QA of an existing / generated Word report against the computed results and the guidelines."""
    from .knowledge import reviewer as RV
    inp = project.inputs()
    out = V.check_report_text(report_docx, inp['forbidden_words'])
    try:
        out += RV.findings(compliance_review(project, R, report_docx, appendix_files), V.Finding)
    except Exception as e:
        out.append(V.Finding('WARNING', 'X00', os.path.basename(report_docx), f'Compliance review failed: {e}'))
    if R.rrp:
        computed, groups_of = {}, {}
        for w in inp['workers']:
            groups_of.setdefault(w['rrp'], []).append(w['work_group'])
        for r in R.people:
            if 'error' in r:
                continue
            vals = [r[k] for k in ('LSIR outdoor', 'LSIR indoor', 'LSIR total', 'IRPA outdoor', 'IRPA indoor',
                                   'IRPA total', 'PLL outdoor', 'PLL indoor', 'PLL total')]
            computed.setdefault(r['Work group'], []).extend(vals)
            computed.setdefault(r['RRP'], []).extend(vals)
        for r in R.exceed:
            for name in [r['RRP']] + groups_of.get(r['RRP'], []):
                computed.setdefault(name, []).append(r['Exceedance frequency [/yr]'])
        out += V.check_report_values(report_docx, computed)
    return out


# ------------------------------------------------------------------------------------------ outputs
def _sheet(wb, name, rows, columns=None):
    ws = wb.create_sheet(name[:31])
    if not rows:
        ws.append(['(no data)'])
        return ws
    cols = columns or list(dict.fromkeys(k for r in rows for k in r))
    ws.append(cols)
    for c in ws[1]:
        c.fill = PatternFill('solid', fgColor='009FDA')
        c.font = Font(bold=True, color='FFFFFF')
        c.alignment = Alignment(wrap_text=True)
    for r in rows:
        ws.append([', '.join('' if x is None else f'{x:.6g}' for x in v) if isinstance(v, list) else v
                   for v in (r.get(k) for k in cols)])
    for i, k in enumerate(cols, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = max(10, min(50, len(str(k)) + 2))
        if re.search(r'freq|lsir|irpa|pll|risk|contribution|criterion|small|medium|large|rupture|total', str(k), re.I):
            for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                for c in row:
                    if isinstance(c.value, float) and c.value != 0 and abs(c.value) < 1e-2:
                        c.number_format = '0.00E+00'
    ws.freeze_panes = 'A2'
    return ws


def company_template(project):
    """The company Word template (look of report and appendices): the previous report, if given."""
    p = project.paths.get('company_template') or project.paths.get('base_report')
    return p if p and os.path.exists(p) else None


def find_template(templates_dir, letter):
    if not templates_dir:
        return None
    for f in sorted(glob.glob(os.path.join(templates_dir, '*.docx'))):
        if re.search(rf'appendix[\s_-]*{letter}\b', os.path.basename(f), re.I):
            return f
    return None


_STOP = {'the', 'and', 'for', 'figure', 'png', 'jpg', 'with', 'from', 'level', 'effect'}


def _words(s):
    return {w for w in re.findall(r'[a-z0-9.]+', s.lower()) if len(w) > 1 and w not in _STOP}


def auto_match_figures(slots, folder):
    """Match image files of a folder to figure captions (figure number in the file name, or caption words)."""
    if not folder or not os.path.isdir(folder):
        return {}
    files = [f for f in os.listdir(folder) if f.lower().endswith(IMG_EXT)]
    out, used = {}, set()
    for s in slots:
        best, score = None, 0
        for f in files:
            stem = os.path.splitext(f)[0]
            num = re.match(r'(?i)(?:fig(?:ure)?[\s_-]*)(\d+)\b', stem)
            sc = len(_words(stem) & _words(s['title'])) + (10 if num and int(num.group(1)) == s['number'] else 0)
            if sc > score and f not in used:
                best, score = f, sc
        if best and score >= 2:
            out[s['text']] = os.path.join(folder, best)
            used.add(best)
    return out


def generate(project: Project, log=print, R=None, outputs=('appendices', 'tables', 'data', 'report')):
    out_dir = project.paths.get('output_dir') or os.path.join(project.folder(), 'output')
    os.makedirs(out_dir, exist_ok=True)
    log(f'QRA Report Tool {__version__} - {datetime.now():%Y-%m-%d %H:%M}')
    R = R or compute(project, log)
    prof = project.profile
    rmap = [tuple(x) for x in project.report.get('replace_map', []) if x and x[0]]
    files = {}

    if 'appendices' in outputs:
        from .report import appendices_abcd as AD
        tdir = project.paths.get('appendix_templates')
        inp = project.inputs()
        period = project.settings.get('iogp_period', '2006-2015')
        old = project.report.get('old_terms', [])
        comp = company_template(project)
        jobs = [('A', 'Assumption Register', lambda o, t: AD.appendix_a(R.P, project, o, t, prof, rmap, old, log, comp)),
                ('B', 'Isolatable Sections', lambda o, t: AD.appendix_b(inp['sections'], o, t, prof, rmap, comp)),
                ('C', 'Parts Count', lambda o, t: AD.appendix_c(inp['sections'], inp['parts'], o, t, prof, rmap,
                                                                company=comp)),
                ('D', 'Release Frequency', lambda o, t: AD.appendix_d(inp['sections'], inp['parts'], o, period, t, prof,
                                                                      rmap, comp))]
        for letter, name, fn in jobs:
            tpl = find_template(tdir, letter)
            out = os.path.join(out_dir, f'APPENDIX {letter} - {name}.docx')
            res = fn(out, tpl)
            mode, todo = res if isinstance(res, tuple) else (res, [])
            for t in todo:
                R.findings.append(V.Finding('INFO', 'G02', t, 'To be completed in the generated appendix (highlighted).'))
            files[f'Appendix {letter}'] = out
            log(f'Appendix {letter}: {name} ({mode} format)')
    if 'appendices' in outputs and R.P:
        for letter, spec in R.specs.items():
            tpl = find_template(project.paths.get('appendix_templates'), letter)
            out = os.path.join(out_dir, f'APPENDIX {letter} - {spec[0].split(": ", 1)[1].title()}.docx')
            mode = write_appendix(spec, out, tpl, log=log, profile=prof, replace_map=rmap,
                                  company_template=company_template(project))
            log(f'Appendix {letter}: {sum(len(t[3]) for t in spec[1])} rows ({mode} format)')
            files[f'Appendix {letter}'] = out
            if tpl:
                R.findings += V.compare_previous_appendix(tpl, spec)

    charts = {}
    if R.people or R.exceed:
        from .report import charts as CH
        charts = CH.make_all(os.path.join(out_dir, 'figures'), R.people, R.exceed, R.contrib, R.smap.name)
        log(f'Charts: {len(charts)} -> figures/')

    if 'tables' in outputs:
        files['Report tables'] = _tables_doc(project, R, charts, out_dir)
        log('Report tables -> Report Tables.docx')

    if 'report' in outputs and project.paths.get('base_report') and os.path.exists(project.paths['base_report']):
        files['Report'] = build_full_report(project, R, out_dir, log)
        R.findings += report_check(project, R, files['Report'], [v for k, v in files.items() if k.startswith('Appendix')])

    if 'data' in outputs:
        files['Study data'] = _data_workbook(R, out_dir)
        log('Study data -> Study Data.xlsx')
    n = {s: sum(f.severity == s for f in R.findings) for s in ('ERROR', 'WARNING', 'INFO')}
    log(f"QA: {n['ERROR']} errors, {n['WARNING']} warnings, {n['INFO']} info")
    return files, R


def report_table_rows(R):
    good = [r for r in R.people if 'error' not in r]
    by_level = {}
    names = list(R.rrp) if R.rrp else []
    for lv in dict.fromkeys(r['Effect level'] for r in R.exceed):
        vals = {r['RRP']: r['Exceedance frequency [/yr]'] for r in R.exceed if r['Effect level'] == lv}
        by_level[lv] = [[n, fmt_sci(vals[n]) if vals.get(n) else 'Not exceeded'] for n in names]
    return {
        'leak': [[r['Section'], r['Description'], fmt_sci(r['Total'])] for r in R.leak],
        'lsir': [[r['Work group'], fmt_sci(r['LSIR outdoor']), fmt_sci(r['LSIR indoor']), fmt_sci(r['LSIR total'])]
                 for r in good],
        'irpa': [[r['Work group'], fmt_sci(r['IRPA outdoor']), fmt_sci(r['IRPA indoor']), fmt_sci(r['IRPA total']),
                  r['Criteria']] for r in good],
        'pll': [[r['Work group'], fmt_sci(r['PLL outdoor']), fmt_sci(r['PLL indoor'])] for r in good],
        'exceedance_by_level': by_level,
        'ignition_sources': [[n] for n in (R.P.ignition_sources() if R.P else [])],
        'worst': R.worst,
    }


EVENT_TYPES = [('ev_jet', r'jet'), ('ev_pool', r'pool'), ('ev_flash', r'flash'), ('ev_fireball', r'fireball|bleve'),
               ('ev_explosion', r'explos|vce|overpressure'), ('ev_toxic', r'toxic')]


def report_records(R, project):
    """Records for header-driven filling of any company template table."""
    from .knowledge.engine import nominal_size
    recs = {}
    good = [r for r in R.people if 'error' not in r]
    recs['people'] = [{'name': r['Work group'], 'rrp': r['RRP'], 'lsir_out': r['LSIR outdoor'], 'lsir_in': r['LSIR indoor'],
                       'lsir_total': r['LSIR total'], 'irpa_out': r['IRPA outdoor'], 'irpa_in': r['IRPA indoor'],
                       'irpa_total': r['IRPA total'], 'pll_out': r['PLL outdoor'], 'pll_in': r['PLL indoor'],
                       'pll_total': r['PLL total'], 'manning': r['Manning'], 'hours': r['Hours/day'], 'days': r['Days/year'],
                       'exposure': r['Exposure'], 'criteria': r['Criteria']} for r in good]
    sid = lambda n: (re.match(r'\S+', n or '') or [''])[0] if n else ''
    recs['leak'] = [{'name': sid(r['Section']), 'description': r['Description'], 'small': r['Small'], 'medium': r['Medium'],
                     'large': r['Large'], 'rupture': r['Rupture'], 'total': r['Total']} for r in R.leak]
    model = {s['name']: s for s in (R.P.sections() if R.P else [])}
    secs = []
    for s in project.inputs()['sections']:
        if s.get('basis') == 'none':
            continue
        m = model.get(s['psux_name'], {})
        secs.append({'name': sid(s['report_name']), 'description': s.get('description') or s['report_name'],
                     'pressure': m.get('pressure_barg'), 'temperature': m.get('temperature_C'),
                     'fluid': 'Natural Gas' if (s.get('fluid') or 'gas') == 'gas' else 'Crude oil',
                     'diameter': f'{nominal_size(m["diameter_inch"]):g}"' if m.get('diameter_inch') else
                     (f'{s["diameter_inch"]:g}"' if s.get('diameter_inch') else None),
                     'length': s.get('length_km')})
    recs['sections'] = secs
    for side, key in (('outdoor', 'contrib_out'), ('indoor', 'contrib_in')):
        rows = []
        for name, r in (R.rrp or {}).items():
            vul = next((v for v in r['risk'] if side in v.lower() and 'vulnerab' in v.lower()), None)
            if not vul or not r['risk'][vul]:
                continue
            tot = sum(r['by_outcome'][vul].values()) or r['risk'][vul]
            row = {'name': name}
            for f, rx in EVENT_TYPES:
                row[f] = 100 * sum(x for o, x in r['by_outcome'][vul].items() if re.search(rx, o, re.I)) / tot
            rows.append(row)
        recs[key] = rows
    tot_by, grand = {}, 0.0                               # overall share by event type (all locations, outdoor)
    for name, r in (R.rrp or {}).items():
        vul = next((v for v in r['risk'] if 'outdoor' in v.lower() and 'vulnerab' in v.lower()), None)
        for o, x in (r['by_outcome'].get(vul, {}) if vul else {}).items():
            tot_by[o] = tot_by.get(o, 0) + x
            grand += x
    if grand:
        row = {'name': 'All locations'}
        for f, rx in EVENT_TYPES:
            row[f] = 100 * sum(x for o, x in tot_by.items() if re.search(rx, o, re.I)) / grand
        recs['contrib_overall'] = [row]
    levels = {}
    names = list(R.rrp) if R.rrp else []
    for lv in dict.fromkeys(r['Effect level'] for r in R.exceed):
        vals = {r['RRP']: r['Exceedance frequency [/yr]'] for r in R.exceed if r['Effect level'] == lv}
        levels[lv] = [{'name': n, 'frequency': vals.get(n) if vals.get(n) else 'Not exceeded'} for n in names]
    recs['exceedance_by_level'] = levels
    recs['ignition'] = [{'name': n} for n in (R.P.ignition_sources() if R.P else [])]
    return recs


def build_full_report(project, R, out_dir, log=print):
    from .report.builder import BuildInput, build_report, inspect_report
    from .scope import scope_items_from_sections, understand_project
    from .knowledge.engine import objectives as gen_objectives
    base = project.paths['base_report']
    info = inspect_report(base)
    slots = [f for f in info['figures'] if f['kind'] == 'study']
    figs = auto_match_figures(slots, project.paths.get('figures_dir'))
    figs.update({k: v for k, v in project.report.get('figures', {}).items() if v})
    sec = project.report.get('sections') or {}
    if not sec:      # no decision taken in the application: use the scope engine recommendation
        from .scope import recommend_sections
        U = R.understanding or understand_project(project, R.P)
        names = [s.get('psux_name', '') for s in project.sections] + [s.get('report_name', '') for s in project.sections]
        sec = {r['text']: r['include'] for r in recommend_sections(info['outline'], U, names)}
    remove = [h for h, inc in sec.items() if inc is False]
    name = re.sub(r'[\\/:*?"<>|]', '', project.profile.get('project_title') or 'Study')[:80].strip() or 'Study'
    out = os.path.join(out_dir, f'{name} - QRA FERA Report.docx')
    bi = BuildInput(base_report=base, out_path=out,
                    replace_map=[tuple(x) for x in project.report.get('replace_map', []) if x and x[0]],
                    old_terms=project.report.get('old_terms', []), remove_headings=remove,
                    scope_items=scope_items_from_sections(project.inputs()['sections']),
                    objectives=([o for o in project.scope.get('objectives', []) if o.strip()] or
                                gen_objectives(R.understanding or understand_project(project, R.P)))
                    if project.scope.get('rewrite_objectives', True) else [],
                    tables=report_table_rows(R), records=report_records(R, project), figures=figs,
                    figure_keep=project.report.get('figure_keep', []))
    if project.report.get('write_conclusions', True) and R.narrative and 'error' not in R.narrative:
        bi.conclusions = project.report.get('conclusions') or list(R.narrative.get('conclusions', []))
        bi.recommendations = project.report.get('recommendations') or [r['measure'] for r in
                                                                         R.narrative.get('recommendations', [])]
    log('Building report from ' + os.path.basename(base))
    todo = build_report(bi, log=log)
    for t in todo:
        R.findings.append(V.Finding('INFO', 'G01', t, 'To be completed in the generated report (highlighted in yellow).'))
    return out


def _tables_doc(project, R, charts, out_dir):
    from docx.shared import Cm
    doc = new_document(title=f"Report tables - {project.profile.get('project_title') or ''}",
                       footer='Generated by QRA Report Tool - check before use', profile=project.profile)
    rows = report_table_rows(R)
    if R.worst:
        add_heading(doc, 'Consequence results for the worst-case scenarios')
        for k, h in (('dispersion', ['Section', 'Scenario', 'Weather', 'UFL [m]', 'LFL [m]', 'LFL fraction [m]']),
                     ('radiation', ['Scenario', 'Weather'] + [f'Level {i + 1} [m]' for i in range(5)]),
                     ('overpressure', ['Section', 'Scenario', 'Weather', 'Overpressure [bar]', 'Distance [m]'])):
            if R.worst.get(k):
                add_table(doc, h[:len(R.worst[k])], [R.worst[k]])
    if R.leak:
        period = project.settings.get('iogp_period')
        add_heading(doc, 'Leak frequency for each isolatable section [/yr]', f'IOGP 434-04 and IOGP 434-01 ({period})')
        add_table(doc, ['Section', 'Description'] + T.HOLE_CATEGORIES + ['Total'],
                  [[r['Section'], r['Description']] + [fmt_sci(r[c]) for c in T.HOLE_CATEGORIES] + [fmt_sci(r['Total'])]
                   for r in R.leak])
    if rows['lsir']:
        add_heading(doc, 'LSIR values for selected risk ranking points [/yr]')
        add_table(doc, ['Location', 'LSIR outdoor', 'LSIR indoor', 'LSIR total'], rows['lsir'])
        add_heading(doc, 'IRPA for each worker group [/yr]', 'IRPA = LSIR x (hours/24) x (days/365)')
        add_table(doc, ['Work group', 'IRPA outdoor', 'IRPA indoor', 'Process IRPA', 'Criteria'], rows['irpa'])
        add_heading(doc, 'PLL for each worker group [/yr]', 'PLL = IRPA x manning')
        add_table(doc, ['Work group', 'PLL outdoor', 'PLL indoor'], rows['pll'])
    if R.exceed:
        add_heading(doc, 'Frequency of exceeding effect levels at buildings [/yr]', 'EGPC-PSM-GL-009 8.8.2.3')
        add_table(doc, ['RRP', 'Effect level', 'Exceedance frequency', 'Criterion', 'Result'],
                  [[r['RRP'], r['Effect level'], fmt_sci(r['Exceedance frequency [/yr]']), fmt_sci(r['Criterion [/yr]'], 0),
                    r['Result']] for r in R.exceed])
    if R.contrib:
        add_heading(doc, 'Major risk contributors', 'EGPC-PSM-GL-008 section 18 / GL-010')
        add_table(doc, ['RRP', 'Vulnerability', 'Rank', 'Section', 'Scenario', 'Contribution', 'Share [%]'],
                  [[r['RRP'], r['Vulnerability'], r['Rank'], R.smap.name(r['Section']), r['Scenario'],
                    fmt_sci(r['Contribution [/yr]']), f"{r['Share [%]']:.1f}"] for r in R.contrib])
    if R.cba:
        add_heading(doc, 'ALARP cost benefit analysis (ICAF)', 'ICAF = C / (L x dPLL), EGPC-PSM-GL-010 Table 6')
        add_table(doc, ['Measure', 'Cost [US$]', 'Lifetime [yr]', 'dPLL', 'ICAF [US$]', 'Decision'],
                  [[r['Measure'], f"{r['Cost [US$]']:,.0f}", f"{r['Lifetime [yr]']:g}", fmt_sci(r['dPLL']),
                    f"{r['ICAF [US$]']:,.0f}" if r['ICAF [US$]'] else '-', r['Decision']] for r in R.cba])
    for title, img in charts.items():
        add_heading(doc, title)
        doc.add_picture(img, width=Cm(22))
    nar = R.narrative or {}
    if nar.get('discussion'):
        add_heading(doc, 'Results discussion (draft)', 'Generated from the study results - review before use')
        for t in nar['discussion']:
            doc.add_paragraph(t)
    if nar.get('conclusions'):
        add_heading(doc, 'Conclusions (draft)')
        for t in nar['conclusions']:
            doc.add_paragraph(t, style='List Bullet') if 'List Bullet' in [s.name for s in doc.styles] \
                else doc.add_paragraph('• ' + t)
    if nar.get('action_plan'):
        add_heading(doc, 'Recommendations and action plan (draft)', 'EGPC-PSM-GL-008 clause 9; hierarchy of control '
                                                                    'per EGPC-PSM-GL-010 / ST-001')
        add_table(doc, ['No.', 'Recommendation', 'Hierarchy of control', 'Basis', 'Term', 'Close-out', 'Action party'],
                  [[str(r['No.']), r['Recommendation'], r['Hierarchy of control'], r['Basis'], r['Term'],
                    r['Close-out'], r['Action party']] for r in nar['action_plan']])
    path = os.path.join(out_dir, 'Report Tables.docx')
    doc.save(path)
    return path


def _data_workbook(R, out_dir):
    wb = Workbook()
    wb.remove(wb.active)
    order = {'ERROR': 0, 'WARNING': 1, 'INFO': 2}
    ws = _sheet(wb, 'QA findings', [f.as_row() for f in sorted(R.findings, key=lambda f: order[f.severity])])
    for row in ws.iter_rows(min_row=2):
        fill = SEV_FILL.get(row[0].value)
        if fill:
            for c in row:
                c.fill = PatternFill('solid', fgColor=fill)
    if R.P:
        _sheet(wb, 'Sections (model)', R.P.sections())
        _sheet(wb, 'Weather', R.P.weathers())
        _sheet(wb, 'Scenarios', R.P.scenario_table())
        _sheet(wb, 'Dispersion', R.disp)
        _sheet(wb, 'Jet fire', [{k: v for k, v in r.items() if k not in ('levels_kW_m2', 'distances_m')} | {
            f'{lv:g} kW/m2 [m]': d for lv, d in zip(r['levels_kW_m2'], r['distances_m'])} for r in R.jet])
        _sheet(wb, 'Explosion', R.exp)
        _sheet(wb, 'Populations', R.P.populations())
    _sheet(wb, 'Leak frequency', R.leak)
    _sheet(wb, 'Leak frequency detail', R.leak_detail)
    _sheet(wb, 'LSIR IRPA PLL', R.people)
    _sheet(wb, 'Exceedance', R.exceed)
    _sheet(wb, 'Major contributors', R.contrib)
    _sheet(wb, 'ALARP CBA', R.cba)
    if R.checklist:
        ws = _sheet(wb, 'Compliance review', R.checklist,
                    ['group', 'item', 'status', 'where', 'clause', 'note', 'severity'])
        fills = {'OK': 'C6EFCE', 'Partial': 'FFEB9C', 'Missing': 'FFC7CE'}
        for row in ws.iter_rows(min_row=2):
            if row[2].value in fills:
                row[2].fill = PatternFill('solid', fgColor=fills[row[2].value])
    if (R.narrative or {}).get('action_plan'):
        _sheet(wb, 'Action plan', R.narrative['action_plan'])
    path = os.path.join(out_dir, 'Study Data.xlsx')
    wb.save(path)
    return path


# ------------------------------------------------------------------------------------------ CLI entry
def run(psux_path, input_xlsx, out_dir, rrp_export=None, templates_dir=None, report_docx=None, log=print,
        base_report=None, project_file=None):
    project = Project.load(project_file) if project_file else Project()
    if input_xlsx:
        project.import_excel(input_xlsx)
    project.paths.update({'psux': psux_path or project.paths.get('psux'), 'output_dir': out_dir,
                          'rrp_export': rrp_export or project.paths.get('rrp_export', ''),
                          'appendix_templates': templates_dir or project.paths.get('appendix_templates', ''),
                          'base_report': base_report or project.paths.get('base_report', '')})
    files, R = generate(project, log=log)
    if report_docx:
        log(f'Checking report {os.path.basename(report_docx)} ...')
        R.findings += report_check(project, R, report_docx)
        files['Study data'] = _data_workbook(R, out_dir)
    return {'findings': R.findings, 'data_xlsx': files.get('Study data'), 'tables_docx': files.get('Report tables'),
            'files': files}
