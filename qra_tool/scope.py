"""Understand the scope of a study and decide what the report must contain.

Two sources are combined:
  * the scope text (scope of work / RFQ / kick-off notes pasted by the engineer), analysed with keyword rules,
  * the SAFETI model itself (which hazards were actually modelled: jet fire, fireball, explosion, flash fire, ...).
The result is a list of report headings with include/exclude and the reason, which the engineer can override.
"""
import re

STUDY_TYPES = ['QRA + FERA', 'QRA only', 'FERA only']

KEYWORDS = {
    'QRA': r'\bQRA\b|quantitative risk',
    'FERA': r'\bFERA\b|\bFREA\b|fire and explosion risk',
    'ALARP': r'\bALARP\b|cost benefit|\bCBA\b|\bICAF\b',
    'EER': r'\bEER\b|escape|evacuation|muster',
    'Toxic / H2S': r'\bH2S\b|toxic|hydrogen sulfide|\bSO2\b|ammonia',
    'Vent dispersion': r'\bvent(s|ing)?\b|cold vent',
    'Buildings (OBRA)': r'\bOBRA\b|occupied building|control room|building',
    'Pipeline': r'pipe ?line',
    'Valve rooms / stations': r'valve (room|station)|block valve',
    'Loading arms / jetty': r'loading arm|\bMLA\b|jetty|FSRU|berth',
    'Liquids / pool fire': r'\bLPG\b|condensate|crude|\boil\b|liquid|pool fire|tank',
    'BLEVE': r'\bBLEVE\b|pressuri[sz]ed (liquefied|storage)|LPG (bullet|sphere)',
    'Offshore': r'offshore|platform',
}

# heading keyword -> (condition id, explanation)
HEADING_RULES = [
    (r'\bbleve\b|boiling liquid', 'bleve', 'BLEVE: only for pressurised liquefied inventories'),
    (r'fireball', 'fireball', 'fireball results present in the model'),
    (r'pool fire', 'pool', 'pool fire: liquid releases in the model / scope'),
    (r'toxic|h2s', 'toxic', 'toxic material in the scope'),
    (r'\bvent\b', 'vent', 'vent dispersion in the model / scope'),
    (r'explosion|vce|overpressure', 'explosion', 'explosion results present in the model'),
    (r'flash fire|flammable dispersion', 'flash', 'flammable dispersion results present'),
    (r'fire and explosion risk|heat radiation exceedance|exceedance curve|overpressure risk contour', 'fera', 'FERA in study type'),
    (r'impact on people|people risk|individual risk|societal|f-?n curve|\bpll\b|\birpa\b|lsir', 'qra', 'QRA in study type'),
]


def analyse_text(text):
    """Keywords found in the scope text and simple facility facts (diameters, lengths, counts)."""
    text = text or ''
    found = {k: bool(re.search(rx, text, re.I)) for k, rx in KEYWORDS.items()}
    facts = []
    for m in re.finditer(r'(\d{1,2})\s*(?:"|”|\'\'|’’|-?\s*inch(?:es)?)\s*([\w\- ]{0,40}?)(pipe ?line|line|loading arm|MLA)', text, re.I):
        facts.append(f'{m.group(1)}" {m.group(3).lower()}')
    for m in re.finditer(r'(\d+(?:\.\d+)?)\s*(km|kilomet\w+)', text, re.I):
        facts.append(f'{m.group(1)} km')
    for m in re.finditer(r'\b(one|two|three|four|five|six|\d+)\s+(valve rooms?|loading arms?|pig traps?|vents?|tanks?)', text, re.I):
        facts.append(f'{m.group(1)} {m.group(2).lower()}')
    return found, facts


def model_hazards(P):
    """Which consequence types exist in the SAFETI model."""
    jet = P.radiation_rows('jet')
    h = {'jet': bool(jet), 'fireball': bool(P.radiation_rows('fireball')), 'explosion': bool(P.explosion_rows()),
         'flash': bool(P.dispersion_rows()), 'pool': False, 'toxic': False,
         'vent': any('vent' in s['name'].lower() for s in P.sections())}
    for run in P.runs()[:200]:
        pf = P.result(run.success_el, 'ImmediatePoolFireResults')
        fo = pf.get('FlameOccurred') if pf else None
        if isinstance(fo, list) and fo and fo[0]:
            h['pool'] = True
            break
    return h


def conditions(study_type, text_found, hazards):
    c = dict(hazards or {})
    c['qra'] = study_type in ('QRA + FERA', 'QRA only')
    c['fera'] = study_type in ('QRA + FERA', 'FERA only')
    c['bleve'] = bool(text_found.get('BLEVE')) or (bool(text_found.get('Liquids / pool fire')) and c.get('fireball', False))
    c['toxic'] = bool(text_found.get('Toxic / H2S')) or c.get('toxic', False)
    c['vent'] = bool(text_found.get('Vent dispersion')) or c.get('vent', False)
    c['pool'] = c.get('pool', False) or bool(text_found.get('Liquids / pool fire'))
    return c


def recommend_sections(outline, cond, section_names=()):
    """For each heading of the previous report: include?, reason. Unknown headings are kept."""
    names = [n.lower() for n in section_names if n]
    out = []
    for h in outline:
        t = h['text'].lower()
        include, reason = True, ''
        m = re.match(r'dispersion of (.+)', t)
        if m and re.search(r'\bvents?\b', t):
            include = bool(cond.get('vent'))
            reason = 'vent dispersion in the model / scope' if include else 'not applicable: no vent in model / scope'
        elif m:   # study-specific "Dispersion of <equipment>" sections
            target = re.sub(r'[^a-z0-9]', '', m.group(1))
            hit = any(re.sub(r'[^a-z0-9]', '', n) in target or target in re.sub(r'[^a-z0-9]', '', n) for n in names if n)
            include, reason = hit, ('equipment in this study' if hit else 'equipment not in this study')
        else:
            for rx, cid, why in HEADING_RULES:
                if re.search(rx, t):
                    include = bool(cond.get(cid, True))
                    reason = why if include else 'not applicable: ' + why
                    break
        out.append({'level': h['level'], 'text': h['text'], 'include': include, 'reason': reason})
    return out


def scope_items_from_sections(sections):
    """Numbered scope-of-work list built from the sections table."""
    items = []
    for s in sections:
        if not s.get('include', True):
            continue
        desc = s.get('description') or s.get('report_name') or s.get('psux_name')
        if s.get('basis') == 'pipeline' and s.get('length_km'):
            L = float(s['length_km'])
            length = f'{L * 1000:.0f} meters' if L < 1 else f'{L:g} km'
            items.append(f'{desc} with a total length of {length}.')
        else:
            items.append(f'{desc}.')
    return items
