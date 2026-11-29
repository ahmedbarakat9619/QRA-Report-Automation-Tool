"""IOGP library reproduces the printed IOGP tables."""
import pytest
from qra_tool.data import iogp

# IOGP 434-01 (2019) printed tabulations, 2006-2015 data; columns: 1-3, 3-10, 10-50, 50-150, >150 mm
PRINTED = {
    'Steel process pipes': {2: [1.5e-5, 6.4e-6, 2.8e-6, 1.0e-6, None], 6: [9.5e-6, 3.9e-6, 1.6e-6, 3.2e-7, 2.0e-7],
                            12: [8.6e-6, 4.2e-6, 2.1e-6, 5.2e-7, 4.6e-7], 18: [8.1e-6, 4.8e-6, 3.0e-6, 9.7e-7, 1.3e-6],
                            24: [7.7e-6, 4.9e-6, 3.3e-6, 1.2e-6, 1.7e-6], 36: [7.7e-6, 4.9e-6, 3.3e-6, 1.2e-6, 1.7e-6]},
    'Flanged joints': {2: [4.4e-6, 2.0e-6, 9.1e-7, 3.8e-7, None], 6: [7.0e-6, 3.1e-6, 1.4e-6, 3.2e-7, 5.7e-7],
                       12: [1.3e-5, 5.0e-6, 1.9e-6, 3.7e-7, 1.3e-6], 18: [1.9e-5, 6.5e-6, 2.1e-6, 3.4e-7, 2.0e-6],
                       24: [2.1e-5, 6.9e-6, 2.2e-6, 3.3e-7, 2.2e-6]},
    'Flexible piping': {2: [5.8e-4, 3.0e-4, 1.7e-4, 9.2e-5, None], 6: [9.7e-5, 6.4e-5, 4.6e-5, 1.7e-5, 2.8e-5],
                        12: [1.9e-5, 1.5e-5, 1.3e-5, 5.6e-6, 1.4e-5], 18: [6.2e-6, 5.3e-6, 5.3e-6, 2.7e-6, 1.0e-5],
                        24: [3.2e-6, 2.9e-6, 3.0e-6, 1.6e-6, 7.5e-6]},
}


@pytest.mark.parametrize('equipment,inch', [(e, i) for e, d in PRINTED.items() for i in d])
def test_process_frequencies_match_printed_tables(equipment, inch):
    got = iogp.band_frequencies(equipment, inch * 25.4)
    for g, e in zip(got, PRINTED[equipment][inch]):
        if e:   # printed values are rounded to 2 significant figures
            assert abs(g - e) / e < 0.05


def test_full_bore_band_rule():
    # hole equal to the full bore belongs to the band starting at D (IOGP convention)
    f = iogp.band_frequencies('Steel process pipes', 50)
    assert f[3] > 0 and f[4] == 0


def test_pipeline_frequency_and_split():
    total, split = iogp.pipeline_frequency(36, 1.0, 'gas')
    assert total == pytest.approx(1.6e-5)
    assert sum(split.values()) == pytest.approx(total)
    assert split['Full rupture'] == pytest.approx(1.6e-6)
    total, _ = iogp.pipeline_frequency(16, 2.0, 'gas')
    assert total == pytest.approx(2 * 1.3e-4)
    total, _ = iogp.pipeline_frequency(10, 1.0, 'oil')
    assert total == pytest.approx(3.5e-4)


def test_all_equipment_types_compute():
    for eq in iogp.PROCESS:
        f = iogp.band_frequencies(eq, 300)
        assert len(f) == 5 and all(x >= 0 for x in f)
