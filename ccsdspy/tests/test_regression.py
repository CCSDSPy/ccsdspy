"""Regression Tests"""

import io
import os
import shutil
import struct
from datetime import datetime, timedelta

import numpy as np
import pytest

from .. import converters, utils
from .. import FixedLength, VariableLength, PacketField, PacketArray
from ccsdspy import log


@pytest.mark.parametrize("packet_class", [FixedLength, VariableLength])
def test_to_file_rejects_unaligned_packet_body(packet_class, tmp_path):
    """A byte count in the primary header cannot represent a nine-bit body (#164)."""
    packet = packet_class(
        [
            PacketField(name="DATA", data_type="uint", bit_length=8),
            PacketField(name="FLAG", data_type="uint", bit_length=1),
        ]
    )
    output_path = tmp_path / "unaligned.bin"
    data = {"DATA": np.array([42]), "FLAG": np.array([1])}

    with pytest.raises(ValueError, match="9 bits"):
        packet.to_file(output_path, pkt_type=0, apid=42, sec_header_flag=0, seq_flag=3, data=data)

    assert not output_path.exists()


def test_to_file_encodes_arrays_sized_by_another_field(tmp_path):
    """Loading and rewriting a file keeps every element of arrays which have
    their size set by another field, and the fields after them.

    See: https://github.com/CCSDSPy/ccsdspy/pull/173
    """
    packet = VariableLength(
        [
            PacketField(name="data1_len", data_type="uint", bit_length=8),
            PacketArray(name="data1", data_type="uint", bit_length=16, array_shape="data1_len"),
            PacketField(name="data2_len", data_type="uint", bit_length=8),
            PacketArray(name="data2", data_type="uint", bit_length=16, array_shape="data2_len"),
            PacketField(name="footer", data_type="uint", bit_length=16),
        ]
    )
    dir_path = os.path.dirname(os.path.realpath(__file__))
    input_path = os.path.join(
        dir_path, "data", "var_length", "var_length_packets_double_varfield_with_footer.bin"
    )
    output_path = tmp_path / "rewritten.bin"

    packet.to_file(
        output_path,
        pkt_type=0,
        apid=226,
        sec_header_flag=0,
        seq_flag=0,
        data=packet.load(input_path),
    )

    expected = utils.split_packet_bytes(input_path, include_primary_header=False)
    assert utils.split_packet_bytes(output_path, include_primary_header=False) == expected


def test_to_file_encodes_empty_array_sized_by_another_field(tmp_path):
    """An array of size zero adds no bytes to the packet.

    See: https://github.com/CCSDSPy/ccsdspy/pull/173
    """
    packet = VariableLength(
        [
            PacketField(name="SIZE", data_type="uint", bit_length=8),
            PacketArray(name="DATA", data_type="uint", bit_length=8, array_shape="SIZE"),
            PacketField(name="FOOTER", data_type="uint", bit_length=8),
        ]
    )
    output_path = tmp_path / "empty-array.bin"
    data = {
        "SIZE": np.array([2, 0], dtype=np.uint8),
        "DATA": [np.array([10, 11], dtype=np.uint8), np.array([], dtype=np.uint8)],
        "FOOTER": np.array([0xAA, 0xBB], dtype=np.uint8),
    }

    packet.to_file(output_path, pkt_type=0, apid=42, sec_header_flag=0, seq_flag=3, data=data)

    packet_bodies = utils.split_packet_bytes(output_path, include_primary_header=False)
    assert packet_bodies == [bytes([2, 10, 11, 0xAA]), bytes([0, 0xBB])]


