"""Report builder on a small synthetic 'previous report'."""
import os
from docx import Document
from docx.shared import Cm
from qra_tool.report import docx_ops as X
from qra_tool.report.builder import BuildInput, build_report, inspect_report, table_key, figure_kind


def _png(path):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(2, 1))
    ax.plot([0, 1], [0, 1])
    fig.savefig(path)
    plt.close(fig)
    return path


def make_previous_report(tmp):
    d = Document()
    d.sections[0].header.paragraphs[0].text = 'QRA report for OLDPROJECT pipeline'
    d.add_heading('INTRODUCTION', 1)
    d.add_paragraph('The OLDPROJECT pipeline is studied.')
    d.add_heading('Scope of work', 2)
    for t in ('Old item 1', 'Old item 2'):
        d.add_paragraph(t, style='List Number')
    d.add_heading('RESULTS', 1)
    d.add_heading('BOILING LIQUID EXPANDING VAPOR EXPLOSION (BLEVE)', 2)
    d.add_paragraph('BLEVE text to be removed.')
    d.add_heading('Risk', 2)
    d.add_paragraph('Table 1 LSIR Values for Selected Risk Ranking Point')
    t = d.add_table(rows=3, cols=2)
    for r, vals in enumerate([('Location', 'LSIR'), ('Old A', '1E-5'), ('Old B', '2E-5')]):
        for c, v in enumerate(vals):
            t.cell(r, c).text = v
    d.add_paragraph('Table 2 Manning Level')
    d.add_table(rows=2, cols=2)
    d.add_paragraph().add_run().add_picture(_png(os.path.join(tmp, 'old.png')), width=Cm(4))
    d.add_paragraph('Figure 1 Outdoor LSIR Contours for OLDPROJECT')
    d.add_paragraph().add_run().add_picture(_png(os.path.join(tmp, 'old2.png')), width=Cm(4))
    d.add_paragraph('Figure 2 Smoothed FN Curve')
    p = os.path.join(tmp, 'previous.docx')
    d.save(p)
    return p


def test_split_run_replacement():
    d = Document()
    p = d.add_paragraph()
    for t in ('from ALP', 'HA to BRA', 'VO Port'):
        p.add_run(t)
    assert X.replace_in_paragraph(p._p, 'ALPHA to BRAVO', 'A to B') == 1
    assert X.p_text(p._p) == 'from A to B Port'


def test_classification():
    assert table_key('Leak Frequency for Each Isolation Section') == 'leak'
    assert table_key('IRPA for Each Worker Group') == 'irpa'
    assert table_key('Manning Level') == 'review'
    assert table_key('Peak Overpressure Reference Values for Outdoor') == 'standard'
    assert figure_kind('Outdoor LSIR Contours for X') == 'study'
    assert figure_kind('Typical Event Tree') == 'standard'


def test_build_report(tmp_path):
    prev = make_previous_report(str(tmp_path))
    info = inspect_report(prev)
    assert [t['key'] for t in info['tables']] == ['lsir', 'review']
    assert [f['kind'] for f in info['figures']] == ['study', 'study']
    new_img = _png(str(tmp_path / 'new.png'))
    out = str(tmp_path / 'new.docx')
    todo = build_report(BuildInput(
        base_report=prev, out_path=out, replace_map=[('OLDPROJECT', 'NEWPROJECT')], old_terms=['OLDPROJECT'],
        remove_headings=['BOILING LIQUID EXPANDING VAPOR EXPLOSION (BLEVE)'], scope_items=['New item A', 'New item B', 'New item C'],
        tables={'lsir': [['New X', '3E-6'], ['New Y', '4E-6'], ['New Z', '5E-6']]},
        figures={'Figure 1 Outdoor LSIR Contours for NEWPROJECT': new_img}), log=lambda m: None)
    d = Document(out)
    text = '\n'.join(p.text for p in d.paragraphs)
    assert 'OLDPROJECT' not in text and 'NEWPROJECT' in d.sections[0].header.paragraphs[0].text
    assert 'BLEVE text' not in text
    assert 'New item A' in text and 'Old item 1' not in text
    assert [c.text for c in d.tables[0].rows[1].cells] == ['New X', '3E-6'] and len(d.tables[0].rows) == 4
    assert 'INSERT FIGURE: Figure 2 Smoothed FN Curve' in text
    assert any('Table 2 Manning Level' in t for t in todo) and any('Figure 2' in t for t in todo)
    assert len(d.inline_shapes) == 1          # figure 1 replaced, figure 2 -> placeholder


def test_appendices_a_to_d_built_in(tmp_path):
    from qra_tool.project import Project
    from qra_tool.report import appendices_abcd as AD
    p = Project()
    p.sections = [{'psux_name': 'PL-1', 'report_name': 'IS-1', 'description': '36" pipeline', 'basis': 'pipeline',
                   'fluid': 'gas', 'diameter_inch': 36, 'length_km': 0.93, 'include': True},
                  {'psux_name': 'VR-1', 'report_name': 'IS-2', 'description': 'Valve room 1', 'basis': 'process',
                   'include': True}]
    p.parts = [{'section': 'VR-1', 'equipment': 'Flanged joints', 'size_mm': 914.4, 'count': 2}]
    inp = p.inputs()
    for fn, args in ((AD.appendix_b, (inp['sections'],)), (AD.appendix_c, (inp['sections'], inp['parts'])),
                     (AD.appendix_d, (inp['sections'], inp['parts']))):
        out = str(tmp_path / f'{fn.__name__}.docx')
        assert fn(*args, out) == 'built-in'
        text = ' '.join(c.text for t in Document(out).tables for r in t.rows for c in r.cells)
        assert 'IS-1' in text or '36" pipeline' in text
    d = ' '.join(c.text for t in Document(str(tmp_path / 'appendix_d.docx')).tables for r in t.rows for c in r.cells)
    assert '1.49E-05' in d                      # 36" x 0.93 km gas pipeline (IOGP 434-04)
    mode, todo = AD.appendix_a(None, p, str(tmp_path / 'a.docx'))
    assert mode == 'built-in' and any('Manning' in t for t in todo)


