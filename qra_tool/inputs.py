"""Study input workbook: the one Excel file the engineer fills per study.

Sheets
  Settings   key / value (project title, IOGP period, forbidden words, ...)
  Sections   SAFETI section name -> report name, description, include in appendices, frequency basis, size, length
  PartsCount process equipment per section (IOGP 434-01 equipment types)
  Workers    worker groups -> RRP, manning, hours/day, days/year, population type
  RRPs       risk ranking point -> building type (for FERA building exceedance criteria)
  RRM        risk reduction measures for the ALARP cost benefit analysis
"""
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from .data import iogp

HEAD_FILL = PatternFill('solid', fgColor='009FDA')
HEAD_FONT = Font(bold=True, color='FFFFFF')
NOTE_FONT = Font(italic=True, color='808080')

SHEETS = {
    'Settings': ['Key', 'Value', 'Notes'],
    'Sections': ['SAFETI name', 'Report name', 'Description', 'Include in appendices (Y/N)',
                 'Frequency basis (pipeline/process/both/none)', 'Fluid (gas/oil)', 'Diameter [inch]', 'Length [km]',
                 'Pressure [barg] (from model)', 'Temperature [C] (from model)'],
    'PartsCount': ['Section (SAFETI or report name)', 'Equipment type (IOGP 434-01)', 'Size [mm]', 'Count / length [m]'],
    'Workers': ['Work group', 'RRP name (as in SAFETI)', 'Manning', 'Hours per day', 'Days per year',
                'Population (worker/public)'],
    'RRPs': ['RRP name (as in SAFETI)', 'Building type (onsite building/control building/accommodation/public residential)'],
    'RRM': ['Risk reduction measure', 'Cost [US$]', 'Remaining lifetime [years]', 'PLL before', 'PLL after'],
}

DEFAULT_SETTINGS = [
    ('Project title', '', 'Used in generated documents'),
    ('IOGP 434-01 period', '2006-2015', '2006-2015 (recommended) or 1992-2015 (sensitivity)'),
    ('Forbidden words', '', 'Comma separated, e.g. names of previous projects, to catch copy/paste errors'),
    ('Significant figures', 6, 'Number format of consequence appendices (SAFETI uses 6)'),
]


def _header(ws, cols):
    ws.append(cols)
    for c in ws[1]:
        c.fill, c.font = HEAD_FILL, HEAD_FONT
        c.alignment = Alignment(wrap_text=True, vertical='center')
    for i, h in enumerate(cols, 1):
        ws.column_dimensions[ws.cell(1, i).column_letter].width = max(14, min(45, len(h) + 4))
    ws.freeze_panes = 'A2'


def create_input_workbook(path, P=None, rrp_names=None):
    """Create the input workbook, pre-filled from the SAFETI model when given."""
    wb = Workbook()
    wb.remove(wb.active)
    for name, cols in SHEETS.items():
        ws = wb.create_sheet(name)
        _header(ws, cols)
    ws = wb['Settings']
    for row in DEFAULT_SETTINGS:
        ws.append(list(row))
    if P is not None:
        ws['B2'] = P.title
        for s in P.sections():
            basis = 'pipeline' if s['type'] == 'LongPipeline' else 'process'
            wb['Sections'].append([s['name'], s['name'], '', 'Y', basis, 'gas',
                                   round(s['diameter_inch'], 2) if s['diameter_inch'] else None,
                                   round(s['length_m'] / 1000, 4) if s['length_m'] else None,
                                   round(s['pressure_barg'], 2) if s['pressure_barg'] is not None else None,
                                   round(s['temperature_C'], 1) if s['temperature_C'] is not None else None])
        rrp_names = rrp_names or P.risk_ranking_points()
    for r in (rrp_names or []):
        wb['Workers'].append([r, r, None, None, None, 'worker'])
        wb['RRPs'].append([r, 'onsite building'])
    dv = DataValidation(type='list', formula1='"' + ','.join(iogp.PROCESS) + '"', allow_blank=True)
    wb['PartsCount'].add_data_validation(dv)
    dv.add('B2:B500')
    wb['PartsCount'].append(['(example) VR-1', 'Flanged joints', 914.4, 12])
    for c in wb['PartsCount'][2]:
        c.font = NOTE_FONT
    wb.save(path)
    return path


def _rows(ws):
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row and any(v not in (None, '') for v in row) and not str(row[0]).startswith('(example)'):
            yield row


def _yes(v):
    return str(v).strip().upper() not in ('N', 'NO', 'FALSE', '0')


def read_input_workbook(path):
    wb = load_workbook(path, data_only=True)
    out = {'settings': {}, 'sections': [], 'parts': [], 'workers': [], 'rrp_types': {}, 'rrm': []}
    if 'Settings' in wb.sheetnames:
        for k, v, *_ in _rows(wb['Settings']):
            out['settings'][str(k).strip()] = v
    for r in _rows(wb['Sections']):
        r = list(r) + [None] * 10
        out['sections'].append({'psux_name': str(r[0]).strip(), 'report_name': (str(r[1]).strip() if r[1] else str(r[0]).strip()),
                                'description': r[2] or '', 'include': _yes(r[3] if r[3] is not None else 'Y'),
                                'basis': (r[4] or 'pipeline').strip().lower(), 'fluid': (r[5] or 'gas').strip().lower(),
                                'diameter_inch': r[6], 'length_km': r[7]})
    for r in _rows(wb['PartsCount']):
        if r[1] and r[2] and r[3]:
            out['parts'].append({'section': str(r[0]).strip(), 'equipment': str(r[1]).strip(),
                                 'size_mm': float(r[2]), 'count': float(r[3])})
    for r in _rows(wb['Workers']):
        from .risk.people import _num
        r = list(r) + [None] * 6
        if not (r[0] or r[1]):
            continue
        out['workers'].append({'work_group': str(r[0] or '').strip(), 'rrp': str(r[1] or '').strip(),
                               'manning': _num(r[2]), 'hours_per_day': _num(r[3]), 'days_per_year': _num(r[4]),
                               'population': str(r[5] or 'worker').strip().lower()})
    for r in _rows(wb['RRPs']):
        out['rrp_types'][str(r[0]).strip()] = (r[1] or 'onsite building').strip().lower()
    for r in _rows(wb['RRM']):
        r = list(r) + [None] * 5
        if all(v is not None for v in r[1:5]):
            out['rrm'].append({'measure': r[0], 'cost_usd': float(r[1]), 'lifetime_years': float(r[2]),
                               'pll_before': float(r[3]), 'pll_after': float(r[4])})
    fw = out['settings'].get('Forbidden words') or ''
    out['forbidden_words'] = [w.strip() for w in str(fw).split(',') if w.strip()]
    return out