@pytest.mark.parametrize("packet_class", [FixedLength, VariableLength])
@pytest.mark.parametrize(
    "array_order,expected_body",
    [("C", [1, 2, 3, 4, 5, 6]), ("F", [1, 4, 2, 5, 3, 6])],
)
def test_to_file_uses_array_order(packet_class, array_order, expected_body, tmp_path):
    """Array elements are written in the order set by array_order, so loading
    the file returns the same array.

    See: https://github.com/CCSDSPy/ccsdspy/pull/175
    """
    packet = packet_class(
        [
            PacketArray(
                name="DATA",
                data_type="uint",
                bit_length=8,
                array_shape=(2, 3),
                array_order=array_order,
            ),
        ]
    )
    output_path = tmp_path / "array-order.bin"
    data = {"DATA": np.array([[[1, 2, 3], [4, 5, 6]]], dtype=np.uint8)}

    packet.to_file(output_path, pkt_type=0, apid=42, sec_header_flag=0, seq_flag=3, data=data)

    packet_bodies = utils.split_packet_bytes(output_path, include_primary_header=False)
    assert packet_bodies == [bytes(expected_body)]
    np.testing.assert_array_equal(packet.load(output_path)["DATA"], data["DATA"])


@pytest.mark.parametrize("packet_class", [FixedLength, VariableLength])
@pytest.mark.parametrize(
    "bit_length,byte_order,expected_body",
    [
        # 1.5, 2.0, -4.0 in each byte order
        (16, "big", "3e00 4000 c400"),
        (16, "little", "003e 0040 00c4"),
        (32, "big", "3fc00000 40000000 c0800000"),
        (32, "little", "0000c03f 00000040 000080c0"),
        (32, "4321", "0000c03f 00000040 000080c0"),
        (32, "2143", "c03f0000 00400000 80c00000"),
        (64, "big", "3ff8000000000000 4000000000000000 c010000000000000"),
        (64, "little", "000000000000f83f 0000000000000040 00000000000010c0"),
    ],
)
def test_to_file_uses_byte_order_of_floats(
    packet_class, bit_length, byte_order, expected_body, tmp_path
):
    """Floats are written in the byte order of their field, so loading the file
    returns the same values.

    See: https://github.com/CCSDSPy/ccsdspy/pull/177
    """
    packet = packet_class(
        [
            PacketField(
                name="ELEMENT", data_type="float", bit_length=bit_length, byte_order=byte_order
            ),
            PacketArray(
                name="ARRAY",
                data_type="float",
                bit_length=bit_length,
                array_shape=2,
                byte_order=byte_order,
            ),
        ]
    )
    output_path = tmp_path / "float-byte-order.bin"
    data = {
        "ELEMENT": np.array([1.5, np.inf]),
        "ARRAY": np.array([[2.0, -4.0], [np.nan, 0.5]]),
    }

    packet.to_file(output_path, pkt_type=0, apid=42, sec_header_flag=0, seq_flag=3, data=data)

    packet_bodies = utils.split_packet_bytes(output_path, include_primary_header=False)
    assert packet_bodies[0] == bytes.fromhex(expected_body)
    result = packet.load(output_path)
    np.testing.assert_array_equal(result["ELEMENT"], data["ELEMENT"])
    np.testing.assert_array_equal(result["ARRAY"], data["ARRAY"])


@pytest.mark.parametrize("packet_class", [FixedLength, VariableLength])
def test_to_file_encodes_fill_fields(packet_class, tmp_path):
    """Fill fields should encode as zero-valued padding bits.

    See: https://github.com/CCSDSPy/ccsdspy/pull/157
    """
    packet = packet_class(
        [
            PacketField(name="DATA", data_type="uint", bit_length=8),
            PacketField(name="PADDING", data_type="fill", bit_length=512),
        ]
    )
    output_path = tmp_path / "fill-field.bin"
    data = {
        "DATA": np.array([0xA5], dtype=np.uint8),
        "PADDING": np.array([0], dtype=np.uint8),
    }

    packet.to_file(
        output_path,
        pkt_type=0,
        apid=42,
        sec_header_flag=0,
        seq_flag=3,
        data=data,
    )

    packet_bytes = output_path.read_bytes()
    assert packet_bytes[6] == 0xA5
    assert packet_bytes[7:] == bytes(64)


