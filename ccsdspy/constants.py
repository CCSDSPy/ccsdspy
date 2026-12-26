"""Constants used in the CCSDSPy package."""

# Number of bits in a byte
BITS_PER_BYTE = 8

# Number of bytes in a CCSDS primary headero
PRIMARY_HEADER_NUM_BYTES = 6

# The packet sequence count is a 14-bit field, so it starts over at zero after
# this many packets
SEQUENCE_COUNT_MODULUS = 2**14
