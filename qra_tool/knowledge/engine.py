"""Scope engine: reads free scope text (English / Arabic), understands it with the industry knowledge base,
infers what the study must cover, and turns that into report decisions and checks.

    U = understand(text, model=Psux or None, sections=[...])
    U.facts        concept -> Fact(status 'stated' | 'inferred' | 'possible' | 'model', evidence, reasons)
    U.quantities   diameters, lengths, pressures, counts, H2S, design life, people ...
    U.study_type   'QRA + FERA' | 'QRA only' | 'FERA only'
    U.has(cid)     concept established (stated, inferred or found in the model)
    recommend_sections(outline, U)   -> include / exclude + reason per heading
    scope_text(U, sections), objectives(U)   -> report text
    check_against_model(U, P, project) -> QA findings (scope vs SAFETI model / inputs)
"""
import difflib
import re
import unicodedata
from dataclasses import dataclass, field

from .lexicon import C, CATEGORY_LABELS, TAG_WORDS, BUILDING_RULES

# terms that are too ambiguous alone: they only make a concept "possible"
WEAK = {'new', 'existing', 'update', 'concept', 'land', 'field', 'well', 'wells', 'header', 'admin', 'lab', 'train',
        'port', 'complex', 'town', 'city', 'liquid', 'liquids', 'shift', 'oil', 'plant', 'office', 'offices', 'road',
        'gas', 'vessel', 'receiver', 'launcher', 'platform', 'staff', 'proposed', 'crude', 'blast', 'feed', 'smoke',
        'خط', 'خطوط', 'خام', 'قائم', 'قائمة', 'جديد', 'جديدة', 'بري', 'تشغيل', 'تحديث', 'مخزن', 'معمل', 'عبور',
        'حقل', 'بئر', 'سائل', 'سوائل', 'طريق', 'طرق', 'مبنى', 'مباني', 'غاز', 'الغاز', 'محطة', 'صمام', 'عداد',
        'مقترح', 'دخان', 'تخزين', 'مجمع', 'مصنع', 'منصة', 'سفينة', 'خزان', 'خزانات', 'h2', 'dal', 'building',
        'buildings', 'public', 'evacuation', 'compression', 'metering', 'regas', 'exchanger', 'header', 'tanks', 'tank'}
# strong despite being one word
STRONG_OVERRIDE = {'public'}

AR_DIGITS = str.maketrans('٠١٢٣٤٥٦٧٨٩', '0123456789')
NUM_WORDS = {'one': 1, 'two': 2, 'three': 3, 'four': 4, 'five': 5, 'six': 6, 'seven': 7, 'eight': 8, 'nine': 9,
             'ten': 10, 'eleven': 11, 'twelve': 12, 'single': 1, 'twin': 2, 'dual': 2, 'double': 2,
             'واحد': 1, 'واحدة': 1, 'اثنين': 2, 'اثنان': 2, 'اثنتين': 2, 'ثلاث': 3, 'ثلاثة': 3, 'اربع': 4, 'اربعة': 4,
             'خمس': 5, 'خمسة': 5, 'ست': 6, 'ستة': 6, 'سبع': 7, 'سبعة': 7, 'ثمان': 8, 'ثمانية': 8, 'تسع': 9, 'تسعة': 9,
             'عشر': 10, 'عشرة': 10}


def normalize(text):
    """Lower case, unify Arabic letter forms and digits, remove diacritics and punctuation noise."""
    t = unicodedata.normalize('NFKC', text or '').translate(AR_DIGITS)
    t = re.sub(r'[ً-ْـ]', '', t)               # Arabic diacritics + tatweel
    t = re.sub('[أإآ]', 'ا', t).replace('ى', 'ي')
    t = t.replace('’’', '"').replace('”', '"').replace('“', '"').replace("''", '"').replace('″', '"')
    t = t.lower()
    t = re.sub(r'[‐-―]', '-', t)
    return t


def _norm_term(term):
    t = normalize(term)
    t = re.sub(r'[^\w\s&/+-]', ' ', t)
    return re.sub(r'\s+', ' ', t).strip()


def _tokens(text):
    return re.findall(r'[\w&+-]+', text)