def test_header_driven_tables_and_caption_above(tmp_path):
    """Company template with other column orders and captions above pictures (e.g. a different company format)."""
    d = Document()
    d.add_heading('I.INTRODUCTION', 1)
    d.add_heading('A.Objectives', 2)
    d.add_paragraph('The objective of the old study is ...')
    d.add_heading('B.Scope of work', 2)
    d.add_paragraph('The scope of the old study:')
    d.add_paragraph('• Old item 1')
    d.add_paragraph('• Old item 2')
    d.add_paragraph('Table 1 LSIR VALUES FOR EACH LOCATION')
    t = d.add_table(rows=2, cols=5)
    for c, v in zip(t.rows[0].cells, ['No.', 'WORKER GROUP', 'Indoor LSIR', 'Outdoor LSIR', 'Total LSIR']):
        c.text = v
    for c, v in zip(t.rows[1].cells, ['1', 'Old group', '1E-3', '2E-3', '3E-3']):
        c.text = v
    d.add_paragraph('Table 2 PLL for each worker group')
    d.add_paragraph('PLL CALCULATIONS for the site')
    t2 = d.add_table(rows=2, cols=4)
    for c, v in zip(t2.rows[0].cells, ['WORKER GROUP', 'PLL OUTDOOR', 'MANNING', 'PLL (Occupational Hazards)']):
        c.text = v
    d.add_paragraph('Figure 1 Day Outdoor LSIR Contours.')
    d.add_paragraph().add_run().add_picture(_png(str(tmp_path / 'old.png')), width=Cm(4))
    prev = str(tmp_path / 'company.docx')
    d.save(prev)
    info = inspect_report(prev)
    assert info['caption_convention'] == 'above' and info['figures'][0]['kind'] == 'study'
    out = str(tmp_path / 'new.docx')
    people = [{'name': 'Operators', 'lsir_in': 1e-6, 'lsir_out': 2e-5, 'lsir_total': 2.1e-5, 'pll_out': 3e-7, 'manning': 4}]
    todo = build_report(BuildInput(base_report=prev, out_path=out, scope_items=['New A', 'New B'],
                                   objectives=['Objective 1', 'Objective 2'], records={'people': people},
                                   figures={'Figure 1 Day Outdoor LSIR Contours.': _png(str(tmp_path / 'n.png'))}),
                        log=lambda m: None)
    nd = Document(out)
    text = [p.text for p in nd.paragraphs]
    assert '• New A' in text and '• Old item 1' not in text
    assert '• Objective 1' in text and not any('objective of the old study' in x for x in text)
    assert [c.text for c in nd.tables[0].rows[1].cells] == ['1', 'Operators', '1.00E-06', '2.00E-05', '2.10E-05']
    assert [c.text for c in nd.tables[1].rows[1].cells] == ['Operators', '3.00E-07', '4', '']
    assert any('Occupational' in t for t in todo)            # unmapped column reported
    assert len(nd.inline_shapes) == 1 and not any('INSERT FIGURE' in x for x in text)


def test_picture_table_replaced_by_generated_table(tmp_path):
    d = Document()
    d.add_heading('RESULTS', 1)
    d.add_paragraph('Table 1 LSIR Values for Selected Risk Ranking Point')
    t = d.add_table(rows=2, cols=2)
    t.cell(0, 0).text, t.cell(0, 1).text = 'Location', 'LSIR'
    d.add_paragraph('Table 2 IRPA for Each worker group')
    d.add_paragraph('IRPA calculations for the old site:')
    d.add_paragraph().add_run().add_picture(_png(os.path.join(str(tmp_path), 'shot.png')), width=Cm(4))
    d.add_heading('CONCLUSION', 1)
    src = str(tmp_path / 'prev.docx')
    d.save(src)
    out = str(tmp_path / 'new.docx')
    recs = {'people': [{'name': 'Operators', 'rrp': 'CR', 'manning': 4.0, 'exposure': 0.25, 'irpa_out': 1e-5,
                        'irpa_in': 1e-7, 'irpa_total': 1.01e-5, 'criteria': 'ALARP', 'lsir_out': 4e-5,
                        'lsir_in': 4e-7, 'lsir_total': 4.04e-5}]}
    build_report(BuildInput(base_report=src, out_path=out, records=recs), log=lambda *a: None)
    nd = Document(out)
    assert len(nd.tables) == 2
    irpa = nd.tables[1]
    assert irpa.rows[0].cells[0].text == 'Worker group' and irpa.rows[1].cells[0].text == 'Operators'
    assert 'ALARP' in [c.text for c in irpa.rows[1].cells]
    assert not any(X.has_drawing(p._p) for p in nd.paragraphs)
