from qra_tool import scope as SC
from qra_tool.knowledge import engine as E
from qra_tool.project import Project
from qra_tool.validation import Finding

GENERAL = ('The Contractor shall carry out the risk studies for the new gas receiving facility, including the 24-inch '
           'export line, the slug catcher, the metering skid and the flare system, in line with EGPC guidelines, and '
           'assess the impact on the existing control building and the nearby residential area. Design life 25 years.')
ARABIC = ('مطلوب عمل دراسة تقييم المخاطر الكمي و الحريق والانفجار لخط غاز ٣٦ بوصة بطول ١٨ كم من الميناء لغرف المحابس '
          '(ثلاث غرف محابس) مع ذراعين تحميل على الرصيف، وفيه فنت على التوب سايد. الخط بيعدي جنب قرية وطريق سريع.')


def test_general_english_scope_is_understood():
    U = E.understand(GENERAL)
    for cid in ('study.qra', 'study.fera', 'equip.slug_catcher', 'fluid.condensate', 'hazard.pool_fire', 'fluid.gas',
                'hazard.jet_fire', 'receptor.public', 'receptor.control_building', 'equip.flare'):
        assert U.has(cid), cid
    assert U.facts['hazard.pool_fire'].status == 'inferred'
    assert U.study_type == 'QRA + FERA'
    assert U.quantities['diameters_in'] == [24.0] and U.quantities['design_life_years'] == 25


def test_arabic_scope_is_understood():
    U = E.understand(ARABIC)
    for cid in ('study.qra', 'study.fera', 'facility.pipeline', 'equip.valve_room', 'equip.loading_arm', 'equip.vent',
                'receptor.public', 'fluid.gas', 'hazard.vce'):
        assert U.has(cid), cid
    q = U.quantities
    assert q['diameters_in'] == [36.0] and q['lengths_km'] == [18.0]
    assert q['counts'] == {'valve room': 3, 'loading arm': 2}


def test_typos_plurals_and_weak_words():
    U = E.understand('QRA for two compresors and the knock-out drums (existing units)')
    assert U.has('equip.compressor') and U.has('equip.separator') and U.has('fluid.liquid')
    assert U.facts['phase.existing'].status == 'possible'          # 'existing' alone is weak evidence
    assert U.study_type == 'QRA only'


def test_lpg_scope_sections():
    U = E.understand('FERA for an LPG depot with 4 spheres; PFP and deluge requirements and escape routes.')
    outline = [{'level': 1, 'text': 'INTRODUCTION'}, {'level': 2, 'text': 'BOILING LIQUID EXPANDING VAPOR EXPLOSION (BLEVE)'},
               {'level': 2, 'text': 'Dispersion of Vent 2"'}, {'level': 2, 'text': 'F-N CURVE'},
               {'level': 2, 'text': 'HEAT RADIATION EXCEEDANCE CONTOURS'}, {'level': 2, 'text': 'TOXIC DISPERSION'}]
    rec = {r['text']: r['include'] for r in E.recommend_sections(outline, U)}
    assert rec == {'INTRODUCTION': True, 'BOILING LIQUID EXPANDING VAPOR EXPLOSION (BLEVE)': True,
                   'Dispersion of Vent 2"': False, 'F-N CURVE': False, 'HEAT RADIATION EXCEEDANCE CONTOURS': True,
                   'TOXIC DISPERSION': False}
    assert U.study_type == 'FERA only'


def test_model_hazards_keep_sections_without_scope_text():
    U = E.understand('', model_hazards={'jet': True, 'explosion': True, 'flash': True, 'fireball': True, 'vent': False})
    rec = {r['text']: r['include'] for r in E.recommend_sections(
        [{'level': 2, 'text': 'VAPOR CLOUD EXPLOSION (VCE)'}, {'level': 2, 'text': 'BLEVE'},
         {'level': 2, 'text': 'IGNITED RELEASE-Fireball'}], U)}
    assert rec == {'VAPOR CLOUD EXPLOSION (VCE)': True, 'BLEVE': False, 'IGNITED RELEASE-Fireball': True}


