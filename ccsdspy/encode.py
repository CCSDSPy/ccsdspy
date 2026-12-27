"""Internal encoding routines.

The functionality in this module is written using the bitstruct module to
pack individual bits. CCSDSPy packet definitions are converted to bitstruct
format strings, and the function bistruct.pack() is used.
"""

import bitstruct
import numpy as np

from .constants import BITS_PER_BYTE, SEQUENCE_COUNT_MODULUS


def _apply_custom_byte_order(val_bytes, byte_order_str):
    """Reorder bytes according to a custom byte order specification.

    Parameters
    ----------
    val_bytes : bytes
        The byte representation of a value (big-endian).
    byte_order_str : str
        Byte order specification, e.g., "4321" or "2143".
        Each digit (1-indexed) specifies which byte position to take.

    Returns
    -------
    bytes
        The reordered bytes ready to be written to file.

    Examples
    --------
    >>> val_bytes = bytes([0x01, 0x02, 0x03, 0x04])  # Big-endian 0x01020304
    >>> _apply_custom_byte_order(val_bytes, "4321")
    b'\\x04\\x03\\x02\\x01'
    """
    byte_order_ints = [int(d) for d in byte_order_str]
    # Convert to zero-indexed and reorder
    indices = [i - 1 for i in byte_order_ints]
    return bytes([val_bytes[i] for i in indices])


def _is_reordered_float(field):
    """Whether the field is a float with a byte order other than big endian.

    Reordered floats are packed as unsigned integers holding the reordered bytes, as
    bitstruct always writes floats in big endian.
    """
    return field._data_type == "float" and field._byte_order != "big"


def _prepare_field_for_encoding(field, data, packet_num):
    """Prepare field data for encoding by applying byte order transformations.

    This function applies the necessary byte order transformations to field data
    before it's packed using bitstruct.pack(). Since bitstruct always packs in
    big-endian, we need to convert from little-endian or custom byte orders.

    Parameters
    ----------
    field : PacketField
        The field definition containing byte order information.
    data : array-like
        The data for this field (for a single packet if element, or array if PacketArray).
    packet_num : int
        The packet number (index) in the field_arrays.

    Returns
    -------
    Transformed data ready for bitstruct.pack().
    """
    # For str and fill types, no byte order transformation needed
    if field._data_type in ("str", "fill"):
        return data

    # Big endian floats are handled by bitstruct format string, no pre-processing needed
    if field._data_type == "float" and not _is_reordered_float(field):
        return data

    # Handle int, uint and float types with byte order
    if field._data_type in ("int", "uint", "float"):
        if field._data_type == "float":
            # Reorder the bytes of the float through an unsigned integer with the same bits
            num_bytes = field._bit_length // BITS_PER_BYTE
            data = np.asarray(data, dtype=f">f{num_bytes}").view(f">u{num_bytes}")

        # Convert to numpy array for consistent handling
        if not isinstance(data, np.ndarray):
            data = np.array(data)
        else:
            data = data.copy()  # Don't modify original

        # Ensure at least 1D for consistent handling
        original_shape = data.shape
        original_dtype = data.dtype  # Preserve original dtype to avoid float conversion
        if data.ndim == 0:
            data = data.reshape(1)

        # Calculate byte size from bit_length
        byte_size = (field._bit_length + 7) // 8
        is_signed = field._data_type == "int"

        # Handle custom byte orders or little endian
        if field._byte_order_post is not None:
            # Custom byte order (e.g., "4321", "2143")
            # Convert each value to bytes, reorder, convert back
            flat_data = data.flatten()
            result_list = []

            for val in flat_data:
                val_bytes = int(val).to_bytes(byte_size, byteorder="big", signed=is_signed)
                reordered_bytes = _apply_custom_byte_order(val_bytes, field._byte_order_post)
                result_list.append(
                    int.from_bytes(reordered_bytes, byteorder="big", signed=is_signed)
                )

            # Return as list or reshaped array, preserving dtype to avoid float conversion
            if original_shape == ():
                data = result_list[0]
            elif len(original_shape) == 1:
                data = np.array(result_list, dtype=original_dtype)
            else:
                data = np.array(result_list, dtype=original_dtype).reshape(original_shape)

        elif field._byte_order_parse == "little":
            # Little endian: reverse bytes so bitstruct packs them correctly
            # The user wants little-endian bytes in the file.
            # bitstruct.pack() always outputs big-endian bytes.
            # So we need to reverse the byte order of our values before passing to bitstruct.
            # Example: user has 0x12345678 (as int), wants file bytes [78 56 34 12] (little endian)
            # We pass 0x78563412 to bitstruct, it writes [78 56 34 12] treating it as big endian

            flat_data = data.flatten()
            result_list = []

            for val in flat_data:
                val_bytes = int(val).to_bytes(byte_size, byteorder="big", signed=is_signed)
                reversed_bytes = val_bytes[::-1]
                result_list.append(
                    int.from_bytes(reversed_bytes, byteorder="big", signed=is_signed)
                )

            # Return as list or reshaped array, preserving dtype to avoid float conversion
            if original_shape == ():
                data = result_list[0]
            elif len(original_shape) == 1:
                data = np.array(result_list, dtype=original_dtype)
            else:
                data = np.array(result_list, dtype=original_dtype).reshape(original_shape)
        else:
            # Big endian (default) - restore original shape and return
            data = data.reshape(original_shape)

        return data

    return data


