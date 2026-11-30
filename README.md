# QRA Report Automation Tool

Desktop application that turns a **DNV SAFETI 9** study into a complete **QRA / FERA report** in the company
format, following the Egyptian **EGPC PSM guidelines** (GL-008 QRA, GL-009 FERA, GL-010 ALARP).

* reads the SAFETI study file (`.psux`) directly and the SAFETI risk-ranking export
* builds the **full report from a previous report** of the same company format: cover, logos,
  header/footer, styles and standard text are kept; study identity, scope list, result tables and figures are
  replaced; sections outside the scope are removed; everything still to complete is **highlighted in yellow**
* **scope engine** (offline knowledge base, English + Arabic): understands facilities, equipment, fluids, hazards,
  receptors, quantities and standards in free scope text, infers what they imply (e.g. slug catcher → condensate →
  pool fire; village → public → 1E-4/yr criterion and F-N curve), decides the report sections, writes the scope list
  and objectives, and checks the scope against the SAFETI model and the inputs
* generates **all appendices A - G** with the company header (previous appendices as templates): A assumption
  register (model data added, study topics flagged), B isolatable sections, C parts count, D release frequency,
  E dispersion, F thermal radiation, G explosion
* computes leak frequencies (IOGP 434-01 / 434-04), LSIR, IRPA, PLL, building exceedance, major risk
  contributors, ALARP CBA (ICAF) and charts
* **QA checks** of model, inputs and report, each with its guideline reference
* **offline expert** (no cloud, no AI service, nothing leaves the PC):
  * **compliance review** of any report against EGPC-PSM-GL-008 / 009 / 010 (required sections and appendices,
    assumption register topics, reporting values, criteria, height of interest, weather, hole sizes, action plan,
    ALARP need from the computed risk, references used for the right purpose and in their current edition), with a
    compliance score
  * **draft results discussion, conclusions and recommendations** written from the results; recommendations come
    from a risk reduction measure knowledge base, driven by the major risk contributors and the exposed work groups,
    in hierarchy-of-control order, with an **action plan** (GL-008 clause 9); the conclusions section of the report is
    rewritten with this draft (highlighted in cyan for review)
  * **knowledge search** in English or Arabic over the guideline requirements, the reference library and the
    measures
* portable Windows EXE, works offline

> **Confidentiality:** study files (`.psux`, reports, Excel sheets, logos) are never stored in this repository.
> `.gitignore` excludes `*.psux`, `*.docx`, `*.xlsx`, `*.pdf`, `studies/` and `output/`.

## Download

Releases page → latest release → `QRA-Report-Tool.exe` (desktop application) and `qra-cli.exe` (command line).
To publish a new version: GitHub → *Releases* → *Draft a new release* → new tag (e.g. `v0.2.0`) → *Publish*;
the build workflow attaches the EXE files to the release automatically. Every push also produces the EXEs as an
artifact of the *Build Windows EXE* workflow run (Actions tab).

## The application

The window is a guided workflow: the step list shows what is done (green), needs attention (amber) or is still to
do (grey); each page starts with a short "what to do here" strip (hide it with *Hide tips*), and *Back / Next*
buttons walk through the steps. The Project page has a **study readiness** checklist; click a line to go to its page.
Double-click a QA finding to open the page where it is corrected.

| Step | What you do |
|---|---|
| 1 Project | study identity (title, client, document no., revision, date, signatures), logos, and the files: SAFETI `.psux`, risk-ranking export, **previous report** (company template), previous appendices, figures folder, output folder |
| 2 Scope | paste the scope of work → detected study types / hazards / facilities; tree of the report headings with include / exclude and the reason (editable) |
| 3 SAFETI model | runs, sections, weathers, effect levels, scenario table with filter |
| 4 Frequencies | sections (report name, description, basis, diameter, length) and parts count → live IOGP frequencies |
| 5 People risk | worker groups: location(s), manning, hours / day, days / year → LSIR / IRPA / PLL coloured by EGPC criteria, IRPA chart; a **Status** column per group says what is missing; a group can split its time over several locations (*Several locations…*); LSIR of each location from the risk export or typed by hand; building exceedance, ALARP measures and ICAF |
| 6 Report content | identity texts of the previous report and their new values; figure slots (auto-matched from the figures folder or assigned one by one, with preview); how each table is handled |
| 7 QA checks | findings with severity, item, message and guideline reference; check any existing report |
| 8 Expert review | guideline compliance checklist + score of the generated (or any) report; editable draft discussion / conclusions / recommendations and action plan; knowledge search (EN / AR) |
| 9 Generate | full report, appendices, report tables + charts, study data workbook; log and produced files |

