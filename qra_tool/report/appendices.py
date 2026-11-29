"""Consequence appendices (E: dispersion, F: thermal radiation, G: explosion) generated from a .psux.

Values come from the results stored in the study file:
  * Explosion (G)            - SAFETI worst-case late explosion results (identical to SAFETI's explosion report)
  * Flame length / fireball diameter / max flash-fire distance - stored values (identical to SAFETI report)
  * Radiation distances (F)  - maximum downwind extent of the radiation effect zone (radiation ellipse).
                               SAFETI's 'distance downwind at height of interest' report value is computed at
                               report time and is not stored; the effect-zone value is equal or larger (conservative).
  * Dispersion distances (E) - maximum downwind distance to the concentration in the side-view envelope (any height);
                               equal or larger than the report value at a single height of interest.
"""
from docx import Document

from .word import (fmt, suppress_repeats, fill_template_table, new_document, add_heading, add_table)

NOTE_RAD = 'Distances are the maximum downwind extent of the radiation effect zone (SAFETI radiation ellipse results).'
NOTE_DISP = ('Distances are the maximum downwind distance to the concentration in the cloud envelope '
             '(any height), from the SAFETI dispersion results.')


class SectionMap:
    """psux section name -> report name, order and inclusion (from the study input workbook)."""

    def __init__(self, entries=None):
        self.entries = entries or []          # list of dicts {psux_name, report_name, include}
        self.by_name = {e['psux_name']: e for e in self.entries}

    def include(self, section):
        e = self.by_name.get(section)
        return True if e is None else e.get('include', True)

    def name(self, section):
        e = self.by_name.get(section)
        return (e.get('report_name') or section) if e else section

    def order(self, section):
        for i, e in enumerate(self.entries):
            if e['psux_name'] == section:
                return i
        return len(self.entries)

    def apply(self, rows):
        out = []
        for r in rows:
            if not self.include(r['Section']):
                continue
            parts = r['Path'].split('\\')
            if len(parts) > 1:
                parts[1] = self.name(r['Section'])
            out.append({**r, 'Path': '\\'.join(parts)})
        return sorted(out, key=lambda r: self.order(r['Section']))   # stable: keeps SAFETI order inside a section


def _lead(r):
    return [r['Path'], r['Scenario'], r['Weather']]


def _radiation_table(rows, size_header):
    levels = rows[0]['levels_kW_m2'] if rows else []
    headers = ['Path', 'Scenario', 'Weather', size_header] + [
        f'Max. distance to intensity level {i + 1} ({lv:g} kW/m2) [m]' for i, lv in enumerate(levels)]
    body = [_lead(r) + [fmt(r['size'], missing='')] + [fmt(d) for d in r['distances_m']] for r in rows]
    return headers, body


