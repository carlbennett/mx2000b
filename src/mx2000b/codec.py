"""Packet codec for the Holtek 04d9:a067 (Perixx MX-2000B) configuration protocol.

Every configuration packet carries 7 plaintext bytes ("digits") d0..d6 that the
Windows app scrambles into 7 wire bytes:

1. add a fixed constant to each digit, modulo 256;
2. rotate the 7 bytes left by 3 bits as one 56-bit ring, so the low 5 bits of
   digit r land in wire byte ORDER[r] and its top 3 bits in ORDER[r + 1];
3. XOR wire byte ORDER[r] with key[7 - r]. The mouse's normal key is all zeros,
   so this changes nothing unless some software has given the mouse a new key.

The key is 8 bytes, like a packet; key[0] lines up with the unscrambled first
byte and is not used. Nothing carries from one digit into the next. Checked against USB captures of
the Windows app (whole Applies and all 24 colour swatches) and against the
media codes the mouse sends. Step 3 was only checked against the vendor's
HIDApi.dll, never with a changed key on a mouse.
"""

OFFSET = bytes.fromhex("76e6544776e4f6")
ORDER = (2, 4, 5, 0, 6, 1, 3)
NO_KEY = bytes(8)


def xor_key(wire, key):
    """Apply an 8-byte key to 7 wire bytes. Doing it twice undoes it."""
    if len(wire) != 7:
        raise ValueError("a packet has 7 wire bytes")
    if len(key) != 8:
        raise ValueError("a key has 8 bytes")
    out = bytearray(wire)
    for r in range(7):
        out[ORDER[r]] ^= key[7 - r]
    return bytes(out)


def encode(digits, key=NO_KEY):
    """Scramble 7 plaintext digits into 7 wire bytes."""
    if len(digits) != 7:
        raise ValueError("a packet has 7 digits")
    wire = [0] * 7
    for r, (d, c) in enumerate(zip(digits, OFFSET)):
        v = (d + c) & 0xFF
        wire[ORDER[r]] |= (v << 3) & 0xFF
        wire[ORDER[(r + 1) % 7]] |= v >> 5
    return xor_key(wire, key)


def decode(wire, key=NO_KEY):
    """Inverse of :func:`encode`."""
    wire = xor_key(wire, key)
    return bytes((((wire[ORDER[r]] >> 3) | (wire[ORDER[(r + 1) % 7]] << 5)) - OFFSET[r]) & 0xFF
                 for r in range(7))


EMPTY = encode(bytes(7))
