"""Risk tolerability criteria (EGPC PSM guidelines) and required reporting values.

References
  EGPC-PSM-GL-008 (QRA) Rev.01, Annex E  : individual / societal risk criteria, reporting values (8.4.2)
  EGPC-PSM-GL-009 (FERA) Rev.0, 8.4.5/8.7: receptor risk tolerability, building exceedance criteria
  EGPC-PSM-GL-010 (ALARP) Rev.0, Table 6 : ICAF decision bands
All limits are editable: a company may impose stricter values (GL-009 8.7 note 4).
"""

INDIVIDUAL_RISK = {            # per year  (GL-008 Table E1)
    'worker': {'intolerable': 1e-3, 'broadly_acceptable': 1e-6},
    'public': {'intolerable': 1e-4, 'broadly_acceptable': 1e-6},
}

# Societal risk FN lines: F = F50 * (50 / N) ** 1   (slope -1)  (GL-008 Annex E-2)
FN_INTOLERABLE_F50 = 2.0e-4
FN_BROADLY_ACCEPTABLE_F50 = 2.0e-6
FN_SLOPE = -1.0

OCCUPIED_BUILDING_RISK = {'new': 1e-5, 'existing': 1e-4}    # GL-008 8.9 (OBRA)

# FERA receptor upper tolerability limits (GL-009 Table 2 and notes)
FERA_RECEPTOR_LIMITS = {
    'steel structure / process equipment / piping': {'upper': 1e-3, 'lower': 1e-5},
    'emergency systems / ESD / SCE': {'upper': 1e-4, 'lower': 1e-5},
    'EER measures': {'upper': 1e-4, 'lower': 1e-5},
    'accommodation buildings': {'upper': 1e-5, 'lower': 1e-5},
}

# Building exceedance criteria (GL-009 8.8.2.3): (effect, frequency limit per building type)
BUILDING_EXCEEDANCE = [
    {'effect': 'Jet fire 12.5 kW/m2 for 5 min', 'onsite building': 1e-4, 'accommodation': 1e-5, 'public residential': 1e-6},
    {'effect': 'Pool fire 12.5 kW/m2 for 10 min', 'onsite building': 1e-4, 'accommodation': 1e-5, 'public residential': 1e-6},
    {'effect': 'Jet fire 25 kW/m2 for 5 min', 'control building': 1e-4},
    {'effect': 'Pool fire 25 kW/m2 for 10 min', 'control building': 1e-4},
    {'effect': 'Flammable gas > 50% LFL', 'onsite building': 1e-4, 'accommodation': 1e-5, 'public residential': 1e-6},
    {'effect': 'Overpressure at building vulnerability value (e.g. 0.07 bar)', 'onsite building': 1e-4, 'accommodation': 1e-5, 'public residential': 1e-6},
]
PFP_AFP_EXCEEDANCE = 1e-4      # 37.5 kW/m2, jet 5 min / pool 10 min (GL-009 8.8.2.1-2)
EER_EXCEEDANCE = 1e-4          # e.g. 5 kW/m2 on unprotected escape routes (GL-009 8.8.2.4)

# Values at which consequence results shall be reported
REQUIRED_RADIATION_KW_M2 = [1.6, 4.7, 6.3, 12.5, 37.5]                 # GL-008 8.4.2.1-3 / GL-009 8.4.5.1
REQUIRED_OVERPRESSURE_MBAR_GL008 = [30, 70, 100, 200, 300, 500]         # GL-008 8.4.2.7
REQUIRED_OVERPRESSURE_MBAR_GL009 = [30, 70, 140, 210, 300, 500]         # GL-009 8.4.5.3
REQUIRED_DISPERSION = ['0.5 LFL', 'LFL', 'UFL']                         # GL-008 8.4.2.4
HOLE_SIZE_CATEGORIES_MM = {'Small': (1, 10), 'Medium': (10, 50), 'Large': (50, 150), 'Rupture': (150, None)}  # GL-008 8.3
MIN_WEATHER_CATEGORIES = 2                                              # GL-008 8.6.3

# ALARP ICAF bands, US$ (GL-010 Table 6)
ICAF_BANDS = [
    (1e5, 'Implement', 'Effective - always implement'),
    (1e6, 'Implement unless', 'Implement unless the current risk is in the lower ALARP region'),
    (1e7, 'Consider', 'Implement if the current risk is in the upper ALARP region'),
    (float('inf'), 'Reject', 'Cost grossly disproportionate'),
]


def classify_individual_risk(value, population='worker'):
    c = INDIVIDUAL_RISK[population]
    if value is None:
        return ''
    if value >= c['intolerable']:
        return 'Intolerable'
    if value > c['broadly_acceptable']:
        return 'ALARP'
    return 'Broadly acceptable'


def classify_frequency(value, upper, lower=1e-5):
    if value is None:
        return ''
    if value >= upper:
        return 'Exceeds criterion'
    if value > lower:
        return 'ALARP'
    return 'Acceptable'


def fn_limit(n, f50):
    return f50 * (50.0 / n) ** (-FN_SLOPE)


def classify_fn(points):
    """points: list of (N, F). Returns 'Intolerable' / 'ALARP' / 'Broadly acceptable'."""
    worst = 'Broadly acceptable'
    for n, f in points:
        if n <= 0 or f is None:
            continue
        if f >= fn_limit(n, FN_INTOLERABLE_F50):
            return 'Intolerable'
        if f > fn_limit(n, FN_BROADLY_ACCEPTABLE_F50):
            worst = 'ALARP'
    return worst