def appendix_specs(P, smap):
    disp = smap.apply(P.dispersion_rows())
    jet = smap.apply(P.radiation_rows('jet'))
    late = smap.apply(P.radiation_rows('late_jet'))
    fb = smap.apply(P.radiation_rows('fireball'))
    exp = smap.apply(P.explosion_rows())

    E = [('Dispersion Results', ['Distance downwind to flammable concentrations', NOTE_DISP],
          ['Path', 'Scenario', 'Weather', 'Max. distance to UFL [m]', 'Max. distance to LFL [m]',
           'Max. distance to LFL fraction [m]'],
          [_lead(r) + [fmt(r['Distance to UFL [m]']), fmt(r['Distance to LFL [m]']),
                       fmt(r['Distance to LFL fraction [m]'])] for r in disp])]
    F = []
    for title, rows, size_h in [('Jet Fire Results', jet, 'Flame length [m]'),
                                ('Delayed Jet Fire Results', late, 'Flame length [m]'),
                                ('Fireball Results', fb, 'Fireball diameter [m]')]:
        h, b = _radiation_table(rows, size_h)
        F.append((title, ['Distance downwind to defined radiation levels', NOTE_RAD], h, b))
    F.append(('Flash Fire Results', ['Distance downwind to defined concentrations', NOTE_DISP],
              ['Path', 'Scenario', 'Weather', 'Max. distance to LFL [m]', 'Max. distance to LFL fraction [m]'],
              [_lead(r) + [fmt(r['Distance to LFL [m]']), fmt(r['Distance to LFL fraction [m]'])] for r in disp]))
    F.append(('Maximum distance to LFL fraction at any height', [],
              ['Path', 'Scenario', 'Weather', 'Max flash fire distance [m]', 'Height of the max flash fire distance [m]',
               'Time [s]'],
              [_lead(r) + [fmt(r['Max flash fire distance [m]']), fmt(r['Height of max flash fire distance [m]']),
                           fmt(r['Time of max flash fire distance [s]'])] for r in disp]))
    n = lambda v: fmt(v, missing='')
    G = [('Explosion Results',
          ['Explosion scenarios for worst-case maximum downwind distance to defined overpressures.',
           'The reported overpressures are defined in the explosion parameters.'],
          ['Path', 'Scenario', 'Weather', 'Overpressure level [bar]', 'Maximum distance [m]', 'Diameter [m]'],
          [_lead(r) + [n(r['Overpressure [bar]']), n(r['Maximum distance [m]']), n(r['Diameter [m]'])] for r in exp]),
         ('Supplementary data for worst-case explosion scenarios', [],
          ['Path', 'Scenario', 'Weather', 'Overpressure level [bar]', 'Explosion flammable mass [kg]',
           'Ignition time [s]', 'Ignition source [m]', 'Cloud centre [m]', 'Explosion centre [m]'],
          [_lead(r) + [n(r['Overpressure [bar]']), n(r['Flammable mass [kg]']), n(r['Ignition time [s]']),
                       n(r['Ignition source [m]']), n(r['Cloud centre [m]']), n(r['Explosion centre [m]'])] for r in exp])]
    return {'E': ('APPENDIX E: DISPERSION RESULTS', E),
            'F': ('APPENDIX F: THERMAL RADIATION RESULTS', F),
            'G': ('APPENDIX G: EXPLOSION RESULTS', G)}


def write_appendix(spec, out_path, template=None, log=print, profile=None, replace_map=None, company_template=None):
    """spec = (title, [(table_title, notes, headers, rows), ...]). Returns 'template' or 'built-in'.
    replace_map: [(old, new)] study identity replacements applied to the template (header title, date...)."""
    from .docx_ops import replace_everywhere
    title, tables = spec
    if template:
        doc = Document(template)
        if replace_map:
            replace_everywhere(doc, replace_map)
        ok = len(doc.tables) >= len(tables) and all(
            len(doc.tables[i].columns) == len(h) and len(doc.tables[i].rows) >= 2
            for i, (_, _, h, _) in enumerate(tables))
        if ok:
            for i, (_, _, headers, rows) in enumerate(tables):
                fill_template_table(doc.tables[i], headers, suppress_repeats(rows))
            doc.save(out_path)
            return 'template'
        log(f'  ! template "{template}" does not match the table layout of {title}; using built-in format')
    if company_template:
        from . import shell as SH
        doc = SH.shell(company_template, landscape=True, replace_map=replace_map)
        SH.add_title(doc, title, 1)
        for ttl, notes, headers, rows in tables:
            SH.add_title(doc, ttl, 2)
            for n in (notes if isinstance(notes, (list, tuple)) else [notes]):
                if n:
                    SH.add_note(doc, n)
            SH.add_table(doc, [headers], suppress_repeats(rows))
        doc.save(out_path)
        return 'company template'
    doc = new_document(title=title, footer=title, profile=profile)
    for ttl, notes, headers, rows in tables:
        add_heading(doc, ttl, notes)
        add_table(doc, headers, suppress_repeats(rows))
    doc.save(out_path)
    return 'built-in'
