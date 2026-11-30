"""Reusable widgets."""
import os

from PySide6.QtCore import Qt, Signal, QObject, QRunnable, Slot
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDialogButtonBox, QDoubleSpinBox, QFileDialog, QFrame,
                               QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QTableWidget,
                               QTableWidgetItem, QVBoxLayout, QWidget, QAbstractItemView)

STATUS_COLORS = {'done': '#2E9E5B', 'warn': '#E0A100', 'todo': '#8A9BAE', 'error': '#D64545'}
SPLIT = 'Several locations…'


def status_icon(state, size=14):
    """Small coloured dot (done / warn / todo / error) used in the step list and checklists."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    c = QColor(STATUS_COLORS.get(state, '#8A9BAE'))
    if state == 'todo':
        p.setPen(c)
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(2, 2, size - 4, size - 4)
    else:
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawEllipse(1, 1, size - 2, size - 2)
        p.setPen(QColor('white'))
        f = p.font()
        f.setPixelSize(size - 4)
        f.setBold(True)
        p.setFont(f)
        p.drawText(pm.rect(), Qt.AlignCenter, {'done': '✓', 'warn': '!', 'error': '×'}.get(state, ''))
    p.end()
    return QIcon(pm)


def card(title=None, hint=None):
    f = QFrame()
    f.setObjectName('card')
    lay = QVBoxLayout(f)
    lay.setContentsMargins(16, 14, 16, 14)
    lay.setSpacing(8)
    if title:
        t = QLabel(title)
        t.setObjectName('cardtitle')
        lay.addWidget(t)
    if hint:
        h = QLabel(hint)
        h.setObjectName('hint')
        h.setWordWrap(True)
        lay.addWidget(h)
    return f, lay


def button(text, primary=False, slot=None):
    b = QPushButton(text)
    if primary:
        b.setObjectName('primary')
    b.setCursor(Qt.PointingHandCursor)
    if slot:
        b.clicked.connect(slot)
    return b


def stat(number, label):
    w = QFrame()
    w.setObjectName('card')
    lay = QVBoxLayout(w)
    lay.setContentsMargins(14, 10, 14, 10)
    n = QLabel(str(number))
    n.setObjectName('statnum')
    t = QLabel(label)
    t.setObjectName('statlbl')
    lay.addWidget(n)
    lay.addWidget(t)
    w.num = n
    return w


class FilePicker(QWidget):
    changed = Signal(str)

    def __init__(self, mode='file', filters='All files (*)', placeholder=''):
        super().__init__()
        self.mode, self.filters = mode, filters
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(placeholder)
        self.edit.editingFinished.connect(lambda: self.changed.emit(self.path()))
        lay.addWidget(self.edit, 1)
        lay.addWidget(button('Browse…', slot=self.browse))

    def browse(self):
        start = os.path.dirname(self.path()) if self.path() else ''
        if self.mode == 'dir':
            p = QFileDialog.getExistingDirectory(self, 'Select folder', start)
        elif self.mode == 'save':
            p, _ = QFileDialog.getSaveFileName(self, 'Save as', start, self.filters)
        else:
            p, _ = QFileDialog.getOpenFileName(self, 'Select file', start, self.filters)
        if p:
            self.set_path(p)
            self.changed.emit(p)

    def path(self):
        return self.edit.text().strip()

    def set_path(self, p):
        self.edit.setText(p or '')


class EditableTable(QTableWidget):
    """Table bound to a list of dicts. columns: [(key, header, kind, options[, tooltip])] with kind in
    'text' | 'ro' | 'check' | 'combo' | 'number'. A combo whose options contain SPLIT emits split_requested."""
    edited = Signal()
    split_requested = Signal(int, str)

    def __init__(self, columns, rows=None, stretch_last=True):
        super().__init__(0, len(columns))
        self.columns = [tuple(c[:4]) for c in columns]
        self.setHorizontalHeaderLabels([c[1] for c in columns])
        for j, c in enumerate(columns):
            if len(c) > 4 and c[4]:
                self.horizontalHeaderItem(j).setToolTip(c[4])
        self.verticalHeader().setVisible(False)
        self.setAlternatingRowColors(True)
        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        h = self.horizontalHeader()
        h.setSectionResizeMode(QHeaderView.Interactive)
        h.setStretchLastSection(stretch_last)
        self.itemChanged.connect(lambda *_: self.edited.emit())
        if rows:
            self.set_rows(rows)

    def set_rows(self, rows):
        self.blockSignals(True)
        self.setRowCount(0)
        for r in rows:
            self._add(r)
        self.blockSignals(False)
        self.resizeColumnsToContents()
        for i in range(self.columnCount()):
            self.setColumnWidth(i, min(max(self.columnWidth(i), 70), 320))

    def _add(self, r):
        i = self.rowCount()
        self.insertRow(i)
        for j, (key, _, kind, opts) in enumerate(self.columns):
            v = r.get(key)
            if kind == 'check':
                w = QCheckBox()
                w.setChecked(bool(v) if v is not None else True)
                w.stateChanged.connect(lambda *_: self.edited.emit())
                box = QWidget()
                bl = QHBoxLayout(box)
                bl.setContentsMargins(8, 0, 0, 0)
                bl.addWidget(w)
                self.setCellWidget(i, j, box)
                box.check = w
            elif kind == 'combo':
                w = QComboBox()
                w.addItems([str(o) for o in (opts() if callable(opts) else opts)])
                w.setEditable(True)
                w.setCurrentText('' if v in (None, '') else str(v))
                w.currentTextChanged.connect(lambda *_: self.edited.emit())
                w.activated.connect(lambda idx, w=w, key=key: self._combo_activated(w, key, idx))
                self.setCellWidget(i, j, w)
            else:
                it = QTableWidgetItem('' if v is None else (f'{v:g}' if isinstance(v, float) else str(v)))
                if kind == 'ro':
                    it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                    it.setForeground(QColor('#5B6B7B'))
                self.setItem(i, j, it)

    def _combo_activated(self, w, key, idx):
        if w.itemText(idx) == SPLIT:
            row = next((i for i in range(self.rowCount())
                        if self.cellWidget(i, self._col(key)) is w), -1)
            if row >= 0:
                self.split_requested.emit(row, key)

    def _col(self, key):
        return next(j for j, c in enumerate(self.columns) if c[0] == key)

    def set_value(self, row, key, value):
        j = self._col(key)
        w = self.cellWidget(row, j)
        if isinstance(w, QComboBox):
            w.setCurrentText(str(value))
        else:
            self.setItem(row, j, QTableWidgetItem(str(value)))

    def value(self, row, key):
        j = self._col(key)
        w = self.cellWidget(row, j)
        if isinstance(w, QComboBox):
            return w.currentText()
        it = self.item(row, j)
        return it.text() if it else ''

    def set_column(self, key, values, colors=None, tooltips=None):
        """Fill a read-only column (e.g. a status) without emitting 'edited'."""
        j = self._col(key)
        self.blockSignals(True)
        for i in range(self.rowCount()):
            v = values[i] if i < len(values) else ''
            it = QTableWidgetItem(v)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            if colors and i < len(colors) and colors[i]:
                it.setBackground(QColor(colors[i]))
            if tooltips and i < len(tooltips) and tooltips[i]:
                it.setToolTip(tooltips[i])
            self.setItem(i, j, it)
        self.blockSignals(False)

    def refresh_combo(self, key):
        """Re-read the options of a combo column (e.g. when the list of locations changes), keeping the values."""
        j = self._col(key)
        opts = self.columns[j][3]
        items = [str(o) for o in (opts() if callable(opts) else opts)]
        for i in range(self.rowCount()):
            w = self.cellWidget(i, j)
            if isinstance(w, QComboBox):
                cur = w.currentText()
                w.blockSignals(True)
                w.clear()
                w.addItems(items)
                w.setCurrentText(cur)
                w.blockSignals(False)

    def add_row(self, r=None):
        self._add(r or {})
        self.edited.emit()

    def remove_selected(self):
        for i in sorted({ix.row() for ix in self.selectedIndexes()}, reverse=True):
            self.removeRow(i)
        self.edited.emit()

    def rows(self):
        out = []
        for i in range(self.rowCount()):
            r = {}
            for j, (key, _, kind, _) in enumerate(self.columns):
                if kind == 'ro' and key == 'status':
                    continue
                if kind == 'check':
                    r[key] = self.cellWidget(i, j).check.isChecked()
                elif kind == 'combo':
                    t = self.cellWidget(i, j).currentText()
                    r[key] = '' if t == SPLIT else t
                else:
                    it = self.item(i, j)
                    t = it.text().strip() if it else ''
                    if kind == 'number':
                        try:
                            r[key] = float(t) if t else None
                        except ValueError:
                            r[key] = None
                    else:
                        r[key] = t
            out.append(r)
        return out


def readonly_table(headers, rows, colors=None):
    """rows: list of lists; colors: optional list of row background colours."""
    t = QTableWidget(len(rows), len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.verticalHeader().setVisible(False)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    fill_readonly(t, headers, rows, colors)
    return t


def fill_readonly(t, headers, rows, colors=None):
    t.setColumnCount(len(headers))
    t.setHorizontalHeaderLabels(headers)
    t.setRowCount(len(rows))
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            it = QTableWidgetItem('' if v is None else (f'{v:.3E}' if isinstance(v, float) and v and abs(v) < 1e-2
                                                        else f'{v:.4g}' if isinstance(v, float) else str(v)))
            if colors and colors[i]:
                it.setBackground(QColor(colors[i]))
            t.setItem(i, j, it)
    t.resizeColumnsToContents()
    for j in range(t.columnCount()):
        t.setColumnWidth(j, min(t.columnWidth(j), 360))
    t.horizontalHeader().setStretchLastSection(True)


class ImagePreview(QLabel):
    def __init__(self, w=220, h=140):
        super().__init__()
        self.setFixedSize(w, h)
        self.setAlignment(Qt.AlignCenter)
        self.setStyleSheet('background:#F7F9FB;border:1px dashed #C9D3DD;border-radius:8px;color:#8A98A6;')
        self.show_image(None)

    def show_image(self, path):
        if path and os.path.exists(path):
            pm = QPixmap(path)
            if not pm.isNull():
                self.setPixmap(pm.scaled(self.width() - 6, self.height() - 6, Qt.KeepAspectRatio, Qt.SmoothTransformation))
                return
        self.setPixmap(QPixmap())
        self.setText('No image')


class _Signals(QObject):
    done = Signal(int, object)
    failed = Signal(int, str)
    log = Signal(str)


class Worker(QRunnable):
    """Run fn(log) in the thread pool. Results are delivered through signals connected to slots of a
    QObject living in the GUI thread (queued connection), never to plain lambdas."""

    def __init__(self, job_id, fn):
        super().__init__()
        self.job_id, self.fn = job_id, fn
        self.signals = _Signals()

    @Slot()
    def run(self):
        import traceback
        try:
            res = self.fn(lambda m: self.signals.log.emit(str(m)))
            self.signals.done.emit(self.job_id, res)
        except Exception as e:      # report any error to the window
            self.signals.failed.emit(self.job_id, f'{e}\n{traceback.format_exc()}')


class LocationDialog(QDialog):
    """Share of the working time of a worker group at each location (risk ranking point)."""

    def __init__(self, parent, group, locations, current=()):
        super().__init__(parent)
        self.setWindowTitle(f'Working time of "{group or "worker group"}"')
        self.setMinimumWidth(460)
        lay = QVBoxLayout(self)
        h = QLabel('Enter the % of the working time spent at each location. IRPA uses the time-weighted LSIR; '
                   'the total is normalised to 100 %.')
        h.setWordWrap(True)
        h.setObjectName('hint')
        lay.addWidget(h)
        cur = {n: f for n, f in current}
        self.table = QTableWidget(len(locations), 2)
        self.table.setHorizontalHeaderLabels(['Location', '% of time'])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.spins = []
        for i, n in enumerate(locations):
            it = QTableWidgetItem(n)
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.table.setItem(i, 0, it)
            sp = QDoubleSpinBox()
            sp.setRange(0, 100)
            sp.setDecimals(1)
            sp.setSuffix(' %')
            sp.setValue(100 * cur.get(n, 0))
            sp.valueChanged.connect(self._total)
            self.table.setCellWidget(i, 1, sp)
            self.spins.append((n, sp))
        lay.addWidget(self.table)
        self.total = QLabel()
        lay.addWidget(self.total)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        lay.addWidget(bb)
        self._total()

    def _total(self, *_):
        t = sum(sp.value() for _, sp in self.spins)
        self.total.setText(f'Total: {t:g} %' + ('' if abs(t - 100) < 0.05 or not t else '  (will be normalised)'))

    def spec(self):
        parts = [(n, sp.value()) for n, sp in self.spins if sp.value() > 0]
        if len(parts) == 1:
            return parts[0][0]
        return '; '.join(f'{n}: {v:g}' for n, v in parts)
