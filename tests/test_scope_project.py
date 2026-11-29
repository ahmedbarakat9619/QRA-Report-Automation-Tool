from qra_tool import scope as SC
from qra_tool.project import Project


def test_scope_text_analysis():
    found, facts = SC.analyse_text('QRA and FERA for a 36" gas pipeline of 18 km with three valve rooms and a cold vent. '
                                   'ALARP demonstration required.')
    assert found['QRA'] and found['FERA'] and found['ALARP'] and found['Vent dispersion'] and not found['Toxic / H2S']
    assert '18 km' in facts and 'three valve rooms' in facts


def test_section_recommendations():
    outline = [{'level': 2, 'text': 'BOILING LIQUID EXPANDING VAPOR EXPLOSION (BLEVE)'},
               {'level': 2, 'text': 'Dispersion of Vent 2"'}, {'level': 2, 'text': 'Dispersion of Valve Room-1'},
               {'level': 2, 'text': 'F-N CURVE'}, {'level': 1, 'text': 'INTRODUCTION'}]
    cond = SC.conditions('FERA only', {'BLEVE': False}, {'vent': False, 'fireball': True})
    rec = {r['text']: r['include'] for r in SC.recommend_sections(outline, cond, ['VR-1', 'Valve Room-1'])}
    assert rec == {'BOILING LIQUID EXPANDING VAPOR EXPLOSION (BLEVE)': False, 'Dispersion of Vent 2"': False,
                   'Dispersion of Valve Room-1': True, 'F-N CURVE': False, 'INTRODUCTION': True}


def test_scope_items():
    items = SC.scope_items_from_sections([
        {'description': '16" loading arm', 'basis': 'pipeline', 'length_km': 0.032, 'include': True},
        {'description': '36" pipeline', 'basis': 'pipeline', 'length_km': 9.3, 'include': True},
        {'description': 'Valve room', 'basis': 'process', 'include': True}, {'description': 'x', 'include': False}])
    assert items == ['16" loading arm with a total length of 32 meters.', '36" pipeline with a total length of 9.3 km.',
                     'Valve room.']


def test_project_roundtrip(tmp_path):
    p = Project()
    p.profile['project_title'] = 'Test'
    p.sections = [{'psux_name': 'A', 'report_name': 'IS-1', 'include': True, 'basis': 'pipeline',
                   'diameter_inch': '36', 'length_km': 1}]
    p.workers = [{'work_group': 'Ops', 'rrp': 'CR', 'manning': '4', 'hours_per_day': 12, 'days_per_year': 365},
                 {'work_group': 'Incomplete', 'rrp': 'X', 'manning': None, 'hours_per_day': None, 'days_per_year': None}]
    f = p.save(str(tmp_path / 's.qraproj'))
    q = Project.load(f)
    inp = q.inputs()
    assert q.profile['project_title'] == 'Test' and inp['sections'][0]['diameter_inch'] == 36.0
    assert [w['work_group'] for w in inp['workers']] == ['Ops']
