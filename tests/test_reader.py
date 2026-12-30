#
# Copyright The NOMAD Authors.
#
# This file is part of NOMAD. See https://nomad-lab.eu for further info.
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.
#
"""
Tests for the pynxtools XRD reader plugin.
"""

import os
import json
from pathlib import Path
from typing import Any

import numpy as np
import pint
import pynxtools_xrd
import pytest
from pynxtools.dataconverter.convert import get_reader
from pynxtools.testing.nexus_conversion import ReaderTest

from pynxtools_xrd.parsers import _get_minimal_step

READER_NAME = "xrd"
READER_CLASS = get_reader(READER_NAME)
NXDLS = READER_CLASS.supported_nxdls

# Define lines/sections to be ignored in _all_ test cases
ignore_lines_all_tests: list[str] = [
    "DEBUG - value: 20",
    "DEBUG - value: 0.",
]


ignore_sections_all_tests: dict[str, list[str]] = {}

# Test cases should be [("folder", ignore_lines, ignore_sections, "test-id")]
test_cases: list[tuple[str, list[str], dict[str, list[str]], str]] = [
    ("xrdml_918-16_10", [], {}, "xrdml"),
]

test_params: list[Any] = []
for test_case in test_cases:
    for nxdl in NXDLS:
        test_params += [
            pytest.param(
                nxdl,
                *test_case[:3],
                id=f"{test_case[3]}-{nxdl.lower()}",
            )
        ]


@pytest.mark.parametrize(
    "nxdl, sub_reader_data_dir, ignore_lines, ignore_sections",
    test_params,
)
def test_nexus_conversion(  # noqa: PLR0917
    nxdl, sub_reader_data_dir, ignore_lines, ignore_sections, tmp_path, caplog
):
    """
    Test XRD reader

    Parameters
    ----------
    nxdl : str
        Name of the NXDL application definition that is to be tested by
        this reader plugin.
    sub_reader_data_dir : str
        Test data directory that contains all the files required for running the data
        conversion through one of the sub-readers. All of these data dirs
        are placed within tests/data/...
    ignore_lines: list[str]
        Lines within the log files to ignore.
    ignore_sections: dict[str, list[str]]
        Subsections of the log files to ignore.
    tmp_path : pathlib.PosixPath
        Pytest fixture variable, used to clean up the files generated during
        the test.
    caplog : _pytest.logging.LogCaptureFixture
        Pytest fixture variable, used to capture the log messages during the
        test.

    Returns
    -------
    None.

    """
    caplog.clear()

    files_or_dir = os.path.join(
        *[os.path.dirname(__file__), "data", sub_reader_data_dir]
    )

    ignore_lines: list[str] = ignore_lines_all_tests + ignore_lines
    ignore_sections: dict[str, list[str]] = ignore_sections_all_tests | ignore_sections

    test = ReaderTest(
        nxdl=nxdl,
        reader_name=READER_NAME,
        files_or_dir=files_or_dir,
        tmp_path=tmp_path,
        caplog=caplog,
    )
    test.convert_to_nexus(caplog_level="ERROR", ignore_undocumented=True)
    test.check_reproducibility_of_nexus(
        ignore_lines=ignore_lines, ignore_sections=ignore_sections
    )


def _invalid_unit_values(config: dict[str, Any]) -> list[str]:
    """
    Return the @units entries of a config whose value is neither a lookup
    token (@attrs:, @data:, @eln, @link:), a fallback list of tokens or
    units, nor a unit that pint can parse.
    """
    unity_registry = pint.UnitRegistry()

    def is_valid(value: str) -> bool:
        value = value.strip().strip("'\"")
        if value.startswith("@"):
            return True
        try:
            unity_registry.parse_units(value.replace("Å", "angstrom"))
        except Exception:  # pint raises several error types
            return False
        return True

    invalid = []
    for key, value in config.items():
        if not key.endswith("@units") or not isinstance(value, str) or not value:
            continue
        items = value.strip("[]").split(",") if value.startswith("[") else [value]
        if not all(is_valid(item) for item in items):
            invalid.append(f"{key}: {value!r}")
    return invalid


def test_config_units_are_lookups_or_units():
    """
    Every @units value in the config must be a lookup or a real unit
    (Bug B23 in https://github.com/FAIRmat-NFDI/pynxtools-plugin-audit/blob/main/pynxtools-unification/FINDINGS.md).
    """
    # kbeta/@units was the literal text "kBeta@units" (the "@attrs:" prefix was
    # missing), so that text was written to the file as the unit.
    config_path = Path(pynxtools_xrd.__file__).parent / "config" / "xrd_pan.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    assert _invalid_unit_values(config) == []


def test_invalid_unit_values_finds_bad_units():
    """The units check itself must flag invalid @units values (B23)."""
    # Without this, the check could silently accept everything. Each case:
    # bad text, missing @attrs: prefix (the original B23 bug), a bad entry in
    # a fallback list, plus valid values and non-unit keys that must be skipped.
    config = {
        "/ENTRY/a/@units": "not a unit",
        "/ENTRY/b/@units": "kBeta@units",
        "/ENTRY/c/@units": "['@attrs:x@units', 'bogus unit']",
        "/ENTRY/d/@units": "@attrs:metadata/d@units",
        "/ENTRY/e/@units": "['@attrs:x@units', 'eV']",
        "/ENTRY/f/@units": "Å",
        "/ENTRY/g/@units": "",
        "/ENTRY/h/@units": 5,
        "/ENTRY/i": "not a unit, but not a @units key",
    }
    assert _invalid_unit_values(config) == [
        "/ENTRY/a/@units: 'not a unit'",
        "/ENTRY/b/@units: 'kBeta@units'",
        "/ENTRY/c/@units: \"['@attrs:x@units', 'bogus unit']\"",
    ]


@pytest.mark.parametrize(
    "step, expected",
    [
        (0.005, 0.005),
        (0.002, 0.002),
        (0.025, 0.025),
        (0.013130282676, 0.01313),
        (0.00005, 0.00005),
    ],
)
def test_minimal_step_keeps_six_decimals(step, expected):
    """
    The scan step must keep 6 decimals, not be rounded to 2
    (Bug B21 in https://github.com/FAIRmat-NFDI/pynxtools-plugin-audit/blob/main/pynxtools-unification/FINDINGS.md).
    """
    # _get_minimal_step used to round to 2 decimals, so typical XRD steps
    # became wrong (0.025 -> 0.02, 0.0131 -> 0.01) or zero (0.005 -> 0.0).
    # 6 decimals also covers high-resolution XRD (steps below 0.0001 degrees,
    # which 4 decimals would still turn into 0.0) and still hides float noise.
    axis = 4.0 + step * np.arange(100)
    found = _get_minimal_step(axis)
    assert found == expected
