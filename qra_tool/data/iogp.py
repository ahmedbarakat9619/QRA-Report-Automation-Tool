"""IOGP Risk Assessment Data Directory - release frequency library.

Sources:
  * IOGP 434-01 (Sept 2019, rev 1.1 May 2021) Process Release Frequencies
      F(d) = C * d**m + B  = frequency of holes with diameter >= d (mm), 1 mm < d <= D, 0 for d > D
      Size-dependent parameters are linearly interpolated on equipment diameter D (mm);
      D above the last breakpoint uses the last breakpoint values.
  * IOGP 434-04 (Sept 2019) Riser & Pipeline Release Frequencies, Tables 2-1 and 2-2.
"""
import bisect

# ---------------- IOGP 434-01 -----------------------------------------------------------
# size-dependent: {"D": [breakpoints mm], "C": [...], "m": [...], "B": [...]}
# size-independent: {"C": c, "m": m, "B": b}
PROCESS = {
 "Steel process pipes": {"unit": "per metre-year",
    "2006-2015": {"D": [0, 170, 508], "C": [2.99e-5, 1.39e-5, 1.87e-5], "m": [-0.798, -0.872, -0.482], "B": [0, 0, 6.69e-8]},
    "1992-2015": {"D": [0, 170, 508], "C": [7.65e-5, 2.09e-5, 1.68e-5], "m": [-0.798, -0.872, -0.482], "B": [0, 0, 7.12e-8]}},
 "Flanged joints": {"unit": "per flanged joint-year",
    "2006-2015": {"D": [0, 174, 508], "C": [5.37e-6, 1.31e-5, 3.10e-5], "m": [-0.775, -0.790, -1.071], "B": [-1.40e-7, 4.00e-7, 2.05e-6]},
    "1992-2015": {"D": [0, 174, 508], "C": [1.64e-5, 4.00e-5, 9.48e-5], "m": [-0.775, -0.790, -1.071], "B": [-4.27e-7, 1.22e-6, 6.26e-6]}},
 "Manual valves": {"unit": "per valve-year",
    "2006-2015": {"D": [0, 165, 508], "C": [3.01e-5, 3.06e-5, 9.38e-5], "m": [-0.557, -0.765, -0.524], "B": [0, 0, 4.41e-7]},
    "1992-2015": {"D": [0, 165, 508], "C": [4.90e-5, 4.99e-5, 1.53e-4], "m": [-0.557, -0.765, -0.524], "B": [0, 0, 7.18e-7]}},
 "Actuated valves": {"unit": "per valve-year",
    "2006-2015": {"D": [0, 172, 508], "C": [2.79e-4, 1.23e-4, 1.37e-4], "m": [-0.957, -0.718, -0.912], "B": [-9.89e-8, 2.90e-7, 0]},
    "1992-2015": {"D": [0, 172, 508], "C": [4.67e-4, 2.06e-4, 2.29e-4], "m": [-0.957, -0.718, -0.912], "B": [-1.66e-7, 4.87e-7, 0]}},
 "Instrument connections": {"unit": "per connection-year",
    "2006-2015": {"C": 1.99e-4, "m": -0.87, "B": 0}, "1992-2015": {"C": 3.41e-4, "m": -0.87, "B": 0}},
 "Process (pressure) vessels": {"unit": "per vessel-year", "size_basis": "largest inlet diameter",
    "2006-2015": {"C": 6.50e-4, "m": -0.66, "B": 0},
    # NOTE: IOGP 434-01 prints the instrument-connection equation for this table (editorial error);
    # the printed tabulation (total 9.8E-04) is used instead -> C≈9.8e-4, m fitted to the 1-3 mm band.
    "1992-2015": {"C": 9.8e-4, "m": -0.649, "B": 0, "flag": "IOGP equation misprint; derived from tabulated values"}},
 "Pumps: centrifugal": {"unit": "per pump-year", "2006-2015": {"C": 3.50e-3, "m": -1.35, "B": 0}, "1992-2015": {"C": 7.68e-3, "m": -1.35, "B": 0}},
 "Pumps: reciprocating": {"unit": "per pump-year", "1992-2015": {"C": 2.22e-3, "m": -0.41, "B": 0}},
 "Compressors: centrifugal": {"unit": "per compressor-year", "2006-2015": {"C": 5.80e-3, "m": -0.80, "B": 0}, "1992-2015": {"C": 6.27e-3, "m": -0.80, "B": 0}},
 "Compressors: reciprocating": {"unit": "per compressor-year", "2006-2015": {"C": 1.19e-2, "m": -0.78, "B": 0}, "1992-2015": {"C": 2.73e-2, "m": -0.78, "B": 0}},
 "Heat exchangers: S&T shell side HC": {"unit": "per exchanger-year", "2006-2015": {"C": 1.64e-3, "m": -0.72, "B": 0}, "1992-2015": {"C": 2.27e-3, "m": -0.72, "B": 0}},
 "Heat exchangers: S&T tube side HC": {"unit": "per exchanger-year", "2006-2015": {"C": 8.83e-4, "m": -0.53, "B": 0}, "1992-2015": {"C": 1.09e-3, "m": -0.53, "B": 0}},
 "Heat exchangers: plate": {"unit": "per exchanger-year", "2006-2015": {"C": 8.42e-3, "m": -0.99, "B": 0}, "1992-2015": {"C": 1.02e-2, "m": -0.99, "B": 0}},
 "Heat exchangers: air-cooled": {"unit": "per exchanger-year", "1992-2015": {"C": 1.34e-3, "m": -0.993, "B": 0}},
 "Filters": {"unit": "per filter-year", "2006-2015": {"C": 1.86e-3, "m": -0.988, "B": 0}, "1992-2015": {"C": 3.53e-3, "m": -0.988, "B": 0}},
 "Pig traps": {"unit": "per pig trap-year", "2006-2015": {"C": 2.80e-3, "m": -0.648, "B": 0}, "1992-2015": {"C": 3.63e-3, "m": -0.648, "B": 0}},
 "Flexible piping": {"unit": "per metre-year",
    "2006-2015": {"D": [0, 170, 508], "C": [1.59e-3, 9.70e-5, 1.82e-5], "m": [-0.748, -0.405, -0.176], "B": [0, 0, 0]},
    "1992-2015": {"D": [0, 170, 508], "C": [2.77e-3, 1.69e-4, 1.68e-5], "m": [-0.748, -0.405, -0.176], "B": [0, 0, 0]}},
 "Pressure vessels (other)": {"unit": "per vessel-year", "2006-2015": {"C": 4.09e-3, "m": -0.51, "B": 0}, "1992-2015": {"C": 4.38e-3, "m": -0.51, "B": 0}},
 "Degassers": {"unit": "per vessel-year", "1992-2015": {"C": 2.14e-3, "m": -0.474, "B": 0}},
 "Expanders": {"unit": "per equipment-year", "1992-2015": {"C": 3.88e-3, "m": -0.8, "B": 0}},
 "Xmas trees": {"unit": "per equipment-year", "2006-2015": {"C": 4.01e-4, "m": -0.822, "B": 0}, "1992-2015": {"C": 1.38e-3, "m": -0.822, "B": 0}},
 "Turbines": {"unit": "per equipment-year", "2006-2015": {"C": 1.02e-2, "m": -1.017, "B": 1.51e-4}, "1992-2015": {"C": 1.02e-2, "m": -1.017, "B": 1.51e-4}},
 "Pipeline ESDVs": {"unit": "per valve-year", "2006-2015": {"C": 6.63e-4, "m": -0.635, "B": 1.68e-5}, "1992-2015": {"C": 7.93e-4, "m": -0.635, "B": 2.01e-5}},
 "SSIV assemblies": {"unit": "per assembly-year", "2006-2015": {"C": 1.22e-3, "m": -0.635, "B": 3.10e-5}},
}