def _singular(w):
    if re.fullmatch(r'[a-z]+', w) and len(w) > 4:
        if w.endswith('ies'):
            return w[:-3] + 'y'
        if w.endswith(('ses', 'xes', 'shes', 'ches')):
            return w[:-2]
        if w.endswith('s') and not w.endswith('ss'):
            return w[:-1]
    if re.fullmatch(r'[\u0600-\u06FF]+', w):        # Arabic: attached prepositions / conjunction + article
        if w.startswith('لل') and len(w) > 4:
            return w[2:]
        if w[0] in 'وبلفك' and len(w) > 4 and (w[1:].startswith('ال') or len(w) > 5):
            w = w[1:]
        if w.startswith('ال') and len(w) > 4:
            w = w[2:]
    return w


@dataclass
class Fact:
    cid: str
    status: str                       # stated | inferred | possible | model
    evidence: list = field(default_factory=list)
    reasons: list = field(default_factory=list)

    @property
    def label(self):
        return C[self.cid]['label']


@dataclass
class Understanding:
    text: str = ''
    facts: dict = field(default_factory=dict)
    quantities: dict = field(default_factory=dict)
    study_type: str = 'QRA + FERA'
    notes: list = field(default_factory=list)

    def has(self, cid, include_possible=False):
        f = self.facts.get(cid)
        return bool(f) and (include_possible or f.status != 'possible')

    def by_category(self):
        out = {}
        for f in self.facts.values():
            out.setdefault(f.cid.split('.')[0], []).append(f)
        return {CATEGORY_LABELS[k]: sorted(v, key=lambda f: ('stated', 'model', 'inferred', 'possible').index(f.status))
                for k, v in out.items()}


# ------------------------------------------------------------------------------------------------ matching
_INDEX = None


def _index():
    global _INDEX
    if _INDEX is None:
        phrases, words = {}, {}
        for cid, c in C.items():
            for term in c['terms']:
                nt = _norm_term(term)
                key = ' '.join(_singular(w) for w in nt.split())
                phrases.setdefault(key, []).append((cid, term))
                if ' ' not in key and len(key) >= 6 and re.fullmatch(r'[a-z0-9-]+', key):
                    words.setdefault(key, []).append((cid, term))
        _INDEX = (phrases, words, max(len(k.split()) for k in phrases))
    return _INDEX


_VOCAB = None


def _vocab():
    global _VOCAB
    if _VOCAB is None:
        _VOCAB = {w for key in _index()[0] for w in key.split()}
    return _VOCAB


def _canon(w):
    """Canonical token: plural / article handling; for Arabic, strip an attached prefix only when the rest is a
    known word (e.g. 'لخط' -> 'خط', 'والانفجار' -> 'انفجار')."""
    base = _singular(w)
    if not re.fullmatch(r'[\u0600-\u06FF]+', w):
        return base
    vocab = _vocab()
    cands = [w, base]
    if w[0] in 'وبلفك':
        cands += [w[1:], w[1:][2:] if w[1:].startswith('ال') else w[1:]]
    if w.startswith('لل'):
        cands.append(w[2:])
    for c in cands:
        if c in vocab:
            return c
    return base


def _match_concepts(text):
    """{cid: [(matched text, term, strong)]} with n-gram phrase matching, plurals and small typos."""
    phrases, words, maxn = _index()
    toks = _tokens(normalize(text))
    sing = [_canon(t) for t in toks]
    hits = {}
    used = [False] * len(toks)
    for n in range(maxn, 0, -1):
        for i in range(len(toks) - n + 1):
            if any(used[i:i + n]):
                continue
            key = ' '.join(sing[i:i + n])
            found = phrases.get(key)
            if not found and n == 1 and len(key) >= 6 and re.fullmatch(r'[a-z-]+', key):
                close = difflib.get_close_matches(key, list(words), n=1, cutoff=0.88)    # typo tolerance
                found = words.get(close[0]) if close else None
            if found:
                for cid, term in found:
                    strong = n > 1 or (_norm_term(term) not in WEAK and key not in WEAK) or key in STRONG_OVERRIDE
                    hits.setdefault(cid, []).append((' '.join(toks[i:i + n]), term, strong))
                for k in range(i, i + n):
                    used[k] = True
    # case-sensitive abbreviations / tags (MLA-1, VR-2, KOD ...)
    for cid, c in C.items():
        for ab in c['abbr']:
            for m in re.finditer(rf'(?<![A-Za-z]){re.escape(ab)}(?:[-\s]?\d+)?(?![A-Za-z])', text or ''):
                hits.setdefault(cid, []).append((m.group(0), ab, True))
    return hits


