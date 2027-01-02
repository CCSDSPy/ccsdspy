"""Tests for fields which do not start on a byte boundary.

See: https://github.com/CCSDSPy/ccsdspy/pull/181
"""

import io
import struct

import numpy as np
import pytest

from .. import FixedLength, PacketArray, PacketField, VariableLength


def _make_stream(packets):
    """Make a stream of packets from strings of bits. The packet body is filled up
    with ones to a whole number of bytes."""
    stream = b""
    for i, bits in enumerate(packets):
        bits += "1" * (-len(bits) % 8)
        body = int(bits, 2).to_bytes(len(bits) // 8, "big")
        stream += struct.pack(">HHH", 100, 0xC000 | i, len(body) - 1) + body
    return io.BytesIO(stream)


def _to_bits(data):
    return "".join(f"{byte:08b}" for byte in data)


def _load_after_skipped_bits(pkt_class, skip_bits, field, field_bits):
    """Load a packet for each item in field_bits. The bits around the field are ones."""
    length = skip_bits + len(field_bits[0])
    fields = [PacketField(name="skipped", data_type="uint", bit_length=skip_bits), field]
    if length % 8 != 0:
        fields.append(PacketField(name="rest", data_type="uint", bit_length=-length % 8))

    result = pkt_class(fields).load(_make_stream(["1" * skip_bits + b for b in field_bits]))
    assert result["skipped"].tolist() == [2**skip_bits - 1] * len(field_bits)
    return result[field._name]


@pytest.mark.parametrize("pkt_class", [FixedLength, VariableLength])
@pytest.mark.parametrize("skip_bits", [1, 4, 7])
@pytest.mark.parametrize("byte_order", ["big", "little"])
@pytest.mark.parametrize("bit_length", [16, 32, 64])
def test_float(pkt_class, skip_bits, byte_order, bit_length):
    values = [1.5, -2.25, 0.0]
    code = (">" if byte_order == "big" else "<") + {16: "e", 32: "f", 64: "d"}[bit_length]
    field = PacketField("value", "float", bit_length, byte_order=byte_order)
    field_bits = [_to_bits(struct.pack(code, value)) for value in values]

    decoded = _load_after_skipped_bits(pkt_class, skip_bits, field, field_bits)

    assert decoded.tolist() == values
    assert decoded.dtype.itemsize == bit_length // 8


@pytest.mark.parametrize("pkt_class", [FixedLength, VariableLength])
def test_float_array(pkt_class):
    values = [[1.5, -2.25, 3.0], [0.0, 0.5, -1.0]]
    field = PacketArray(name="value", data_type="float", bit_length=32, array_shape=3)
    field_bits = [_to_bits(struct.pack(">3f", *row)) for row in values]

    decoded = _load_after_skipped_bits(pkt_class, 4, field, field_bits)

    assert decoded.tolist() == values


@pytest.mark.parametrize("pkt_class", [FixedLength, VariableLength])
@pytest.mark.parametrize("data_type", ["uint", "int"])
@pytest.mark.parametrize("skip_bits,bit_length", [(1, 64), (4, 64), (7, 64), (7, 58), (5, 60)])
def test_integer_spanning_nine_bytes(pkt_class, data_type, skip_bits, bit_length):
    values = [0, 1, 2 ** (bit_length - 1) - 1]
    values += [2**bit_length - 1] if data_type == "uint" else [-1, -(2 ** (bit_length - 1))]
    field = PacketField("value", data_type, bit_length)
    field_bits = [f"{value % 2**bit_length:0{bit_length}b}" for value in values]

    decoded = _load_after_skipped_bits(pkt_class, skip_bits, field, field_bits)

    assert decoded.tolist() == values


@pytest.mark.parametrize("pkt_class", [FixedLength, VariableLength])
@pytest.mark.parametrize("skip_bits", [4, 8])
@pytest.mark.parametrize("length", range(1, 11))
def test_string(pkt_class, skip_bits, length):
    text = b"SPACECRAFT"[:length]
    field = PacketField("value", "str", 8 * length)

    decoded = _load_after_skipped_bits(pkt_class, skip_bits, field, [_to_bits(text)])

    assert decoded.tolist() == [text]


def test_fields_after_variable_length_array():
    """An odd number of 12 bit elements moves the next fields off the byte boundary."""
    pkt = VariableLength(
        [
            PacketArray(name="data", data_type="uint", bit_length=12, array_shape="expand"),
            PacketField(name="status", data_type="uint", bit_length=8),
            PacketField(name="temperature", data_type="float", bit_length=32),
            PacketField(name="rest", data_type="uint", bit_length=4),
        ]
    )
    footer = f"{200:08b}" + _to_bits(struct.pack(">f", 21.5)) + "0000"

    result = pkt.load(_make_stream([f"{1:012b}" + footer, f"{1:012b}{2:012b}{3:012b}" + footer]))

    assert [data.tolist() for data in result["data"]] == [[1], [1, 2, 3]]
    assert result["status"].tolist() == [200, 200]
    assert np.all(result["temperature"] == 21.5)
