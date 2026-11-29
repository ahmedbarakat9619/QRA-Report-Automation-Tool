"""GUI smoke test (runs where PySide6 is installed)."""
import os
import pytest

pytest.importorskip('PySide6')


def test_main_window_builds():
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtWidgets import QApplication
    from qra_tool.app.main import MainWindow, PAGES
    app = QApplication.instance() or QApplication([])
    w = MainWindow()
    for i in range(len(PAGES)):
        w.nav.setCurrentRow(i)
        app.processEvents()
    w.collect()
    assert w.stack.count() == len(PAGES)
    w.close()