@pytest.mark.parametrize("packet_class", [FixedLength, VariableLength])
def test_to_file_uses_seq_count(packet_class, tmp_path):
    """The sequence count of the packets starts at the seq_count argument.

    See: https://github.com/CCSDSPy/ccsdspy/pull/176
    """
    packet = packet_class([PacketField(name="DATA", data_type="uint", bit_length=8)])
    output_path = tmp_path / "seq-count.bin"

    packet.to_file(
        output_path,
        pkt_type=0,
        apid=42,
        sec_header_flag=0,
        seq_flag=3,
        data={"DATA": np.array([7, 8, 9])},
        seq_count=100,
    )

    result = packet.load(output_path, include_primary_header=True)
    assert result["CCSDS_SEQUENCE_COUNT"].tolist() == [100, 101, 102]
    assert result["DATA"].tolist() == [7, 8, 9]


@pytest.mark.parametrize("packet_class", [FixedLength, VariableLength])
def test_to_file_sequence_count_rollover(packet_class, tmp_path):
    """The sequence count is a 14-bit field, so it starts over at zero after
    16383 and a file can hold more than 16384 packets.

    See: https://github.com/CCSDSPy/ccsdspy/pull/176
    """
    packet = packet_class([PacketField(name="DATA", data_type="uint", bit_length=16)])
    output_path = tmp_path / "rollover.bin"
    data = {"DATA": np.arange(16386)}

    packet.to_file(output_path, pkt_type=0, apid=42, sec_header_flag=0, seq_flag=3, data=data)

    result = packet.load(output_path, include_primary_header=True)
    assert result["CCSDS_SEQUENCE_COUNT"].tolist() == [*range(16384), 0, 1]
    np.testing.assert_array_equal(result["DATA"], data["DATA"])


@pytest.mark.parametrize("pkt_class", [FixedLength, VariableLength])
def test_odd_length_neg_ints(pkt_class):
    """This fixes an issue with odd-length integers being negative (odd length
     meaning something like 24 bit).

    See: https://github.com/CCSDSPy/ccsdspy/issues/76
    """
    # This will parse the apid=1227 packet. Code obtained from @nischayn99 created
    # the definition dynamically, so repeating that here.
    TIME_SAMPLE_PER_HF_PACKET = 160

    fields = [
        PacketField(name="Instrument SCLK Time second", bit_length=32, data_type="uint"),
        PacketField(name="Instrument SCLK Time subsec", bit_length=16, data_type="uint"),
        PacketField(name="Accountability ID", bit_length=32, data_type="uint"),
    ]

    for i in range(TIME_SAMPLE_PER_HF_PACKET):
        for c in range(3, 0, -1):
            fields.append(PacketField(f"FGx_CH{c}_{i}", bit_length=24, data_type="int"))

    fields.extend(
        [
            PacketField(name="FGx_-4.7VHK", bit_length=24, data_type="int"),
            PacketField(name="FGx_+4.7VHK", bit_length=24, data_type="int"),
            PacketField(name="FGx_2VREF", bit_length=24, data_type="int"),
            PacketField(name="FGx_1VREF", bit_length=24, data_type="int"),
            PacketField(name="FGx_DRV_SNS", bit_length=24, data_type="int"),
            PacketField(name="FGx_OP_PRTA", bit_length=24, data_type="int"),
            PacketField(name="FGx_FBX", bit_length=24, data_type="int"),
            PacketField(name="FGx_FBY", bit_length=24, data_type="int"),
            PacketField(name="FGx_FBZ", bit_length=24, data_type="int"),
            PacketField(name="FGx_BPFX", bit_length=24, data_type="int"),
            PacketField(name="FGx_BPFY", bit_length=24, data_type="int"),
            PacketField(name="FGx_BPFZ", bit_length=24, data_type="int"),
            PacketField(name="FGx_+4.7_I", bit_length=24, data_type="int"),
            PacketField(name="FGx_-4.7_I", bit_length=24, data_type="int"),
            PacketField(name="FGx_HK_CH14", bit_length=24, data_type="int"),
            PacketField(name="FGx_HK_CH15", bit_length=24, data_type="int"),
            PacketField(name="Register 80", bit_length=16, data_type="uint"),
            PacketField(name="PEC (CRC-16-CCITT)", bit_length=16, data_type="uint"),
        ]
    )

    # Try parsing the packet
    dir_path = os.path.dirname(os.path.realpath(__file__))
    bin_path = os.path.join(dir_path, "data", "europa_clipper", "apid01227.tlm")

    pkt = pkt_class(fields)
    results = pkt.load(bin_path)

    assert np.all(results["FGx_CH1_134"] == -88)
    assert np.issubdtype(results["FGx_CH1_134"].dtype, np.int32)

    assert np.all(results["Accountability ID"] == 400)
    assert np.issubdtype(results["Accountability ID"].dtype, np.uint32)


