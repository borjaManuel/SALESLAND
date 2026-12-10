"""
Characterisation of every loader: the records sent to the database (or the
error raised) must match the reference for each scenario of scenarios.py.
"""

import pytest

import golden
import scenarios

CASES = list(scenarios.all_cases())
REFERENCE = golden.read(golden.LOAD_FILE)


def test_reference_covers_every_scenario():
    assert sorted(case_id for case_id, *_ in CASES) == sorted(REFERENCE)


@pytest.mark.parametrize(
    "case_id, loader_class, dataframe, args, fail",
    CASES,
    ids=[case[0] for case in CASES],
)
def test_load_matches_reference(case_id, loader_class, dataframe, args, fail):
    assert scenarios.run_load(loader_class, dataframe, *args, fail=fail) == REFERENCE[case_id]
