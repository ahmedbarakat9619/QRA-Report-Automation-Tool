"""Results discussion, conclusions and recommendations written from the computed results (offline, rule based).

The text is a draft in the usual consultant style; numbers come from the study results, and every recommendation
names the risk contributor that triggered it and its place in the hierarchy of control (EGPC-PSM-GL-010 / ST-001).
"""
import re

from ..risk.criteria import INDIVIDUAL_RISK, classify_individual_risk
from .guidelines import HIERARCHY

# ------------------------------------------------------------------------------------------------ RRM knowledge base
# id: when = regex on the contributor text (section name / description / scenario / receptor) and / or concept ids;
#     measures = [(hierarchy level, measure, effect: frequency | consequence | exposure)]
RRM_KB = [
    {'id': 'pipeline', 'label': 'Buried / above-ground gas pipeline',
     'rx': r'pipe ?line|\bpl\b|\bpl-|buried|row\b|right of way', 'concepts': ['facility.pipeline'],
     'measures': [
         ('Engineering - prevent', 'Confirm the depth of cover, concrete slabs and warning tape at road / track '
                                   'crossings and at the approach to occupied areas to reduce third-party impact.',
          'frequency'),
         ('Administrative / procedural', 'Maintain right-of-way patrolling, pipeline markers and a "call before you '
                                         'dig" / work permit system for any excavation near the line.', 'frequency'),
         ('Engineering - prevent', 'Keep the cathodic protection and coating survey and intelligent pigging (ILI) '
                                   'programme in the integrity management plan.', 'frequency'),
         ('Engineering - detect & control', 'Provide leak detection with remote (or automatic line-break) closure of '
                                            'the sectionalising valves to limit the released inventory.',
          'consequence')]},
    {'id': 'rupture', 'label': 'Full-bore rupture dominating the risk',
     'rx': r'\bfbr\b|rupture|full.?bore|catastroph',
     'measures': [
         ('Engineering - prevent', 'Rupture cases dominate: review protection against external impact (vehicle '
                                   'barriers, dropped objects, excavation) and overpressure protection of the '
                                   'connected system.', 'frequency'),
         ('Engineering - detect & control', 'Reduce the isolation time (ESD valves with remote / automatic '
                                            'actuation) and the isolatable inventory of the dominant section.',
          'consequence')]},
    {'id': 'jetty', 'label': 'Jetty / marine loading arms',
     'rx': r'\bmla\b|loading arm|berth|marine|ship|fsru|vessel transfer|jetty head', 'concepts': ['facility.jetty',
                                                                                            'equip.loading_arm'],
     'measures': [
         ('Engineering - detect & control', 'Loading arms fitted with an emergency release system (ERS / PERC) and '
                                            'envelope monitoring, linked to the ship-shore ESD.', 'consequence'),
         ('Engineering - detect & control', 'Gas and flame detection at the jetty head with automatic ESD of the '
                                            'transfer.', 'consequence'),
         ('Engineering - prevent', 'Mooring load monitoring and a berthing aid system to avoid excessive vessel '
                                   'movement and ship impact (see IOGP 434-16).', 'frequency'),
         ('Engineering - mitigate', 'Fire water monitors / water curtain covering the loading platform and the '
                                    'escape route from the jetty head.', 'consequence')]},
    {'id': 'valve_room', 'label': 'Valve room / pig trap / metering skid',
     'rx': r'valve room|\bvr-?\d|pig|launcher|receiver|metering|skid|manifold|scraper', 'concepts': ['equip.pig_trap',
                                                                                                  'equip.valve_room'],
     'measures': [
         ('Substitute / minimise', 'Minimise flanged joints and small-bore connections (use welded connections '
                                   'where possible) in the valve rooms.', 'frequency'),
         ('Engineering - prevent', 'Pig trap closures with interlocked (pressure-safe) opening and vent / drain '
                                   'confirmation before opening.', 'frequency'),
         ('Engineering - detect & control', 'Fixed gas detection in the valve rooms with alarm and automatic '
                                            'isolation; keep the enclosures naturally ventilated.', 'consequence')]},
    {'id': 'process', 'label': 'Process equipment / topsides',
     'rx': r'process|top ?side|separator|scrubber|filter|compressor|heater|exchanger|vessel|drum|pump',
     'measures': [
         ('Substitute / minimise', 'Reduce the number of potential leak points (flanges, instrument tappings, '
                                   'small-bore fittings) of the dominant process section.', 'frequency'),
         ('Engineering - detect & control', 'Gas detection with automatic ESD and short isolation times for the '
                                            'process area; confirm blowdown to reduce the release duration.',
          'consequence'),
         ('Engineering - mitigate', 'Passive / active fire protection of the equipment and supports exposed to jet '
                                    'fire from the dominant section.', 'consequence')]},
    {'id': 'vent', 'label': 'Vent / cold vent',
     'rx': r'\bvent\b|cold vent|blowdown|stack|flare', 'concepts': ['study.vent', 'equip.vent'],
     'measures': [
         ('Engineering - mitigate', 'Confirm the vent outlet height and location so that the flammable cloud '
                                    '(LFL / 50 % LFL) does not reach platforms, buildings or ignition sources.',
          'consequence'),
         ('Administrative / procedural', 'Control ignition sources and personnel access in the vent hazard zone '
                                         'during venting / blowdown operations.', 'exposure')]},
    {'id': 'lpg', 'label': 'LPG / pressurised liquefied storage (BLEVE)',
     'rx': r'\blpg\b|propane|butane|bullet|sphere|bleve|fireball', 'concepts': ['fluid.lpg'],
     'measures': [
         ('Engineering - mitigate', 'Passive fire protection and deluge on pressurised vessels to prevent a BLEVE '
                                    '(API RP 2218 fireproofing zones).', 'consequence'),
         ('Engineering - detect & control', 'Remote depressurisation and remotely operated shut-off valves on the '
                                            'vessel outlets.', 'consequence'),
         ('Engineering - mitigate', 'Grade sloping / remote impounding away from the vessels to avoid pool fires '
                                    'under them.', 'consequence')]},
    {'id': 'explosion', 'label': 'Vapour cloud explosion',
     'rx': r'explos|overpressure|\bvce\b|congest', 'concepts': ['hazard.vce'],
     'measures': [
         ('Substitute / minimise', 'Reduce congestion and confinement in the process area (layout, open grating, '
                                   'no enclosed modules) to lower the explosion overpressure.', 'consequence'),
         ('Engineering - mitigate', 'Blast-resistant design or relocation of occupied buildings inside the '
                                    'overpressure contours of concern (API RP 752 / 753).', 'exposure')]},
    {'id': 'flash_fire', 'label': 'Flash fire / flammable gas dispersion',
     'rx': r'flash fire|dispersion|\blfl\b', 'concepts': ['hazard.flash_fire'],
     'measures': [
         ('Engineering - prevent', 'Hazardous area classification and ignition source control (hot work permits, '
                                   'vehicle access control) within the flammable cloud envelope.', 'frequency'),
         ('Engineering - detect & control', 'HVAC intakes of occupied buildings fitted with gas detection and '
                                            'automatic damper closure.', 'exposure')]},
    {'id': 'portable', 'label': 'Portable building / caravan',
     'rx': r'caravan|porta.?cabin|portable|trailer|container office|kiosk',
     'measures': [
         ('Eliminate', 'Relocate the portable building outside the fire and explosion hazard zones or replace it '
                       'with a protected building (API RP 753).', 'exposure'),
         ('Administrative / procedural', 'Limit the occupancy of the portable building to the essential staff and '
                                         'periods (no overnight occupancy).', 'exposure')]},
    {'id': 'building', 'label': 'Occupied building',
     'rx': r'building|control room|substation|admin|office|guard|house|workshop|canteen|accommodation',
     'measures': [
         ('Engineering - mitigate', 'Verify the building can protect occupants for the fire / overpressure loads '
                                    'at its location (occupied building risk assessment, API RP 752).', 'exposure'),
         ('Emergency response', 'Escape routes away from the source and a muster point outside the hazard '
                                'contours; include in the emergency response plan and drills.', 'exposure')]},
    {'id': 'generic', 'label': 'General process safety measures', 'rx': r'.',
     'measures': [
         ('Engineering - prevent', 'Keep the mechanical integrity / inspection programme for the equipment that '
                                   'dominates the release frequency.', 'frequency'),
         ('Administrative / procedural', 'Operating and maintenance procedures, permit to work and competence '
                                         'training for the transfer and pigging operations.', 'frequency'),
         ('Emergency response', 'Update the emergency response plan with the hazard distances of this study '
                                '(evacuation zones, muster points, fire-fighting access).', 'consequence')]},
]

