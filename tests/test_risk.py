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
