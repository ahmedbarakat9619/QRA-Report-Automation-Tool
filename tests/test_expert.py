"""Offline expert: guideline knowledge, compliance reviewer, narrative / recommendations, knowledge search."""
import os
from types import SimpleNamespace

from docx import Document

from qra_tool import validation as V
from qra_tool.knowledge import guidelines as G
from qra_tool.knowledge import narrative as N
from qra_tool.knowledge import reviewer as RV
from qra_tool.knowledge.search import search
from qra_tool.report import docx_ops as X
from qra_tool.report.builder import BuildInput, build_report


# ------------------------------------------------------------------------------------------------ fixtures
def _people(name, irpa, lsir=None, crit=None):
    lsir = lsir or irpa * 4
    return {'Work group': name, 'RRP': name, 'LSIR outdoor': lsir, 'LSIR indoor': lsir / 100, 'LSIR total': lsir,
            'IRPA total': irpa, 'PLL total': irpa * 2, 'PLL indoor': irpa / 50, 'Criteria': crit}


class _Map:
    by_name = {'PL-1': {'report_name': 'IS-1 (Pipeline)', 'description': '36" pipeline from jetty to valve room'},
               'VR-1': {'report_name': 'IS-2 (VR-1)', 'description': 'Valve room 1'}}

    def name(self, s):
        return self.by_name.get(s, {}).get('report_name', s)


def fake_results(alarp=True):
    people = [_people('Jetty Caravan', 3e-6 if alarp else 3e-8, crit='ALARP' if alarp else 'Broadly acceptable'),
              _people('Guard House', 2e-8, crit='Broadly acceptable')]
    contrib = [{'RRP': 'Jetty Caravan', 'Vulnerability': 'Outdoor vulnerability', 'Total LSIR [/yr]': 1.2e-5, 'Rank': 1,
                'Section': 'PL-1', 'Scenario': 'FBR', 'Contribution [/yr]': 1e-5, 'Share [%]': 83.0},
               {'RRP': 'Guard House', 'Vulnerability': 'Outdoor vulnerability', 'Total LSIR [/yr]': 8e-8, 'Rank': 1,
                'Section': 'VR-1', 'Scenario': 'Large leakage', 'Contribution [/yr]': 5e-8, 'Share [%]': 60.0}]
    return SimpleNamespace(people=people, contrib=contrib, exceed=[], leak=[], worst={}, P=None, smap=_Map(),
                           cba=[], understanding=None)


def make_report(path, with_alarp=False):
    d = Document()
    d.add_heading('Executive Summary', 1)
    d.add_paragraph('Summary of the study.')
    d.add_heading('1. Introduction', 1)
    d.add_heading('2. Methodology', 1)
    d.add_paragraph('Consequences calculated with DNV SAFETI 9.3 at a height of interest of 1 m above ground. '
                    'Weather 5/D and 2/F. Radiation levels 4.7 kW/m2, 12.5 kW/m2 and 37.5 kW/m2.')
    d.add_paragraph('Human vulnerability is taken from IOGP 434-01, March 2010.')
    d.add_heading('3. Consequence Assessment', 1)
    d.add_heading('4. Frequency Assessment', 1)
    if with_alarp:
        d.add_heading('5. ALARP Demonstration', 1)
        d.add_paragraph('Risk reduction measures were evaluated with cost-benefit analysis (ICAF).')
    d.add_heading('6. Conclusions', 1)
    d.add_paragraph('Old conclusion text of another study.')
    d.add_paragraph('Old bullet', style='List Bullet')
    d.add_heading('7. References', 1)
    d.add_paragraph('IOGP 434-01 Process Release Frequencies, March 2010.')
    d.save(path)
    return path


# ------------------------------------------------------------------------------------------------ guidelines
def test_required_sections_by_study_type():
    qra = [t for t, *_ in G.required_sections('QRA')]
    fera = [t for t, *_ in G.required_sections('FERA')]
    both = [t for t, *_ in G.required_sections('QRA + FERA')]
    assert 'Manning levels' in qra and 'Manning levels' not in fera
    assert 'ALARP demonstration' in both and 'References' in both
    assert len(both) >= len(qra)
    assert G.study_kinds('Consequence') == {'QRA'} and G.study_kinds('FERA') == {'FERA'}


def test_reference_library_rules():
    assert G.REFERENCES['IOGP 434-14']['use'].startswith('human vulnerability')
    assert any(w == 'IOGP 434-01' and r == 'IOGP 434-14' for _, w, r in G.MISUSE)
    assert G.rule('radiation_levels')['values'] == [1.6, 4.7, 6.3, 12.5, 37.5]


