"""End-to-end test on a real study kept outside the repository.

Set QRA_TEST_PSUX (and optionally QRA_TEST_RRP) to run it:  QRA_TEST_PSUX=path/to/study.psux pytest
"""
import os
import pytest

PSUX = os.environ.get('QRA_TEST_PSUX')
pytestmark = pytest.mark.skipif(not PSUX or not os.path.exists(PSUX), reason='no local study file (QRA_TEST_PSUX)')


def test_reader_and_pipeline(tmp_path):
    from qra_tool.safeti.psux import Psux
    from qra_tool.inputs import create_input_workbook
    from qra_tool.pipeline import run
    P = Psux(PSUX)
    assert P.runs() and P.weathers()
    rows = P.scenario_table()
    assert all(r['Release rate [kg/s]'] for r in rows)
    inp = tmp_path / 'input.xlsx'
    create_input_workbook(inp, P)
    res = run(PSUX, inp, tmp_path / 'out', os.environ.get('QRA_TEST_RRP'), log=lambda m: None)
    assert os.path.exists(res['data_xlsx']) and os.path.exists(res['tables_docx'])
    for letter in 'EFG':
        assert any(f.startswith(f'APPENDIX {letter}') for f in os.listdir(tmp_path / 'out'))