_HOC_ORDER = {h: i for i, h in enumerate(HIERARCHY)}


def _e(v):
    if v is None:
        return 'n/a'
    return f'{v:.2E}'.replace('E-0', 'E-').replace('E+0', 'E+')


def _sname(R, section):
    smap = getattr(R, 'smap', None)
    return smap.name(section) if smap is not None else section


def _stext(R, section):
    """Report name + description of a model section (used to recognise the equipment type)."""
    smap = getattr(R, 'smap', None)
    e = smap.by_name.get(section) if smap is not None else None
    return ' '.join(x for x in (section, (e or {}).get('report_name', ''), (e or {}).get('description', '')) if x)


def _num(x, nd=0):
    try:
        v = float(x)
    except (TypeError, ValueError):
        return str(x)
    return f'{v:,.{nd}f}' if abs(v) >= 10 else f'{v:.1f}'


def _good(people):
    return [r for r in (people or []) if 'error' not in r and r.get('LSIR total') is not None]


def _crit(population):
    c = INDIVIDUAL_RISK.get(population or 'worker', INDIVIDUAL_RISK['worker'])
    return c['intolerable'], c['broadly_acceptable']


def _pop_of(project, rrp):
    for w in getattr(project, 'workers', []) or []:
        if w.get('rrp') == rrp or w.get('work_group') == rrp:
            return w.get('population') or 'worker'
    return 'worker'


