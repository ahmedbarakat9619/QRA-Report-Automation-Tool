"""Individual risk per annum (IRPA) and potential loss of life (PLL) for worker groups.

IRPA = LSIR x (hours per day / 24) x (days per year / 365)      (outdoor and indoor separately)
PLL  = IRPA x manning                                              (as used in the EGPC QRA reports)
"""
from .criteria import classify_individual_risk


def exposure(hours_per_day, days_per_year):
    return (hours_per_day / 24.0) * (days_per_year / 365.0)


def irpa_table(workers, lsir):
    """workers: list of dicts {work_group, rrp, manning, hours_per_day, days_per_year, population(worker/public),
                               indoor_fraction (optional, if given LSIR is split by it)}
    lsir: {rrp_name: {'outdoor': x, 'indoor': y}}
    """
    rows = []
    for w in workers:
        r = lsir.get(w['rrp'])
        if r is None:
            rows.append({**w, 'error': f"RRP '{w['rrp']}' not found in risk results"})
            continue
        e = exposure(w['hours_per_day'], w['days_per_year'])
        out_, in_ = r.get('outdoor'), r.get('indoor')
        i_out = out_ * e if out_ is not None else None
        i_in = in_ * e if in_ is not None else None
        total = (i_out or 0) + (i_in or 0)
        rows.append({
            'Work group': w['work_group'], 'RRP': w['rrp'], 'Manning': w['manning'],
            'Hours/day': w['hours_per_day'], 'Days/year': w['days_per_year'], 'Exposure': e,
            'LSIR outdoor': out_, 'LSIR indoor': in_, 'LSIR total': (out_ or 0) + (in_ or 0),
            'IRPA outdoor': i_out, 'IRPA indoor': i_in, 'IRPA total': total,
            'PLL outdoor': i_out * w['manning'] if i_out is not None else None,
            'PLL indoor': i_in * w['manning'] if i_in is not None else None,
            'PLL total': total * w['manning'],
            'Criteria': classify_individual_risk(total, w.get('population', 'worker')),
        })
    return rows
