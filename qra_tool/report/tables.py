"""Main-report tables computed from the study inputs, the IOGP library and SAFETI risk exports."""
from collections import defaultdict

from ..data import iogp
from ..risk.people import irpa_table
from ..safeti.rrp_report import scenario_group

HOLE_CATEGORIES = ['Small', 'Medium', 'Large', 'Rupture']
# IOGP 434-04 Table 2-2 onshore pipeline bands -> study hole categories (default practice; editable in Settings)
PIPELINE_BAND_MAP = {'Very small (<5 mm)': 'Small', 'Small (5-20 mm)': 'Small', 'Medium (20-80 mm)': 'Medium',
                     'Large (>80 mm)': 'Large', 'Full rupture': 'Rupture'}
# IOGP 434-01 hole ranges -> GL-008 categories (1-10 / 10-50 / 50-150 / >150 mm)
PROCESS_BAND_MAP = ['Small', 'Small', 'Medium', 'Large', 'Rupture']


def leak_frequencies(sections, parts, period='2006-2015'):
    """Release frequency per isolatable section and hole category.

    sections: [{psux_name, report_name, description, basis ('pipeline'|'process'|'both'), diameter_inch, length_km, fluid}]
    parts:    [{section, equipment, size_mm, count}]  (IOGP 434-01 equipment type names)
    """
    rows, detail = [], []
    for s in sections:
        basis = (s.get('basis') or 'pipeline').lower()
        if basis == 'none':
            continue
        cat = defaultdict(float)
        if basis in ('pipeline', 'both') and s.get('diameter_inch') and s.get('length_km'):
            tot, split = iogp.pipeline_frequency(s['diameter_inch'], s['length_km'], s.get('fluid', 'gas'))
            d = {c: 0.0 for c in HOLE_CATEGORIES}
            for band, f in split.items():
                d[PIPELINE_BAND_MAP[band]] += f
            for c in HOLE_CATEGORIES:
                cat[c] += d[c]
            detail.append({'Section': s['report_name'], 'Item': f"Pipeline {s['diameter_inch']:g} in x {s['length_km']:g} km",
                           'Source': 'IOGP 434-04 Tables 2-1 / 2-2', **d, 'Total': tot})
        if basis in ('process', 'both'):
            for p in parts:
                if p['section'] != s['psux_name'] and p['section'] != s['report_name']:
                    continue
                bands = iogp.band_frequencies(p['equipment'], p['size_mm'], period=period)
                d = {c: 0.0 for c in HOLE_CATEGORIES}
                for c, f in zip(PROCESS_BAND_MAP, bands):
                    d[c] += f * p['count']
                for c in HOLE_CATEGORIES:
                    cat[c] += d[c]
                detail.append({'Section': s['report_name'], 'Item': f"{p['count']:g} x {p['equipment']} {p['size_mm']:g} mm",
                               'Source': f'IOGP 434-01 ({period})', **d, 'Total': sum(d.values())})
        rows.append({'Section': s['report_name'], 'Description': s.get('description', ''),
                     **{c: cat[c] for c in HOLE_CATEGORIES}, 'Total': sum(cat.values())})
    return rows, detail


def _vul_key(keys, side):
    """Risk column of the export for outdoor / indoor people (labels differ between SAFETI versions)."""
    ks = [k for k in keys if side in k.lower()]
    return next((k for k in ks if 'vulnerab' in k.lower()), ks[0] if ks else None)


def lsir_from_rrp(rrp_data, outdoor_key='Outdoor vulnerability', indoor_key='Indoor vulnerability'):
    out = {}
    for name, r in (rrp_data or {}).items():
        risk = r['risk']
        ok = outdoor_key if outdoor_key in risk else _vul_key(risk, 'outdoor')
        ik = indoor_key if indoor_key in risk else _vul_key(risk, 'indoor')
        out[name] = {'outdoor': risk.get(ok) if ok else None, 'indoor': risk.get(ik) if ik else None,
                     'source': 'risk export'}
    return out


def lsir_table(rrp_data, manual=None):
    """LSIR per location: risk export, completed / overridden by values typed by the engineer."""
    out = lsir_from_rrp(rrp_data)
    for name, v in (manual or {}).items():
        o, i = v.get('outdoor'), v.get('indoor')
        if o is None and i is None:
            continue
        cur = out.setdefault(name, {'outdoor': None, 'indoor': None})
        if o is not None:
            cur['outdoor'] = o
        if i is not None:
            cur['indoor'] = i
        cur['source'] = 'entered' if cur.get('source') != 'risk export' else 'risk export + entered'
    return out


def people_risk(rrp_data, workers, manual=None):
    return irpa_table(workers, lsir_table(rrp_data, manual))


def exceedance_table(rrp_data, rrp_types=None, default_limit=1e-4):
    """Frequency of exceeding each defined effect level at each RRP (FERA building exceedance)."""
    rrp_types = rrp_types or {}
    limits = {'onsite building': 1e-4, 'control building': 1e-4, 'accommodation': 1e-5, 'public residential': 1e-6}
    rows = []
    for name, r in rrp_data.items():
        btype = rrp_types.get(name, 'onsite building')
        limit = limits.get(btype, default_limit)
        for effect, f in r['risk'].items():
            if 'vulnerability' in effect.lower():
                continue
            rows.append({'RRP': name, 'Building type': btype, 'Effect level': effect, 'Exceedance frequency [/yr]': f,
                         'Criterion [/yr]': limit,
                         'Result': 'Exceeds criterion' if f is not None and f >= limit else 'Within criterion'})
    return rows


def major_contributors(rrp_data, top=3):
    rows = []
    for name, r in rrp_data.items():
        for vul, tot in r['risk'].items():
            if 'vulnerability' not in vul.lower() or not tot:
                continue
            g = defaultdict(float)
            for m, x in r['by_model'][vul].items():
                g[scenario_group(m)] += x
            for rank, ((sec, scen), x) in enumerate(sorted(g.items(), key=lambda kv: -kv[1])[:top], 1):
                rows.append({'RRP': name, 'Vulnerability': vul, 'Total LSIR [/yr]': tot, 'Rank': rank,
                             'Section': sec, 'Scenario': scen, 'Contribution [/yr]': x, 'Share [%]': 100 * x / tot})
    return rows


def worst_case(P_rows, key, label):
    """Row with the largest value of `key` (first element if list) from a list of result rows."""
    best = None
    for r in P_rows:
        v = r.get(key)
        v = max([x for x in v if x is not None], default=None) if isinstance(v, list) else v
        if v is not None and (best is None or v > best[0]):
            best = (v, r)
    return None if best is None else {'Result': label, 'Path': best[1]['Path'], 'Scenario': best[1]['Scenario'],
                                       'Weather': best[1]['Weather'], 'Value [m]': best[0]}
