"""Tests for VariableLength class and data in tests/data/var_length"""

import io
import os
import struct

import numpy as np
import pytest

from .. import VariableLength, PacketField, PacketArray


@pytest.mark.parametrize("include_primary_header", [True, False])
def test_var_length_data(include_primary_header):
    dir_path = os.path.dirname(os.path.realpath(__file__))
    bin_path = os.path.join(dir_path, "data", "var_length", "var_length_packets.bin")

    pkt = VariableLength(
        [
            PacketArray(
                name="data",
                data_type="uint",
                bit_length=16,
                array_shape="expand",
            )
        ]
    )

    field_arrays = pkt.load(bin_path, include_primary_header=include_primary_header)

    assert field_arrays["data"].dtype == object
    assert field_arrays["data"].size == 10
    assert all([arr.itemsize == 2 for arr in field_arrays["data"]])

    sizes = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29]

    for i in range(len(sizes)):
        try:
            assert field_arrays["data"][i].shape == (sizes[i],)
        except:
            import pdb

            pdb.set_trace()

        expected = np.arange(sizes[i], dtype="uint16") + sizes[i]
        assert np.all(field_arrays["data"][i] == expected)


@pytest.mark.parametrize("include_primary_header", [True, False])
def test_var_length_data_with_footer(include_primary_header):
    dir_path = os.path.dirname(os.path.realpath(__file__))
    bin_path = os.path.join(dir_path, "data", "var_length", "var_length_packets_with_footer.bin")

    pkt = VariableLength(
        [
            PacketArray(
                name="data",
                data_type="uint",
                bit_length=16,
                array_shape="expand",
            ),
            PacketField(name="footer", data_type="uint", bit_length=16),
        ]
    )

    field_arrays = pkt.load(bin_path, include_primary_header=include_primary_header)

    assert field_arrays["data"].dtype == object
    assert field_arrays["data"].size == 10
    assert np.all(field_arrays["footer"] == 1)

    sizes = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29]

    for i in range(10):
        assert field_arrays["data"][i].shape == (sizes[i],)
        expected = np.arange(sizes[i], dtype="uint16") + sizes[i]
        assert np.all(field_arrays["data"][i] == expected)


@pytest.mark.parametrize("include_primary_header", [True, False])
def test_var_length_double_varfield_with_footer(include_primary_header):
    dir_path = os.path.dirname(os.path.realpath(__file__))
    bin_path = os.path.join(
        dir_path, "data", "var_length", "var_length_packets_double_varfield_with_footer.bin"
    )

    pkt = VariableLength(
        [
            PacketField(name="data1_len", data_type="uint", bit_length=8),
            PacketArray(
                name="data1",
                data_type="uint",
                bit_length=16,
                array_shape="data1_len",
            ),
            PacketField(name="data2_len", data_type="uint", bit_length=8),
            PacketArray(
                name="data2",
                data_type="uint",
                bit_length=16,
                array_shape="data2_len",
            ),
            PacketField(name="footer", data_type="uint", bit_length=16),
        ]
    )

    field_arrays = pkt.load(bin_path, include_primary_header=include_primary_header)

    # Check footer
    assert np.all(field_arrays["footer"] == 1)

    # Check data1 array
    assert field_arrays["data1"].dtype == object
    assert field_arrays["data1"].size == 10
    sizes = [2, 3, 5, 7, 11, 13, 17, 19, 23, 29]

    for i in range(10):
        assert field_arrays["data1"][i].shape == (sizes[i],)
        expected = np.arange(sizes[i], dtype="uint16") + sizes[i]
        assert np.all(field_arrays["data1"][i] == expected)

    # Check data2 array
    assert field_arrays["data2"].dtype == object
    assert field_arrays["data2"].size == 10
    sizes = [5, 7, 2, 8, 3, 41, 42, 1, 3, 4]

    for i in range(10):
        assert field_arrays["data2"][i].shape == (sizes[i],)
        expected = np.arange(sizes[i], dtype="uint16")
        assert np.all(field_arrays["data2"][i] == expected)


@pytest.mark.parametrize("array_shape", ["expand", "data_len"])
@pytest.mark.parametrize("byte_order", ["big", "little"])
@pytest.mark.parametrize("bit_length", [8, 12, 16, 24, 40, 48, 64])
def test_var_length_element_sizes(tmp_path, bit_length, byte_order, array_shape):
    """Elements of any size must be read back, not only those of 8, 16, 32 and 64 bits."""
    if byte_order == "little" and bit_length % 8 != 0:
        pytest.skip("little endian needs whole bytes")

    max_value = 2**bit_length - 1
    values = [[1, 2, 3, max_value], [], [max_value - 1, 5]]
    file_bytes = b""

    for i, packet_values in enumerate(values):
        bits = f"{len(packet_values):08b}"
        for value in packet_values:
            if byte_order == "little":
                value = int.from_bytes(value.to_bytes(bit_length // 8, "little"), "big")
            bits += f"{value:0{bit_length}b}"
        bits += f"{1000 + i:016b}"
        body = int(bits, 2).to_bytes(len(bits) // 8, "big")
        file_bytes += struct.pack(">HHH", 10, (3 << 14) | i, len(body) - 1) + body

    bin_path = tmp_path / "packets.bin"
    bin_path.write_bytes(file_bytes)

    pkt = VariableLength(
        [
            PacketField(name="data_len", data_type="uint", bit_length=8),
            PacketArray(
                name="data",
                data_type="uint",
                bit_length=bit_length,
                array_shape=array_shape,
                byte_order=byte_order,
            ),
            PacketField(name="footer", data_type="uint", bit_length=16),
        ]
    )
    result = pkt.load(str(bin_path))

    assert [arr.tolist() for arr in result["data"]] == values
    assert result["footer"].tolist() == [1000, 1001, 1002]


def test_var_length_24_bit_elements_real_file():
    """An expanding array must give the same values as an array of the same, fixed size."""
    dir_path = os.path.dirname(os.path.realpath(__file__))
    bin_path = os.path.join(dir_path, "data", "europa_clipper", "expanding_footer_packet.bin")

    def load_channels(array_shape):
        pkt = VariableLength(
            [
                PacketField(name="header", data_type="fill", bit_length=80),
                PacketArray(
                    name="channels", data_type="uint", bit_length=24, array_shape=array_shape
                ),
                PacketArray(name="footer", data_type="uint", bit_length=8, array_shape=52),
            ]
        )
        return pkt.load(bin_path)["channels"]

    expected = load_channels(480)
    result = load_channels("expand")

    assert len(result) == len(expected)
    for i in range(len(expected)):
        assert np.array_equal(result[i], expected[i])


def test_var_length_expand_partial_elements():
    """Up to 7 padding bits may follow the last element, but not whole bytes."""
    pkt = VariableLength(
        [PacketArray(name="data", data_type="uint", bit_length=12, array_shape="expand")]
    )
    header = struct.pack(">HH", 10, 3 << 14)

    # Three elements and 4 bits of padding
    stream = io.BytesIO(header + b"\x00\x04" + bytes.fromhex("abc1234560"))
    assert pkt.load(stream)["data"][0].tolist() == [0xABC, 0x123, 0x456]

    # Two elements and 8 bits which do not belong to any element
    stream = io.BytesIO(header + b"\x00\x03" + bytes.fromhex("abc12345"))
    with pytest.raises(ValueError, match="whole number of 12 bit elements"):
        pkt.load(stream)