# ------------------------------------------------------------------------------------------------ reviewer
def test_reviewer_flags_missing_alarp_misuse_and_values(tmp_path):
    rep = make_report(str(tmp_path / 'r.docx'))
    R = fake_results(alarp=True)
    rows = RV.checklist(rep, 'QRA + FERA', R)
    st = {(r['group'], r['item']): r for r in rows}
    assert st[('Report sections', 'Executive summary & conclusion')]['status'] == 'OK'
    alarp = st[('Report sections', 'ALARP demonstration')]
    assert alarp['status'] == 'Missing' and alarp['severity'] == 'ERROR'
    rad = st[('Reporting values', 'Thermal radiation levels (kW/m2)')]
    assert rad['status'] == 'Partial' and '1.6' in rad['note'] and '6.3' in rad['note']
    assert st[('Methodology & criteria', 'Height of interest (1 m for people)')]['status'] == 'OK'
    assert st[('Methodology & criteria', 'Software name and version')]['status'] == 'OK'
    assert any(r['item'].startswith('IOGP 434-01 cited for vulnerab') for r in rows)
    assert any(r['item'] == 'IOGP 434-01 edition' for r in rows)
    assert any(r['group'] == 'Results consistency' and r['status'] == 'Missing' for r in rows)
    f = RV.findings(rows, V.Finding)
    assert f and all(x.check.startswith('X') for x in f)
    assert 0 < RV.score(rows) < 100


def test_reviewer_no_alarp_needed(tmp_path):
    rep = make_report(str(tmp_path / 'r.docx'))
    rows = RV.checklist(rep, 'QRA', fake_results(alarp=False))
    alarp = next(r for r in rows if r['item'] == 'ALARP demonstration')
    assert alarp['status'] == 'N/A'
    assert not any(r['group'] == 'Results consistency' for r in rows)


# ------------------------------------------------------------------------------------------------ narrative
def test_section_kind_priority():
    assert N.section_kind('36" pipeline from jetty to valve room-1') == 'pipeline'
    assert N.section_kind('MLA-1 16" marine loading arm') == 'jetty'
    assert N.section_kind('Valve Room-2') == 'valve_room'
    assert N.section_kind('cold vent stack') == 'vent'


def test_narrative_and_recommendations():
    R = fake_results(alarp=True)
    disc = N.results_discussion(R)
    assert 'Jetty Caravan' in disc[0] and 'ALARP region' in disc[0]
    assert any('IS-1 (Pipeline)' in t for t in disc)
    conc = N.conclusions(R)
    assert any('ALARP demonstration' in c for c in conc)
    recs = N.recommendations(R, limit=0)
    assert recs[0]['hoc'] == 'Eliminate' and 'portable building' in recs[0]['measure']
    kbs = {r['kb'] for r in recs if r['priority'] == 0}
    assert 'Buried / above-ground gas pipeline' in kbs and 'Full-bore rupture dominating the risk' in kbs
    assert not any('loading arm' in r['measure'].lower() and r['priority'] == 0 for r in recs)
    plan = N.action_plan(recs[:3])
    assert plan[0]['No.'] == 1 and plan[0]['Action party'] == '[TBD]'
    assert N.alarp_needed(R) and not N.alarp_needed(fake_results(alarp=False))


def test_conclusions_written_into_report(tmp_path):
    rep = make_report(str(tmp_path / 'r.docx'))
    out = str(tmp_path / 'o.docx')
    todo = build_report(BuildInput(base_report=rep, out_path=out, conclusions=['New conclusion A'],
                                   recommendations=['Measure B']), log=lambda *a: None)
    d = Document(out)
    texts = [p.text for p in d.paragraphs]
    assert 'Old conclusion text of another study.' not in texts and 'Old bullet' not in texts
    assert any('New conclusion A' in t for t in texts) and any('Measure B' in t for t in texts)
    p = next(p for p in d.paragraphs if 'New conclusion A' in p.text)
    assert p._p.find('.//' + X.qn('w:highlight')) is not None
    assert 'References' in ' '.join(texts)
    assert any('Conclusions' in t for t in todo)


# ------------------------------------------------------------------------------------------------ search
def test_knowledge_search_en_ar():
    r = search('which reference for ignition probability')
    assert any(x['title'] == 'IOGP 434-06' for x in r[:3])
    r = search('معايير المخاطر الفردية')
    assert r and r[0]['title'] == 'Individual risk criteria'
    assert search('') == []