@pytest.mark.parametrize("pkt_class", [FixedLength, VariableLength])
def test_nbytes_file_too_long(pkt_class):
    """This fixes an issue where nbytes_file was incorrectly incremented
    and sometimes reaches past the end of the file.

    See: https://github.com/CCSDSPy/ccsdspy/issues/78
    """

    # Create packet definition
    pkt = pkt_class(
        [
            PacketArray(
                name="twelve", data_type="int", bit_length=12, array_shape=(8, 1), array_order="C"
            )
        ]
    )

    # Test with one packets
    fakepkt = io.BytesIO(
        b"\x00\x01\xc0\x00\x00\x0b\x00\x00\x01\x00\x20\x03\x00\x40\x05\x00\x60\x07"
    )

    with open("fake_twelve_single.ccsds", "wb") as file:
        file.write(fakepkt.getbuffer())

    result = pkt.load(fakepkt)

    assert result["twelve"].shape == (1, 8, 1)
    assert np.array_equal(result["twelve"], np.arange(8).reshape((1, 8, 1)))

    # Test with two packets
    fakepkts_even = io.BytesIO(
        b"\x00\x01\xc0\x01\x00\x0b\x00\x00\x01\x00\x20\x03\x00\x40\x05\x00\x60\x07\x00\x01\xc0\x02\x00\x0b\x00\x00\x01\x00\x20\x03\x00\x40\x05\x00\x60\x07"
    )

    with open("fake_twelve_even.ccsds", "wb") as file:
        file.write(fakepkts_even.getbuffer())

    result = pkt.load(fakepkts_even)

    expected = np.array([np.arange(8), np.arange(8)]).reshape(2, 8, 1)

    assert result["twelve"].shape == (2, 8, 1)
    assert np.array_equal(result["twelve"], expected)

    # Test with three packets
    fakepkts_odd = io.BytesIO(
        b"\x00\x01\xc0\x01\x00\x0b\x00\x00\x01\x00\x20\x03\x00\x40\x05\x00\x60\x07\x00\x01\xc0\x02\x00\x0b\x00\x00\x01\x00\x20\x03\x00\x40\x05\x00\x60\x07\x00\x01\xc0\x03\x00\x0b\x00\x00\x01\x00\x20\x03\x00\x40\x05\x00\x60\x07"
    )

    with open("fake_twelve_odd.ccsds", "wb") as file:
        file.write(fakepkts_odd.getbuffer())

    result = pkt.load(fakepkts_odd)

    expected = np.array([np.arange(8), np.arange(8), np.arange(8)]).reshape(3, 8, 1)

    assert result["twelve"].shape == (3, 8, 1)
    assert np.array_equal(result["twelve"], expected)


@pytest.mark.parametrize("pkt_class", [FixedLength, VariableLength])
def test_neg_ints_flip_start_bit(pkt_class):
    """This fixes an issue where flipping the padding bits was done
    from the incorrect start bit.

    See: https://github.com/CCSDSPy/ccsdspy/issues/80
    """
    pkt = pkt_class(
        [
            PacketField(name="uinttwo", data_type="uint", bit_length=3),
            PacketField(name="negfive", data_type="int", bit_length=5),
            PacketField(name="postwelve", data_type="int", bit_length=12),
            PacketField(name="negsix", data_type="int", bit_length=12),
        ]
    )

    # 0b101, 0b11011, 0b000000001100, 0b111111110100
    fakepkt = io.BytesIO(b"\x00\x01\xc0\x00\x00\x03\x5b\x00\xcf\xfa")
    result = pkt.load(fakepkt)

    assert np.array_equal(result["uinttwo"], np.array([2], dtype=np.uint8))
    assert np.array_equal(result["negfive"], np.array([-5], dtype=np.int8))
    assert np.array_equal(result["postwelve"], np.array([12], dtype=np.int16))
    assert np.array_equal(result["negsix"], np.array([-6], dtype=np.int16))


