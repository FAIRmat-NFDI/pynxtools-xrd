# Convert X-ray powder diffraction data and metadata to NeXus

## Who is this tutorial for?

This document is for X-ray diffraction scientists who want to standardize their research data by converting these into a NeXus standardized format.

## What should you know before this tutorial?

- You should have a basic understanding of [NeXus and FAIRmat's contribution to NeXus](https://github.com/FAIRmat-NFDI/nexus_definitions) and [`pynxtools`](https://github.com/FAIRmat/pynxtools)

## What you will know at the end of this tutorial?

You will have a basic understanding how to use pynxtools-xrd for converting XRD data to a NeXus/HDF5 file.

## Steps

### Installation

See [the installation tutorial](installation.md) for how to install pynxtools together with the XRD reader plugin.

### Running the reader from the command line

An example command to run the XRD reader in `pynxtools`:

```console
user@box:~$ pynx convert <xrd-file path> --reader xrd --nxdl NXxrd_pan --output <output-file path>.nxs
```

The XRD file can be a PANalytical `.xrdml`, a Rigaku `.rasx` or a Bruker `.brml` file, and the reader checks its content to find out which. Give one XRD file per conversion. You can find an example `.xrdml` file in `tests/data/xrdml_918-16_10`.

You can add an ELN file (`.yaml`) and a config file of your own (`.json`) to the command. The values of the ELN file are only written where the config file names them with `@eln`. See [Learn > Reader architecture](../learn/architecture.md) for how the reader works and which config file it uses.

**Congrats! You now have a NeXus file!**

