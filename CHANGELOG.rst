Notable changes to this project will be documented in this file.
The format is based on `Keep a Changelog <https://keepachangelog.com/en/1.0.0/>`__.

Unreleased
==========
  * Primary header validation now handles the 14-bit `CCSDS_SEQUENCE_COUNT` rolling over to 0: an in-order rollover no longer warns about out-of-order packets, and packets missing across a rollover are reported (`Issue #170 <https://github.com/CCSDSPy/ccsdspy/issues/170>`_)
  * Variable length arrays (`array_shape="expand"` or sized by another field) with elements that are not 8, 16, 32 or 64 bits long, such as 12 or 24 bits, are now decoded correctly. Previously they were returned with wrong values or raised an error.
  * A last packet which is cut off is now left out when loading with `VariableLength`, as it already was with `FixedLength`. Previously it was returned as a packet with every field set to zero, which also led to false warnings about multiple APIDs and out-of-order packets, including from `utils.validate()`.
  * Calling `add_converted_field()` more than once with the same input field now keeps every converted field. Previously only the last one was returned by `load()`.
  * Fields of type `float` and `str` which do not start on a byte boundary, for example after a 4 bit field, are now decoded correctly. Previously they were returned with wrong values or raised an error, as did integer fields which span nine bytes (58 to 64 bits long) and fields which follow a variable length array that does not end on a byte boundary.
  * Fields of type `str` which are 3, 5, 6 or 7 bytes long are no longer returned with added zero bytes in front, such as `b'\x00ABC'` for `b'ABC'`.

Version 2.1.0 - 2026-10-28
==========================
  * The function `utils.iter_packet_bytes()` now supports reading from blocking binary streams, such as from a socket. The user is responsibile for aligning the stream so that reading starts at the beginning of a packet. See an example at :doc:`/user-guide/utils`.
  * Fixed missing import in Synthetic Packets Documentation (`Pull Request 163 <https://github.com/CCSDSPy/ccsdspy/pull/163>`_)
  * When loading array fields from a CSV file, the array dimensions may now include whitespace (`Pull Request #161 <https://github.com/CCSDSPy/ccsdspy/pull/161>`_)
  * A packet APID, name, and description can now be specified when loading a packet definition from a CSV (`Issue #159 <https://github.com/CCSDSPy/ccsdspy/issues/159>`_)

Version 2.0.1 - 2026-08-12
==========================
  * Changed logging to file setting to False by default, to prevent an import-time crash on machines that don't have a writable home directory (`Issue #156 <https://github.com/CCSDSPy/ccsdspy/issues/156>`_)
  * Fixed encoding issue bug with fill fields (`Pull Request #157 <https://github.com/CCSDSPy/ccsdspy/pull/157>`_)

Version 2.0.0 - 2026-06-10
===========================
  * New capabilities to generate synthetic packets based on existing packet definitions. See documentation at :doc:`/user-guide/synthetic`.
  * Change to use built-in logging module instead of issuing `Warning`'s. See documentation at :doc:`/user-guide/logging`.
  * Optional fields in packet definitions to supply and acccess metadata such as descriptions of packet fields and APID for packets. 
  * Drop support for Python <3.10.

Coinciding with this release is the release of `SPaC-kit <https://ccsdspy.github.io/SPaC-Kit>`_. Funded through a ROSES High-Priority Open-Source Software award, `SPaC-kit <https://ccsdspy.github.io/SPaC-Kit>`_ extends the capabilities of ccsdspy to streamline CCSDS Space Packet management for flight missions. It provides a GitHub repository template for defining and documenting mission packet formats (see the `Europa Clipper example <https://nasa-jpl.github.io/spac-kit-europa-clipper/>`_). Mission-specific packet definitions are distributed as SPaC-kit plugins and can be used with SPaC-kit utilities to parse and generate test datasets.
    
Version 1.4.3 - 2025-11-06
============================
  * Add explicit support up to Python 3.13.

Version 1.4.2 - 2025-06-08
============================
  * Fixed bug in `pkt.load()` where `IndexError` would be thrown when <6 bytes of garbage at ened of file (`Issue #139 <https://github.com/CCSDSPy/ccsdspy/issues/139>`_)
  * Fixed bug in `utils.split_by_apid()` where `IndexError` would be thrown when <6 bytes of garbage at end of file (`Discussion #105 <https://github.com/CCSDSPy/ccsdspy/discussions/105>`_)

Version 1.4.1 - 2025-03-19
============================
  * Updates the `ccsdspy.utils.validate()` function so that packets are split by APID before primary headers data is parsed. This change allows for more accurate validation of the primary headers and APIDs.
  * This removes potentially misleading warnings from `read_primary_headers` for having multiple apids, having missing or out of order sequence counts.

Version 1.4.0 - 2025-03-05
============================
  * Enhanced Docstrings to call out `Raises` and `Warns` 
  * Updated sphinx docs to include descriptions of file and packet checks when loading files. 
  * Introduced new `utils.validate()` function for high-level validation of CCSDS packet files:
    
    * Checks file integrity (e.g., truncation or extra bytes) and header consistency.
    * Returns a list of warnings or exceptions (e.g., "UserWarning: File appears truncated" or "UserWarning: Found unknown APID") encountered during validation.
      
  * Supports optional `valid_apids` parameter to warn about unexpected APIDs.