def test_expand_with_footer_bits():
    """This fixes an issue where expanding field length is not calculated correctly
    when fields follow it.

    See: https://github.com/CCSDSPy/ccsdspy/discussions/102
    """
    pkt = VariableLength(
        [
            PacketField(name="Instrument SCLK Time second", bit_length=32, data_type="uint"),
            PacketField(name="Instrument SCLK Time subsec", bit_length=16, data_type="uint"),
            PacketField(name="Accountability ID", bit_length=32, data_type="uint"),
            PacketArray(name="FGX_CHANNELS", data_type="uint", bit_length=8, array_shape="expand"),
            PacketField(name="FGx_-4.7VHK", bit_length=24, data_type="int"),
            PacketField(name="FGx_+4.7VHK", bit_length=24, data_type="int"),
            PacketField(name="FGx_2VREF", bit_length=24, data_type="int"),
            PacketField(name="FGx_1VREF", bit_length=24, data_type="int"),
            PacketField(name="FGx_DRV_SNS", bit_length=24, data_type="int"),
            PacketField(name="FGx_OP_PRTA", bit_length=24, data_type="int"),
            PacketField(name="FGx_FBX", bit_length=24, data_type="int"),
            PacketField(name="FGx_FBY", bit_length=24, data_type="int"),
            PacketField(name="FGx_FBZ", bit_length=24, data_type="int"),
            PacketField(name="FGx_BPFX", bit_length=24, data_type="int"),
            PacketField(name="FGx_BPFY", bit_length=24, data_type="int"),
            PacketField(name="FGx_BPFZ", bit_length=24, data_type="int"),
            PacketField(name="FGx_+4.7_I", bit_length=24, data_type="int"),
            PacketField(name="FGx_-4.7_I", bit_length=24, data_type="int"),
            PacketField(name="FGx_HK_CH14", bit_length=24, data_type="int"),
            PacketField(name="FGx_HK_CH15", bit_length=24, data_type="int"),
            PacketField(name="Register 80", bit_length=16, data_type="uint"),
            PacketField(name="PEC (CRC-16-CCITT)", bit_length=16, data_type="uint"),
        ]
    )

    # Try parsing the packet
    dir_path = os.path.dirname(os.path.realpath(__file__))
    bin_path = os.path.join(dir_path, "data", "europa_clipper", "expanding_footer_packet.bin")
    results = pkt.load(bin_path)

    for arr in results["FGX_CHANNELS"]:
        assert arr.shape == (1440,)


@pytest.mark.parametrize("pkt_class", [FixedLength, VariableLength])
def test_non_byte_aligned_uint(pkt_class):
    """Add a test to address issue #101 which broke parsing of uints not
    aligned on bytes.

    See: https://github.com/CCSDSPy/ccsdspy/discussions/101
    """
    pkt1 = pkt_class(
        [
            PacketField(name="filler", data_type="fill", bit_length=954),
            PacketField(name="param1", data_type="uint", bit_length=7),
            PacketField(name="filler2", data_type="fill", bit_length=159),
        ]
    )

    pkt2 = pkt_class(
        [
            PacketField(name="filler", data_type="fill", bit_length=970),
            PacketField(name="param2", data_type="uint", bit_length=7),
            PacketField(name="filler2", data_type="fill", bit_length=143),
        ]
    )

    dir_path = os.path.dirname(os.path.realpath(__file__))
    bin_path = os.path.join(dir_path, "data", "csa", "apid00400.tlm")

    result1 = pkt1.load(bin_path)
    result2 = pkt2.load(bin_path)

    assert all(elem == 32 for elem in result1["param1"]), f"Got: repr(result1['param1'])"
    assert all(elem == 31 for elem in result2["param2"]), f"Got: repr(result2['param2'])"