# ------------------------------------------------------------------------------------------------ quantities
def extract_quantities(text):
    t = normalize(text)
    q = {'diameters_in': [], 'line_diameters_in': [], 'lengths_km': [], 'pressures_barg': [], 'temperatures_C': [], 'counts': {},
         'h2s': [], 'people': [], 'design_life_years': None, 'flow': []}
    for m in re.finditer(r'(\d+(?:\.\d+)?)\s*(?:"|-?\s*inch(?:es)?\b|\s*in\.?\s+(?=pipe|line|header)|\s*بوصه|\s*بوصة|\s*انش)', t):
        q['diameters_in'].append(float(m.group(1)))
        after = t[m.end():m.end() + 45]
        if re.search(r'pipe|line|arm|header|trunk|خط|ذراع', after) and not re.search(r'^\W*(?:cold\s+)?vent', after):
            q['line_diameters_in'].append(float(m.group(1)))
    for m in re.finditer(r'(\d+(?:[.,]\d+)?)\s*(km|kilomet\w*|كم|كيلو\w*|m\b|meters?|metres?|متر)', t):
        v = float(m.group(1).replace(',', '.'))
        unit = m.group(2)
        km = v if unit.startswith(('k', 'ك')) else v / 1000.0
        q['lengths_km'].append(round(km, 4))
    for m in re.finditer(r'(\d+(?:\.\d+)?)\s*(barg|bar\s*g|bar|psig|psi|kpa|mpa|بار)', t):
        v, u = float(m.group(1)), m.group(2)
        barg = v if u.startswith(('bar', 'بار')) else v * 0.0689476 if u.startswith('psi') else v / 100 if u == 'kpa' else v * 10
        q['pressures_barg'].append(round(barg, 2))
    for m in re.finditer(r'(-?\d+(?:\.\d+)?)\s*(?:°\s*c|deg\.?\s*c|degc|درجة)', t):
        q['temperatures_C'].append(float(m.group(1)))
    for m in re.finditer(r'(\d+(?:\.\d+)?)\s*(ppm|mol\s*%|%\s*mol|ppmv)', t):
        q['h2s'].append(m.group(0))
    for m in re.finditer(r'(\d+)\s*(persons?|people|workers|operators|employees|staff|فرد|افراد|عامل|عمال|شخص)', t):
        q['people'].append(int(m.group(1)))
    m = re.search(r'(?:design life|lifetime|life time|remaining life|العمر التصميمي|عمر)\D{0,20}(\d{1,3})\s*(?:years?|yrs?|سنه|سنة|سنوات|عام)', t)
    if m:
        q['design_life_years'] = int(m.group(1))
    count_words = '|'.join(sorted(NUM_WORDS, key=len, reverse=True))
    for word, n, thing in (('ذراعين', 2, 'loading arm'), ('ذراعي', 2, 'loading arm'), ('غرفتين', 2, 'valve room'),
                           ('خطين', 2, 'pipeline'), ('خزانين', 2, 'tank'), ('ضاغطين', 2, 'compressor')):
        if word in t:
            q['counts'][thing] = n
    things = {'valve room': r'valve rooms?|valve stations?|block valves?|غرف(?:ة)? (?:ال)?محابس',
              'loading arm': r'(?:marine )?loading arms?|mlas?|اذرع تحميل|ذراع تحميل',
              'pig trap': r'pig (?:traps?|launchers?|receivers?)', 'compressor': r'compressors?|ضواغط|ضاغط',
              'tank': r'(?:storage )?tanks?|خزانات|خزان', 'vent': r'vents?|vent stacks?', 'well': r'wells?|ابار|بئر',
              'pipeline': r'pipelines?|خطوط|خط', 'building': r'buildings?|مباني'}
    for name, rx in things.items():
        for m in re.finditer(rf'\b(\d+|{count_words})\s+(?:new\s+|existing\s+)?(?:{rx})', t):
            n = m.group(1)
            q['counts'][name] = int(n) if n.isdigit() else NUM_WORDS.get(n, 0)
    return q


