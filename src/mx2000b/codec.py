"""Packet codec for the Holtek 04d9:a067 (Perixx MX-2000B) configuration protocol.

Every configuration packet carries 7 plaintext bytes ("digits") d0..d6 that the
Windows app scrambles into 7 wire bytes. Starting from the constant K, for
r = 0..6 the app adds ``signed(d[r]) << 3`` as a 16-bit number to the wire byte
pair (hi = O[r+1], lo = O[r]) (indices mod 7), carrying from lo into hi only.

This was found from USB captures of the Windows app and reproduces every
packet it wrote byte for byte.
"""

K = bytes.fromhex("3a23b7b733a7b2")
O = (2, 4, 5, 0, 6, 1, 3)


def _add(b, r, d, signed=True):
    lo, hi = O[r], O[(r + 1) % 7]
    x = (d - 256 if signed and d >= 128 else d) << 3
    v = (((b[hi] << 8) | b[lo]) + (x & 0xFFFF)) & 0xFFFF
    b[hi], b[lo] = v >> 8, v & 0xFF


def encode(digits, unsigned=()):
    """Scramble 7 plaintext digits into 7 wire bytes.

    ``unsigned`` lists digit positions the app adds as unsigned values.
    """
    if len(digits) != 7:
        raise ValueError("a packet has 7 digits")
    b = list(K)
    for r in range(7):
        _add(b, r, digits[r], r not in unsigned)
    return bytes(b)


def decode(wire, unsigned=()):
    """Inverse of :func:`encode`. Raises ValueError unless exactly one decoding exists."""
    wire = bytes(wire)
    sols = set()

    def step(r, b, ds):
        if r == 7:
            if encode(ds, unsigned) == wire:
                sols.add(bytes(ds))
            return
        lo, hi = O[r], O[(r + 1) % 7]
        if r == 0:
            cands = range(256)
        else:
            low5 = (wire[lo] - b[lo]) & 0xFF
            if low5 & 7:
                return
            cands = [((top << 5) | (low5 >> 3)) & 0xFF for top in range(8)]
        for d in cands:
            nb = list(b)
            _add(nb, r, d, r not in unsigned)
            if r < 6 and (nb[hi] & 7) != (wire[hi] & 7):
                continue
            step(r + 1, nb, ds + [d])

    step(0, list(K), [])
    if len(sols) != 1:
        raise ValueError(f"{wire.hex(' ')}: {len(sols)} decodings")
    return sols.pop()


# Macro lines: digit 3 holds a release flag the app adds unsigned, and when the
# first event's code (digit 6) overflows its low byte the app stores digit 0 one
# lower. Both quirks are copied so blocks match the app's output exactly.
MACRO_UNSIGNED = (3,)


def encode_macro_line(digits):
    d = list(digits)
    if d[6] < 0x80 and K[O[6]] + ((d[6] << 3) & 0xFF) > 0xFF:
        d[0] = (d[0] - 1) & 0xFF
    return encode(d, MACRO_UNSIGNED)