def test_numpy2_dtype_poly_and_linear():
    """Fixes compatability issue with converters and NumPy 2

    See: https://github.com/CCSDSPy/ccsdspy/issues/132
    """
    # Test this doesn't throw an exception

    coeffs = np.array([-2, -1], np.int16)
    field_array = np.array([50], dtype=np.uint16)

    # test polyconverter (no exception)
    converter = converters.PolyConverter(coeffs)
    converted = converter.convert(field_array)

    # test linearconverter (no exception)
    converter = converters.LinearConverter(*coeffs)
    converted = converter.convert(field_array)


@pytest.mark.parametrize("pkt_class", [FixedLength, VariableLength])
@pytest.mark.parametrize("num_garbage_bytes", list(range(1, 11)))
def test_load_readahead_primary_header_IndexError(pkt_class, num_garbage_bytes, caplog):
    """Fixes IndexError from reading primary header in packet iteration when
    file ends abruptly, with pkt.load()

    See: https://github.com/CCSDSPy/ccsdspy/issues/139
    """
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

    dir_path = os.path.dirname(os.path.realpath(__file__))
    bin_path = os.path.join(dir_path, "data", "var_length", "var_length_packets_with_footer.bin")
    new_path = os.path.join(dir_path, "data", "garbage_at_end.bin")
    shutil.copy(bin_path, new_path)

    with open(new_path, "ab") as fh:
        fh.write(b"a" * num_garbage_bytes)

    result = pkt.load(new_path)
    assert caplog.records[0].levelname == "WARNING"
    assert caplog.records[0].message.count("File appears truncated") == 1


@pytest.mark.parametrize("num_garbage_bytes", list(range(1, 11)))
def test_split_readahead_primary_header_IndexError(num_garbage_bytes, caplog):
    """Fixes IndexError from reading primary header in packet iteration when
    file ends abruptly, with split_by_apid()

    See: https://github.com/CCSDSPy/ccsdspy/discussions/105
    """
    dir_path = os.path.dirname(os.path.realpath(__file__))
    bin_path = os.path.join(dir_path, "data", "var_length", "var_length_packets_with_footer.bin")
    new_path = os.path.join(dir_path, "data", "garbage_at_end.bin")
    shutil.copy(bin_path, new_path)

    with open(new_path, "ab") as fh:
        fh.write(b"a" * num_garbage_bytes)

    utils.split_by_apid(new_path)
    assert caplog.records[0].levelname == "WARNING"
    assert caplog.records[0].message.count("File appears truncated") == 1


def _make_truncation_test_stream(num_packets):
    """Make a stream of 12 byte packets with the APID 100."""
    return b"".join(
        struct.pack(">HHHIH", 100, 0xC000 | i, 5, 1000 + i, 7 + i) for i in range(num_packets)
    )


@pytest.mark.parametrize("num_missing_bytes", range(0, 13))
def test_variable_length_leaves_out_truncated_last_packet(num_missing_bytes, caplog):
    """A last packet which is cut off is left out, instead of being returned as
    a packet with every field set to zero.

    See: https://github.com/CCSDSPy/ccsdspy/pull/179
    """
    pkt = VariableLength(
        [
            PacketField(name="time", data_type="uint", bit_length=32),
            PacketArray(name="data", data_type="uint", bit_length=8, array_shape="expand"),
        ]
    )
    stream = _make_truncation_test_stream(3)
    stream = stream[: len(stream) - num_missing_bytes]

    result = pkt.load(io.BytesIO(stream), include_primary_header=True)

    expected = 3 if num_missing_bytes == 0 else 2
    assert result["CCSDS_APID"].tolist() == [100, 100, 100][:expected]
    assert result["CCSDS_SEQUENCE_COUNT"].tolist() == [0, 1, 2][:expected]
    assert result["time"].tolist() == [1000, 1001, 1002][:expected]
    assert [data.tolist() for data in result["data"]] == [[0, 7], [0, 8], [0, 9]][:expected]

    # Only the truncation is reported, not multiple APIDs or a wrong order
    messages = [record.message for record in caplog.records if record.levelname == "WARNING"]
    assert len(messages) == (0 if num_missing_bytes in (0, 12) else 1)
    assert all(message.startswith("File appears truncated") for message in messages)


