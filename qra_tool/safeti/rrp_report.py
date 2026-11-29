"""Parser for the SAFETI "Risk ranking point" report exported to Excel (Reports > Risk ranking > Export).

Row types are recognised by which columns are filled (headers are not repeated per block):
  C=name, D=east, E=north                     -> risk ranking point
  E=building/vulnerability type, F=total risk -> vulnerability total for current RRP
  G=model path, H=location idx ... L=risk     -> scenario contribution (summed over location indices)
  I=outcome type, J=risk                      -> outcome contribution (for current model)
"""
import openpyxl
from collections import defaultdict

HEADERS = {'Group Name', 'Risk Ranking Point Name', 'Building Type Name', 'Model Name', 'Outcome Type Description'}
num = lambda x: isinstance(x, (int, float))

def parse_rrp_report(path):
    ws = openpyxl.load_workbook(path, read_only=True).worksheets[0]
    rrps = {}
    rrp = vuln = None
    for row in ws.iter_rows(values_only=True):
        v = list(row) + [None] * 14
        if any(isinstance(x, str) and x in HEADERS for x in v[:14]): continue
        if isinstance(v[2], str) and num(v[3]) and num(v[4]):
            rrp = rrps.setdefault(v[2], {'east': v[3], 'north': v[4], 'risk': {},
                                         'by_model': defaultdict(lambda: defaultdict(float)),
                                         'by_outcome': defaultdict(lambda: defaultdict(float))})
        elif isinstance(v[4], str) and num(v[5]) and rrp is not None:
            vuln = v[4]; rrp['risk'][vuln] = v[5]
        elif isinstance(v[6], str) and num(v[11]) and rrp is not None:
            rrp['by_model'][vuln][v[6]] += v[11]
        elif isinstance(v[8], str) and num(v[9]) and rrp is not None:
            rrp['by_outcome'][vuln][v[8]] += v[9]
    return rrps

def scenario_group(model_path):
    """'Study\\IS-2\\Auto-generated sections\\FBR\\...\\RDS 1_FBR' -> ('IS-2', 'FBR')"""
    p = model_path.split('\\')
    sec = p[1] if len(p) > 1 else model_path
    if 'Auto-generated sections' in p:
        return sec, p[p.index('Auto-generated sections') + 1]
    return sec, p[-1]