def risk_regions(R, project=None):
    """{'Intolerable': [...], 'ALARP': [...], 'Broadly acceptable': [...]} of work groups (IRPA)."""
    out = {'Intolerable': [], 'ALARP': [], 'Broadly acceptable': []}
    for r in _good(R.people):
        c = r.get('Criteria') or classify_individual_risk(r.get('IRPA total'), _pop_of(project, r['RRP']))
        out.setdefault(c, []).append(r)
    return out


def alarp_needed(R, project=None):
    reg = risk_regions(R, project)
    return bool(reg['Intolerable'] or reg['ALARP'])


# ------------------------------------------------------------------------------------------------ discussion
def _top_contributors(R, n=3):
    """Dominant section / scenario per RRP (outdoor vulnerability preferred) -> list of rows."""
    by = {}
    for c in R.contrib or []:
        if c.get('Rank') != 1:
            continue
        cur = by.get(c['RRP'])
        if cur is None or ('outdoor' in c['Vulnerability'].lower() and 'outdoor' not in cur['Vulnerability'].lower()):
            by[c['RRP']] = c
    rows = sorted(by.values(), key=lambda c: -(c.get('Total LSIR [/yr]') or 0))
    return rows[:n] if n else rows


def _section_shares(R):
    """Share of the summed LSIR contributions per section over all RRPs (outdoor)."""
    tot, by = 0.0, {}
    for c in R.contrib or []:
        if 'outdoor' not in c['Vulnerability'].lower():
            continue
        v = c.get('Contribution [/yr]') or 0
        tot += v
        by[c['Section']] = by.get(c['Section'], 0) + v
    return sorted(((s, 100 * v / tot) for s, v in by.items()), key=lambda x: -x[1]) if tot else []


