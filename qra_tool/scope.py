"""Scope of a study -> what the report must contain. Thin layer over the knowledge engine
(qra_tool/knowledge/engine.py), plus the hazards actually present in the SAFETI model."""
from .knowledge import engine as E

STUDY_TYPES = ['QRA + FERA', 'QRA only', 'FERA only']


def model_hazards(P):
    """Which consequence types exist in the SAFETI model."""
    h = {'jet': bool(P.radiation_rows('jet')), 'fireball': bool(P.radiation_rows('fireball')),
         'explosion': bool(P.explosion_rows()), 'flash': bool(P.dispersion_rows()), 'pool': False, 'toxic': False,
         'vent': any('vent' in s['name'].lower() for s in P.sections())}
    for run in P.runs()[:300]:
        pf = P.result(run.success_el, 'ImmediatePoolFireResults')
        fo = pf.get('FlameOccurred') if pf else None
        if isinstance(fo, list) and fo and fo[0]:
            h['pool'] = True
            break
    return h


def understand_project(project, P=None):
    """Understanding of the project's scope text + SAFETI model + sections table."""
    hz = model_hazards(P) if P is not None else None
    U = E.understand(project.scope.get('text', ''), P, project.sections, hz)
    forced = project.scope.get('study_type_override')
    if forced in STUDY_TYPES:
        U.study_type = forced
    _apply_study_type(U)
    return U


def _apply_study_type(U):
    """The chosen study type wins over the text for QRA / FERA sections."""
    if U.study_type == 'QRA only':
        U.facts.pop('study.fera', None)
    elif U.study_type == 'FERA only':
        U.facts.pop('study.qra', None)
    for cid in ('study.qra', 'study.fera'):
        if (cid == 'study.qra' and U.study_type != 'FERA only') or (cid == 'study.fera' and U.study_type != 'QRA only'):
            if cid not in U.facts:
                U.facts[cid] = E.Fact(cid, 'inferred', reasons=[f'study type: {U.study_type}'])


def recommend_sections(outline, U, section_names=()):
    return E.recommend_sections(outline, U, section_names)


def scope_items_from_sections(sections):
    return E.scope_items(sections)


# ------------------------------------------------------------------ backward compatible helpers
def analyse_text(text):
    U = E.understand(text)
    found = {f.label: True for f in U.facts.values() if f.status != 'possible'}
    q = U.quantities
    facts = [f'{d:g}"' for d in q['diameters_in']] + [f'{x:g} km' for x in q['lengths_km']] + \
            [f'{n} {k}' for k, n in q['counts'].items()]
    return found, facts
