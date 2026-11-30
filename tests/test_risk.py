import pytest
from qra_tool.risk import criteria as C
from qra_tool.risk.alarp import icaf, icaf_decision, cba_table
from qra_tool.risk.people import irpa_table, exposure


def test_individual_risk_classification():
    assert C.classify_individual_risk(2e-3, 'worker') == 'Intolerable'
    assert C.classify_individual_risk(5e-6, 'worker') == 'ALARP'
    assert C.classify_individual_risk(5e-7, 'worker') == 'Broadly acceptable'
    assert C.classify_individual_risk(2e-4, 'public') == 'Intolerable'


def test_fn_lines():
    assert C.fn_limit(50, C.FN_INTOLERABLE_F50) == pytest.approx(2e-4)
    assert C.fn_limit(5, C.FN_INTOLERABLE_F50) == pytest.approx(2e-3)
    assert C.classify_fn([(10, 2e-3)]) == 'Intolerable'
    assert C.classify_fn([(10, 1e-5)]) == 'ALARP'
    assert C.classify_fn([(10, 1e-6)]) == 'Broadly acceptable'


def test_icaf_bands():
    v = icaf(500_000, 25, 1e-3, 5e-4)           # 500k / (25 x 5e-4) = 40 M$
    assert v == pytest.approx(4e7)
    assert icaf_decision(v)[0] == 'Reject'
    assert icaf_decision(5e4)[0] == 'Implement'
    assert icaf_decision(5e5)[0] == 'Implement unless'
    assert icaf_decision(5e6)[0] == 'Consider'
    assert cba_table([{'measure': 'x', 'cost_usd': 1, 'lifetime_years': 1, 'pll_before': 1, 'pll_after': 1}])[0]['Decision'] == 'Reject'


def test_irpa_and_pll():
    rows = irpa_table([{'work_group': 'Ops', 'rrp': 'CR', 'manning': 4, 'hours_per_day': 12, 'days_per_year': 182.5}],
                      {'CR': {'outdoor': 1e-5, 'indoor': 2e-6}})
    r = rows[0]
    assert r['Exposure'] == pytest.approx(exposure(12, 182.5)) == pytest.approx(0.25)
    assert r['IRPA total'] == pytest.approx(3e-6)
    assert r['PLL total'] == pytest.approx(1.2e-5)
    assert r['Criteria'] == 'ALARP'
    assert 'error' in irpa_table([{'work_group': 'X', 'rrp': 'missing', 'manning': 1, 'hours_per_day': 1,
                                   'days_per_year': 1}], {})[0]


def test_worker_groups_locations_and_status():
    from qra_tool.risk.people import irpa_table, parse_locations
    assert parse_locations('A') == [('A', 1.0)]
    assert parse_locations('A: 60; B: 40') == [('A', 0.6), ('B', 0.4)]
    assert parse_locations('A 25%, B') == [('A', 0.25), ('B', 0.75)]
    lsir = {'Admin Building': {'outdoor': 1e-5, 'indoor': 1e-6}, 'Jetty': {'outdoor': 1e-4, 'indoor': None}}
    rows = irpa_table([
        {'work_group': 'Operators', 'rrp': 'admin building: 50; JETTY: 50', 'manning': '4', 'hours_per_day': 12,
         'days_per_year': 365},
        {'work_group': 'Guards', 'rrp': 'Gate', 'manning': 2, 'hours_per_day': 12, 'days_per_year': 365},
        {'work_group': 'Admin', 'rrp': 'Admin Building', 'manning': 3, 'hours_per_day': None, 'days_per_year': 200},
        {'work_group': '', 'rrp': '', 'manning': None}], lsir)
    assert len(rows) == 3
    op = rows[0]
    assert op['Status'] == 'OK' and abs(op['LSIR outdoor'] - 5.5e-5) < 1e-12
    assert abs(op['IRPA total'] - (5.5e-5 + 0.5e-6) * 0.5) < 1e-12 and abs(op['PLL total'] - op['IRPA total'] * 4) < 1e-15
    assert "no LSIR for 'Gate'" in rows[1]['error'] and 'enter hours / day' in rows[2]['error']


def test_lsir_table_manual_and_labels():
    from qra_tool.report.tables import lsir_table
    rrp = {'CR': {'risk': {'Outdoor (people) vulnerability': 2e-5, 'Indoor (people) vulnerability': 1e-6}}}
    t = lsir_table(rrp, {'New hut': {'outdoor': 3e-6, 'indoor': None}, 'CR': {'outdoor': None, 'indoor': 5e-7}})
    assert t['CR']['outdoor'] == 2e-5 and t['CR']['indoor'] == 5e-7 and t['New hut']['outdoor'] == 3e-6
