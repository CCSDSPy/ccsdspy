"""Tests for complex byte orderings, eg. 3412.

The test data covers all XTCE orderings requested in
  https://github.com/CCSDSPy/ccsdspy/discussions/110

See also:
  ccsdspy/tests/data/byte_order/byte_order_packets.py
"""

import glob
import io
import itertools
import os
import string

import numpy as np
import pytest

from ccsdspy import (
    PacketField,
    PacketArray,
    VariableLength,
    FixedLength,
)

# Current directory of the module we are in.
CUR_DIR = os.path.dirname(os.path.abspath(__file__))

# The test_byte_order function takes combinational variations of arguments.
# These constants and the itertools.product() function create these
# combinations.
PARAM_BYTE_ORDER_FILES = glob.glob(f"{CUR_DIR}/data/byte_order/byteorder*.bin")
PARAM_CLASSES = [FixedLength, VariableLength]
PARAM_DECODEMETHODS = ["array", "fields", "multiarray"]
PARAM_OPTIONS = list(itertools.product(PARAM_BYTE_ORDER_FILES, PARAM_CLASSES, PARAM_DECODEMETHODS))


@pytest.mark.parametrize("bin_file,cls,decode_method", PARAM_OPTIONS)
def test_byte_order(bin_file, cls, decode_method):
    """Test loading a .bin file and matching its contents to its .csv
    counterpart.

    See also:
      ccsdspy/tests/data/byte_order/byte_order_packets.py
    """
    csv_file = bin_file.replace(".bin", ".csv")
    assert os.path.exists(bin_file)
    assert os.path.exists(csv_file)

    byte_order = os.path.basename(bin_file).split(".")[0].split("_")[1]
    assert all((char in string.digits) for char in byte_order)

    # Parse CSV file
    expected_file_data = []

    with open(csv_file) as fh:
        for line in fh:
            line_values = [int(v) for v in line.strip().split(",")]
            expected_file_data.append(line_values)

    expected_file_data = np.array(expected_file_data)

    if decode_method in ("array", "multiarray", "expand"):
        shape = {
            "array": 80,
            "multiarray": (40, 2),
            "expand": "expand",
        }[decode_method]

        # Build Packet with PacketArray instance
        packet = cls(
            [
                PacketArray(
                    name="body",
                    data_type="uint",
                    array_shape=shape,
                    bit_length=8 * len(byte_order),
                    byte_order=byte_order,
                )
            ]
        )
        result = packet.load(bin_file)

        for got_data, expected_data in zip(result["body"], expected_file_data):
            if decode_method == "multiarray":
                expected_data = np.array(expected_data).reshape(shape)

            np.testing.assert_array_equal(got_data, expected_data)
    else:
        # Build Packet with individual fields
        packet_fields = []

        for i in range(80):
            packet_fields.append(
                PacketField(
                    name=f"body{i}",
                    data_type="uint",
                    bit_length=8 * len(byte_order),
                    byte_order=byte_order,
                )
            )
        packet = cls(packet_fields)
        result = packet.load(bin_file)

        for pkt_num, expected_data in enumerate(expected_file_data):
            got_data = [result[f"body{i}"][pkt_num] for i in range(80)]
            np.testing.assert_array_equal(got_data, expected_data)


def test_expanding():
    """Simple test for expanding fields."""
    bin_file = f"{CUR_DIR}/data/byte_order/byteorder_1234.bin"
    test_byte_order(bin_file, VariableLength, "expand")


def _wrap_in_packet(body):
    """Put a primary header for APID 77 in front of a packet body."""
    header = bytes([0x00, 0x4D, 0xC0, 0x00]) + (len(body) - 1).to_bytes(2, "big")
    return header + body


@pytest.mark.parametrize("cls", PARAM_CLASSES)
@pytest.mark.parametrize("bit_length", [16, 24, 32, 40, 48, 56, 64])
def test_little_endian_uint_every_byte_width(cls, bit_length):
    """Little endian integers decode for every whole number of bytes, not
    only the widths that match a NumPy integer size.
    """
    body = bytes(range(1, bit_length // 8 + 1))
    packet = cls(
        [PacketField(name="value", data_type="uint", bit_length=bit_length, byte_order="little")]
    )

    result = packet.load(io.BytesIO(_wrap_in_packet(body) * 2))

    assert result["value"].tolist() == [int.from_bytes(body, "little")] * 2


@pytest.mark.parametrize("cls", PARAM_CLASSES)
@pytest.mark.parametrize("bit_length", [24, 40, 48, 56])
def test_little_endian_int_odd_byte_width(cls, bit_length):
    """Signed little endian integers keep their sign and value at widths
    that are padded to a wider NumPy integer.
    """
    body = (-2).to_bytes(bit_length // 8, "little", signed=True)
    packet = cls(
        [PacketField(name="value", data_type="int", bit_length=bit_length, byte_order="little")]
    )

    result = packet.load(io.BytesIO(_wrap_in_packet(body) * 2))

    assert result["value"].tolist() == [-2, -2]


@pytest.mark.parametrize("cls", PARAM_CLASSES)
def test_little_endian_array_odd_byte_width(cls):
    """Each element of a little endian array is swapped on its own."""
    body = bytes([1, 2, 3, 4, 5, 6])
    packet = cls(
        [
            PacketArray(
                name="value", data_type="uint", bit_length=24, array_shape=2, byte_order="little"
            )
        ]
    )

    result = packet.load(io.BytesIO(_wrap_in_packet(body) * 2))

    assert result["value"].tolist() == [[0x030201, 0x060504]] * 2


def test_little_endian_encode_decode_roundtrip(tmp_path):
    """Fields written by to_file() load back to the same values, including
    a little endian field that does not start on a byte boundary.
    """
    packet = FixedLength(
        [
            PacketField(name="flags", data_type="uint", bit_length=4),
            PacketField(name="count", data_type="uint", bit_length=16, byte_order="little"),
            PacketField(name="time", data_type="uint", bit_length=24, byte_order="little"),
            PacketField(name="level", data_type="int", bit_length=24, byte_order="little"),
            PacketField(name="spare", data_type="uint", bit_length=4),
        ]
    )
    data = {
        "flags": np.array([0xA, 0x5]),
        "count": np.array([0x1234, 0xFEDC]),
        "time": np.array([0x123456, 0xABCDEF]),
        "level": np.array([-2, 70000]),
        "spare": np.array([0x3, 0xC]),
    }
    bin_file = tmp_path / "packets.bin"

    packet.to_file(str(bin_file), pkt_type=0, apid=77, sec_header_flag=0, seq_flag=3, data=data)
    result = packet.load(str(bin_file))

    for name, values in data.items():
        assert result[name].tolist() == values.tolist()