def results_discussion(R, project=None, name=None):
    """List of paragraphs discussing the results."""
    name = name or (lambda s: _sname(R, s))
    out = []
    good = _good(R.people)
    if good:
        lsir = max(good, key=lambda r: r['LSIR total'])
        irpa = max(good, key=lambda r: r['IRPA total'])
        hi_w, lo_w = _crit('worker')
        reg = risk_regions(R, project)
        txt = (f"The highest location-specific individual risk (LSIR) is {_e(lsir['LSIR total'])} per year at "
               f"{lsir['RRP']}. Taking into account the manning and exposure of each work group, the highest "
               f"individual risk per annum (IRPA) is {_e(irpa['IRPA total'])} per year for the "
               f"{irpa['Work group']} work group, ")
        if reg['Intolerable']:
            txt += (f"which exceeds the intolerable limit of {_e(hi_w)} per year for workers "
                    f"(EGPC-PSM-GL-008 Annex E). ")
        elif irpa['IRPA total'] > lo_w:
            txt += (f"which is below the intolerable limit of {_e(hi_w)} per year for workers but above the broadly "
                    f"acceptable level of {_e(lo_w)} per year, i.e. in the ALARP region. ")
        else:
            txt += f"which is below the broadly acceptable level of {_e(lo_w)} per year. "
        parts = [f"{len(v)} in the {'ALARP' if k == 'ALARP' else k.lower()} region" for k, v in reg.items() if v]
        txt += f"Of the {len(good)} work groups assessed, " + ', '.join(parts) + '.'
        out.append(txt)
        pll = sum(r.get('PLL total') or 0 for r in good)
        ind = [r for r in good if (r.get('LSIR indoor') or 0) > 0]
        t2 = f"The total potential loss of life (PLL) of the facility is {_e(pll)} fatalities per year."
        if ind:
            share = sum(r['PLL indoor'] or 0 for r in good) / pll * 100 if pll else 0
            t2 += (f" The indoor contribution is {share:.0f} % of the PLL, showing "
                   + ('that the buildings give good protection to their occupants.' if share < 30 else
                      'that the occupied buildings contribute significantly; their location and construction '
                      'should be reviewed.'))
        out.append(t2)
    top = _top_contributors(R)
    if top:
        lines = [f"{name(c['Section'])} ({c['Scenario']}) at {c['RRP']} with {c['Share [%]']:.0f} %"
                 for c in top]
        out.append('The major risk contributors are: ' + '; '.join(lines) + '.')
        shares = _section_shares(R)
        if shares and shares[0][1] >= 50:
            out.append(f"{name(shares[0][0])} alone accounts for about {shares[0][1]:.0f} % of the risk at the "
                       f"assessed locations; risk reduction should first address this section.")
    w = R.worst or {}
    if w.get('dispersion'):
        d = w['dispersion']
        out.append(f"The longest flammable cloud is from {d[0]} ({d[1]}, {d[2]}) with a distance to the LFL of "
                   f"{_num(d[4], 1)} m and to 50 % LFL of {_num(d[5], 1)} m.")
    if w.get('radiation') and R.P is not None:
        try:
            levels = R.P.effect_levels()[0]
        except Exception:
            levels = []
        r = w['radiation']
        if levels:
            pairs = ', '.join(f'{lv:g} kW/m2: {_num(x)} m' for lv, x in zip(levels, r[2:]))
            out.append(f"The largest thermal radiation distances are from the {r[0]} jet fire ({r[1]}): {pairs}.")
    if w.get('overpressure'):
        o = w['overpressure']
        pairs = ', '.join(f'{float(b) * 1000:.0f} mbar: {_num(x)} m' for b, x in zip(o[3], o[4]) if b)
        out.append(f"The maximum explosion overpressure distances are from {o[0]} ({o[1]}, {o[2]}): {pairs}.")
    ex = [r for r in R.exceed or [] if r.get('Result') and r['Result'] != 'Within criterion']
    if R.exceed:
        out.append(f"{len(ex)} of the {len(R.exceed)} building exceedance frequencies checked exceed the FERA "
                   f"criteria (EGPC-PSM-GL-009)." if ex else
                   f"All {len(R.exceed)} building exceedance frequencies checked are within the FERA criteria "
                   f"(EGPC-PSM-GL-009).")
    if R.leak:
        tot = [r for r in R.leak if r.get('Total')]
        if tot:
            hi = max(tot, key=lambda r: r['Total'])
            out.append(f"The total release frequency of the assessed isolatable sections is "
                       f"{_e(sum(r['Total'] for r in tot))} per year; the highest is {hi['Section']} with "
                       f"{_e(hi['Total'])} per year (IOGP 434-01 / 434-04).")
    return out


def conclusions(R, project=None):
    out = []
    reg = risk_regions(R, project)
    good = _good(R.people)
    if good:
        if reg['Intolerable']:
            out.append('The individual risk of ' + ', '.join(r['Work group'] for r in reg['Intolerable']) +
                       ' is intolerable; risk reduction measures are mandatory before operation.')
        if reg['ALARP']:
            out.append('The individual risk of ' + ', '.join(r['Work group'] for r in reg['ALARP']) +
                       ' falls in the ALARP region; an ALARP demonstration (EGPC-PSM-GL-010) is required.')
        if reg['Broadly acceptable']:
            out.append('The individual risk of ' + ', '.join(r['Work group'] for r in reg['Broadly acceptable']) +
                       ' is broadly acceptable.')
        if not reg['Intolerable']:
            out.append('No work group exceeds the EGPC intolerable individual risk criterion.')
    ex = [r for r in R.exceed or [] if r.get('Result') and r['Result'] != 'Within criterion']
    if R.exceed:
        out.append(f"{len(ex)} building exceedance case(s) exceed the FERA criteria." if ex else
                   'All buildings are within the FERA fire and explosion exceedance criteria.')
    shares = _section_shares(R)
    if shares:
        out.append(f"The dominant risk contributor is {_sname(R, shares[0][0])} ({shares[0][1]:.0f} % of the "
                   f"assessed risk).")
    return out