# ------------------------------------------------------------------------------------------------ inference
def understand(text, P=None, sections=None, model_hazards=None):
    U = Understanding(text=text or '')
    for cid, hits in _match_concepts(text).items():
        strong = any(h[2] for h in hits)
        U.facts[cid] = Fact(cid, 'stated' if strong else 'possible', [h[0] for h in hits])
    # a fluid named inside a longer phrase ("gas receiving facility", "خط غاز", "oil pipeline")
    for cid, hits in list(_match_concepts(text).items()):
        for h in hits:
            words = set(_tokens(normalize(h[0])))
            if words & {'gas', 'غاز'} and 'fluid.gas' not in U.facts and h[2]:
                U.facts['fluid.gas'] = Fact('fluid.gas', 'stated', [h[0]])
            elif words & {'gas', 'غاز'} and h[2] and U.facts['fluid.gas'].status == 'possible':
                U.facts['fluid.gas'].status = 'stated'
                U.facts['fluid.gas'].evidence.append(h[0])
    # names of the SAFETI sections and RRPs are also evidence (MLA-1, VR-2, Vent ...)
    names = ' '.join((s.get('psux_name') or '') + ' ' + (s.get('report_name') or '') + ' ' + (s.get('description') or '')
                     for s in (sections or []))
    for cid, hits in _match_concepts(names).items():
        if cid.split('.')[0] in ('equip', 'facility') and cid not in U.facts and any(h[2] for h in hits):
            U.facts[cid] = Fact(cid, 'model', [h[0] for h in hits], ['named in the SAFETI model / sections table'])
    hz = model_hazards or {}
    for key, cid in (('jet', 'hazard.jet_fire'), ('fireball', 'hazard.fireball'), ('explosion', 'hazard.vce'),
                     ('flash', 'hazard.flash_fire'), ('pool', 'hazard.pool_fire'), ('toxic', 'hazard.toxic'),
                     ('vent', 'equip.vent')):
        if hz.get(key):
            f = U.facts.get(cid)
            if f is None or f.status == 'possible':
                U.facts[cid] = Fact(cid, 'model', reasons=['results present in the SAFETI model'])
            else:
                f.reasons.append('also present in the SAFETI model')
    # forward chaining through the knowledge base
    changed = True
    while changed:
        changed = False
        for f in list(U.facts.values()):
            for target, why in C[f.cid]['implies']:
                status = 'possible' if f.status == 'possible' else 'inferred'
                g = U.facts.get(target)
                reason = f'{f.label} → {why}'
                if g is None:
                    U.facts[target] = Fact(target, status, reasons=[reason])
                    changed = True
                elif g.status == 'possible' and status == 'inferred':
                    g.status = 'inferred'
                    g.reasons.append(reason)
                    changed = True
                elif reason not in g.reasons and len(g.reasons) < 4:
                    g.reasons.append(reason)
    # a hydrocarbon facility without any stated fluid is assumed to be gas when the model says so
    U.quantities = extract_quantities(text)
    # study type
    qra, fera = U.has('study.qra'), U.has('study.fera')
    explicit_qra = U.facts.get('study.qra') and U.facts['study.qra'].status == 'stated'
    explicit_fera = U.facts.get('study.fera') and U.facts['study.fera'].status == 'stated'
    if explicit_qra and not explicit_fera and not U.has('study.risk_generic') and not U.has('study.fire_protection'):
        U.study_type = 'QRA only'
    elif explicit_fera and not explicit_qra and not U.has('study.risk_generic') and not U.has('receptor.public'):
        U.study_type = 'FERA only'
    else:
        U.study_type = 'QRA + FERA'
    if not text.strip():
        U.notes.append('No scope text: decisions are based on the SAFETI model only.')
    return U


