# SPDX-FileCopyrightText: The pynxtools-xrd Authors
#
# This file is part of pynxtools-xrd.
#
# SPDX-License-Identifier: Apache-2.0
"""Tests for the XRD file parsers and how the reader uses them."""

import json
import shutil
import zipfile
from pathlib import Path

import numpy as np
import pytest
from fairmat_readers_xrd import read_file
from pynxtools.dataconverter.readers.parsers.probe import FileProbe
from pynxtools.dataconverter.readers.parsers.registry import UnsupportedFileError
from pynxtools.testing.config_check import assert_valid_config

from pynxtools_xrd.parsers import (
    BrmlParser,
    RasxParser,
    XrdmlParser,
    XrdParser,
    make_entry,
)
from pynxtools_xrd.reader import XRDReader

XRDML_FILE = Path(__file__).parent / "data" / "xrdml_918-16_10" / "XRD-918-16_10.xrdml"
INTENSITY = "/ENTRY[entry]/experiment_result/intensity"


def make_zip(path: Path, names: list[str]) -> Path:
    """Write a zip archive with an empty file for each name, and return its path."""
    with zipfile.ZipFile(path, "w") as archive:
        for name in names:
            archive.writestr(name, "")
    return path


def convert(*paths: Path, **kwargs) -> dict:
    """
    Convert the files with the xrd reader and return the filled template.

    Extra keywords are passed on to the reader, e.g. ``skip_unsupported=True``.
    """
    reader = XRDReader()
    return reader.read(template={}, file_paths=tuple(map(str, paths)), **kwargs)


# Which files the parsers read


def test_reads_xrdml_file():
    """XrdmlParser accepts the example file and reads its version, 1.6."""
    probe = FileProbe.from_path(XRDML_FILE)
    assert XrdmlParser.match(probe)
    assert XrdmlParser.detect_version(probe) == "1.6"


@pytest.mark.parametrize(
    "parser, names",
    [
        pytest.param(
            RasxParser,
            ["Data0/Profile0.txt", "Data0/MesurementConditions0.xml"],
            id="rasx",
        ),
        pytest.param(BrmlParser, ["Experiment0/DataContainer.xml"], id="brml"),
    ],
)
def test_reads_zip_formats(tmp_path, parser, names):
    """RasxParser and BrmlParser accept a zip archive with the right files in it."""
    path = make_zip(tmp_path / f"scan{parser.supported_file_extensions[0]}", names)
    assert parser.match(FileProbe.from_path(path))


@pytest.mark.parametrize(
    "parser, name, content, reason",
    [
        pytest.param(
            XrdmlParser, "scan.xrdml", "<other/>", "expected format", id="other-xml"
        ),
        pytest.param(
            XrdmlParser, "scan.xml", XRDML_FILE.read_text(), "extension", id="xml"
        ),
        pytest.param(
            RasxParser, "scan.rasx", "not a zip", "expected format", id="rasx-text"
        ),
        pytest.param(
            BrmlParser, "scan.brml", "not a zip", "expected format", id="brml-text"
        ),
    ],
)
def test_rejects_other_files(tmp_path, parser, name, content, reason):
    """
    The parsers turn down files of another format, and say why.

    Examples: an xrdml file without the xrdml root element, an xrdml file
    saved as .xml, and .rasx and .brml files that are not zip archives.
    """
    path = tmp_path / name
    path.write_text(content)
    result = parser.match(FileProbe.from_path(path))
    assert not result
    assert reason in result.reason


@pytest.mark.parametrize(
    "parser, names",
    [
        pytest.param(RasxParser, ["Data0/Other.txt"], id="rasx"),
        pytest.param(BrmlParser, ["Experiment1/DataContainer.xml"], id="brml"),
    ],
)
def test_rejects_other_zip_files(tmp_path, parser, names):
    """RasxParser and BrmlParser turn down a zip archive without their files."""
    path = make_zip(tmp_path / f"scan{parser.supported_file_extensions[0]}", names)
    result = parser.match(FileProbe.from_path(path))
    assert not result
    assert "expected format" in result.reason


# What the parsers read


def test_xrdml_entry():
    """
    XrdmlParser gives one entry, named "entry". The arrays are in its data,
    the other values in its metadata, with the units as text.
    """
    parser = XrdmlParser()
    parser.parse(FileProbe.from_path(XRDML_FILE))
    entry = parser.data["entry"]
    assert entry.source == XRDML_FILE
    assert entry.data["intensity"].shape == (5027,)
    assert entry.data["2Theta"].shape == (5027,)
    assert entry.metadata["2Theta@units"] == "deg"
    assert entry.metadata["metadata/source/voltage"] == 45.0
    assert entry.metadata["metadata/source/voltage@units"] == "kV"


