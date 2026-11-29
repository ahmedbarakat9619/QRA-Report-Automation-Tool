"""Reader for DNV SAFETI 9 study files (.psux).

A .psux is an OPC/ZIP package:
  Content/Main                  XML study model (inputs + part of the results; only non-default values stored, SI units)
  RiskObjectInfoPersistence     ZIP -> persistedObjects.sqlite3 (binary result objects keyed by the XML element Key)
  Content/Database              SQL Server backup of the SAFETI "Data Provider" (risk results; needs SQL LocalDB)

All values returned by this module are in the units stated in the field names.
"""
from __future__ import annotations

import io
import math
import re
import sqlite3
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field

from .blob import decode

PLACEHOLDERS = {'Success', 'ModelPlaceHolder', 'SuperModelPlaceHolder', 'EventData'}
_MISSING = -9.0e36            # SAFETI "not set / not reached" values are -9.95e36
NOT_REACHED = 'Not reached'


def clean(x):
    """Return None for SAFETI missing values (-9.95E36, NaN, -8 sentinel)."""
    if x is None or isinstance(x, (bytes, bytearray, str)):
        return None
    if isinstance(x, float) and (math.isnan(x) or x < _MISSING or x == -8.0):
        return None
    return x


def _floats(text):
    out = []
    for t in (text or '').split(','):
        try:
            out.append(float(t))
        except ValueError:
            return None
    return out


@dataclass
class Run:
    """One consequence calculation = one scenario x one weather."""
    path: list                 # ['Study', 'IS-1', ..., scenario]
    weather: str
    scenario_el: object = field(repr=False)
    success_el: object = field(repr=False)

    @property
    def section(self):
        return self.path[1] if len(self.path) > 1 else self.path[0]

    @property
    def scenario(self):
        return self.path[-1]

    @property
    def path_str(self):
        return '\\'.join(self.path[:-1])