When the `.psux` is selected, the tool also picks up the files next to it (risk ranking export, figures folder,
previous appendices folder) when the choice is unambiguous, and fills blank manning from the SAFETI populations.

IRPA of a worker group working at several locations: LSIR_eff = Σ (share of time × LSIR of the location), then
IRPA = LSIR_eff × hours/24 × days/365 and PLL = IRPA × manning (outdoor and indoor separately).

The project is saved as one file (`*.qraproj`); `python -m qra_tool project Study.qraproj` regenerates everything
without the window.

### Company template

Any finished report of the company (e.g. the latest QRA / FERA report in the required client format) is used as the
**company template**: its look (cover, header / footer, logos, styles, numbering, table formatting) and its
structure. Its study content is never kept as is: identity texts are replaced, results tables refilled, study
figures replaced or left as placeholders, and anything still belonging to the old study is highlighted.

* tables are filled **by reading their column headers** (e.g. `Indoor LSIR`, `IRPA OUTDOOR`, `Medium Leak`,
  `Pressure (barg)`, `Jet Fire`), so any column order works; columns the tool has no data for are reported
* captions above or below figures / tables are detected per document; headings may be numbered (`A.`, `II.`, `3.2`)
* appendices without their own template get the company look too (an empty "shell" of the template: page setup,
  header / footer and the template's table formatting)

### How the report is generated from a previous report

| Element of the previous report | Handling |
|---|---|
| header / footer / cover texts, dates, document number | replaced from the *Study identity* table |
| headings outside the scope (e.g. BLEVE, vent dispersion) | section removed |
| numbered list under *Scope of work* | rewritten from the sections table |
| tables recognised by caption: leak frequency, worst case, LSIR, IRPA, PLL, exceedance (level read from the caption), ignition sources | refilled with the new results, same formatting |
| result "tables" that are pictures in the template (e.g. an Excel screenshot of the IRPA table) | replaced by a Word table with the new results in the template's table style |
| study tables not computed (manning, information needs, valve rooms ...) | kept + yellow *REVIEW* note |
| study figures (contours, footprints, LSIR maps, FN curve, exceedance curves ...) | new image, or yellow *INSERT FIGURE* placeholder |
| pictures without caption | yellow *REVIEW* note |
| conclusions / recommendations section | rewritten with the expert draft (cyan highlight), unless disabled on the Expert page |
| paragraphs still containing words of the previous study | highlighted |
| table of contents, lists of figures / tables, page numbers | refreshed when Word opens the file |

## Command line

```bash
python -m qra_tool project Study.qraproj                                  # everything, from a saved project
python -m qra_tool init study.psux "Study Input.xlsx" --rrp IR_Ranking.xlsx  # Excel input workbook
python -m qra_tool run  study.psux "Study Input.xlsx" output --rrp IR_Ranking.xlsx --templates previous_appendices \
       --base-report previous_report.docx --report report_to_check.docx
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
| N01-N04 | section / RRP names consistent between model, inputs and risk export; N03 worker group not calculated (what is missing) | |
| N05 | worker group manning vs the persons of the SAFETI population of the same name | model consistency |
| F01 | sections with zero leak frequency | |
| R01-R03 | IRPA intolerable / ALARP (CBA required); building exceedance above criteria | GL-008 Annex E, GL-009 8.8.2.3, GL-010 |
| D01-D03 | report typos (e.g. `5.03E8`), forbidden words, report values not reproduced by SAFETI results | |
| V01 | revision comparison with the previous appendices | |
| X01-X07 | compliance review: sections, appendices, assumption register, reporting values, methodology & criteria, references, consistency with the results (ALARP) | GL-008 8.2 / 8.10 / 9, GL-009 8.2 / 8.9, GL-010 8.7 |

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