def test_make_entry_adds_scan_axes():
    """
    The start, end and step of the 2Theta and Omega axes are added to the
    metadata. Å is written as angstrom.
    """
    raw = read_file(str(XRDML_FILE))
    entry = make_entry(raw)
    two_theta = entry.data["2Theta"]
    assert entry.metadata["2Theta_start"] == two_theta[0]
    assert entry.metadata["2Theta_end"] == two_theta[-1]
    assert entry.metadata["2Theta_step"] == pytest.approx(0.013130, abs=1e-6)
    assert entry.metadata["metadata/source/kAlpha1@units"] == "angstrom"


# How the reader uses the parsers


def test_config_file_is_valid():
    """
    The config file of the parsers fits NXxrd_pan and has no broken links.

    Before, q_data/q_perpendicular linked to the group experiment_result.
    """
    config = XRDReader.parser_configs[XrdParser]
    assert_valid_config(
        str(config), "NXxrd_pan", ignore_undocumented=True, reader="xrd"
    )


def test_converts_xrdml_file():
    """The reader converts the example file with the config file of the parsers."""
    reader = XRDReader()
    template = reader.read(template={}, file_paths=(str(XRDML_FILE),))
    assert template[INTENSITY].shape == (5027,)
    assert reader.config_file.name == "xrd_pan.json"


def test_two_xrd_files_fail(tmp_path):
    """Two XRD files in one conversion give a clear error."""
    other = tmp_path / "other.xrdml"
    shutil.copy(XRDML_FILE, other)
    with pytest.raises(ValueError, match="one XRD file at a time"):
        convert(XRDML_FILE, other)


@pytest.mark.parametrize("skip_unsupported", [False, True])
def test_other_file(tmp_path, skip_unsupported):
    """
    A file that no parser reads stops the conversion with an error. With
    skip_unsupported, it is skipped and the XRD file is still converted.
    """
    other = tmp_path / "notes.txt"
    other.write_text("Some notes\n")
    if not skip_unsupported:
        with pytest.raises(UnsupportedFileError, match="notes.txt"):
            convert(other, XRDML_FILE)
        return
    template = convert(other, XRDML_FILE, skip_unsupported=True)
    assert template[INTENSITY].shape == (5027,)


def test_no_xrd_file_fails():
    """A conversion without an XRD file gives a clear error."""
    with pytest.raises(ValueError, match="No XRD file was given"):
        convert()


def test_data_from_python_object():
    """XRD data that is already read can be given as an object instead of a file."""
    reader = XRDReader()
    template = reader.read(template={}, objects=(read_file(str(XRDML_FILE)),))
    assert template[INTENSITY].shape == (5027,)
    assert np.array_equal(
        template[INTENSITY], convert(XRDML_FILE)[INTENSITY], equal_nan=True
    )


def test_user_config_and_eln_file(tmp_path):
    """
    A config file of the user wins over the config file of the parsers, and
    it can take values from an ELN file with "@eln".
    """
    config = tmp_path / "my_config.json"
    config.write_text(json.dumps({"/ENTRY/title": "@eln"}))
    eln = tmp_path / "eln_data.yaml"
    eln.write_text("title: My XRD scan\n")
    template = convert(config, eln, XRDML_FILE)
    assert template["/ENTRY[entry]/title"] == "My XRD scan"
    assert INTENSITY not in template


@pytest.mark.parametrize("count", [1, 5027], ids=["one-value", "same-values"])
def test_fixed_omega(count):
    """
    An Omega axis with only one value, or with the same value everywhere,
    can be converted. Omega start and end are that value, and no Omega step
    is written. Before, this failed with "zero-size array".
    """
    raw = read_file(str(XRDML_FILE))
    raw["Omega"] = raw["Omega"][:1].repeat(count)
    value = raw["Omega"][0].magnitude
    template = XRDReader().read(template={}, objects=(raw,))
    omega = "/ENTRY[entry]/experiment_config/omega"
    assert template[f"{omega}/start"] == value
    assert template[f"{omega}/end"] == value
    assert f"{omega}/step" not in template
    assert template[INTENSITY].shape == (5027,)