class Psux:
    def __init__(self, path):
        self.file = str(path)
        z = zipfile.ZipFile(path)
        self.root = ET.fromstring(z.read('Content/Main'))
        self.title = self.root.get('Title')
        self.schema_version = self.root.get('SchemaVersion')
        self.blobs = {}
        if 'RiskObjectInfoPersistence' in z.namelist():
            inner = zipfile.ZipFile(io.BytesIO(z.read('RiskObjectInfoPersistence')))
            tmp = tempfile.mkdtemp(prefix='psux_')
            db = inner.extract('persistedObjects.sqlite3', tmp)
            con = sqlite3.connect(db)
            self.blobs = dict(con.execute('select key, data from objects').fetchall())
            con.close()
        self.parent = {c: p for p in self.root.iter() for c in p}
        self._runs = None

    # ------------------------------------------------------------------ helpers
    def result(self, success_el, tag):
        """Decoded result object `tag` under a Success element (from blob store, else XML)."""
        e = success_el.find(tag)
        if e is None:
            return {}
        if e.get('Key') in self.blobs:
            return decode(self.blobs[e.get('Key')])[1]
        out = {}
        for k in e:
            if len(k) == 0 and k.text is not None:
                v = _floats(k.text)
                out[k.tag] = v if v is not None else k.text
        return out

    def path(self, el):
        chain, e = [], el
        while e is not None and e.tag != 'Workspace':
            if e.get('Title') and e.tag not in PLACEHOLDERS:
                chain.append(e.get('Title'))
            e = self.parent.get(e)
        return chain[::-1]

    def _leaf(self, el, tag, default=None):
        if el is None:
            return default
        x = el.find(tag)
        if x is None or x.text is None:
            return default
        v = _floats(x.text)
        return (v[0] if v and len(v) == 1 else v) if v is not None else x.text

    def _ancestor_with(self, el, tag):
        e = el
        while e is not None:
            if e.find(tag) is not None:
                return e.find(tag)
            e = self.parent.get(e)
        return None

    # ------------------------------------------------------------------ study objects
    def runs(self):
        if self._runs is None:
            self._runs = []
            for s in self.root.iter('Success'):
                if s.find('DischargeResults') is None:
                    continue
                sc = s
                while sc is not None and sc.tag in PLACEHOLDERS:
                    sc = self.parent.get(sc)
                m = re.search(r'Weather (.+?) Results', s.get('Title', ''))
                self._runs.append(Run(self.path(sc), m.group(1) if m else s.get('Title', ''), sc, s))
        return self._runs

    def sections(self):
        """Top-level equipment items under the Study (isolatable sections)."""
        proj = self.root.find('Project')
        out = []
        for e in proj:
            if e.get('Title') and e.find('.//Success') is not None:
                oc = e.find('OnshoreOperatingConditions')
                seg = e.find('PipeSegment')
                dia = self._leaf(seg, 'PipeDiameter')
                length = self._leaf(seg, 'LP_OverallPipelineLength')
                out.append({
                    'name': e.get('Title'), 'type': e.tag,
                    'pressure_barg': (self._leaf(oc, 'Pressure') / 1e5 - 1.01325) if self._leaf(oc, 'Pressure') else None,
                    'temperature_C': (self._leaf(oc, 'Temperature') - 273.15) if self._leaf(oc, 'Temperature') else None,
                    'diameter_inch': dia / 0.0254 if isinstance(dia, float) else None,
                    'length_m': length if isinstance(length, float) else None,
                })
        return out

    def weathers(self):
        out = []
        for w in self.root.find('WeatherFolder'):
            if w.tag != 'Weather':
                continue
            pasq = self._leaf(w, 'PasqIndex')
            out.append({'name': w.get('Title'), 'wind_speed_ms': self._leaf(w, 'WindSpeed'),
                        'stability': 'ABCDEF'[int(pasq) - 4] if isinstance(pasq, float) and 4 <= pasq <= 9 else None,  # PasqIndex 7 = D, 9 = F
                        'selected': self._leaf(w, 'SelectedForCalculation', 1.0) == 1.0})
        return out

    def populations(self):
        out = []
        pops = self.root.find('Populations')
        for p in (pops if pops is not None else []):
            if p.get('Title'):
                out.append({'name': p.get('Title'), 'persons': self._leaf(p, 'Population'),
                            'density': self._leaf(p, 'Density')})
        return out

    def risk_ranking_points(self):
        rr = self.root.find('RiskRankingPoints')
        return [p.get('Title') for p in (rr if rr is not None else []) if p.get('Title')]

    def ignition_sources(self):
        ig = self.root.find('Ignitions')
        return [e.get('Title') for e in (ig.iter() if ig is not None else [])
                if e.tag in ('IgnitionSource', 'IgnitionTransport', 'IgnitionElectrical') and e.get('Title')]

    # ------------------------------------------------------------------ results per run
    def scenario_table(self):
        """One row per run: inputs, discharge, fire, dispersion summary."""
        rows = []
        for r in self.runs():
            s, sc = r.success_el, r.scenario_el
            dis = self.result(s, 'DischargeResults')
            jf = self.result(s, 'JetFireResults')
            hole = None
            for x in sc.iter('LP_Aperture'):          # breach / rationalised scenario hole diameter [m]
                hole = _floats(x.text)[0] if _floats(x.text) else None
                break
            freq = self._leaf(sc.find('EventData'), 'EventFrequency')
            oc = self._ancestor_with(sc, 'OnshoreOperatingConditions')
            warnings = s.find('Warnings')
            rows.append({
                'Section': r.section, 'Path': r.path_str, 'Scenario': r.scenario, 'Weather': r.weather,
                'Pressure [barg]': (self._leaf(oc, 'Pressure') / 1e5 - 1.01325) if isinstance(self._leaf(oc, 'Pressure'), float) else None,
                'Temperature [C]': (self._leaf(oc, 'Temperature') - 273.15) if isinstance(self._leaf(oc, 'Temperature'), float) else None,
                'Hole [mm]': hole * 1000 if isinstance(hole, float) else None,
                'Event frequency [/yr]': freq if isinstance(freq, float) else None,
                'Release rate [kg/s]': clean((dis.get('AvgMassFlows') or [None])[0]),
                'Release duration [s]': clean((dis.get('AvgReleaseDurations') or [None])[0]),
                'Flame length [m]': clean((jf.get('FlameLength') or [None])[0]) if jf.get('FlameOccurred', [0])[0] else None,
                'SEP [kW/m2]': (clean((jf.get('FlameEmissivePower') or [None])[0]) or 0) / 1000 or None,
                'Warnings': len(warnings) if warnings is not None else 0,
            })
        return rows

    def radiation_rows(self, kind='jet'):
        """Distances to radiation levels from the stored radiation ellipses.

        Value = maximum downwind extent of the radiation effect zone (SAFETI 'effect zone radius').
        kind: 'jet' (early/immediate jet fire), 'late_jet' (delayed jet fire) or 'fireball'.
        """
        tag, res = {'jet': ('JetRadnEllipseResults', 'JetFireResults'),
                    'late_jet': ('LateJetRadnEllipseResults', 'LateJetFireResults'),
                    'fireball': ('BleveRadnEllipseResults', 'BleveResults')}[kind]
        rows = []
        for r in self.runs():
            ell = self.result(r.success_el, tag)
            fire = self.result(r.success_el, res)
            if not ell or not fire or not (fire.get('FlameOccurred') or [0])[0]:
                continue
            n = int((ell.get('NumEllipse') or [0])[0])
            levels = [q / 1000 for q in ell.get('IncidentRadiation', [])[:n]]
            dists = [clean(d) for d in ell.get('EffectZoneRadius', [])[:n]]
            if kind == 'fireball':
                size = 2 * fire['BleveRadius'][0] if clean((fire.get('BleveRadius') or [None])[0]) else None
            else:
                size = clean((fire.get('FlameLength') or [None])[0])
            rows.append({'Section': r.section, 'Path': r.path_str, 'Scenario': r.scenario, 'Weather': r.weather,
                         'size': size, 'levels_kW_m2': levels, 'distances_m': dists})
        return rows

    def dispersion_rows(self):
        """Maximum downwind distance to UFL / LFL / LFL-fraction (side-view centre-line envelope)."""
        rows = []
        for r in self.runs():
            d = self.result(r.success_el, 'DispersionResults')
            if not d:
                continue
            conc = {}
            for c, x in zip(d.get('SR_Concentrations', []), d.get('SR_Distances', [])):
                if clean(c) is not None:
                    conc[round(c, 6)] = clean(x)
            lfl_frac = (d.get('OO_ConcOfInterest') or [None])[0]
            lfl = (d.get('OO_SecondConc') or [None])[0]
            ufl = (d.get('OO_ThirdConc') or [None])[0]
            get = lambda c: conc.get(round(c, 6)) if c else None
            rows.append({'Section': r.section, 'Path': r.path_str, 'Scenario': r.scenario, 'Weather': r.weather,
                         'UFL conc': ufl, 'LFL conc': lfl, 'LFL fraction conc': lfl_frac,
                         'Distance to UFL [m]': get(ufl), 'Distance to LFL [m]': get(lfl),
                         'Distance to LFL fraction [m]': get(lfl_frac),
                         'Max flash fire distance [m]': clean((d.get('MaxFlashFireDistance') or [None])[0]),
                         'Height of max flash fire distance [m]': clean((d.get('HeightAtMaxFlashFireDistance') or [None])[0]),
                         'Time of max flash fire distance [s]': clean((d.get('TimeAtMaxFlashFireDistance') or [None])[0])})
        return rows

    def explosion_rows(self):
        """Worst-case late explosion results per overpressure level (as SAFETI 'Explosion results' report)."""
        rows = []
        for r in self.runs():
            ex = self.result(r.success_el, 'LateExplosionResults')
            if not ex:
                continue
            ovp = [o for o in ex.get('InputOverpressures', []) if clean(o) is not None]
            n = len(ovp)
            dist = [clean(d) for d in ex.get('MaxDistancesToSpecOvp', [])[:n]]
            if not any(dist):
                continue
            g = lambda k: [clean(x) for x in ex.get(k, [])[:n]]
            rows.append({
                'Section': r.section, 'Path': r.path_str, 'Scenario': r.scenario, 'Weather': r.weather,
                'Overpressure [bar]': [o / 1e5 for o in ovp],
                'Maximum distance [m]': dist,
                'Diameter [m]': [2 * x if x else None for x in g('WorstExplosionRadii')],
                'Flammable mass [kg]': g('WorstFlammableMassOvp'),
                'Ignition time [s]': g('daExplWorstTimesAtOvpresIn'),
                'Ignition source [m]': g('WorstIgnitionSourceOvp'),
                'Cloud centre [m]': g('WorstCloudCentreOvp'),
                'Explosion centre [m]': g('WorstExplosionCentres'),
            })
        return rows

    def effect_levels(self):
        """Radiation levels (kW/m2) and overpressure levels (bar) used in the consequence results
        (most common set over all runs)."""
        from collections import Counter
        rad, ovp = Counter(), Counter()
        for r in self.runs():
            ell = self.result(r.success_el, 'JetRadnEllipseResults')
            if ell:
                n = int((ell.get('NumEllipse') or [0])[0])
                rad[tuple(round(q / 1000, 3) for q in ell.get('IncidentRadiation', [])[:n])] += 1
            ex = self.result(r.success_el, 'LateExplosionResults')
            if ex:
                lv = tuple(round(o / 1e5, 5) for o in ex.get('InputOverpressures', []) if clean(o) and o > 0)
                if lv:
                    ovp[lv] += 1
        return (list(rad.most_common(1)[0][0]) if rad else [],
                list(ovp.most_common(1)[0][0]) if ovp else [])