@pytest.mark.parametrize("pkt_class", [FixedLength, VariableLength])
def test_load_only_truncated_packet(pkt_class):
    """A file with nothing but a packet which is cut off loads as zero packets.

    See: https://github.com/CCSDSPy/ccsdspy/pull/179
    """
    pkt = pkt_class([PacketField(name="data", data_type="uint", bit_length=48)])

    result = pkt.load(io.BytesIO(_make_truncation_test_stream(1)[:-1]))

    assert result["data"].tolist() == []


def test_validate_truncated_packet_without_false_warnings():
    """utils.validate() reports the truncation, but no APID or order problems.

    See: https://github.com/CCSDSPy/ccsdspy/pull/179
    """
    records = utils.validate(io.BytesIO(_make_truncation_test_stream(3)[:-1]))

    assert len(records) > 0
    assert all(record.message.startswith("File appears truncated") for record in records)


def _make_converter_test_stream():
    """Make a stream of three packets with a coarse time, a fine time and a sensor value."""
    bodies = [struct.pack(">IHH", 100 + i, 500 * i, 10 * i) for i in range(3)]
    return b"".join(
        struct.pack(">HHH", 100, 0xC000 | i, len(body) - 1) + body for i, body in enumerate(bodies)
    )


def _make_converter_test_packet(pkt_class):
    return pkt_class(
        [
            PacketField(name="coarse", data_type="uint", bit_length=32),
            PacketField(name="fine", data_type="uint", bit_length=16),
            PacketField(name="sensor", data_type="uint", bit_length=16),
        ]
    )


@pytest.mark.parametrize("pkt_class", [FixedLength, VariableLength])
def test_converters_with_same_input_field(pkt_class):
    """Every converted field is returned when several use the same input field or
    fields, instead of only the last one.

    See: https://github.com/CCSDSPy/ccsdspy/pull/180
    """
    pkt = _make_converter_test_packet(pkt_class)
    pkt.add_converted_field("sensor", "celsius", converters.LinearConverter(0.5, -20))
    pkt.add_converted_field("sensor", "kelvin", converters.LinearConverter(0.5, 253.15))
    pkt.add_converted_field("sensor", "hex", converters.StringifyBytesConverter("hex"))

    units = ("seconds", "milliseconds")
    epochs = {"utc": datetime(1970, 1, 1), "mission": datetime(2020, 1, 1)}
    for name, epoch in epochs.items():
        converter = converters.DatetimeConverter(since=epoch, units=units)
        pkt.add_converted_field(("coarse", "fine"), name, converter)

    result = pkt.load(io.BytesIO(_make_converter_test_stream()))

    assert result["sensor"].tolist() == [0, 10, 20]
    assert np.allclose(result["celsius"], [-20, -15, -10])
    assert np.allclose(result["kelvin"], [253.15, 258.15, 263.15])
    assert result["hex"].tolist() == ["0x0", "0xa", "0x14"]
    for name, epoch in epochs.items():
        expected = [epoch + timedelta(seconds=100 + 1.5 * i) for i in range(3)]
        assert result[name].tolist() == expected


@pytest.mark.parametrize("pkt_class", [FixedLength, VariableLength])
@pytest.mark.parametrize("second_input", ["sensor", "fine"])
def test_converters_with_same_output_field(pkt_class, second_input):
    """Adding a converted field again under the same name replaces the first one.

    See: https://github.com/CCSDSPy/ccsdspy/pull/180
    """
    pkt = _make_converter_test_packet(pkt_class)
    pkt.add_converted_field("sensor", "converted", converters.LinearConverter(1, 1))
    pkt.add_converted_field(second_input, "converted", converters.LinearConverter(2, 0))

    result = pkt.load(io.BytesIO(_make_converter_test_stream()))

    assert result["converted"].tolist() == (2 * result[second_input]).tolist()
