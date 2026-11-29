"""Run a complete study: SAFETI model + inputs -> data workbook, appendices, report tables and QA findings."""
import glob
import os
import re
from datetime import datetime

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment

from . import __version__, validation as V
from .inputs import read_input_workbook
from .report import tables as T
from .report.appendices import SectionMap, appendix_specs, write_appendix
from .report.word import new_document, add_heading, add_table, fmt_sci
from .risk.alarp import cba_table
from .safeti.psux import Psux
from .safeti.rrp_report import parse_rrp_report

SEV_FILL = {'ERROR': 'F8CBAD', 'WARNING': 'FFE699', 'INFO': 'DDEBF7'}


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
        vals = []
        for k in cols:
            v = r.get(k)
            vals.append(', '.join('' if x is None else f'{x:.6g}' for x in v) if isinstance(v, list) else v)
        ws.append(vals)
    for i, k in enumerate(cols, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = max(10, min(50, len(str(k)) + 2))
        if re.search(r'freq|lsir|irpa|pll|risk|contribution|criterion|small|medium|large|rupture|total', str(k), re.I):
            for row in ws.iter_rows(min_row=2, min_col=i, max_col=i):
                for c in row:
                    if isinstance(c.value, float) and c.value != 0 and abs(c.value) < 1e-2:
                        c.number_format = '0.00E+00'
    ws.freeze_panes = 'A2'
    return ws


def _find_template(templates_dir, letter):
    if not templates_dir:
        return None
    for f in sorted(glob.glob(os.path.join(templates_dir, '*.docx'))):
        if re.search(rf'appendix[\s_-]*{letter}\b', os.path.basename(f), re.I):
            return f
    return None


def run(psux_path, input_xlsx, out_dir, rrp_export=None, templates_dir=None, report_docx=None, log=print):
    os.makedirs(out_dir, exist_ok=True)
    log(f'QRA Report Tool {__version__} - {datetime.now():%Y-%m-%d %H:%M}')
    log(f'Reading SAFETI model {os.path.basename(psux_path)} ...')
    P = Psux(psux_path)
    log(f'  {len(P.runs())} consequence runs, {len(P.sections())} sections, weathers: '
        + ', '.join(f"{w['name']} ({w['wind_speed_ms']:g} m/s)" for w in P.weathers()))
    inp = read_input_workbook(input_xlsx)
    smap = SectionMap(inp['sections'])
    rrp = None
    if rrp_export:
        log(f'Reading SAFETI risk ranking export {os.path.basename(rrp_export)} ...')
        rrp = parse_rrp_report(rrp_export)
        log(f'  {len(rrp)} risk ranking points')

    findings = []
    # ---------------------------------------------------------------- appendices
    specs = appendix_specs(P, smap)
    for letter, spec in specs.items():
        tpl = _find_template(templates_dir, letter)
        out = os.path.join(out_dir, f'APPENDIX {letter} - {spec[0].split(": ", 1)[1].title()}.docx')
        mode = write_appendix(spec, out, tpl, log=log)
        log(f'Appendix {letter}: {sum(len(t[3]) for t in spec[1])} rows -> {os.path.basename(out)} ({mode} format)')
        if tpl:
            findings += V.compare_previous_appendix(tpl, spec)

    # ---------------------------------------------------------------- tables
    period = str(inp['settings'].get('IOGP 434-01 period') or '2006-2015')
    leak, leak_detail = T.leak_frequencies(inp['sections'], inp['parts'], period)
    people = T.people_risk(rrp, inp['workers']) if rrp else []
    exceed = T.exceedance_table(rrp, inp['rrp_types']) if rrp else []
    contrib = T.major_contributors(rrp) if rrp else []
    cba = cba_table(inp['rrm']) if inp['rrm'] else []
    disp, jet, exp = (smap.apply(P.dispersion_rows()), smap.apply(P.radiation_rows('jet')),
                      smap.apply(P.explosion_rows()))
    worst = [w for w in (
        T.worst_case(disp, 'Distance to LFL [m]', 'Max. distance to LFL'),
        T.worst_case([{**r, 'd': r['distances_m'][min(2, len(r['distances_m']) - 1)]} for r in jet if r['distances_m']],
                     'd', 'Max. distance to 3rd radiation level (jet fire)'),
        T.worst_case(exp, 'Maximum distance [m]', 'Max. distance to lowest overpressure')) if w]

    # ---------------------------------------------------------------- QA
    findings += V.check_weather(P) + V.check_effect_levels(P) + V.check_hole_sizes(P)
    findings += V.check_identical_sections(P) + V.check_calculation_warnings(P)
    findings += V.check_mapping(P, inp['sections'], inp['workers'], rrp)
    findings += V.check_people_risk(people) + V.check_exceedance(exceed)
    for r in leak:
        if not r['Total']:
            findings.append(V.Finding('WARNING', 'F01', r['Section'], 'Leak frequency is zero: no pipeline size/length '
                                      'or parts count given for this section (sheets Sections / PartsCount).'))
    if report_docx:
        log(f'Checking report {os.path.basename(report_docx)} ...')
        findings += V.check_report_text(report_docx, inp['forbidden_words'])
        if rrp:
            computed = {}
            for r in people:
                if 'error' in r:
                    continue
                vals = [r[k] for k in ('LSIR outdoor', 'LSIR indoor', 'LSIR total', 'IRPA outdoor', 'IRPA indoor',
                                       'IRPA total', 'PLL outdoor', 'PLL indoor', 'PLL total')]
                computed.setdefault(r['Work group'], []).extend(vals)
                computed.setdefault(r['RRP'], []).extend(vals)
            groups_of = {}
            for w in inp['workers']:
                groups_of.setdefault(w['rrp'], []).append(w['work_group'])
            for r in exceed:
                for name in [r['RRP']] + groups_of.get(r['RRP'], []):
                    computed.setdefault(name, []).append(r['Exceedance frequency [/yr]'])
            findings += V.check_report_values(report_docx, computed)
    order = {'ERROR': 0, 'WARNING': 1, 'INFO': 2}
    findings.sort(key=lambda f: order[f.severity])

    # ---------------------------------------------------------------- data workbook
    wb = Workbook()
    wb.remove(wb.active)
    ws = _sheet(wb, 'QA findings', [f.as_row() for f in findings])
    for row in ws.iter_rows(min_row=2):
        fill = SEV_FILL.get(row[0].value)
        if fill:
            for c in row:
                c.fill = PatternFill('solid', fgColor=fill)
    _sheet(wb, 'Sections (model)', P.sections())
    _sheet(wb, 'Weather', P.weathers())
    _sheet(wb, 'Scenarios', P.scenario_table())
    _sheet(wb, 'Dispersion', disp)
    _sheet(wb, 'Jet fire', [{k: v for k, v in r.items() if k not in ('levels_kW_m2', 'distances_m')} | {
        f'{lv:g} kW/m2 [m]': d for lv, d in zip(r['levels_kW_m2'], r['distances_m'])} for r in jet])
    _sheet(wb, 'Explosion', exp)
    _sheet(wb, 'Worst case', worst)
    _sheet(wb, 'Leak frequency', leak)
    _sheet(wb, 'Leak frequency detail', leak_detail)
    _sheet(wb, 'LSIR IRPA PLL', people)
    _sheet(wb, 'Exceedance', exceed)
    _sheet(wb, 'Major contributors', contrib)
    _sheet(wb, 'ALARP CBA', cba)
    _sheet(wb, 'Populations', P.populations())
    data_xlsx = os.path.join(out_dir, 'Study Data.xlsx')
    wb.save(data_xlsx)
    log(f'Study data -> {os.path.basename(data_xlsx)}')

    # ---------------------------------------------------------------- report tables document
    doc = new_document(title=f"Report tables - {inp['settings'].get('Project title') or P.title}",
                       footer='Generated by QRA Report Tool - check before use')
    if worst:
        add_heading(doc, 'Consequence results for the worst-case scenarios')
        add_table(doc, ['Result', 'Path', 'Scenario', 'Weather', 'Value [m]'],
                  [[w['Result'], w['Path'], w['Scenario'], w['Weather'], f"{w['Value [m]']:.6g}"] for w in worst])
    if leak:
        add_heading(doc, 'Leak frequency for each isolatable section [/yr]',
                    f'IOGP 434-04 (pipelines) and IOGP 434-01 {period} (process equipment)')
        add_table(doc, ['Section', 'Description'] + T.HOLE_CATEGORIES + ['Total'],
                  [[r['Section'], r['Description']] + [fmt_sci(r[c]) for c in T.HOLE_CATEGORIES] + [fmt_sci(r['Total'])]
                   for r in leak])
    good = [r for r in people if 'error' not in r]
    if good:
        add_heading(doc, 'LSIR values for selected risk ranking points [/yr]')
        add_table(doc, ['Location', 'LSIR outdoor', 'LSIR indoor', 'LSIR total'],
                  [[r['Work group'], fmt_sci(r['LSIR outdoor']), fmt_sci(r['LSIR indoor']), fmt_sci(r['LSIR total'])]
                   for r in good])
        add_heading(doc, 'IRPA for each worker group [/yr]', 'IRPA = LSIR x (hours/24) x (days/365)')
        add_table(doc, ['Work group', 'IRPA outdoor', 'IRPA indoor', 'Process IRPA', 'Criteria'],
                  [[r['Work group'], fmt_sci(r['IRPA outdoor']), fmt_sci(r['IRPA indoor']), fmt_sci(r['IRPA total']),
                    r['Criteria']] for r in good])
        add_heading(doc, 'PLL for each worker group [/yr]', 'PLL = IRPA x manning')
        add_table(doc, ['Work group', 'Manning', 'PLL outdoor', 'PLL indoor', 'PLL total'],
                  [[r['Work group'], f"{r['Manning']:g}", fmt_sci(r['PLL outdoor']), fmt_sci(r['PLL indoor']),
                    fmt_sci(r['PLL total'])] for r in good] +
                  [['Total', '', '', '', fmt_sci(sum(r['PLL total'] for r in good))]])
    if exceed:
        add_heading(doc, 'Frequency of exceeding effect levels at buildings [/yr]', 'EGPC-PSM-GL-009 8.8.2.3')
        add_table(doc, ['RRP', 'Effect level', 'Exceedance frequency', 'Criterion', 'Result'],
                  [[r['RRP'], r['Effect level'], fmt_sci(r['Exceedance frequency [/yr]']), fmt_sci(r['Criterion [/yr]'], 0),
                    r['Result']] for r in exceed])
    if contrib:
        add_heading(doc, 'Major risk contributors', 'EGPC-PSM-GL-008 section 18 / GL-010 8.6.1.3.2')
        add_table(doc, ['RRP', 'Vulnerability', 'Rank', 'Section', 'Scenario', 'Contribution', 'Share [%]'],
                  [[r['RRP'], r['Vulnerability'], r['Rank'], smap.name(r['Section']), r['Scenario'],
                    fmt_sci(r['Contribution [/yr]']), f"{r['Share [%]']:.1f}"] for r in contrib])
    if cba:
        add_heading(doc, 'ALARP cost benefit analysis (ICAF)', 'ICAF = C / (L x dPLL), EGPC-PSM-GL-010 Table 6')
        add_table(doc, ['Measure', 'Cost [US$]', 'Lifetime [yr]', 'dPLL', 'ICAF [US$]', 'Decision'],
                  [[r['Measure'], f"{r['Cost [US$]']:,.0f}", f"{r['Lifetime [yr]']:g}", fmt_sci(r['dPLL']),
                    f"{r['ICAF [US$]']:,.0f}" if r['ICAF [US$]'] else '-', r['Decision']] for r in cba])
    tables_docx = os.path.join(out_dir, 'Report Tables.docx')
    doc.save(tables_docx)
    log(f'Report tables -> {os.path.basename(tables_docx)}')
    n = {s: sum(f.severity == s for f in findings) for s in ('ERROR', 'WARNING', 'INFO')}
    log(f"QA: {n['ERROR']} errors, {n['WARNING']} warnings, {n['INFO']} info (sheet 'QA findings')")
    return {'findings': findings, 'data_xlsx': data_xlsx, 'tables_docx': tables_docx}
