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
"""XRD reader built on MultiFormatReader."""

from importlib.resources import files
from importlib.resources.abc import Traversable
from typing import Any, ClassVar

from pynxtools.dataconverter.readers.multi.reader import MultiFormatReader
from pynxtools.dataconverter.readers.parsers.file_parser import FileParser
from pynxtools.dataconverter.readers.parsers.parsed_data import ParsedData

from pynxtools_xrd.parsers import (
    BrmlParser,
    RasxParser,
    XrdmlParser,
    XrdParser,
    make_entry,
)


class XRDReader(MultiFormatReader):
    """Reads XRD files of PANalytical (.xrdml), Rigaku (.rasx) and Bruker
    (.brml) instruments into a NeXus template.
    """

    supported_nxdls = ["NXxrd_pan"]

    # pynxtools finds the parser for each data file.
    file_parsers: ClassVar[list[type[FileParser]]] = [
        XrdmlParser,
        RasxParser,
        BrmlParser,
    ]
    # The three formats share one config file, so it is given to their
    # shared parent class. A config file of the user (-c or a .json input
    # file) wins over it.
    parser_configs: ClassVar[dict[type[FileParser], Traversable]] = {
        XrdParser: files("pynxtools_xrd") / "config" / "xrd_pan.json",
    }

    def __init__(self, *args, **kwargs):
        """Set up the files that the reader reads itself: ELN and config files."""
        super().__init__(*args, **kwargs)
        self.extensions = {
            ".yaml": self.handle_eln_file,
            ".yml": self.handle_eln_file,
            ".json": self.set_config_file,
        }
        # The entry from a Python object, see handle_objects.
        self.object_entry: ParsedData | None = None

    def handle_objects(self, objects: tuple[Any]) -> dict[str, Any]:
        """
        Use XRD data that is already read, instead of a file.

        The first object must be a dict as fairmat-readers-xrd returns it,
        e.g. from read_file("scan.xrdml"). It is only used if no XRD file
        is given. No parser reads the object, so the config file of the
        parsers is used here, unless the user gave one.
        """
        self.object_entry = None
        if objects and isinstance(objects[0], dict):
            self.object_entry = make_entry(objects[0])
            if not self.user_config_files:
                self.config_file = self.parser_configs[XrdParser]
        return {}

    def combine_entries(self, name: str, entries: list[ParsedData]) -> ParsedData:
        """
        Stop with a clear error if more than one XRD file is given.

        Each XRD file gives the entry "entry", and the reader writes one
        entry per conversion.
        """
        names = ", ".join(str(entry.source) for entry in entries)
        raise ValueError(
            f"The xrd reader converts one XRD file at a time, but got {names}. "
            "Please convert these files separately."
        )

    def post_process(self) -> dict[str, Any]:
        """
        Use the entry from a Python object if no XRD file was read.

        Raises:
            ValueError: If there is neither an XRD file nor an object.
        """
        if not self.parsed and self.object_entry is not None:
            self.parsed["entry"] = self.object_entry
        if not self.parsed:
            raise ValueError(
                "No XRD file was given. The xrd reader needs one file of these "
                "formats: .xrdml, .rasx or .brml."
            )
        return {}


READER = XRDReader
