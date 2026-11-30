"""A study project: everything the engineer enters, saved as one JSON file (*.qraproj)."""
import json
import os
import re
from dataclasses import dataclass, field, asdict

from .risk.people import DEFAULT_HOURS, DEFAULT_DAYS

PROFILE_FIELDS = [
    ('project_title', 'Study title (as in the header line)'),
    ('client', 'Client'),
    ('consultant', 'Prepared by'),
    ('doc_no', 'Document number'),
    ('revision', 'Revision'),
    ('date', 'Date (e.g. November 2026)'),
    ('prepared_by', 'Prepared by (initials)'),
    ('checked_by', 'Checked by'),
    ('approved_by', 'Approved by'),
]


@dataclass
class Project:
    profile: dict = field(default_factory=lambda: {k: '' for k, _ in PROFILE_FIELDS} | {'client_logo': '', 'consultant_logo': ''})
    paths: dict = field(default_factory=lambda: {'psux': '', 'rrp_export': '', 'base_report': '', 'appendix_templates': '',
                                                 'figures_dir': '', 'output_dir': ''})
    scope: dict = field(default_factory=lambda: {'text': '', 'study_type_override': '', 'objectives': [],
                                                 'rewrite_objectives': True})
    sections: list = field(default_factory=list)       # {psux_name, report_name, description, include, basis, fluid, diameter_inch, length_km}
    parts: list = field(default_factory=list)          # {section, equipment, size_mm, count}
    workers: list = field(default_factory=list)        # {work_group, rrp, manning, hours_per_day, days_per_year, population}
    rrp_types: dict = field(default_factory=dict)
    manual_lsir: dict = field(default_factory=dict)    # {rrp: {'outdoor': x, 'indoor': y}} typed by the engineer
    rrm: list = field(default_factory=list)
    settings: dict = field(default_factory=lambda: {'iogp_period': '2006-2015', 'forbidden_words': ''})
    report: dict = field(default_factory=lambda: {'replace_map': [], 'old_terms': [], 'sections': {}, 'figures': {},
                                                  'figure_keep': []})
    file: str = ''

    # ------------------------------------------------------------------ persistence
    def save(self, path=None):
        path = path or self.file
        self.file = path
        data = asdict(self)
        data.pop('file')
        with open(path, 'w', encoding='utf8') as f:
            json.dump(data, f, indent=1, ensure_ascii=False)
        return path

    @classmethod
    def load(cls, path):
        with open(path, encoding='utf8') as f:
            data = json.load(f)
        p = cls()
        for k, v in data.items():
            if hasattr(p, k):
                cur = getattr(p, k)
                setattr(p, k, (cur | v) if isinstance(cur, dict) and isinstance(v, dict) else v)
        p.file = path
        return p

    # ------------------------------------------------------------------ filling from sources
    def init_from_model(self, P, rrp_names=None):
        """Pre-fill sections / workers from a SAFETI model (keeps what is already entered)."""
        from .knowledge.engine import describe_tag, classify_rrp
        known = {s['psux_name'] for s in self.sections}
        for s in P.sections():
            if s['name'] in known:
                continue
            desc = describe_tag(s['name'])
            if desc and s['diameter_inch']:
                desc = f'{s["diameter_inch"]:.0f}” {desc}'
            self.sections.append({
                'psux_name': s['name'], 'report_name': s['name'], 'description': desc,
                'include': 'vent' not in s['name'].lower(),
                'basis': 'pipeline' if s['type'] == 'LongPipeline' else 'process', 'fluid': 'gas',
                'diameter_inch': round(s['diameter_inch'], 2) if s['diameter_inch'] else None,
                'length_km': round(s['length_m'] / 1000, 4) if s['length_m'] else None})
        names = rrp_names or P.risk_ranking_points()
        have = {w['rrp'] for w in self.workers}
        for r in names:
            btype, pop = classify_rrp(r)
            if r not in have:
                self.workers.append({'work_group': r, 'rrp': r, 'manning': None, 'hours_per_day': DEFAULT_HOURS,
                                     'days_per_year': DEFAULT_DAYS, 'population': pop})
            self.rrp_types.setdefault(r, btype)
        self.fill_manning_from_model(P)
        if not self.profile.get('project_title'):
            self.profile['project_title'] = P.title or ''

    def fill_manning_from_model(self, P):
        """Blank manning of a worker group <- persons of the SAFETI population with the same (or a very close)
        name. Returns the names filled."""
        pops = {p['name']: p['persons'] for p in P.populations() if p.get('persons')}
        done = []
        for w in self.workers:
            if w.get('manning') not in (None, ''):
                continue
            m = match_population(w.get('work_group') or w.get('rrp'), pops) or match_population(w.get('rrp'), pops)
            if m:
                w['manning'] = pops[m]
                done.append(w.get('work_group') or w.get('rrp'))
        return done

    def suggest_paths(self):
        """Fill empty paths with the files found next to the SAFETI study (only when the choice is unambiguous)."""
        psux = self.paths.get('psux')
        if not psux or not os.path.exists(psux):
            return {}
        found = {}
        roots = [os.path.dirname(psux), os.path.dirname(os.path.dirname(psux))]
        def scan(rx, want_dir=False, ext=()):
            hits = []
            for r in roots:
                try:
                    names = os.listdir(r)
                except OSError:
                    continue
                for n in names:
                    p = os.path.join(r, n)
                    if want_dir != os.path.isdir(p) or n.startswith('~$'):
                        continue
                    if ext and not n.lower().endswith(ext):
                        continue
                    if re.search(rx, n, re.I):
                        hits.append(p)
            return hits
        rules = [('rrp_export', scan(r'rank|rrp|risk.?result|ir.?grid', ext=('.xlsx',))),
                 ('figures_dir', scan(r'figure|image|picture|graph', want_dir=True)),
                 ('appendix_templates', scan(r'appendi|template', want_dir=True))]
        for key, hits in rules:
            if not self.paths.get(key) and len(hits) == 1:
                self.paths[key] = hits[0]
                found[key] = hits[0]
        if not self.paths.get('output_dir'):
            self.paths['output_dir'] = os.path.join(os.path.dirname(psux), 'QRA Tool Output')
        return found

    def import_excel(self, path):
        from .inputs import read_input_workbook
        inp = read_input_workbook(path)
        self.sections, self.parts, self.workers = inp['sections'], inp['parts'], inp['workers']
        self.rrp_types, self.rrm = inp['rrp_types'], inp['rrm']
        s = inp['settings']
        self.settings['iogp_period'] = str(s.get('IOGP 434-01 period') or '2006-2015')
        self.settings['forbidden_words'] = s.get('Forbidden words') or ''
        if s.get('Project title'):
            self.profile['project_title'] = s['Project title']

    # ------------------------------------------------------------------ for the engine
    def inputs(self):
        """Same structure as inputs.read_input_workbook()."""
        # incomplete worker rows are kept: the calculation reports what is missing instead of dropping them
        workers = [{**w, 'manning': _num(w.get('manning')), 'hours_per_day': _num(w.get('hours_per_day')),
                    'days_per_year': _num(w.get('days_per_year'))} for w in self.workers
                   if str(w.get('work_group') or '').strip() or str(w.get('rrp') or '').strip()]
        fw = self.settings.get('forbidden_words') or ''
        return {'settings': {'Project title': self.profile.get('project_title'), 'IOGP 434-01 period': self.settings.get('iogp_period')},
                'sections': [{**s, 'include': bool(s.get('include', True)),
                              'diameter_inch': _num(s.get('diameter_inch')), 'length_km': _num(s.get('length_km'))}
                             for s in self.sections],
                'parts': [{**p, 'size_mm': float(p['size_mm']), 'count': float(p['count'])} for p in self.parts
                          if p.get('equipment') and _num(p.get('size_mm')) and _num(p.get('count'))],
                'workers': workers, 'rrp_types': self.rrp_types, 'rrm': self.rrm,
                'manual_lsir': {k: {'outdoor': _num(v.get('outdoor')), 'indoor': _num(v.get('indoor'))}
                                for k, v in (self.manual_lsir or {}).items()},
                'forbidden_words': [w.strip() for w in str(fw).split(',') if w.strip()]}

    def folder(self):
        return os.path.dirname(self.file) if self.file else os.getcwd()


def _num(v):
    from .risk.people import _num as parse
    return parse(v)


def match_population(name, pops):
    """SAFETI population name for a worker group / location name (case and punctuation ignored, small typos)."""
    import difflib
    from .risk.people import norm_name
    if not name:
        return None
    k = norm_name(name)
    by = {norm_name(p): p for p in pops}
    if k in by:
        return by[k]
    close = difflib.get_close_matches(k, list(by), n=1, cutoff=0.85)
    return by[close[0]] if close else None
