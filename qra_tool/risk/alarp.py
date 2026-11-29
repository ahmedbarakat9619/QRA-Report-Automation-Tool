"""Quantitative ALARP assessment - cost benefit analysis (EGPC-PSM-GL-010, 8.6.1.3.2).

ICAF = C / (L x dPLL)    C = cost of the measure (US$), L = remaining lifetime (years), dPLL = PLL before - PLL after
"""
from .criteria import ICAF_BANDS


def icaf(cost_usd, lifetime_years, pll_before, pll_after):
    dpll = pll_before - pll_after
    if dpll <= 0:
        return None
    return cost_usd / (lifetime_years * dpll)


def icaf_decision(value):
    if value is None:
        return ('Reject', 'No risk reduction achieved')
    for limit, action, guidance in ICAF_BANDS:
        if value < limit:
            return action, guidance
    return ICAF_BANDS[-1][1:]


def cba_table(measures):
    """measures: list of dicts {measure, cost_usd, lifetime_years, pll_before, pll_after}"""
    rows = []
    for m in measures:
        v = icaf(m['cost_usd'], m['lifetime_years'], m['pll_before'], m['pll_after'])
        action, guidance = icaf_decision(v)
        rows.append({'Measure': m['measure'], 'Cost [US$]': m['cost_usd'], 'Lifetime [yr]': m['lifetime_years'],
                     'PLL before': m['pll_before'], 'PLL after': m['pll_after'],
                     'dPLL': m['pll_before'] - m['pll_after'], 'ICAF [US$]': v,
                     'Decision': action, 'Guidance': guidance})
    return rows