IOGP_BANDS = [(1, 3), (3, 10), (10, 50), (50, 150), (150, None)]   # mm

def _params(equipment, D, period):
    p = PROCESS[equipment].get(period) or PROCESS[equipment]["1992-2015"]
    if "D" not in p:
        return p["C"], p["m"], p["B"]
    xs = p["D"]
    if D >= xs[-1]:
        return p["C"][-1], p["m"][-1], p["B"][-1]
    i = max(1, bisect.bisect_right(xs, D))
    t = (D - xs[i-1]) / (xs[i] - xs[i-1])
    lerp = lambda a: a[i-1] + t * (a[i] - a[i-1])
    return lerp(p["C"]), lerp(p["m"]), lerp(p["B"])

def exceedance(equipment, D, d, period="2006-2015"):
    """Frequency of holes >= d mm for equipment of diameter D mm."""
    if d > D: return 0.0
    C, m, B = _params(equipment, D, period)
    return C * d ** m + B

def band_frequencies(equipment, D, bands=IOGP_BANDS, period="2006-2015"):
    """Frequency per hole-size band [(lo, hi)], hi=None means 'lo to full bore'."""
    out = []
    for lo, hi in bands:
        if lo > D: out.append(0.0); continue          # IOGP: a hole equal to full bore (d = D) belongs to the band starting at D
        f_hi = 0.0 if (hi is None or hi > D) else exceedance(equipment, D, hi, period)
        out.append(max(exceedance(equipment, D, lo, period) - f_hi, 0.0))
    return out

# ---------------- IOGP 434-04 -----------------------------------------------------------
ONSHORE_GAS_PIPELINE = [  # (min inch incl., max inch excl., per km-year)
    (0, 5, 4.1e-4), (5, 11, 2.6e-4), (11, 17, 1.3e-4), (17, 23, 9.1e-5), (23, 29, 5.9e-5),
    (29, 35, 2.0e-5), (35, 41, 1.6e-5), (41, 47, 3.3e-6), (47, 1e9, 8.6e-6)]
ONSHORE_OIL_PIPELINE = [
    (0, 8, 4.7e-4), (8, 12, 3.5e-4), (12, 16, 2.7e-4), (16, 24, 3.3e-4), (24, 30, 1.9e-4), (30, 1e9, 2.1e-4)]
PIPELINE_HOLE_DIST = {  # Table 2-2
    "onshore gas": {"Very small (<5 mm)": .55, "Small (5-20 mm)": .15, "Medium (20-80 mm)": .15, "Large (>80 mm)": .05, "Full rupture": .10},
    "onshore oil": {"Very small (<5 mm)": .15, "Small (5-20 mm)": .16, "Medium (20-80 mm)": .34, "Large (>80 mm)": .16, "Full rupture": .19},
    "offshore steel": {"Very small (<5 mm)": .70, "Small (5-20 mm)": .15, "Medium (20-80 mm)": .10, "Large (>80 mm)": .02, "Full rupture": .03},
}

def pipeline_frequency(dia_inch, length_km, fluid="gas"):
    table = ONSHORE_GAS_PIPELINE if fluid == "gas" else ONSHORE_OIL_PIPELINE
    rate = next(f for lo, hi, f in table if lo <= dia_inch < hi)
    total = rate * length_km
    dist = PIPELINE_HOLE_DIST[f"onshore {fluid}"]
    return total, {k: total * v for k, v in dist.items()}