# ------------------------------------------------------------------------------------------------ recommendations
# equipment kinds: a section gets ONE kind, first match in this order ("pipeline from jetty to valve room" = pipeline)
EQUIPMENT_ORDER = ['vent', 'lpg', 'jetty', 'pipeline', 'valve_room', 'process']
SCENARIO_KB = ['rupture']
HAZARD_KB = ['explosion', 'flash_fire']
_KB = {k['id']: k for k in RRM_KB}


def section_kind(text):
    t = (text or '').lower()
    for k in EQUIPMENT_ORDER:
        if re.search(_KB[k]['rx'], t):
            return k
    return None


def recommendations(R, project=None, U=None, limit=12):
    """[{'measure', 'hoc', 'effect', 'reason', 'kb', 'priority'}]: measures for the major risk contributors first,
    then for the exposed work groups, the scope items and general good practice; each group ordered by the
    hierarchy of control."""
    facts = set(getattr(U, 'facts', None) or [])
    top = _top_contributors(R, n=0)
    shares = dict(_section_shares(R))
    reasons = {}                                    # kb id -> (priority, reason)

    def add(kid, pr, why):
        if kid not in reasons or reasons[kid][0] > pr:
            reasons[kid] = (pr, why)
    hits = {}
    for c in top:
        label = f"{_sname(R, c['Section'])} ({c['Scenario']})"
        k = section_kind(_stext(R, c['Section']))
        if k:
            hits.setdefault(k, {})[label] = 1
        if re.search(_KB['rupture']['rx'], (c['Scenario'] or '').lower()):
            hits.setdefault('rupture', {})[label] = 1
    for k, labels in hits.items():
        add(k, 0, 'major risk contributor: ' + ', '.join(labels))
    reg = risk_regions(R, project)
    exposed = [r for k in ('Intolerable', 'ALARP') for r in reg[k]]
    for kid in ('portable', 'building'):
        names = [r['Work group'] for r in exposed if re.search(_KB[kid]['rx'], (r['RRP'] + ' ' + r['Work group']).lower())]
        if names:
            add(kid, 0, 'work group(s) in the ALARP / intolerable region: ' + ', '.join(dict.fromkeys(names)))
            break
    for s in getattr(project, 'sections', []) or []:
        if s.get('include', True) is False:
            continue
        k = section_kind(' '.join((s.get('psux_name', ''), s.get('report_name', ''), s.get('description', ''))))
        if k:
            add(k, 1, 'present in the study scope')
    for kid in HAZARD_KB + EQUIPMENT_ORDER:
        if any(f in facts for f in _KB[kid].get('concepts', [])):
            add(kid, 1, 'present in the study scope')
    add('generic', 2, 'good practice for all facilities')
    out, seen = [], set()
    for kid, (pr, why) in reasons.items():
        for hoc, m, eff in _KB[kid]['measures']:
            if m not in seen:
                seen.add(m)
                out.append({'measure': m, 'hoc': hoc, 'effect': eff, 'reason': why, 'kb': _KB[kid]['label'],
                            'priority': pr})
    out.sort(key=lambda r: (r['priority'], _HOC_ORDER.get(r['hoc'], 9)))
    return out[:limit] if limit else out


def action_plan(recs, phase='design'):
    """Action plan rows (EGPC-PSM-GL-008 clause 9)."""
    rows = []
    for i, r in enumerate(recs, 1):
        long_term = r['hoc'] in ('Eliminate', 'Substitute / minimise') and phase != 'design'
        rows.append({'No.': i, 'Recommendation': r['measure'], 'Hierarchy of control': r['hoc'],
                     'Basis': r['reason'], 'Term': 'Long-term' if long_term else 'Short-term',
                     'Close-out': 'Before design is finalised' if phase == 'design' else 'Next maintenance window'
                     if long_term else 'Before operation', 'Action party': '[TBD]', 'Status': 'Open'})
    return rows