# ------------------------------------------------------------------------------------------------ report decisions
# heading regex -> (concept(s) that keep the section, explanation). Unmatched headings are kept.
HEADING_RULES = [
    (r'\bbleve\b|boiling liquid', ['hazard.bleve'], 'BLEVE'),
    (r'boil ?over', ['hazard.boilover'], 'boilover'),
    (r'rim seal|full surface|tank fire', ['hazard.tank_fire'], 'tank fires'),
    (r'pool fire', ['hazard.pool_fire'], 'pool fire'),
    (r'fireball|fire ball', ['hazard.fireball', 'hazard.bleve'], 'fireball'),
    (r'toxic|h2s|hydrogen sulphide|hydrogen sulfide', ['hazard.toxic'], 'toxic release'),
    (r'smoke', ['hazard.smoke'], 'smoke'),
    (r'blowout', ['hazard.blowout'], 'well blowout'),
    (r'\bvents?\b|venting|flare radiation', ['equip.vent', 'study.vent'], 'vent dispersion'),
    (r'explosion|\bvce\b|overpressure|obstructed region|congest', ['hazard.vce'], 'explosion'),
    (r'flash fire|flammable dispersion|dispersion contour|cloud footprint', ['hazard.flash_fire'], 'flash fire / dispersion'),
    (r'jet fire', ['hazard.jet_fire'], 'jet fire'),
    (r'\beer\b|escape|evacuation|muster', ['study.eer'], 'EER assessment'),
    (r'alarp|cost benefit|icaf', ['study.alarp'], 'ALARP demonstration'),
    (r'fire and explosion risk|exceedance|heat radiation risk|radiation risk contour|overpressure risk|pfp|afp|'
     r'fire protection|fire zone', ['study.fera'], 'FERA'),
    (r'impact on people|people risk|individual risk|societal|f-?n curve|\bpll\b|\birpa\b|lsir|loss of life|'
     r'risk criteria for people|personnel distribution|manning', ['study.qra'], 'QRA (risk to people)'),
    (r'offshore', ['loc.offshore'], 'offshore'),
]
# sections that the EGPC guidelines require whenever the study type applies (never removed by hazard rules)
ALWAYS = r'introduction|objective|scope|methodology|reference|recommendation|conclusion|abbreviation|information source|appendi'


def recommend_sections(outline, U, section_names=()):
    names = [re.sub(r'[^a-z0-9]', '', n.lower()) for n in section_names if n]
    from ..report.docx_ops import clean_heading
    out = []
    for h in outline:
        t = clean_heading(h['text']).lower()
        include, reason = True, ''
        if re.search(ALWAYS, t):
            reason = 'required report section'
        else:
            m = re.match(r'dispersion of (.+)', t)
            if m and not re.search(r'\bvents?\b', t):
                target = re.sub(r'[^a-z0-9]', '', m.group(1))
                hit = any(n and (n in target or target in n) for n in names)
                include = hit
                reason = 'equipment is in this study' if hit else 'equipment not in this study'
            else:
                for rx, cids, what in HEADING_RULES:
                    if re.search(rx, t):
                        ok = [c for c in cids if U.has(c)]
                        if ok:
                            f = U.facts[ok[0]]
                            why = {'stated': 'stated in the scope', 'model': 'found in the SAFETI model',
                                   'inferred': 'inferred: ' + (f.reasons[0] if f.reasons else '')}[f.status]
                            include, reason = True, f'{what} - {why}'
                        elif any(U.has(c, include_possible=True) for c in cids):
                            include, reason = True, f'{what} - possibly in scope (weak evidence), kept'
                        else:
                            include, reason = False, f'{what} - not in the scope or the model'
                        break
        out.append({'level': h['level'], 'text': h['text'], 'include': include, 'reason': reason})
    # a parent heading removed -> its children go too; children kept -> parent kept
    for i, r in enumerate(out):
        if not r['include']:
            for r2 in out[i + 1:]:
                if r2['level'] <= r['level']:
                    break
                r2['include'] = False
                r2['reason'] = r2['reason'] or 'parent section removed'
    return out


