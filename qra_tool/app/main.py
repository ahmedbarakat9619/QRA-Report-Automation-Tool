"""QRA Report Tool - desktop application (PySide6)."""
import os
import sys
import tempfile

from PySide6.QtCore import Qt, QThreadPool, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont
from PySide6.QtWidgets import (QApplication, QComboBox, QFileDialog, QFormLayout, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMessageBox, QPlainTextEdit,
                               QProgressBar, QScrollArea, QStackedWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout,
                               QWidget, QCheckBox, QSplitter, QTableWidget, QTableWidgetItem, QHeaderView,
                               QAbstractItemView)

from .. import __version__
from ..data import iogp
from ..project import Project, PROFILE_FIELDS
from .. import scope as SC
from .style import QSS, SEV_COLORS, CRITERIA_COLORS
from .widgets import (card, button, stat, FilePicker, EditableTable, readonly_table, fill_readonly, ImagePreview, Worker)

PAGES = [
    ('Project', 'Study identity, logos and the files of the study'),
    ('Scope', 'Scope of work, hazards in the model and the sections the report must contain'),
    ('SAFETI model', 'What was read from the .psux study file'),
    ('Frequencies', 'Isolatable sections, parts count and IOGP release frequencies'),
    ('People risk', 'Worker groups, LSIR / IRPA / PLL, building exceedance and ALARP'),
    ('Report content', 'Identity replacements, figures and tables of the report'),
    ('QA checks', 'Automatic checks against EGPC guidelines, model consistency and the report'),
    ('Expert review', 'Guideline compliance review, draft conclusions / recommendations and the knowledge base'),
    ('Generate', 'Produce the report, appendices, tables and the study data workbook'),
]
SEC_COLS = [('psux_name', 'SAFETI name', 'ro', None), ('report_name', 'Report name', 'text', None),
            ('description', 'Description', 'text', None), ('include', 'In appendices', 'check', None),
            ('basis', 'Frequency basis', 'combo', ['pipeline', 'process', 'both', 'none']),
            ('fluid', 'Fluid', 'combo', ['gas', 'oil']), ('diameter_inch', 'Diameter [in]', 'number', None),
            ('length_km', 'Length [km]', 'number', None)]
WORKER_COLS_BASE = [('work_group', 'Work group', 'text', None)]
POPULATION = ['worker', 'public']
BUILDING_TYPES = ['onsite building', 'control building', 'accommodation', 'public residential']