# Dictionary which maps CCSDSPy data types to a corresponding data type used
# by the bitstruct module.
DATA_TYPE_CCSDSPY_TO_BITSTRUCT = {"str": "u", "int": "s", "uint": "u", "float": "f", "fill": "u"}

# The CCSDSPy header specified in terms of a bitstruct format string
PRIMARY_HEADER_FMT_BITSTRUCT = "u3u1u1u11u2u14u16"


def _field_format(field):
    """Get the bitstruct format string for a single element of the field."""
    data_type = "uint" if _is_reordered_float(field) else field._data_type
    return DATA_TYPE_CCSDSPY_TO_BITSTRUCT[data_type] + str(field._bit_length)


def _packet_length_field(pack_format):
    """The CCSDS packet length field stores the data length in bytes minus one."""
    body_bits = bitstruct.calcsize(pack_format) - bitstruct.calcsize(PRIMARY_HEADER_FMT_BITSTRUCT)
    body_bytes, remainder = divmod(body_bits, BITS_PER_BYTE)
    if remainder:
        raise ValueError(
            f"Packet body is {body_bits} bits long and must be a multiple of {BITS_PER_BYTE} bits. "
            f"Add {BITS_PER_BYTE - remainder} fill bits."
        )
    return body_bytes - 1


def _encode_fixed_length(
    fields, expand_fields, field_arrays, pkt_type, apid, sec_header_flag, seq_flag, seq_count
):
    """Encode a sequence of fields and accompanying field arrays into a binary
    stream of packets. This is the variant for fixed length packets.
    """
    _raise_if_field_arrays_not_same_length(field_arrays)

    # Apply byte order transformations to field_arrays before encoding.
    # bitstruct.pack() expects big-endian data, so we convert from little-endian
    # or custom byte orders to big-endian.
    field_arrays_encoded = {}
    for field in fields:
        field_data = field_arrays[field._name]
        if field._field_type == "element":
            # For scalar fields, process each packet value
            encoded_values = []
            for packet_num in range(len(field_data)):
                encoded_val = _prepare_field_for_encoding(field, field_data[packet_num], packet_num)
                encoded_values.append(encoded_val)
            # Preserve the original dtype to avoid unwanted float conversion for large integers
            # (reordered floats are integers by now)
            dtype = np.uint64 if _is_reordered_float(field) else field_data.dtype
            field_arrays_encoded[field._name] = np.array(encoded_values, dtype=dtype)
        elif field._field_type == "array":
            # For array fields, process each packet's array
            encoded_arrays = []
            for packet_num in range(len(field_data)):
                encoded_arr = _prepare_field_for_encoding(field, field_data[packet_num], packet_num)
                encoded_arrays.append(encoded_arr)
            # Preserve the original dtype to avoid unwanted float conversion for large integers
            if any(isinstance(x, np.ndarray) for x in encoded_arrays):
                field_arrays_encoded[field._name] = np.array(encoded_arrays, dtype=object)
            else:
                field_arrays_encoded[field._name] = np.array(encoded_arrays, dtype=field_data.dtype)

    # The bitstruct.pack() function is used to pack the individual bits. This
    # function takes a pack format string which specifies something analogous
    # to a low-level packet definition, and a list of values which correspond
    # to that.
    # ------------------------------------------------------------------------
    # Generate the pack format for the entire packet before looping
    pack_format = PRIMARY_HEADER_FMT_BITSTRUCT

    for field in expand_fields:
        pack_format += _field_format(field)

    primary_header_packet_length = _packet_length_field(pack_format)

    # Loop through packets and pack values for use with bitstruct.pack(). These
    # start with the primary header values list, and then values for each field
    # are added.
    packet_stream = b""
    num_packets = len(next(iter(field_arrays_encoded.values())))

    for packet_num in range(num_packets):
        # Get list of pack values
        pack_values = [
            0,
            pkt_type,
            sec_header_flag,
            apid,
            seq_flag,
            (int(seq_count) + packet_num) % SEQUENCE_COUNT_MODULUS,
            primary_header_packet_length,
        ]

        for field in fields:
            if field._field_type == "element":
                val = field_arrays_encoded[field._name][packet_num]
                # Convert numpy types to Python native types for bitstruct
                if isinstance(val, np.ndarray) and val.ndim == 0:
                    val = val.item()
                elif isinstance(val, (np.integer, np.floating)):
                    val = val.item()
                pack_values.append(val)
            elif field._field_type == "array":
                val = field_arrays_encoded[field._name][packet_num]
                pack_values.extend(val.flatten(order=field._array_order).tolist())

        # Add to packet stream using bitstruct.pack()
        packet_stream += bitstruct.pack(pack_format, *pack_values)

    return packet_stream