# ------------------------------------------------------------------------------------------------ text generation
def _study_words(U):
    return {'QRA + FERA': 'Quantitative Risk Assessment (QRA) and Fire and Explosion Risk Assessment (FERA)',
            'QRA only': 'Quantitative Risk Assessment (QRA)',
            'FERA only': 'Fire and Explosion Risk Assessment (FERA)'}[U.study_type]


def scope_items(sections):
    items = []
    for s in sections:
        if not s.get('include', True) and s.get('basis') == 'none':
            continue
        desc = (s.get('description') or describe_tag(s.get('psux_name', '')) or s.get('report_name') or '').strip()
        if not desc:
            continue
        L = s.get('length_km')
        try:
            L = float(L) if L not in (None, '') else None
        except (TypeError, ValueError):
            L = None
        if s.get('basis') == 'pipeline' and L:
            items.append(f'{desc} with a total length of {L * 1000:.0f} meters.' if L < 1 else
                         f'{desc} with a total length of {L:g} km.')
        else:
            items.append(desc.rstrip('.') + '.')
    return items


def scope_text(U, sections, facility_name=''):
    eq = [f.label.lower() for f in U.facts.values() if f.cid.startswith('equip.') and f.status in ('stated', 'model')]
    rec = [f.label.lower() for f in U.facts.values() if f.cid.startswith('receptor.') and f.status == 'stated'
           and f.cid not in ('receptor.ignition', 'receptor.workers')]
    lines = [f'The scope of this {_study_words(U)} covers {facility_name or "the facilities listed below"}'
             + (f', including {", ".join(sorted(set(eq)))}' if eq else '') + '.']
    if rec:
        lines.append('The assessment considers the risk to personnel on site and to the following receptors: '
                     + ', '.join(sorted(set(rec))) + '.')
    return lines


def objectives(U):
    o = []
    if U.has('study.qra'):
        o.append('To quantify the risk to personnel and to the public in terms of individual risk (LSIR, IRPA) and '
                 'societal risk (PLL, F-N curve), and to compare it with the EGPC risk tolerability criteria '
                 '(EGPC-PSM-GL-008).')
    if U.has('study.fera'):
        o.append('To characterise the thermal radiation and overpressure of credible fire and explosion scenarios and '
                 'the risk of exceeding the impairment criteria of buildings, equipment and safety systems '
                 '(EGPC-PSM-GL-009, API RP 752).')
    o.append('To identify credible fire, explosion and flammable gas release scenarios'
             + (' and toxic release scenarios' if U.has('hazard.toxic') else '') + ' from the facilities in scope.')
    if U.has('study.fire_protection') or U.has('study.fera'):
        o.append('To provide input for passive and active fire protection and blast protection requirements.')
    if U.has('study.eer'):
        o.append('To assess the impairment of escape routes, muster points and other EER measures.')
    if U.has('study.vent'):
        o.append('To assess the dispersion of vented gas and the extent of flammable concentrations at the heights of '
                 'interest.')
    o.append('To identify risk reduction measures and demonstrate that the residual risk is As Low As Reasonably '
             'Practicable (ALARP) (EGPC-PSM-GL-010).')
    return o


NPS = [0.5, 0.75, 1, 1.5, 2, 3, 4, 6, 8, 10, 12, 14, 16, 18, 20, 22, 24, 26, 28, 30, 32, 34, 36, 40, 42, 44, 48, 56, 60]


def nominal_size(inner_diameter_inch):
    """Nominal pipe size for an internal diameter (15.3 -> 16, 35.1 -> 36)."""
    return next((n for n in NPS if n >= inner_diameter_inch - 0.1), round(inner_diameter_inch))


def describe_tag(name):
    """'MLA-1' -> 'Marine Loading Arm-1', 'VR-2' -> 'Valve Room-2'."""
    m = re.match(r'^\s*([A-Za-z]+)[\s_-]*(\d+)?\s*$', name or '')
    if not m or m.group(1).upper() not in TAG_WORDS:
        return ''
    return TAG_WORDS[m.group(1).upper()] + (f'-{m.group(2)}' if m.group(2) else '')


def classify_rrp(name):
    """(building type, population) from an RRP / building name."""
    t = normalize(name)
    for rx, btype, pop in BUILDING_RULES:
        if re.search(rx, t):
            return btype, pop
    return 'onsite building', 'worker'


