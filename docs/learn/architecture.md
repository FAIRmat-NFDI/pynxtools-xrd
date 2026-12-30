# Reader architecture

`pynxtools-xrd` is a `pynxtools` reader plugin, built on the [`MultiFormatReader`](https://fairmat-nfdi.github.io/pynxtools/how-tos/use-multi-format-reader.html){:target="_blank" rel="noopener"} of `pynxtools`. This page explains how the input files are read, which config file is used, and where a new file format would go.

## How the input files are read

`XRDReader` (`src/pynxtools_xrd/reader.py`) is registered as the `xrd` reader. When you start a conversion, `pynxtools` looks at each input file and chooses the file parser that can read it. The reader has three file parsers, one for each format, in `src/pynxtools_xrd/parsers.py`:

| Parser        | Format                 | What it checks in the file                                                        |
| ------------- | ---------------------- | --------------------------------------------------------------------------------- |
| `XrdmlParser` | PANalytical `.xrdml`   | The root element `xrdMeasurements` with the xrdml namespace, which also gives the version of the format. |
| `RasxParser`  | Rigaku `.rasx`         | A zip archive with a profile (the measured data) and the measurement conditions. |
| `BrmlParser`  | Bruker `.brml`         | A zip archive with `Experiment0/DataContainer.xml`.                               |

So the parsers do not rely on the file extension alone. If no parser can read a file, the conversion stops with an error that explains why. Add `--skip-unsupported` to the command to skip such files with a warning instead.

The files themselves are read by [`fairmat-readers-xrd`](https://github.com/FAIRmat-NFDI/readers-xrd){:target="_blank" rel="noopener"}. The parsers put its arrays, such as the intensity and the scan axes, into the data of the entry, and all other values into its metadata. They also add the start, end and step of the `2Theta` and `Omega` axes. Each conversion reads exactly one XRD file, because the reader writes one NeXus entry per conversion.

You can also give XRD data that is already read in Python, as an object instead of a file. The object is a dict as `fairmat-readers-xrd` returns it, for example from `read_file("scan.xrdml")`.

## The config file

The three parsers share one config file, `config/xrd_pan.json`, which maps the data with `@data` and the metadata with `@attrs`. The reader gives it to `XrdParser`, the parent class of the three parsers, in `parser_configs`, so it is used for every format. If you give your own config file (`-c` or a `.json` input file), it is used instead.

An ELN file (`.yaml`) is read by `pynxtools` itself. Its values end up in the NeXus file only where a config file names them with `@eln`, for example `"/ENTRY/title": "@eln"`. The default config file does not name any ELN values yet, so to add values from an ELN file, use your own config file.

## Adding a new file format

1. Add a subclass of `XrdParser` to `parsers.py`. Give it its file extension, a `read_file` method that reads the file into a dict as `fairmat-readers-xrd` does, and a `matches_file` method that checks the content of the file.
2. Add the parser to `file_parsers` in `XRDReader`.
3. If its data does not fit `xrd_pan.json`, add a config file for it to `parser_configs`.
4. Add an example file and its reference NeXus file under `tests/data/`, and a test case for it in `tests/test_reader.py`.
