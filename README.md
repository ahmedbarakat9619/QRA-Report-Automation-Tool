# QRA Report Automation Tool

Automates the reporting part of QRA / FERA studies made with **DNV SAFETI 9** and the Egyptian
**EGPC PSM guidelines** (GL-008 QRA, GL-009 FERA, GL-010 ALARP):

* reads the SAFETI study file (`.psux`) directly - no manual export of consequence results
* generates the consequence appendices (**E** dispersion, **F** thermal radiation, **G** explosion) in Word,
  in the company format (a previous appendix is used as template) or in a built-in SAFETI-like format
* computes the main-report tables: leak frequencies (IOGP 434-01 / 434-04), LSIR, IRPA, PLL, building
  exceedance, major risk contributors, ALARP cost-benefit (ICAF)
* runs **QA checks** on the model, the inputs and the Word report and lists every finding with its guideline reference
* portable Windows EXE (no installation)

> **Confidentiality:** study files (`.psux`, reports, Excel sheets) are never stored in this repository.
> `.gitignore` excludes `*.psux`, `*.docx`, `*.xlsx`, `*.pdf`, `studies/` and `output/`.

## Download the EXE

GitHub → **Actions** → *Build Windows EXE* → latest run → artifact **QRA-Report-Tool-windows**
(or the *Releases* page for tagged versions). It contains:

* `QRA-Report-Tool.exe` - desktop window
* `qra-cli.exe` - command line (for batch use)

## Workflow

1. **Select the SAFETI study** (`.psux`) and press **Create input workbook from model**.
   The workbook is pre-filled with the sections, pressures, diameters, lengths and risk ranking points of the model.
2. **Fill the input workbook** (`Study Input.xlsx`):

   | Sheet | What to fill |
   |---|---|
   | Settings | project title, IOGP period (2006-2015 / 1992-2015), *forbidden words* (names of previous projects) |
   | Sections | report name of each SAFETI section (e.g. `MLA-1` → `IS-1 (MLA-1)`), description, include in appendices, frequency basis (pipeline / process / both / none), nominal diameter and length |
   | PartsCount | process equipment per section - IOGP 434-01 equipment type, size [mm], count (or length [m] for pipes) |
   | Workers | work group, RRP name in SAFETI, manning, hours/day, days/year, worker/public |
   | RRPs | building type of each RRP (onsite building / control building / accommodation / public residential) |
   | RRM | risk reduction measures for the ALARP CBA: cost, lifetime, PLL before/after |

3. Optional inputs:
   * **Risk ranking export** - SAFETI *Reports → Risk ranking points* exported to Excel (LSIR per RRP, effect-level
     exceedance, scenario contributions)
   * **Templates folder** - appendices of a previous study/revision (`APPENDIX E ...docx`, `APPENDIX F ...`, `APPENDIX G ...`).
     Their header, footer, logos and table style are kept; their values are used for the revision comparison.
   * **Report to check** - the Word report (typos, values vs SAFETI results)
4. Press **Generate**. The output folder contains:

   | File | Content |
   |---|---|
   | `APPENDIX E/F/G - ....docx` | consequence appendices |
   | `Report Tables.docx` | worst case, leak frequency, LSIR, IRPA, PLL, exceedance, major contributors, ICAF |
   | `Study Data.xlsx` | all extracted data + **QA findings** sheet |

Command line equivalent:

```bash
python -m qra_tool init  study.psux "Study Input.xlsx" --rrp IR_Ranking.xlsx
python -m qra_tool run   study.psux "Study Input.xlsx" output --rrp IR_Ranking.xlsx --templates previous_appendices --report report.docx
```

## What is read from the `.psux`

A `.psux` is a ZIP package: `Content/Main` (XML model, SI units, only non-default values),
`RiskObjectInfoPersistence` (SQLite store of binary result objects keyed by the XML element key; decoded by
`qra_tool/safeti/blob.py`) and `Content/Database` (SQL Server backup of the SAFETI Data Provider).

| Result | Source | Equal to SAFETI report? |
|---|---|---|
| Discharge rate / duration, hole size, P, T | model + discharge results | yes |
| Flame length, SEP, fireball diameter | jet fire / fireball results | yes |
| Explosion (distance, diameter, mass, ignition time / source, centres) | late explosion results | yes (Appendix G reproduced row by row) |
| Max flash fire distance, height, time | dispersion results | yes |
| Radiation distances | radiation ellipse effect zone (max downwind extent) | conservative vs SAFETI "at height of interest" value |
| Dispersion distances (UFL / LFL / LFL fraction) | side-view cloud envelope (any height) | conservative vs SAFETI "at height of interest" value |

SAFETI computes the *at height of interest* values only when its report is generated (they are not stored in
the study file); the appendix notes state the definition used.

## QA checks

| Id | Check | Reference |
|---|---|---|
| W01-W03 | ≥ 2 weather categories; weather name vs actual wind speed / stability | GL-008 8.6.3 |
| L01-L02 | radiation (1.6, 4.7, 6.3, 12.5, 37.5 kW/m²) and overpressure levels required for reporting | GL-008 8.4.2, GL-009 8.4.5 |
| H01 | hole size inside its category (1-10 / 10-50 / 50-150 / >150 mm) | GL-008 8.3 |
| S01-S02 | sections with identical inputs give identical results | model consistency |
| M01-M02 | runs with SAFETI warnings / without discharge results | |
| N01-N04 | section / RRP names consistent between model, inputs and risk export | |
| F01 | sections with zero leak frequency | |
| R01-R03 | IRPA intolerable / ALARP (CBA required); building exceedance above criteria | GL-008 Annex E, GL-009 8.8.2.3, GL-010 |
| D01-D03 | report typos (e.g. `5.03E8`), forbidden words, report values not reproduced by SAFETI results | |
| V01 | revision comparison with the previous appendices | |

## IOGP frequency library

`qra_tool/data/iogp.py` implements IOGP 434-01 (2019, rev 1.1) as the published correlations
`F(d) = C·d^m + B` (all 24 equipment types, both data periods) and IOGP 434-04 (2019) onshore pipeline
frequencies and hole-size distributions. `tests/test_iogp.py` checks 77 printed table values (≤ 5 %, the
rounding of the printed tables). Note: the IOGP 434-01 1992-2015 vessel table prints the instrument-connection
equation (editorial error); the tabulated values are used.

## Development

```bash
pip install -r requirements.txt pytest
python -m pytest                                   # unit tests
QRA_TEST_PSUX=path/study.psux QRA_TEST_RRP=path/IR_Ranking.xlsx python -m pytest   # + end-to-end on a local study
```

Package layout: `safeti/` (psux reader, blob decoder, risk-ranking export parser), `data/` (IOGP),
`risk/` (criteria, IRPA/PLL, ALARP), `report/` (Word, appendices, tables), `validation.py`, `inputs.py`,
`pipeline.py`, `cli.py`, `gui.py`.
