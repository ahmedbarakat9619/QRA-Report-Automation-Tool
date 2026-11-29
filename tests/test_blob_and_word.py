import struct
from docx import Document
from qra_tool.safeti.blob import decode
from qra_tool.report.word import new_document, add_table, fill_template_table, suppress_repeats, fmt


def _field(name, values, kind='d'):
    b = bytes([len(name)]) + name.encode() + struct.pack('<i', len(values)) + struct.pack(f'<{len(values)}{kind}', *values)
    return b


def test_decode_synthetic_blob():
    body = _field('NumLevels', [3], 'i') + b'\x00\x01\x01' + _field('Distances2', [1.5, 2.5, 3.5]) + b'\x00\x01\x01' + \
        _field('Flag', [7], 'i')
    blob = struct.pack('<i', 3) + bytes([4]) + b'Test' + body
    cls, f = decode(blob)
    assert cls == 'Test'
    assert f['NumLevels'] == [3]
    assert f['Distances2'] == [1.5, 2.5, 3.5]   # name ending in a digit must not break the field boundary
    assert f['Flag'] == [7]


def test_suppress_repeats_and_fmt():
    rows = [['A', 's1', 'w1', 1], ['A', 's1', 'w2', 2], ['B', 's1', 'w2', 3]]
    assert suppress_repeats(rows) == [['A', 's1', 'w1', 1], ['', '', 'w2', 2], ['B', 's1', 'w2', 3]]
    assert fmt(134.04153) == '134.042' and fmt(None) == 'Not reached' and fmt(2.5e-6) == '2.50E-06'


def test_template_fill_keeps_table(tmp_path):
    doc = new_document(title='T')
    add_table(doc, ['a', 'b'], [['1', '2'], ['3', '4']])
    p = tmp_path / 't.docx'
    doc.save(p)
    d = Document(p)
    fill_template_table(d.tables[0], ['A', 'B'], [['x', ['l1', 'l2']], ['y', 'z'], ['w', 'v']])
    d.save(p)
    t = Document(p).tables[0]
    assert [c.text for c in t.rows[0].cells] == ['A', 'B']
    assert len(t.rows) == 4 and t.rows[1].cells[1].text == 'l1\nl2'