def test_cross_checks_against_inputs():
    U = E.understand(ARABIC + ' ALARP demonstration required.')
    sections = [{'psux_name': 'VR-1', 'report_name': 'VR-1', 'basis': 'process'},
                {'psux_name': 'VR-2', 'report_name': 'VR-2', 'basis': 'process'},
                {'psux_name': 'PL', 'report_name': 'PL', 'basis': 'pipeline', 'length_km': 12}]
    f = E.check_against_model(U, None, sections, workers=[{'population': 'worker'}], rrp_types={'CR': 'control building'},
                              rrm=[], Finding=Finding)
    codes = {x.check: x.message for x in f}
    assert 'K03' in codes and '18 km' in codes['K03']             # 18 km in scope vs 12 km modelled
    assert 'K04' in codes and '3 valve room' in codes['K04']      # three valve rooms vs two sections
    assert 'K05' in codes and 'K06' in codes                      # public not evaluated, ALARP measures missing


def test_tags_and_buildings():
    assert E.describe_tag('MLA-1') == 'Marine Loading Arm-1' and E.describe_tag('VR-2') == 'Valve Room-2'
    assert E.classify_rrp('Central Control Room') == ('control building', 'worker')
    assert E.classify_rrp('Al Ahram village') == ('public residential', 'public')
    assert E.classify_rrp('Workers camp')[0] == 'accommodation'


def test_scope_items():
    items = SC.scope_items_from_sections([
        {'description': '16" loading arm', 'basis': 'pipeline', 'length_km': 0.032, 'include': True},
        {'description': '36" pipeline', 'basis': 'pipeline', 'length_km': 9.3, 'include': True},
        {'description': 'Valve room', 'basis': 'process', 'include': True}, {'description': 'x', 'basis': 'none',
                                                                             'include': False}])
    assert items == ['16" loading arm with a total length of 32 meters.', '36" pipeline with a total length of 9.3 km.',
                     'Valve room.']


def test_objectives_follow_scope():
    o = E.objectives(E.understand('FERA only for the compressor station, with EER assessment'))
    text = ' '.join(o)
    assert 'thermal radiation' in text and 'escape routes' in text and 'LSIR' not in text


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
    assert [w['work_group'] for w in inp['workers']] == ['Ops', 'Incomplete']   # kept, reported as incomplete
    from qra_tool.risk.people import irpa_table
    rows = irpa_table(inp['workers'], {'CR': {'outdoor': 1e-4, 'indoor': 1e-5}})
    assert rows[0]['Status'] == 'OK' and 'enter manning' in rows[1]['error']


def test_manning_from_model_and_paths(tmp_path):
    from qra_tool.project import match_population
    pops = {'Admin building': 89.0, 'Guard House': 3.0}
    assert match_population('ADMIN BUILDING', pops) == 'Admin building'
    assert match_population('Guard Huose', pops) == 'Guard House'
    assert match_population('Jetty', pops) is None

    class FakeP:
        def populations(self):
            return [{'name': n, 'persons': v} for n, v in pops.items()]
    p = Project()
    p.workers = [{'work_group': 'Admin Building', 'rrp': 'Admin Building', 'manning': None},
                 {'work_group': 'Guards', 'rrp': 'Guard House', 'manning': 5}]
    assert p.fill_manning_from_model(FakeP()) == ['Admin Building']
    assert p.workers[0]['manning'] == 89.0 and p.workers[1]['manning'] == 5
    from qra_tool.validation import check_manning
    f = check_manning(FakeP(), p.workers)
    assert [x.check for x in f] == ['N05'] and 'Guards' in f[0].item
    d = tmp_path / 'study'
    d.mkdir()
    (d / 'm.psux').write_bytes(b'x')
    (d / 'IR_Ranking_Grid.xlsx').write_bytes(b'x')
    (d / 'Figures').mkdir()
    p.paths['psux'] = str(d / 'm.psux')
    found = p.suggest_paths()
    assert found['rrp_export'].endswith('IR_Ranking_Grid.xlsx') and found['figures_dir'].endswith('Figures')
    assert p.paths['output_dir'].endswith('QRA Tool Output')
