# SPDX-FileCopyrightText: The pynxtools-xrd Authors
#
# This file is part of pynxtools-xrd.
#
# SPDX-License-Identifier: Apache-2.0
"""File parsers for the XRD formats of PANalytical, Rigaku and Bruker.

The files are read by fairmat-readers-xrd. The parsers here check that a
file has the right format, and turn what fairmat-readers-xrd returns into
the ParsedData of pynxtools: arrays in ``data``, all other values in
``metadata``.
"""

import re
import zipfile
from typing import Any

import flatdict
import numpy as np
import pint
from fairmat_readers_xrd.readers import (
    read_bruker_brml,
    read_panalytical_xrdml,
    read_rigaku_rasx,
)
from pynxtools.dataconverter.readers.parsers.file_parser import FileParser
from pynxtools.dataconverter.readers.parsers.parsed_data import ParsedData
from pynxtools.dataconverter.readers.parsers.probe import FileProbe

# Units with a short name that is not ASCII, and the name to write instead.
UNIT_NAMES = {"Å": "angstrom"}

# The xrdml namespace holds the version of the format, e.g.
# "http://www.xrdml.com/XRDMeasurement/1.6".
XRDML_NAMESPACE = re.compile(r"www\.xrdml\.com/XRDMeasurement/(\d+(?:\.\d+)*)")


def _get_minimal_step(lst: list[float] | np.ndarray) -> float | None:
    """
    Return the smallest step between two neighboring values that is not 0.

    The step is rounded to 6 decimals. Example: for [4.0, 4.005, 4.01] the
    step is 0.005. If all values are the same, or there is only one value,
    there is no step and None is returned.
    """
    lst1 = np.roll(lst, -1)
    diff = np.abs(np.subtract(lst, lst1))
    steps = diff[diff != 0]
    if steps.size == 0:
        return None

    return round(np.min(steps), 6)


def _extract_experiment_config(data: dict[str, Any]) -> dict[str, Any]:
    """
    Return the start, end and step of the 2Theta and Omega scan axes.

    Example: an axis "2Theta" gives the keys "2Theta_start", "2Theta_end"
    and "2Theta_step". An axis that the file does not have is left out.
    """
    axes = ("2Theta", "Omega")
    config: dict[str, Any] = {}

    for axis in axes:
        values = data.get(axis)
        if values is None:
            continue

        config[f"{axis}_start"] = values[0]
        config[f"{axis}_end"] = values[-1]
        step = _get_minimal_step(values)
        if step is not None:
            config[f"{axis}_step"] = step

    return config


def _normalize_units(data: dict[str, Any]) -> None:
    """Write units with a non-ASCII short name by their full name, e.g. Å as angstrom."""
    for key, value in data.items():
        if key.endswith("@units"):
            data[key] = UNIT_NAMES.get(value, value)


def _split_quantities(values: dict[str, Any]) -> dict[str, Any]:
    """
    Split each pint quantity into its number and its unit.

    Example: {"voltage": 45 kV} becomes {"voltage": 45, "voltage@units": "kV"}.
    Nested dicts are split too. The dict is changed in place and returned.
    """
    for key, value in list(values.items()):
        if isinstance(value, pint.Quantity):
            values[key] = value.magnitude
            values[f"{key}@units"] = format(value.units, "~")
        if isinstance(value, dict):
            values[key] = _split_quantities(value)
    return values


def make_entry(raw: dict[str, Any]) -> ParsedData:
    """
    Turn what fairmat-readers-xrd read from a file into one ParsedData.

    The nested keys are joined with "/", e.g. "metadata/source/voltage".
    Arrays (intensity and the axes) go into ``data``, all other values into
    ``metadata``. The start, end and step of the scan axes are added to the
    metadata.
    """
    values = dict(flatdict.FlatDict(_split_quantities(raw), delimiter="/"))
    values.update(_extract_experiment_config(values))
    _normalize_units(values)

    entry = ParsedData()
    for key, value in values.items():
        if isinstance(value, np.ndarray):
            entry.data[key] = value
        else:
            entry.metadata[key] = value
    return entry


class XrdParser(FileParser):
    """
    The part that the three XRD parsers share.

    Each parser reads one format with fairmat-readers-xrd and gives one
    entry, named "entry". The reader gives this class the config file, so
    all three formats use the same one.
    """

    @staticmethod
    def read_file(file_path: str) -> dict[str, Any]:
        """Read the file with fairmat-readers-xrd. Each parser sets its own reader."""
        raise NotImplementedError

    def _parse(self, probe: FileProbe, **options: Any) -> dict[str, ParsedData]:
        """Read the file and return its one entry, named "entry"."""
        return {"entry": make_entry(self.read_file(str(probe.path)))}


def _zip_names(probe: FileProbe) -> list[str]:
    """Return the names of the files in a zip archive, or [] for another file."""
    if not probe.is_zip:
        return []
    with zipfile.ZipFile(probe.path) as archive:
        return archive.namelist()


class XrdmlParser(XrdParser):
    """Reads .xrdml files of PANalytical (Malvern Panalytical) instruments."""

    supported_file_extensions = (".xrdml",)
    supported_vendor = "PANalytical"

    @staticmethod
    def read_file(file_path: str) -> dict[str, Any]:
        """Read the file with the xrdml reader of fairmat-readers-xrd."""
        return read_panalytical_xrdml(file_path)

    @classmethod
    def matches_file(cls, probe: FileProbe) -> bool:
        """
        Check that the file is an xrdml file.

        An xrdml file is XML text. Its root element is "xrdMeasurements",
        with the xrdml namespace, e.g. "http://www.xrdml.com/XRDMeasurement/1.6".
        """
        text = probe.text_head
        return (
            text is not None
            and "<xrdMeasurements" in text
            and XRDML_NAMESPACE.search(text) is not None
        )

    @classmethod
    def detect_version(cls, probe: FileProbe) -> str | None:
        """Return the version of the xrdml format from its namespace, e.g. "1.6"."""
        match = XRDML_NAMESPACE.search(probe.text_head or "")
        return match[1] if match else None


class RasxParser(XrdParser):
    """Reads .rasx files of Rigaku instruments."""

    supported_file_extensions = (".rasx",)
    supported_vendor = "Rigaku"

    @staticmethod
    def read_file(file_path: str) -> dict[str, Any]:
        """Read the file with the rasx reader of fairmat-readers-xrd."""
        return read_rigaku_rasx(file_path)

    @classmethod
    def matches_file(cls, probe: FileProbe) -> bool:
        """
        Check that the file is a rasx file.

        A rasx file is a zip archive with at least one profile (the measured
        data, e.g. "Data0/Profile0.txt") and the measurement conditions
        (e.g. "Data0/MesurementConditions0.xml", spelled like this by Rigaku).
        """
        names = _zip_names(probe)
        return any("Profile" in name for name in names) and any(
            "MesurementConditions" in name for name in names
        )


class BrmlParser(XrdParser):
    """Reads .brml files of Bruker instruments."""

    supported_file_extensions = (".brml",)
    supported_vendor = "Bruker"

    @staticmethod
    def read_file(file_path: str) -> dict[str, Any]:
        """Read the file with the brml reader of fairmat-readers-xrd."""
        return read_bruker_brml(file_path)

    @classmethod
    def matches_file(cls, probe: FileProbe) -> bool:
        """
        Check that the file is a brml file.

        A brml file is a zip archive. fairmat-readers-xrd reads the first
        experiment in it, which starts with "Experiment0/DataContainer.xml".
        """
        return "Experiment0/DataContainer.xml" in _zip_names(probe)