# ------------------------------------------------------------------------------------------------ cross-checks
def check_against_model(U, P=None, sections=(), workers=(), rrp_types=None, rrm=(), Finding=None):
    """Scope statements that the SAFETI model / study inputs do not reflect."""
    out = []
    add = lambda sev, code, item, msg: out.append(Finding(sev, code, item, msg, 'Scope vs model'))
    hz = {}
    if P is not None:
        from ..scope import model_hazards
        hz = model_hazards(P)
    stated = lambda cid: U.facts.get(cid) and U.facts[cid].status in ('stated', 'inferred')
    if P is not None:
        for cid, key, what in (('hazard.toxic', 'toxic', 'toxic results'), ('hazard.pool_fire', 'pool', 'pool fire results'),
                               ('hazard.fireball', 'fireball', 'fireball results'), ('hazard.vce', 'explosion', 'explosion results'),
                               ('equip.vent', 'vent', 'a vent section')):
            if stated(cid) and not hz.get(key):
                f = U.facts[cid]
                add('WARNING', 'K01', f.label, f'The scope implies {f.label.lower()} ('
                    + (', '.join(f.evidence[:2]) if f.evidence else (f.reasons[0] if f.reasons else '')) +
                    f') but the SAFETI model has no {what}.')
        model_d = sorted({nominal_size(s['diameter_inch']) for s in P.sections() if s.get('diameter_inch')})
        for d in sorted(set(U.quantities['line_diameters_in'])):
            if model_d and d not in model_d:
                add('WARNING', 'K02', f'{d:g}" line', f'The scope mentions a {d:g}" line; no section of that size '
                    f'in the model (nominal sizes: {", ".join(f"{x:g}" for x in model_d)}").')
    pipe_len = sum(float(s['length_km']) for s in sections if s.get('basis') in ('pipeline', 'both') and s.get('length_km'))
    long = [x for x in U.quantities['lengths_km'] if x >= 1]
    if long and pipe_len:
        L = max(long)
        if abs(L - pipe_len) / L > 0.1:
            add('WARNING', 'K03', 'Pipeline length', f'The scope mentions {L:g} km; the pipeline sections of the study '
                f'total {pipe_len:.3g} km.')
    names = ' '.join(f"{s.get('psux_name', '')} {s.get('report_name', '')} {s.get('description', '')}".lower() for s in sections)
    for thing, n in U.quantities['counts'].items():
        rx = {'valve room': r'valve room|\bvr', 'loading arm': r'loading arm|\bmla', 'vent': r'vent',
              'compressor': r'compressor', 'tank': r'tank', 'pig trap': r'pig|launcher|receiver'}.get(thing)
        if rx and n:
            numbers = {m.group(1) for m in re.finditer(rf'(?:{rx})[\s-]*(\d+)', names)}
            k = len(numbers) or (1 if re.search(rx, names) else 0)
            if not k:
                add('WARNING', 'K04', thing, f'The scope mentions {n} {thing}(s); none in the sections table.')
            elif k != n:
                add('WARNING', 'K04', thing, f'The scope mentions {n} {thing}(s); the sections table has {k}.')
    if stated('receptor.public'):
        pops = [w for w in workers if (w.get('population') or 'worker') == 'public']
        types = [t for t in (rrp_types or {}).values() if t == 'public residential']
        if not pops and not types:
            add('WARNING', 'K05', 'Public', 'The scope includes the public / residential areas, but no worker group is '
                'set as "public" and no RRP as "public residential": public criteria (1E-4/yr) and the F-N curve '
                'must be evaluated (GL-008 Annex E).')
    if stated('study.alarp') and not rrm:
        add('INFO', 'K06', 'ALARP', 'The scope requires an ALARP demonstration: enter the risk reduction measures '
            '(People risk page) for the ICAF cost benefit analysis (GL-010).')
    if U.has('receptor.accommodation') and not any(t == 'accommodation' for t in (rrp_types or {}).values()):
        add('INFO', 'K07', 'Accommodation', 'Accommodation is in scope: set its RRP building type to "accommodation" '
            '(1E-5/yr exceedance criterion, GL-009 8.8.2.3).')
    return out