def scroll(widget):
    s = QScrollArea()
    s.setWidgetResizable(True)
    s.setWidget(widget)
    return s


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle(f'QRA Report Tool {__version__}')
        self.resize(1360, 860)
        self.project = Project()
        self.R = None
        self.report_info = None
        self.pool = QThreadPool.globalInstance()
        self.tmp = tempfile.mkdtemp(prefix='qra_tool_')
        self._busy = 0
        self._build()
        self.recalc_timer = QTimer(self, singleShot=True, interval=700, timeout=self.recompute)
        self.statusBar().showMessage('New project - start with the study files on the Project page')

    # ================================================================ layout
    def _build(self):
        root = QWidget()
        h = QHBoxLayout(root)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        side = QWidget()
        side.setObjectName('sidebar')
        side.setFixedWidth(230)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 12)
        b = QLabel('QRA Report Tool')
        b.setObjectName('brand')
        s = QLabel('SAFETI → company report · EGPC PSM')
        s.setObjectName('brandsub')
        sl.addWidget(b)
        sl.addWidget(s)
        self.nav = QListWidget()
        self.nav.setObjectName('nav')
        for i, (name, _) in enumerate(PAGES, 1):
            QListWidgetItem(f'{i}   {name}', self.nav)
        sl.addWidget(self.nav, 1)
        ver = QLabel(f'v{__version__}')
        ver.setObjectName('brandsub')
        sl.addWidget(ver)
        h.addWidget(side)

        content = QWidget()
        content.setObjectName('content')
        cl = QVBoxLayout(content)
        cl.setContentsMargins(26, 18, 26, 12)
        top = QHBoxLayout()
        tl = QVBoxLayout()
        self.title = QLabel()
        self.title.setObjectName('pagetitle')
        self.subtitle = QLabel()
        self.subtitle.setObjectName('pagesub')
        tl.addWidget(self.title)
        tl.addWidget(self.subtitle)
        top.addLayout(tl, 1)
        self.busy = QProgressBar()
        self.busy.setRange(0, 0)
        self.busy.setFixedWidth(120)
        self.busy.hide()
        top.addWidget(self.busy)
        top.addWidget(button('Open project', slot=self.open_project))
        top.addWidget(button('Save project', primary=True, slot=self.save_project))
        cl.addLayout(top)
        self.stack = QStackedWidget()
        cl.addWidget(self.stack, 1)
        h.addWidget(content, 1)
        self.setCentralWidget(root)

        for fn in (self._page_project, self._page_scope, self._page_model, self._page_freq, self._page_people,
                   self._page_report, self._page_qa, self._page_expert, self._page_generate):
            self.stack.addWidget(fn())
        self.nav.currentRowChanged.connect(self._goto)
        self.nav.setCurrentRow(0)

    def _goto(self, i):
        self.collect()
        self.stack.setCurrentIndex(i)
        self.title.setText(PAGES[i][0])
        self.subtitle.setText(PAGES[i][1])

    def _page(self):
        w = QWidget()
        lay = QVBoxLayout(w)
        lay.setContentsMargins(0, 10, 6, 10)
        lay.setSpacing(14)
        return w, lay

    # ================================================================ 1. project
    def _page_project(self):
        w, lay = self._page()
        row = QHBoxLayout()
        c, cl = card('Study identity', 'Used in the report and appendix headers, cover and file names.')
        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignRight)
        self.profile_edits = {}
        for key, label in PROFILE_FIELDS:
            e = QLineEdit()
            self.profile_edits[key] = e
            form.addRow(label, e)
        cl.addLayout(form)
        row.addWidget(c, 3)
        c2, cl2 = card('Logos', 'Used for appendices built without a company template.')
        self.logo_pickers, self.logo_previews = {}, {}
        for key, label in (('client_logo', 'Client logo'), ('consultant_logo', 'Consultant logo')):
            cl2.addWidget(QLabel(label))
            fp = FilePicker('file', 'Images (*.png *.jpg *.jpeg *.bmp)')
            pv = ImagePreview(200, 80)
            fp.changed.connect(lambda p, pv=pv: pv.show_image(p))
            self.logo_pickers[key], self.logo_previews[key] = fp, pv
            cl2.addWidget(fp)
            cl2.addWidget(pv)
        cl2.addStretch()
        row.addWidget(c2, 2)
        lay.addLayout(row)

        c3, cl3 = card('Study files', 'Only the SAFETI study is required; every other file adds more to the outputs.')
        g = QGridLayout()
        self.path_pickers = {}
        spec = [('psux', 'SAFETI study (.psux)', 'file', 'SAFETI (*.psux)'),
                ('rrp_export', 'Risk ranking export (.xlsx)', 'file', 'Excel (*.xlsx)'),
                ('base_report', 'Company template report (.docx) - look + structure', 'file', 'Word (*.docx)'),
                ('appendix_templates', 'Previous appendices folder', 'dir', ''),
                ('figures_dir', 'Figures folder (SAFETI images)', 'dir', ''),
                ('output_dir', 'Output folder', 'dir', '')]
        for i, (key, label, mode, flt) in enumerate(spec):
            g.addWidget(QLabel(label), i, 0)
            fp = FilePicker(mode, flt)
            fp.changed.connect(lambda p, k=key: self._path_changed(k, p))
            self.path_pickers[key] = fp
            g.addWidget(fp, i, 1)
        cl3.addLayout(g)
        bl = QHBoxLayout()
        bl.addWidget(button('Import inputs from Excel workbook…', slot=self.import_excel))
        bl.addStretch()
        cl3.addLayout(bl)
        lay.addWidget(c3)
        lay.addStretch()
        return scroll(w)

    def _path_changed(self, key, p):
        self.project.paths[key] = p
        if key == 'psux' and p:
            self.load_model()
        elif key == 'rrp_export' and p:
            self.recompute()
        elif key == 'base_report' and p:
            self.load_report_template()
        elif key == 'figures_dir':
            self.auto_figures()

    # ================================================================ 2. scope
    def _page_scope(self):
        w, lay = self._page()
        row = QHBoxLayout()
        c, cl = card('Scope of work', 'Write or paste the scope in your own words - English or Arabic (RFQ text, '
                                      'kick-off notes, e-mail). The engine understands facilities, equipment, fluids, '
                                      'hazards, receptors, quantities and standards and adjusts the report.')
        self.scope_text = QPlainTextEdit()
        self.scope_text.setMinimumHeight(200)
        self.scope_text.setPlaceholderText('e.g. Risk studies for the new gas receiving facility: 24" export line, slug '
                                           'catcher, metering skid and flare; impact on the control building and the '
                                           'nearby village.  /  دراسة مخاطر لخط غاز 36 بوصة بطول 18 كم وثلاث غرف محابس')
        cl.addWidget(self.scope_text)
        hl = QHBoxLayout()
        hl.addWidget(QLabel('Study type'))
        self.study_type = QComboBox()
        self.study_type.addItems(['Auto (from the scope)'] + SC.STUDY_TYPES)
        hl.addWidget(self.study_type)
        hl.addStretch()
        hl.addWidget(button('Understand scope', primary=True, slot=self.analyse_scope))
        cl.addLayout(hl)
        row.addWidget(c, 1)
        c2, cl2 = card('What the engine understood', 'Green = stated, blue = in the SAFETI model, purple = inferred '
                                                     '(hover for the reasoning), grey = weak evidence.')
        self.understood = QTreeWidget()
        self.understood.setHeaderLabels(['Concept', 'Basis'])
        self.understood.header().setSectionResizeMode(0, QHeaderView.ResizeToContents)
        self.understood.setMinimumHeight(260)
        cl2.addWidget(self.understood)
        self.quant_label = QLabel('')
        self.quant_label.setObjectName('hint')
        self.quant_label.setWordWrap(True)
        cl2.addWidget(self.quant_label)
        row.addWidget(c2, 1)
        lay.addLayout(row)

        c3, cl3 = card('Report sections', 'Headings of the previous report with the engine decision and its reason. '
                                          'Untick / tick to override.')
        self.sections_tree = QTreeWidget()
        self.sections_tree.setHeaderLabels(['Heading', 'Reason'])
        self.sections_tree.setMinimumHeight(330)
        self.sections_tree.header().setSectionResizeMode(0, QHeaderView.Stretch)
        cl3.addWidget(self.sections_tree)
        lay.addWidget(c3)

        row2 = QHBoxLayout()
        c4, cl4 = card('Generated text', 'Scope paragraph (preview) and the objectives written into the report - '
                                         'edit freely, one objective per line.')
        self.scope_preview = QLabel('—')
        self.scope_preview.setWordWrap(True)
        cl4.addWidget(self.scope_preview)
        self.objectives_edit = QPlainTextEdit()
        self.objectives_edit.setMinimumHeight(150)
        cl4.addWidget(self.objectives_edit)
        self.rewrite_obj = QCheckBox('Rewrite the Objectives list of the report with this text')
        self.rewrite_obj.setChecked(True)
        cl4.addWidget(self.rewrite_obj)
        row2.addWidget(c4, 1)
        c5, cl5 = card('Scope vs SAFETI model and inputs', 'Contradictions between what the scope says and what was '
                                                           'modelled or entered.')
        self.scope_checks = QListWidget()
        self.scope_checks.setWordWrap(True)
        self.scope_checks.setMinimumHeight(150)
        cl5.addWidget(self.scope_checks)
        cl5.addWidget(button('Apply suggestions (section descriptions, building types, public / worker)',
                             slot=self.apply_scope_suggestions))
        row2.addWidget(c5, 1)
        lay.addLayout(row2)
        return scroll(w)

    STATUS_COLORS = {'stated': '#2E7D32', 'model': '#1565C0', 'inferred': '#6A1B9A', 'possible': '#9AA7B4'}
    STATUS_TEXT = {'stated': 'stated in the scope', 'model': 'found in the SAFETI model', 'inferred': 'inferred',
                   'possible': 'weak evidence'}

    def analyse_scope(self):
        from ..knowledge.engine import scope_text, objectives, check_against_model
        from ..validation import Finding
        self.collect()
        P = self.R.P if self.R else None
        U = SC.understand_project(self.project, P)
        # understood concepts
        self.understood.clear()
        for cat, facts in U.by_category().items():
            top = QTreeWidgetItem([cat, ''])
            f0 = top.font(0)
            f0.setBold(True)
            top.setFont(0, f0)
            self.understood.addTopLevelItem(top)
            for f in facts:
                basis = self.STATUS_TEXT[f.status] + (': "' + '", "'.join(dict.fromkeys(f.evidence[:3])) + '"'
                                                      if f.evidence else '')
                it = QTreeWidgetItem([f.label, basis])
                it.setForeground(0, QColor(self.STATUS_COLORS[f.status]))
                tip = '\n'.join(['Evidence: ' + ', '.join(dict.fromkeys(f.evidence))] if f.evidence else []) + \
                    ('\n' if f.evidence and f.reasons else '') + '\n'.join('Because ' + r for r in f.reasons)
                it.setToolTip(0, tip)
                it.setToolTip(1, tip)
                top.addChild(it)
        self.understood.expandAll()
        q = U.quantities
        parts = [f'Study type: <b>{U.study_type}</b>']
        if q['diameters_in']:
            parts.append('diameters ' + ', '.join(f'{d:g}"' for d in q['diameters_in']))
        if q['lengths_km']:
            parts.append('lengths ' + ', '.join(f'{x:g} km' for x in q['lengths_km']))
        if q['pressures_barg']:
            parts.append('pressures ' + ', '.join(f'{x:g} barg' for x in q['pressures_barg']))
        if q['counts']:
            parts.append(', '.join(f'{n} × {k}' for k, n in q['counts'].items()))
        if q['h2s']:
            parts.append('H2S ' + ', '.join(q['h2s']))
        if q['design_life_years']:
            parts.append(f"design life {q['design_life_years']} years")
        self.quant_label.setText(' · '.join(parts))
        self.quant_label.setTextFormat(Qt.RichText)
        # report sections
        if self.report_info:
            names = [s['psux_name'] for s in self.project.sections] + [s['report_name'] for s in self.project.sections]
            rec = SC.recommend_sections(self.report_info['outline'], U, names)
            self.project.report['sections'] = {r['text']: r['include'] for r in rec}
            self._fill_sections_tree(rec)
        # generated text
        sc = scope_text(U, self.project.sections, self.project.profile.get('project_title', ''))
        items = SC.scope_items_from_sections(self.project.sections)
        self.scope_preview.setText('<b>Scope of work</b><br>' + ' '.join(sc) + '<ol>' + ''.join(f'<li>{i}</li>' for i in items)
                                   + '</ol><b>Objectives</b>')
        self.scope_preview.setTextFormat(Qt.RichText)
        gen = '\n'.join(objectives(U))
        cur = self.objectives_edit.toPlainText().strip()
        if not cur or cur == getattr(self, '_generated_objectives', None):   # never overwrite the engineer's edits
            self.objectives_edit.setPlainText(gen)
        self._generated_objectives = gen
        # cross checks
        self.scope_checks.clear()
        inp = self.project.inputs()
        for f in check_against_model(U, P, inp['sections'], self.project.workers, inp['rrp_types'], inp['rrm'], Finding=Finding):
            it = QListWidgetItem(f'{f.severity}  {f.item}: {f.message}')
            it.setBackground(QColor(SEV_COLORS.get(f.severity, '#FFFFFF')))
            self.scope_checks.addItem(it)
        if not self.scope_checks.count():
            self.scope_checks.addItem('No contradiction found.')
        removed = sum(1 for v in self.project.report.get('sections', {}).values() if v is False)
        self.statusBar().showMessage(f'Scope understood: {len(U.facts)} concepts, study type {U.study_type}, '
                                     f'{removed} report sections removed')

    def apply_scope_suggestions(self):
        from ..knowledge.engine import describe_tag, classify_rrp
        self.collect()
        n = 0
        for s in self.project.sections:
            if not s.get('description'):
                d = describe_tag(s.get('psux_name', ''))
                if d:
                    s['description'] = (f'{float(s["diameter_inch"]):.0f}” ' if s.get('diameter_inch') else '') + d
                    n += 1
        for w in self.project.workers:
            btype, pop = classify_rrp(w.get('rrp') or w.get('work_group') or '')
            if pop == 'public' and w.get('population') != 'public':
                w['population'] = 'public'
                n += 1
        for r in list(self.project.rrp_types):
            btype, _ = classify_rrp(r)
            if btype != 'onsite building' and self.project.rrp_types[r] != btype:
                self.project.rrp_types[r] = btype
                n += 1
        self.populate()
        self.recompute()
        self.statusBar().showMessage(f'{n} suggestions applied')

    def _fill_sections_tree(self, rec):
        self.sections_tree.clear()
        stack = []
        for r in rec:
            it = QTreeWidgetItem([r['text'], r.get('reason', '')])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(0, Qt.Checked if r['include'] else Qt.Unchecked)
            if not r['include']:
                it.setForeground(0, QColor('#B03A2E'))
            while stack and stack[-1][0] >= r['level']:
                stack.pop()
            (stack[-1][1].addChild(it) if stack else self.sections_tree.addTopLevelItem(it))
            stack.append((r['level'], it))
        self.sections_tree.expandAll()

    # ================================================================ 3. model
    def _page_model(self):
        w, lay = self._page()
        self.stats_row = QHBoxLayout()
        self.stat_widgets = {}
        for k in ('Consequence runs', 'Sections', 'Weathers', 'Explosion results', 'Fireball results'):
            s = stat('—', k)
            self.stat_widgets[k] = s
            self.stats_row.addWidget(s)
        lay.addLayout(self.stats_row)
        c, cl = card('Weather and effect levels')
        self.weather_table = readonly_table(['Weather', 'Wind speed [m/s]', 'Stability'], [])
        self.weather_table.setMaximumHeight(120)
        cl.addWidget(self.weather_table)
        self.levels_label = QLabel('—')
        self.levels_label.setObjectName('hint')
        cl.addWidget(self.levels_label)
        lay.addWidget(c)
        c2, cl2 = card('Scenarios', 'Discharge and jet fire results of every consequence run (scenario x weather).')
        self.scen_filter = QLineEdit()
        self.scen_filter.setPlaceholderText('Filter (section, scenario, weather)…')
        self.scen_filter.textChanged.connect(self._filter_scenarios)
        cl2.addWidget(self.scen_filter)
        self.scen_table = readonly_table([], [])
        self.scen_table.setMinimumHeight(380)
        cl2.addWidget(self.scen_table)
        lay.addWidget(c2)
        return scroll(w)

    def _filter_scenarios(self, text):
        t = text.lower()
        for i in range(self.scen_table.rowCount()):
            row = ' '.join(self.scen_table.item(i, j).text() for j in range(min(4, self.scen_table.columnCount()))
                           if self.scen_table.item(i, j)).lower()
            self.scen_table.setRowHidden(i, bool(t) and t not in row)

    # ================================================================ 4. frequencies
    def _page_freq(self):
        w, lay = self._page()
        c, cl = card('Isolatable sections', 'Report name and description are used in all tables, appendices and the '
                                            'scope list. Frequency basis: pipeline = IOGP 434-04 (diameter, length), '
                                            'process = parts count below (IOGP 434-01).')
        self.sec_table = EditableTable(SEC_COLS)
        self.sec_table.setMinimumHeight(260)
        self.sec_table.edited.connect(self.schedule_recompute)
        cl.addWidget(self.sec_table)
        lay.addWidget(c)
        c2, cl2 = card('Parts count (IOGP 434-01)', 'Count of each equipment item per section; for pipes enter the '
                                                    'length in metres.')
        hl = QHBoxLayout()
        hl.addWidget(QLabel('IOGP data period'))
        self.iogp_period = QComboBox()
        self.iogp_period.addItems(['2006-2015', '1992-2015'])
        self.iogp_period.currentTextChanged.connect(self.schedule_recompute)
        hl.addWidget(self.iogp_period)
        hl.addStretch()
        hl.addWidget(button('Add item', slot=lambda: self.parts_table.add_row({})))
        hl.addWidget(button('Remove selected', slot=lambda: self.parts_table.remove_selected()))
        cl2.addLayout(hl)
        self.parts_table = EditableTable([
            ('section', 'Section', 'combo', lambda: [s['report_name'] for s in self.project.sections]),
            ('equipment', 'Equipment type', 'combo', list(iogp.PROCESS)),
            ('size_mm', 'Size [mm]', 'number', None), ('count', 'Count / length [m]', 'number', None)])
        self.parts_table.setMinimumHeight(200)
        self.parts_table.edited.connect(self.schedule_recompute)
        cl2.addWidget(self.parts_table)
        lay.addWidget(c2)
        c3, cl3 = card('Release frequency per section [per year]')
        self.leak_table = readonly_table([], [])
        self.leak_table.setMinimumHeight(260)
        cl3.addWidget(self.leak_table)
        lay.addWidget(c3)
        return scroll(w)

    # ================================================================ 5. people
    def _page_people(self):
        w, lay = self._page()
        c, cl = card('Worker groups', 'Each group is linked to a risk ranking point of the SAFETI risk export.')
        hl = QHBoxLayout()
        hl.addStretch()
        hl.addWidget(button('Add group', slot=lambda: self.workers_table.add_row({'population': 'worker'})))
        hl.addWidget(button('Remove selected', slot=lambda: self.workers_table.remove_selected()))
        cl.addLayout(hl)
        self.workers_table = EditableTable([
            ('work_group', 'Work group (report name)', 'text', None),
            ('rrp', 'Risk ranking point', 'combo', lambda: list(self.R.rrp) if self.R and self.R.rrp else []),
            ('manning', 'Manning', 'number', None), ('hours_per_day', 'Hours / day', 'number', None),
            ('days_per_year', 'Days / year', 'number', None), ('population', 'Population', 'combo', POPULATION)])
        self.workers_table.setMinimumHeight(220)
        self.workers_table.edited.connect(self.schedule_recompute)
        cl.addWidget(self.workers_table)
        lay.addWidget(c)
        row = QHBoxLayout()
        c2, cl2 = card('LSIR / IRPA / PLL', 'Colours: red intolerable, yellow ALARP, green broadly acceptable.')
        self.people_table = readonly_table([], [])
        self.people_table.setMinimumHeight(260)
        cl2.addWidget(self.people_table)
        row.addWidget(c2, 3)
        c3, cl3 = card('IRPA chart')
        self.irpa_img = ImagePreview(430, 260)
        cl3.addWidget(self.irpa_img)
        row.addWidget(c3, 2)
        lay.addLayout(row)
        c4, cl4 = card('Building exceedance (FERA)', 'Building type of each RRP sets the criterion (GL-009 8.8.2.3).')
        self.rrp_types_table = EditableTable([('rrp', 'Risk ranking point', 'ro', None),
                                              ('type', 'Building type', 'combo', BUILDING_TYPES)])
        self.rrp_types_table.setMaximumHeight(200)
        self.rrp_types_table.edited.connect(self.schedule_recompute)
        cl4.addWidget(self.rrp_types_table)
        self.exceed_table = readonly_table([], [])
        self.exceed_table.setMinimumHeight(220)
        cl4.addWidget(self.exceed_table)
        lay.addWidget(c4)
        c5, cl5 = card('ALARP - cost benefit analysis (GL-010)', 'ICAF = C / (L x ΔPLL)')
        hl5 = QHBoxLayout()
        hl5.addStretch()
        hl5.addWidget(button('Add measure', slot=lambda: self.rrm_table.add_row({})))
        hl5.addWidget(button('Remove selected', slot=lambda: self.rrm_table.remove_selected()))
        cl5.addLayout(hl5)
        self.rrm_table = EditableTable([('measure', 'Risk reduction measure', 'text', None),
                                        ('cost_usd', 'Cost [US$]', 'number', None),
                                        ('lifetime_years', 'Lifetime [yr]', 'number', None),
                                        ('pll_before', 'PLL before', 'number', None), ('pll_after', 'PLL after', 'number', None)])
        self.rrm_table.setMaximumHeight(170)
        self.rrm_table.edited.connect(self.schedule_recompute)
        cl5.addWidget(self.rrm_table)
        self.cba_table = readonly_table([], [])
        self.cba_table.setMaximumHeight(170)
        cl5.addWidget(self.cba_table)
        lay.addWidget(c5)
        return scroll(w)

    # ================================================================ 6. report content
    def _page_report(self):
        w, lay = self._page()
        c, cl = card('Study identity in the previous report',
                     'Texts of the previous study (header title, cover lines, dates, document number) and their new '
                     'value. Leave "New text" empty to keep a text.')
        hl = QHBoxLayout()
        hl.addStretch()
        hl.addWidget(button('Add row', slot=lambda: self.replace_table.add_row({})))
        hl.addWidget(button('Remove selected', slot=lambda: self.replace_table.remove_selected()))
        cl.addLayout(hl)
        self.replace_table = EditableTable([('kind', 'Where', 'ro', None), ('old', 'Text in previous report', 'text', None),
                                            ('new', 'New text', 'text', None)])
        self.replace_table.setMinimumHeight(240)
        cl.addWidget(self.replace_table)
        f = QFormLayout()
        self.old_terms = QLineEdit()
        self.old_terms.setPlaceholderText('e.g. names of the previous project, site, client - paragraphs still containing them are highlighted')
        f.addRow('Words of the previous study', self.old_terms)
        cl.addLayout(f)
        lay.addWidget(c)

        c2, cl2 = card('Figures', 'Study figures of the previous report (contours, curves, layouts). Assign the new '
                                  'SAFETI images; figures without an image get a highlighted placeholder.')
        hl2 = QHBoxLayout()
        hl2.addWidget(button('Auto-match from figures folder', slot=self.auto_figures))
        hl2.addWidget(button('Assign image to selected…', primary=True, slot=self.assign_figure))
        hl2.addWidget(button('Clear selected', slot=self.clear_figure))
        hl2.addStretch()
        cl2.addLayout(hl2)
        split = QSplitter()
        self.fig_table = QTableWidget(0, 3)
        self.fig_table.setHorizontalHeaderLabels(['Figure', 'Kind', 'Image'])
        self.fig_table.verticalHeader().setVisible(False)
        self.fig_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.fig_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.fig_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.fig_table.itemSelectionChanged.connect(self._fig_selected)
        self.fig_table.setMinimumHeight(320)
        split.addWidget(self.fig_table)
        self.fig_preview = ImagePreview(360, 260)
        split.addWidget(self.fig_preview)
        cl2.addWidget(split)
        lay.addWidget(c2)

        c3, cl3 = card('Tables', 'How each table of the previous report is handled.')
        self.tables_table = readonly_table(['Table', 'Handling'], [])
        self.tables_table.setMinimumHeight(260)
        cl3.addWidget(self.tables_table)
        lay.addWidget(c3)
        return scroll(w)

    def _fill_figures(self):
        figs = (self.report_info or {}).get('figures', [])
        assigned = self.project.report.get('figures', {})
        self.fig_table.setRowCount(len(figs))
        for i, f in enumerate(figs):
            items = [f['text'], 'study (replace)' if f['kind'] == 'study' else 'standard (kept)',
                     os.path.basename(assigned.get(f['text'], '')) if assigned.get(f['text']) else
                     ('— placeholder —' if f['kind'] == 'study' else '')]
            for j, t in enumerate(items):
                it = QTableWidgetItem(t)
                if f['kind'] == 'study':
                    it.setBackground(QColor('#E2F0D9' if assigned.get(f['text']) else '#FFF7DB'))
                self.fig_table.setItem(i, j, it)
        self.fig_table.resizeColumnToContents(1)

    def _selected_figure(self):
        rows = {ix.row() for ix in self.fig_table.selectedIndexes()}
        figs = (self.report_info or {}).get('figures', [])
        return [figs[r] for r in sorted(rows) if r < len(figs)]

    def _fig_selected(self):
        sel = self._selected_figure()
        self.fig_preview.show_image(self.project.report.get('figures', {}).get(sel[0]['text']) if sel else None)

    def assign_figure(self):
        sel = self._selected_figure()
        if not sel:
            return QMessageBox.information(self, 'Figures', 'Select a figure first.')
        start = self.project.paths.get('figures_dir') or ''
        p, _ = QFileDialog.getOpenFileName(self, f"Image for {sel[0]['text']}", start,
                                           'Images (*.png *.jpg *.jpeg *.bmp *.tif *.tiff)')
        if p:
            for f in sel:
                self.project.report.setdefault('figures', {})[f['text']] = p
            self._fill_figures()
            self.fig_preview.show_image(p)

    def clear_figure(self):
        for f in self._selected_figure():
            self.project.report.get('figures', {}).pop(f['text'], None)
        self._fill_figures()

    def auto_figures(self):
        from ..pipeline import auto_match_figures
        if not self.report_info:
            return
        slots = [f for f in self.report_info['figures'] if f['kind'] == 'study']
        found = auto_match_figures(slots, self.project.paths.get('figures_dir'))
        self.project.report.setdefault('figures', {}).update(found)
        self._fill_figures()
        self.statusBar().showMessage(f'{len(found)} figures matched from the figures folder')

    # ================================================================ 7. QA
    def _page_qa(self):
        w, lay = self._page()
        row = QHBoxLayout()
        self.qa_stats = {}
        for k in ('ERROR', 'WARNING', 'INFO'):
            s = stat(0, {'ERROR': 'Errors', 'WARNING': 'Warnings', 'INFO': 'Information'}[k])
            self.qa_stats[k] = s
            row.addWidget(s)
        lay.addLayout(row)
        c, cl = card('Findings', 'Each finding gives the item, the issue and the guideline reference.')
        hl = QHBoxLayout()
        self.qa_filter = QComboBox()
        self.qa_filter.addItems(['All', 'ERROR', 'WARNING', 'INFO'])
        self.qa_filter.currentTextChanged.connect(self._fill_qa)
        hl.addWidget(QLabel('Show'))
        hl.addWidget(self.qa_filter)
        hl.addStretch()
        self.check_doc = FilePicker('file', 'Word (*.docx)', 'Optional: an existing report to check')
        hl.addWidget(self.check_doc, 2)
        hl.addWidget(button('Check report', slot=self.check_report))
        hl.addWidget(button('Re-run checks', primary=True, slot=self.recompute))
        cl.addLayout(hl)
        self.qa_table = readonly_table(['Severity', 'Check', 'Item', 'Message', 'Reference'], [])
        self.qa_table.setMinimumHeight(480)
        self.qa_table.setWordWrap(True)
        cl.addWidget(self.qa_table)
        lay.addWidget(c)
        return scroll(w)

    def _fill_qa(self, *_):
        f = self.R.findings if self.R else []
        flt = self.qa_filter.currentText()
        rows = [x for x in f if flt == 'All' or x.severity == flt]
        fill_readonly(self.qa_table, ['Severity', 'Check', 'Item', 'Message', 'Reference'],
                      [[x.severity, x.check, x.item, x.message, x.reference] for x in rows],
                      [SEV_COLORS.get(x.severity) for x in rows])
        self.qa_table.setColumnWidth(2, 260)
        self.qa_table.setColumnWidth(3, 520)
        self.qa_table.resizeRowsToContents()
        for k, s in self.qa_stats.items():
            s.num.setText(str(sum(x.severity == k for x in f)))

    def check_report(self):
        p = self.check_doc.path()
        if not p or not self.R:
            return
        from ..pipeline import report_check
        self.collect()
        self.R.findings = [f for f in self.R.findings if not f.check.startswith(('D', 'X'))] + report_check(self.project, self.R, p)
        self._fill_qa()
        self.statusBar().showMessage('Report checked: ' + os.path.basename(p))

    # ================================================================ 8. expert review
    def _page_expert(self):
        w, lay = self._page()
        c, cl = card('Guideline compliance review',
                     'Checks a Word report against EGPC-PSM-GL-008 / 009 / 010: required sections and appendices, '
                     'assumption register topics, reporting values, criteria, references and the ALARP need. '
                     'Runs offline on this PC.')
        hl = QHBoxLayout()
        self.review_doc = FilePicker('file', 'Word (*.docx)', 'Report to review (generated or previous)')
        hl.addWidget(self.review_doc, 3)
        hl.addWidget(button('Review report', primary=True, slot=self.review_report))
        cl.addLayout(hl)
        sr = QHBoxLayout()
        self.review_stats = {}
        for k, lab in (('score', 'Compliance score'), ('Missing', 'Missing'), ('Partial', 'Partial'), ('OK', 'OK')):
            self.review_stats[k] = stat('-', lab)
            sr.addWidget(self.review_stats[k])
        cl.addLayout(sr)
        fl = QHBoxLayout()
        fl.addWidget(QLabel('Show'))
        self.review_filter = QComboBox()
        self.review_filter.addItems(['Not OK', 'All', 'Missing', 'Partial', 'OK', 'N/A'])
        self.review_filter.currentTextChanged.connect(self._fill_review)
        fl.addWidget(self.review_filter)
        fl.addStretch()
        cl.addLayout(fl)
        self.review_table = readonly_table(['Group', 'Item', 'Status', 'Found', 'Clause / use', 'Note'], [])
        self.review_table.setMinimumHeight(360)
        self.review_table.setWordWrap(True)
        cl.addWidget(self.review_table)
        lay.addWidget(c)

        c, cl = card('Draft text from the results',
                     'Written by the offline expert from LSIR / IRPA / PLL, contributors, consequence and exceedance '
                     'results. Edit freely: the edited conclusions and recommendations (one per line) are written '
                     'into the report (highlighted in cyan for review).')
        self.write_conc = QCheckBox('Write conclusions and recommendations into the report')
        self.write_conc.setChecked(True)
        cl.addWidget(self.write_conc)
        cl.addWidget(QLabel('Results discussion'))
        self.disc_edit = QPlainTextEdit()
        self.disc_edit.setMinimumHeight(150)
        cl.addWidget(self.disc_edit)
        g = QHBoxLayout()
        v1, v2 = QVBoxLayout(), QVBoxLayout()
        v1.addWidget(QLabel('Conclusions'))
        self.conc_edit = QPlainTextEdit()
        self.conc_edit.setMinimumHeight(170)
        v1.addWidget(self.conc_edit)
        v2.addWidget(QLabel('Recommendations (hierarchy of control order)'))
        self.rec_edit = QPlainTextEdit()
        self.rec_edit.setMinimumHeight(170)
        v2.addWidget(self.rec_edit)
        g.addLayout(v1)
        g.addLayout(v2)
        cl.addLayout(g)
        bl = QHBoxLayout()
        bl.addWidget(button('Regenerate draft from results', slot=self.regenerate_draft))
        bl.addStretch()
        cl.addLayout(bl)
        cl.addWidget(QLabel('Action plan (EGPC-PSM-GL-008 clause 9)'))
        self.action_table = readonly_table(['No.', 'Recommendation', 'Hierarchy of control', 'Basis', 'Term',
                                            'Close-out'], [])
        self.action_table.setMinimumHeight(220)
        self.action_table.setWordWrap(True)
        cl.addWidget(self.action_table)
        lay.addWidget(c)

        c, cl = card('Knowledge base search',
                     'Ask in English or Arabic: e.g. "reference for ignition probability", "height of interest", '
                     '"معايير المخاطر الفردية", "caravan risk reduction".')
        hl = QHBoxLayout()
        self.kb_query = QLineEdit()
        self.kb_query.setPlaceholderText('Search the guidelines, references and risk reduction measures…')
        self.kb_query.returnPressed.connect(self.kb_search)
        hl.addWidget(self.kb_query, 1)
        hl.addWidget(button('Search', slot=self.kb_search))
        cl.addLayout(hl)
        self.kb_table = readonly_table(['Type', 'Title', 'Content', 'Source'], [])
        self.kb_table.setMinimumHeight(260)
        self.kb_table.setWordWrap(True)
        cl.addWidget(self.kb_table)
        lay.addWidget(c)
        return scroll(w)

    REVIEW_COLORS = {'OK': '#E2F0D9', 'Partial': '#FFF2CC', 'Missing': '#F8CBAD', 'N/A': '#EDEDED'}

    def review_report(self):
        p = self.review_doc.path()
        if not p:
            return QMessageBox.warning(self, 'Expert review', 'Select the Word report to review.')
        if not self.R:
            return QMessageBox.warning(self, 'Expert review', 'Calculate the study first (QA checks > Re-run checks).')
        from ..pipeline import compliance_review
        self.collect()
        proj, R = self.project, self.R
        out_dir = proj.paths.get('output_dir') or ''
        apps = [os.path.join(out_dir, f) for f in os.listdir(out_dir)] if out_dir and os.path.isdir(out_dir) else []
        self.run_bg(lambda log: compliance_review(proj, R, p, apps), self._show_review, 'Reviewing the report')

    def _show_review(self, rows):
        from ..knowledge.reviewer import score
        self._review_rows = rows
        self.review_stats['score'].num.setText(f'{score(rows):.0f} %')
        for k in ('Missing', 'Partial', 'OK'):
            self.review_stats[k].num.setText(str(sum(r['status'] == k for r in rows)))
        self._fill_review()
        self.statusBar().showMessage(f'Report reviewed - compliance {score(rows):.0f} %')

    def _fill_review(self, *_):
        rows = getattr(self, '_review_rows', [])
        flt = self.review_filter.currentText()
        rows = [r for r in rows if flt == 'All' or r['status'] == flt or
                (flt == 'Not OK' and r['status'] in ('Missing', 'Partial'))]
        fill_readonly(self.review_table, ['Group', 'Item', 'Status', 'Found', 'Clause / use', 'Note'],
                      [[r['group'], r['item'], r['status'], r['where'], r['clause'], r['note']] for r in rows],
                      [self.REVIEW_COLORS.get(r['status']) for r in rows])
        for i, wdt in enumerate((130, 240, 70, 170, 170)):
            self.review_table.setColumnWidth(i, wdt)
        self.review_table.resizeRowsToContents()

    def _fill_draft(self, force=False):
        nar = (self.R.narrative if self.R else None) or {}
        rep = self.project.report
        self.disc_edit.setPlainText('\n\n'.join(nar.get('discussion', [])))
        conc = rep.get('conclusions') if not force else None
        recs = rep.get('recommendations') if not force else None
        self.conc_edit.setPlainText('\n'.join(conc or nar.get('conclusions', [])))
        self.rec_edit.setPlainText('\n'.join(recs or [r['measure'] for r in nar.get('recommendations', [])]))
        ap = nar.get('action_plan', [])
        fill_readonly(self.action_table, ['No.', 'Recommendation', 'Hierarchy of control', 'Basis', 'Term',
                                          'Close-out'],
                      [[r['No.'], r['Recommendation'], r['Hierarchy of control'], r['Basis'], r['Term'],
                        r['Close-out']] for r in ap])
        self.action_table.setColumnWidth(1, 420)
        self.action_table.setColumnWidth(3, 260)
        self.action_table.resizeRowsToContents()

    def regenerate_draft(self):
        self.project.report.pop('conclusions', None)
        self.project.report.pop('recommendations', None)
        self._fill_draft(force=True)

    def kb_search(self):
        from ..knowledge.search import search
        res = search(self.kb_query.text(), limit=25)
        fill_readonly(self.kb_table, ['Type', 'Title', 'Content', 'Source'],
                      [[r['kind'], r['title'], r['text'], r['source']] for r in res])
        self.kb_table.setColumnWidth(0, 150)
        self.kb_table.setColumnWidth(1, 230)
        self.kb_table.setColumnWidth(2, 560)
        self.kb_table.resizeRowsToContents()

    # ================================================================ 9. generate
    def _page_generate(self):
        w, lay = self._page()
        c, cl = card('Outputs')
        self.out_checks = {}
        g = QGridLayout()
        for i, (k, label) in enumerate([('report', 'Full report (from the previous report)'),
                                        ('appendices', 'Appendices A to G'),
                                        ('tables', 'Report tables + charts'), ('data', 'Study data workbook + QA')]):
            cb = QCheckBox(label)
            cb.setChecked(True)
            self.out_checks[k] = cb
            g.addWidget(cb, i // 2, i % 2)
        cl.addLayout(g)
        hl = QHBoxLayout()
        self.gen_btn = button('Generate', primary=True, slot=self.generate)
        self.gen_btn.setMinimumHeight(40)
        hl.addWidget(self.gen_btn)
        hl.addWidget(button('Open output folder', slot=self.open_output))
        hl.addStretch()
        cl.addLayout(hl)
        lay.addWidget(c)
        row = QHBoxLayout()
        c2, cl2 = card('Log')
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setFont(QFont('Consolas', 9))
        self.log.setMinimumHeight(380)
        cl2.addWidget(self.log)
        row.addWidget(c2, 3)
        c3, cl3 = card('Produced files')
        self.files_list = QListWidget()
        self.files_list.itemDoubleClicked.connect(lambda it: QDesktopServices.openUrl(QUrl.fromLocalFile(it.data(Qt.UserRole))))
        cl3.addWidget(self.files_list)
        h = QLabel('Double-click to open.')
        h.setObjectName('hint')
        cl3.addWidget(h)
        row.addWidget(c3, 2)
        lay.addLayout(row)
        return scroll(w)

    def open_output(self):
        p = self.project.paths.get('output_dir')
        if p and os.path.isdir(p):
            QDesktopServices.openUrl(QUrl.fromLocalFile(p))

    # ================================================================ data <-> widgets
    def collect(self):
        """Widgets -> project."""
        if not hasattr(self, 'gen_btn'):
            return
        P = self.project
        for k, e in self.profile_edits.items():
            P.profile[k] = e.text().strip()
        for k, fp in self.logo_pickers.items():
            P.profile[k] = fp.path()
        for k, fp in self.path_pickers.items():
            P.paths[k] = fp.path()
        P.scope['text'] = self.scope_text.toPlainText()
        st = self.study_type.currentText()
        P.scope['study_type_override'] = st if st in SC.STUDY_TYPES else ''
        objs = [o.strip() for o in self.objectives_edit.toPlainText().splitlines() if o.strip()]
        if objs:
            P.scope['objectives'] = objs
        P.scope['rewrite_objectives'] = self.rewrite_obj.isChecked()
        P.sections = self.sec_table.rows() if self.sec_table.rowCount() else P.sections
        P.parts = self.parts_table.rows()
        P.settings['iogp_period'] = self.iogp_period.currentText()
        P.workers = self.workers_table.rows()
        P.rrp_types = {r['rrp']: r['type'] for r in self.rrp_types_table.rows()} or P.rrp_types
        P.rrm = [r for r in self.rrm_table.rows() if all(r.get(k) is not None for k in
                                                          ('cost_usd', 'lifetime_years', 'pll_before', 'pll_after'))]
        P.report['replace_map'] = [[r['old'], r['new']] for r in self.replace_table.rows() if r['old'] and r['new']]
        P.report['identity_rows'] = self.replace_table.rows()
        P.report['old_terms'] = [t.strip() for t in self.old_terms.text().split(',') if t.strip()]
        secs = {}

        def walk(it):
            secs[it.text(0)] = it.checkState(0) == Qt.Checked
            for i in range(it.childCount()):
                walk(it.child(i))
        for i in range(self.sections_tree.topLevelItemCount()):
            walk(self.sections_tree.topLevelItem(i))
        if secs:
            P.report['sections'] = secs
        P.report['write_conclusions'] = self.write_conc.isChecked()
        nar = (self.R.narrative if self.R else None) or {}
        for key, ed, gen in (('conclusions', self.conc_edit, nar.get('conclusions', [])),
                             ('recommendations', self.rec_edit,
                              [r['measure'] for r in nar.get('recommendations', [])])):
            lines = [x.strip() for x in ed.toPlainText().splitlines() if x.strip()]
            if lines and lines != gen:            # keep only real edits; otherwise the draft follows the results
                P.report[key] = lines

    def populate(self):
        """Project -> widgets."""
        P = self.project
        for k, e in self.profile_edits.items():
            e.setText(P.profile.get(k, '') or '')
        for k, fp in self.logo_pickers.items():
            fp.set_path(P.profile.get(k, ''))
            self.logo_previews[k].show_image(P.profile.get(k))
        for k, fp in self.path_pickers.items():
            fp.set_path(P.paths.get(k, ''))
        self.scope_text.setPlainText(P.scope.get('text', ''))
        self.study_type.setCurrentText(P.scope.get('study_type_override') or 'Auto (from the scope)')
        self.objectives_edit.setPlainText('\n'.join(P.scope.get('objectives', [])))
        self.rewrite_obj.setChecked(P.scope.get('rewrite_objectives', True))
        self.sec_table.set_rows(P.sections)
        self.parts_table.set_rows(P.parts)
        self.iogp_period.setCurrentText(P.settings.get('iogp_period', '2006-2015'))
        self.workers_table.set_rows(P.workers)
        self.rrp_types_table.set_rows([{'rrp': k, 'type': v} for k, v in P.rrp_types.items()])
        self.rrm_table.set_rows(P.rrm)
        rows = P.report.get('identity_rows') or [{'kind': '', 'old': o, 'new': n} for o, n in P.report.get('replace_map', [])]
        self.replace_table.set_rows(rows)
        self.old_terms.setText(', '.join(P.report.get('old_terms', [])))
        self.check_doc.set_path('')
        self.write_conc.setChecked(P.report.get('write_conclusions', True))
        self.conc_edit.setPlainText('\n'.join(P.report.get('conclusions', [])))
        self.rec_edit.setPlainText('\n'.join(P.report.get('recommendations', [])))

    # ================================================================ background jobs
    def run_bg(self, fn, done, label):
        self._busy += 1
        self._job_seq = getattr(self, '_job_seq', 0) + 1
        self._jobs = getattr(self, '_jobs', {})
        self._jobs[self._job_seq] = done
        self.busy.show()
        self.statusBar().showMessage(label + '…')
        wk = Worker(self._job_seq, fn)
        wk.signals.log.connect(self._log)
        wk.signals.done.connect(self._job_done)          # bound methods of this window -> queued to GUI thread
        wk.signals.failed.connect(self._job_failed)
        self._workers = getattr(self, '_workers', [])
        self._workers.append(wk)
        self.pool.start(wk)

    def _job_done(self, job_id, res):
        cb = self._jobs.pop(job_id, None)
        self._end_bg()
        if cb:
            try:
                cb(res)
            except Exception as e:
                import traceback
                self._error(f'{e}\n{traceback.format_exc()}')

    def _job_failed(self, job_id, err):
        self._jobs.pop(job_id, None)
        self._end_bg()
        self._error(err)

    def _end_bg(self):
        self._busy = max(0, self._busy - 1)
        if not self._busy:
            self.busy.hide()
            self._workers = []

    def _error(self, err):
        self._log('ERROR: ' + err)
        QMessageBox.critical(self, 'QRA Report Tool', err.split('\n')[0])

    def _log(self, m):
        if not hasattr(self, 'log'):
            return
        self.log.appendPlainText(m)

    def load_model(self):
        from ..pipeline import load_model
        path = self.project.paths.get('psux')

        def job(log):
            return load_model(path)

        def done(P):
            self.collect()
            rrp_names = list(self.R.rrp) if self.R and self.R.rrp else None
            self.project.init_from_model(P, rrp_names)
            if not self.project.paths.get('output_dir'):
                self.project.paths['output_dir'] = os.path.join(os.path.dirname(path), 'QRA Tool Output')
            self.populate()
            self.recompute()
        self.run_bg(job, done, 'Reading SAFETI study')

    def load_report_template(self):
        from ..report.builder import inspect_report
        path = self.project.paths.get('base_report')

        def done(info):
            self.report_info = info
            self.collect()
            if not self.project.report.get('identity_rows'):
                self.replace_table.set_rows([{'kind': i['kind'], 'old': i['text'], 'new': ''} for i in info['identity']])
            self.fill_tables_info()
            self.auto_figures() if self.project.paths.get('figures_dir') else self._fill_figures()
            if self.project.report.get('sections'):
                cur = self.project.report['sections']
                self._fill_sections_tree([{'level': h['level'], 'text': h['text'],
                                           'include': cur.get(h['text'], True), 'reason': ''} for h in info['outline']])
            else:
                self.analyse_scope()
            self.statusBar().showMessage(f"Previous report: {len(info['outline'])} headings, {len(info['tables'])} tables, "
                                         f"{len(info['figures'])} figures")
        self.run_bg(lambda log: inspect_report(path), done, 'Reading previous report')

    def fill_tables_info(self):
        how = {'leak': 'filled: leak frequency per section', 'worst': 'filled: worst-case consequence results',
               'lsir': 'filled: LSIR', 'irpa': 'filled: IRPA + criteria', 'pll': 'filled: PLL',
               'exceedance': 'filled: exceedance frequency (level from caption)', 'ignition_sources': 'filled: from model',
               'sections': 'filled: isolatable sections', 'review': 'kept + highlighted for review',
               'standard': 'kept (standard)'}
        rows = [[f"Table {t['number']} {t['title']}", how.get(t['key'], t['key'])] for t in self.report_info['tables']]
        colors = ['#E2F0D9' if r[1].startswith('filled') else '#FFF7DB' if 'review' in r[1] else None for r in rows]
        fill_readonly(self.tables_table, ['Table', 'Handling'], rows, colors)

    def schedule_recompute(self, *_):
        self.recalc_timer.start()

    def recompute(self):
        from ..pipeline import compute
        self.collect()
        proj = self.project
        self.run_bg(lambda log: compute(proj, log), self._show_results, 'Calculating')

    def _show_results(self, R):
        self.R = R
        P = R.P
        if P:
            st = self.stat_widgets
            st['Consequence runs'].num.setText(str(len(P.runs())))
            st['Sections'].num.setText(str(len(P.sections())))
            st['Weathers'].num.setText(str(len(P.weathers())))
            st['Explosion results'].num.setText(str(len(R.exp)))
            st['Fireball results'].num.setText(str(len(P.radiation_rows('fireball'))))
            fill_readonly(self.weather_table, ['Weather', 'Wind speed [m/s]', 'Stability'],
                          [[w['name'], w['wind_speed_ms'], w['stability']] for w in P.weathers()])
            rad, ovp = P.effect_levels()
            self.levels_label.setText(f"Radiation levels: {', '.join(f'{x:g}' for x in rad)} kW/m²     "
                                      f"Overpressure levels: {', '.join(f'{x * 1000:g}' for x in ovp)} mbar")
            rows = P.scenario_table()
            hdr = ['Section', 'Scenario', 'Weather', 'Hole [mm]', 'Release rate [kg/s]', 'Release duration [s]',
                   'Flame length [m]', 'SEP [kW/m2]', 'Pressure [barg]']
            fill_readonly(self.scen_table, hdr, [[R.smap.name(r['Section'])] + [r.get(h) for h in hdr[1:]] for r in rows])
            self._filter_scenarios(self.scen_filter.text())
        cats = ['Small', 'Medium', 'Large', 'Rupture']
        fill_readonly(self.leak_table, ['Section'] + cats + ['Total'],
                      [[r['Section']] + [r[c] for c in cats] + [r['Total']] for r in R.leak],
                      ['#FFF7DB' if not r['Total'] else None for r in R.leak])
        good = [r for r in R.people if 'error' not in r]
        fill_readonly(self.people_table, ['Work group', 'LSIR out', 'LSIR in', 'IRPA total', 'PLL total', 'Criteria'],
                      [[r['Work group'], r['LSIR outdoor'], r['LSIR indoor'], r['IRPA total'], r['PLL total'], r['Criteria']]
                       for r in good], [CRITERIA_COLORS.get(r['Criteria']) for r in good])
        if good:
            from ..report.charts import irpa_chart
            img = irpa_chart(R.people, os.path.join(self.tmp, 'irpa.png'))
            self.irpa_img.show_image(img)
        if R.rrp and not self.rrp_types_table.rowCount():
            self.rrp_types_table.set_rows([{'rrp': k, 'type': self.project.rrp_types.get(k, 'onsite building')} for k in R.rrp])
        fill_readonly(self.exceed_table, ['RRP', 'Effect level', 'Frequency [/yr]', 'Criterion', 'Result'],
                      [[r['RRP'], r['Effect level'], r['Exceedance frequency [/yr]'], r['Criterion [/yr]'], r['Result']]
                       for r in R.exceed], [CRITERIA_COLORS.get(r['Result']) for r in R.exceed])
        fill_readonly(self.cba_table, ['Measure', 'ICAF [US$]', 'Decision'],
                      [[r['Measure'], f"{r['ICAF [US$]']:,.0f}" if r['ICAF [US$]'] else '-', r['Decision']] for r in R.cba])
        self._fill_qa()
        self._fill_draft()
        if R.checklist:
            self._show_review(R.checklist)
        n = {k: sum(f.severity == k for f in R.findings) for k in ('ERROR', 'WARNING')}
        self.statusBar().showMessage(f"Calculated - QA: {n['ERROR']} errors, {n['WARNING']} warnings")

    def generate(self):
        from ..pipeline import generate
        self.collect()
        outs = tuple(k for k, cb in self.out_checks.items() if cb.isChecked())
        if not self.project.paths.get('psux'):
            return QMessageBox.warning(self, 'Generate', 'Select the SAFETI study first (Project page).')
        self.log.clear()
        self.files_list.clear()
        self.gen_btn.setEnabled(False)
        proj = self.project

        def done(res):
            files, R = res
            self.gen_btn.setEnabled(True)
            self._show_results(R)
            if files.get('Report'):
                self.review_doc.set_path(files['Report'])
            for k, p in files.items():
                it = QListWidgetItem(f'{k}  —  {os.path.basename(p)}')
                it.setData(Qt.UserRole, p)
                self.files_list.addItem(it)
            if self.project.file:
                self.project.save()
        self.run_bg(lambda log: generate(proj, log=log, outputs=outs), done, 'Generating')

    # ================================================================ project files
    def save_project(self):
        self.collect()
        path = self.project.file
        if not path:
            start = os.path.dirname(self.project.paths.get('psux') or '') or ''
            path, _ = QFileDialog.getSaveFileName(self, 'Save project', os.path.join(start, 'Study.qraproj'),
                                                  'QRA project (*.qraproj)')
            if not path:
                return
        self.project.save(path)
        self.setWindowTitle(f'QRA Report Tool {__version__} - {os.path.basename(path)}')
        self.statusBar().showMessage('Saved ' + path)

    def open_project(self, path=None):
        if not path:
            path, _ = QFileDialog.getOpenFileName(self, 'Open project', '', 'QRA project (*.qraproj)')
            if not path:
                return
        self.project = Project.load(path)
        self.report_info = None
        self.populate()
        self.setWindowTitle(f'QRA Report Tool {__version__} - {os.path.basename(path)}')
        if self.project.paths.get('psux') and os.path.exists(self.project.paths['psux']):
            self.recompute()
        if self.project.paths.get('base_report') and os.path.exists(self.project.paths['base_report']):
            self.load_report_template()

    def import_excel(self):
        p, _ = QFileDialog.getOpenFileName(self, 'Study input workbook', '', 'Excel (*.xlsx)')
        if p:
            self.collect()
            self.project.import_excel(p)
            self.populate()
            self.recompute()

    def closeEvent(self, e):
        self.collect()
        if self.project.file:
            self.project.save()
        e.accept()


def main(argv=None):
    app = QApplication(argv or sys.argv)
    app.setApplicationName('QRA Report Tool')
    app.setStyleSheet(QSS)
    w = MainWindow()
    w.show()
    args = [a for a in (argv or sys.argv)[1:] if a.endswith('.qraproj')]
    if args:
        w.open_project(args[0])
    return app.exec()


if __name__ == '__main__':
    sys.exit(main())