def _encode_variable_length(
    fields, expand_fields, field_arrays, pkt_type, apid, sec_header_flag, seq_flag, seq_count
):
    """Encode a sequence of fields and accompanying field arrays into a binary
    stream of packets. This is the variant for variable length packets.
    """
    _raise_if_field_arrays_not_same_length(field_arrays)

    # The bitstruct.pack() function is used to pack the individual bits. This
    # function takes a pack format string which specifies something analogous
    # to a low-level packet definition, and a list of values which correspond
    # to that.
    packet_stream = b""
    num_packets = len(next(iter(field_arrays.values())))  # use any array

    for packet_num in range(num_packets):
        # Apply byte order transformations for this packet.
        # bitstruct.pack() expects big-endian data, so we convert from little-endian
        # or custom byte orders to big-endian.
        packet_field_values = {}
        for field in fields:
            field_data = field_arrays[field._name][packet_num]
            encoded_data = _prepare_field_for_encoding(field, field_data, packet_num)
            packet_field_values[field._name] = encoded_data

        # Generate pack format. This starts from the primary header format (a
        # constant), and then is appended for each field in the packet definition.
        # The expanded fields are used for convenience.
        pack_format = PRIMARY_HEADER_FMT_BITSTRUCT

        for field in expand_fields:
            if isinstance(field._array_shape, str):
                # Either "expand" or the name of the field holding the size
                field_num_items = len(packet_field_values[field._name])
            else:
                field_num_items = 1

            pack_format += _field_format(field) * field_num_items

        # Generate list of the values which correspond to the pack format string
        primary_header_packet_length = _packet_length_field(pack_format)

        pack_values = [
            0,
            pkt_type,
            sec_header_flag,
            apid,
            seq_flag,
            (int(seq_count) + packet_num) % SEQUENCE_COUNT_MODULUS,
            primary_header_packet_length,
        ]

        for field in fields:
            if field._field_type == "element":
                pack_values.append(packet_field_values[field._name])
            elif field._field_type == "array" and field._array_shape != "expand":
                pack_values += list(
                    packet_field_values[field._name].flatten(order=field._array_order)
                )
            elif field._field_type == "array" and field._array_shape == "expand":
                pack_values += list(packet_field_values[field._name])

        # Add to packet stream using bitstruct.pack()
        packet_stream += bitstruct.pack(pack_format, *pack_values)

    return packet_stream


def _raise_if_field_arrays_not_same_length(field_arrays):
    """Check all field arrays have the same length in the first dimension.

    Parameters
    ----------
    field_arrays : dict, string to NumPy array
      Dictionary mapping field names to NumPy arrays

    Raises
    ------
    ValueError
      The check fails and at the lengths are not all the same
    """
    field_array_lengths = [len(field_array) for field_array in field_arrays.values()]

    if np.unique(field_array_lengths).size > 1:
        raise ValueError(
            "Unable to write file when not all field arrays have the same "
            "length in the first dimension."
        )
