"""Packet codec for the Holtek 04d9:a067 (Perixx MX-2000B) configuration protocol.

Every configuration packet carries 7 plaintext bytes ("digits") d0..d6 that the
Windows app scrambles into 7 wire bytes:

1. add a fixed constant to each digit, modulo 256;
2. rotate the 7 bytes left by 3 bits as one 56-bit ring, so the low 5 bits of
   digit r land in wire byte ORDER[r] and its top 3 bits in ORDER[r + 1].

Nothing carries from one digit into the next. Checked against USB captures of
the Windows app (whole Applies and all 24 colour swatches) and against the
media codes the mouse sends.
"""

OFFSET = bytes.fromhex("76e6544776e4f6")
ORDER = (2, 4, 5, 0, 6, 1, 3)


def encode(digits):
    """Scramble 7 plaintext digits into 7 wire bytes."""
    if len(digits) != 7:
        raise ValueError("a packet has 7 digits")
    wire = [0] * 7
    for r, (d, c) in enumerate(zip(digits, OFFSET)):
        v = (d + c) & 0xFF
        wire[ORDER[r]] |= (v << 3) & 0xFF
        wire[ORDER[(r + 1) % 7]] |= v >> 5
    return bytes(wire)


def decode(wire):
    """Inverse of :func:`encode`."""
    if len(wire) != 7:
        raise ValueError("a packet has 7 wire bytes")
    return bytes((((wire[ORDER[r]] >> 3) | (wire[ORDER[(r + 1) % 7]] << 5)) - OFFSET[r]) & 0xFF
                 for r in range(7))


EMPTY = encode(bytes(7))