Version 1.3.3 - 2025-01-31
============================
  * Fix bug where `converters.PolyConverter` and `converters.LinearConverter` would raise an exception when the field array was unsigned and coefficient was negative (`Issue #132 <https://github.com/CCSDSPy/ccsdspy/issues/132>`_)

Version 1.3.2 - 2024-10-17
============================
  * Add support for NumPy >2.0, while maintining support for <2.0
  * Fix link to bluebook and update sequence control field

Version 1.3.1 - 2024-07-30
============================
  * Pin NumPy under 2.0 to Dependencies (Support for NumPy 2 will come at a later date)

Version 1.3.0 - 2024-05-24
============================
  * Added support for custom byte orderings in  `ccsdspy.PacketField` and `ccsdspy.PacketArray`. You can now pass strings like `byte_order="3412"` in addition to `byte_order="big"` and `byte_order="little"`. (Discussion `#110 <https://github.com/CCSDSPy/ccsdspy/discussions/110>`_)

  * Implement loading variable length packets from CSV (`Issue #115 <https://github.com/CCSDSPy/ccsdspy/issues/115>`_)
  * Add documentation page: :doc:`/user-guide/loadfile`
  * Accept CCSDS header fields as converter inputs (`PR #118 <https://github.com/CCSDSPy/ccsdspy/pull/118>`_)
  * Add support `pkt.load(fh, reset_file_obj=True)` keyword argument which resets file handle to original position before loading (`Issue #111 <https://github.com/CCSDSPy/ccsdspy/issues/111>`_)
    
Version 1.2.1 - 2023-11-26
==========================
  * Fixed bug/regression introduced in 1.2.0 from signed integer patch (Discussion `#101 <https://github.com/CCSDSPy/ccsdspy/discussions/101>`_)
  * Fixed bug with expanding fields that occur in the middle of the packet (Discussion `#102 <https://github.com/CCSDSPy/ccsdspy/discussions/102>`_)

Version 1.2.0 - 2023-09-27
==========================
  * Add new class `~ccsdspy.converters.StringifyBytesConverter`, which can be used to inspect individual bytes in string representations such as binary, hexadecimal, or octal. For an introduction to post-processing transformations, see the documentation at :doc:`/user-guide/converters`.
  * Fixed issue with parsing signed integers that are not aligned to byte boundaries (Issues `#80 <https://github.com/CCSDSPy/ccsdspy/issues/80>`_ and `#76 <https://github.com/CCSDSPy/ccsdspy/issues/76>`_)
  * Corrected several spelling errors and typos in the documentation.

Version 1.1.0 - 2023-04-11
==========================
  * Added a `~ccsdspy.converters` system, which applies post-process to decoded packet fields. This post-processing includes applying linear/polynomial calibration curves, dictionary replacement, and time parsing. See the documentation at :doc:`/user-guide/converters`.

  * Major extensions to `~ccsdspy.VariableLength` class to support arrays whose length is determined by another field. See documentation at :doc:`/user-guide/variablelength`.
  * Added the following utility functions to the `ccsdspy.utils` module. See documentation at :doc:`/user-guide/utils`.
    
    * `~ccsdspy.utils.read_primary_headers()`
    * `~ccsdspy.utils.iter_packet_bytes()`
    * `~ccsdspy.utils.split_packet_bytes()`
    * `~ccsdspy.utils.count_packets()`
    * `~ccsdspy.utils.get_packet_apid()`
    * `~ccsdspy.utils.get_packet_total_bytes()`

  * Add warnings when issues are detected in the primary headers when loading data. Warnings are issued in the following scenarios. This information can also be found in the documentation for the `~FixedLength.load()` method.

    * `UserWarning`: The CCSDS sequence count headers are not in order
    * `UserWarning`: The CCSDS sequence count headers indicate missing packets
    * `UserWarning`: There was more than one APID present in the decoded stream
      
Version 1.0.0 - 2023-02-02
===========================
  * Major new documentation added and re-organization.
  * Started tracking coverage percentage
  * Repackaging using pyproject.toml file

Version 0.0.13 - 2023-01-03
===========================
  * Added the ability to parse variable length files
  * Added the ability to specify packet field that are arrays
  * Added the ability to define a packet through a csv file
  * Added github actions to perform continuous integration
  * Specified black as the only accepted code formatter

Version 0.0.12 - 2022-08-06
===========================

  * Add split_by_apid() function and command line interface `python -m ccsdspy split`.

Version 0.0.9 - 2018-11-19
==========================

  * Improve handling of packet definitions with intermittently specified bit_offset (ie. some bit_offset specified, others None).
  * Respect byte_ordering for float datatypes.

Version 0.0.8 - 2018-10-11
==========================

  * Removed astropy dependency. Changes return type of ccsdspy.FixedLength.load from astropy.table.Table to OrderedDict.
  * Added CHANGELOG.
