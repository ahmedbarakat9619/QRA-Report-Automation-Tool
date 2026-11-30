"""Individual risk per annum (IRPA) and potential loss of life (PLL) for worker groups.

A worker group spends its working time at one or several locations (risk ranking points, RRPs):
  LSIR_eff = sum_i ( fraction_i x LSIR_i )                      (outdoor and indoor separately)
  IRPA     = LSIR_eff x (hours per day / 24) x (days per year / 365)
  PLL      = IRPA x manning                                      (as used in the EGPC QRA reports)

Locations are written as "Admin Building" or "Admin Building: 70; Jetty: 30" (percent or fractions).
Rows with missing data are never dropped: they come back with an 'error' text saying what to enter.
"""
import re

from .criteria import classify_individual_risk

DEFAULT_HOURS = 12.0
DEFAULT_DAYS = 182.5             # 12 h shifts on a 2-on / 2-off rotation


def exposure(hours_per_day, days_per_year):
    return (hours_per_day / 24.0) * (days_per_year / 365.0)


def _num(v):
    if v is None or v == '':
        return None
    if isinstance(v, (int, float)):
        return float(v)
    m = re.search(r'[-+]?\d+(?:[.,]\d+)?(?:[eE][-+]?\d+)?', str(v))
    return float(m.group(0).replace(',', '.')) if m else None


def norm_name(s):
    return re.sub(r'[^a-z0-9؀-ۿ]', '', str(s or '').lower())


def parse_locations(spec):
    """'A' | 'A: 60; B: 40' | 'A 60%, B 40%' | [(name, frac)] -> [(name, fraction)] with fractions summing to 1."""
    if not spec:
        return []
    if isinstance(spec, (list, tuple)):
        items = [(str(n), _num(f)) for n, f in spec]
    else:
        items = []
        for part in re.split(r'[;\n]|,(?=\s*[^\d\s])', str(spec)):
            part = part.strip()
            if not part:
                continue
            m = re.match(r'^(.*?)\s*[:=]\s*([\d.,]+)\s*%?\s*$', part) or re.match(r'^(.*?\S)\s+([\d.,]+)\s*%\s*$', part)
            items.append((m.group(1).strip(), _num(m.group(2))) if m else (part, None))
    items = [(n, f) for n, f in items if n]
    if not items:
        return []
    given = [f for _, f in items if f is not None]
    if not given:
        return [(n, 1.0 / len(items)) for n, _ in items]
    scale = 100.0 if sum(given) > 1.5 else 1.0
    rest = max(0.0, 1.0 - sum(given) / scale)
    n_missing = sum(f is None for _, f in items)
    out = [(n, (f / scale) if f is not None else rest / n_missing) for n, f in items]
    tot = sum(f for _, f in out)
    return [(n, f / tot) for n, f in out] if tot else out


def format_locations(locs):
    if len(locs) == 1:
        return locs[0][0]
    return '; '.join(f'{n}: {f * 100:g}' for n, f in locs)


def match_location(name, lsir):
    """Name in the LSIR table matching a typed location (case / spaces / punctuation ignored)."""
    if name in lsir:
        return name
    k = norm_name(name)
    for n in lsir:
        if norm_name(n) == k:
            return n
    return None


def worker_status(w, lsir):
    """(problems list, resolved locations [(rrp, frac)], numbers dict)."""
    problems = []
    nums = {k: _num(w.get(k)) for k in ('manning', 'hours_per_day', 'days_per_year')}
    if not str(w.get('work_group') or '').strip():
        problems.append('enter the work group name')
    for k, label in (('manning', 'manning'), ('hours_per_day', 'hours / day'), ('days_per_year', 'days / year')):
        if nums[k] is None:
            problems.append(f'enter {label}')
    if nums['hours_per_day'] is not None and not 0 < nums['hours_per_day'] <= 24:
        problems.append('hours / day must be 0-24')
    if nums['days_per_year'] is not None and not 0 < nums['days_per_year'] <= 366:
        problems.append('days / year must be 1-366')
    locs = parse_locations(w.get('rrp'))
    resolved = []
    if not locs:
        problems.append('choose the location (risk ranking point)')
    for n, f in locs:
        m = match_location(n, lsir)
        if m is None:
            problems.append(f"no LSIR for '{n}' (not in the risk export - check the name or enter its LSIR)")
        else:
            resolved.append((m, f))
    return problems, resolved, nums


def irpa_table(workers, lsir):
    """workers: [{work_group, rrp (location spec), manning, hours_per_day, days_per_year, population}]
    lsir: {rrp_name: {'outdoor': x, 'indoor': y}}"""
    rows = []
    for w in workers:
        if not any(str(w.get(k) or '').strip() for k in ('work_group', 'rrp')):
            continue                                   # empty row
        problems, locs, n = worker_status(w, lsir)
        name = str(w.get('work_group') or '').strip() or '(unnamed)'
        base = {'Work group': name, 'RRP': format_locations(locs) if locs and not problems else str(w.get('rrp') or ''),
                'Manning': n['manning'], 'Hours/day': n['hours_per_day'], 'Days/year': n['days_per_year']}
        if problems:
            rows.append({**base, 'error': '; '.join(problems), 'Status': 'Incomplete: ' + '; '.join(problems)})
            continue
        e = exposure(n['hours_per_day'], n['days_per_year'])

        def eff(side):
            vals = [(lsir[r].get(side), f) for r, f in locs]
            if all(v is None for v, _ in vals):
                return None
            return sum((v or 0.0) * f for v, f in vals)
        out_, in_ = eff('outdoor'), eff('indoor')
        i_out = out_ * e if out_ is not None else None
        i_in = in_ * e if in_ is not None else None
        total = (i_out or 0) + (i_in or 0)
        m = n['manning']
        rows.append({
            **base, 'Exposure': e,
            'LSIR outdoor': out_, 'LSIR indoor': in_, 'LSIR total': (out_ or 0) + (in_ or 0),
            'IRPA outdoor': i_out, 'IRPA indoor': i_in, 'IRPA total': total,
            'PLL outdoor': i_out * m if i_out is not None else None,
            'PLL indoor': i_in * m if i_in is not None else None,
            'PLL total': total * m,
            'Criteria': classify_individual_risk(total, w.get('population') or 'worker'),
            'Status': 'OK' if (out_ is not None or in_ is not None) else 'No LSIR values at this location',
        })
    return rows
