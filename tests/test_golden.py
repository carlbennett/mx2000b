"""The tool must reproduce the Windows app's writes byte for byte (fixtures are USB captures)."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from mx2000b import cli, codec, config, protocol  # noqa: E402

APP_DEFAULTS = """
polling = 500
dpi = 1500
[led]
color = "00ff00"
brightness = "high"
pulse = "fast"
[buttons]
forward = "{forward}"
{macros}
"""

CASES = {
    "app-defaults-forward-volup.seq": ("media:volume_up", ""),
    "app-52-s4-copy.seq": ("key:ctrl+c", ""),
    "app-57-s4-keyA.seq": ("key:a", ""),
    "app-61-s4-keyRCtrl.seq": ("key:rctrl", ""),
    "app-69-s4-closewin.seq": ("key:alt+f4", ""),
    "app-76-ctrlA.seq": ("key:ctrl+a", ""),
    "app-78-AtoH.seq": ("macro:m", '[macros]\nm = ["a","b","c","d","e","f","g","h"]'),
    "app-79-nest.seq": ("macro:m", '[macros]\nm = ["+a","+b","+c","+d","+e","+f","+g","+h",'
                                   '"-h","-g","-f","-e","-d","-c","-b","-a"]'),
}


# The 24 swatches of the Windows app's Color tab and the report it sent for each.
COLOURS = {
    "000000": "073a23b00733a7b2",
    "ff0080": "073a23b00733a7ae",
    "fe0000": "073a23b00733a7a2",
    "fe8081": "074223b00333a7a6",
    "ff7f00": "073a1bb00333a7aa",
    "ff8041": "074223b00333a7ac",
    "ffff01": "07421bb00733a7aa",
    "ffff81": "07421bb00733a7ae",
    "008001": "074223b00333a7b2",
    "00ff01": "07421bb00733a7b2",
    "01ffff": "07321bb00733a7ba",
    "81fdfb": "07120fb00733a7ba",
    "0000fe": "072a23b00733a7b2",
    "807ffe": "072a1fb00333a7b2",
    "8080c0": "073a27b00333a7b0",
    "0080ff": "073223b00333a7b2",
    "408080": "073a25b00333a7b6",
    "0000a0": "073a23b00733a7b7",
    "ff00fe": "072a23b00733a7aa",
    "fe80c0": "073a23b00333a7a0",
    "ffffff": "07321bb00733a7aa",
    "c0c0c0": "073a21b00533a7b0",
    "7f00ff": "073227b00733a7aa",
    "fe80fe": "072a23b00333a7a2",
}


def load_text(text):
    with tempfile.NamedTemporaryFile("w", suffix=".toml", delete=False) as f:
        f.write(text)
    try:
        return config.load(f.name)
    finally:
        os.unlink(f.name)


def fixture(name):
    with open(os.path.join(HERE, "fixtures", name)) as f:
        return [l.strip() for l in f if l.strip()]


class Golden(unittest.TestCase):
    def check(self, cfg, name):
        got = cli.seq_lines(protocol.apply_sequence(cfg))
        want = fixture(name)
        self.assertEqual(len(got), len(want))
        for i, (g, w) in enumerate(zip(got, want), 1):
            self.assertEqual(g, w, f"{name} write {i}")

    def test_carl_baseline(self):
        self.check(config.load(os.path.join(HERE, "..", "examples", "carl.toml")), "carl-baseline.seq")

    def test_app_captures(self):
        for name, (fwd, macros) in CASES.items():
            with self.subTest(name):
                self.check(load_text(APP_DEFAULTS.format(forward=fwd, macros=macros)), name)


class Codec(unittest.TestCase):
    def test_roundtrip_all_fixture_packets(self):
        for name in os.listdir(os.path.join(HERE, "fixtures")):
            for line in fixture(name):
                wire = bytes.fromhex(line.split(None, 3)[3].replace(" ", ""))
                self.assertEqual(codec.encode(codec.decode(wire)), wire)

    def test_polling_values(self):
        for hz, ms in ((1000, 1), (500, 2), (250, 4), (125, 8)):
            kind, payload = protocol.cmd_polling(hz)
            self.assertEqual((kind, payload[0]), ("feature", 7))
            self.assertEqual(bytes(codec.decode(payload[1:])), bytes([0, 0, 0, 0, 0, ms, 1]))
        with self.assertRaises(ValueError):
            protocol.cmd_polling(333)

    def test_sensitivity(self):
        # Y = 2, X = 10: these bytes slowed only up/down on the mouse.
        tested = ("feature", bytes.fromhex("073a34b04733a702"))
        normal = protocol.apply_sequence(load_text(""))
        slow_y = protocol.apply_sequence(load_text("[sensitivity]\ny = 2"))
        self.assertEqual(slow_y[2], tested)
        self.assertEqual([i for i, (p, q) in enumerate(zip(normal, slow_y), 1) if p != q], [3])
        for bad in ("x = 0", "y = 11", "x = 2.5", "x = true", 'y = "5"', "z = 3"):
            with self.subTest(bad), self.assertRaises(ValueError):
                protocol.apply_sequence(load_text("[sensitivity]\n" + bad))
        with self.assertRaises(ValueError):
            load_text("sensitivity = 5")

    def test_macro_waits(self):
        # This macro was timed on the mouse: 504, 1000 and 50 ms between its events.
        ev = protocol.parse_events(["+shift", "wait:500", "-shift", "wait:1000", "ctrl"])
        self.assertEqual(ev, [(0x0A, 0xE1), (0x94, 0xE1), (0x00, 0xE0), (0x80, 0xE0)])
        self.assertEqual(protocol.parse_events(["a", "wait:6350"])[-1], (0xFF, 0x04))
        prefix, wire = protocol.macro_packets(ev)[0]
        self.assertEqual((prefix, bytes(codec.decode(wire)).hex()), (0, "e000e194e10a01"))
        for bad in (["wait:500"], ["a", "wait:0"], ["a", "wait:75"], ["a", "wait:6400"], ["a", "wait:x"],
                    ["a", "wait:-50"], ["a", "wait:100", "wait:100"]):
            with self.subTest(bad), self.assertRaises(ValueError):
                protocol.parse_events(bad)

    def test_app_colours(self):
        for rgb, wire in COLOURS.items():
            with self.subTest(rgb):
                self.assertEqual(protocol.cmd_color(config.parse_color(rgb))[1].hex(), wire)

    def test_media_codes(self):
        # Every code in each half of a packet must survive next to any neighbour.
        for usage in range(0, 0x3000, 7):
            f = protocol.parse_function(f"media:{usage:#x}")
            d = codec.decode(protocol.table_packets({4: f, 5: f})[2][1])
            self.assertEqual((d[4] | d[5] << 8, d[0] | d[1] << 8), (usage, usage))
        # 0x183 on Back and 0x185 on tilt left: bytes confirmed on the mouse.
        got = protocol.table_packets({4: protocol.parse_function("media:0x183"), 5: protocol.parse_function("media:0x185")})[2][1]
        self.assertEqual(got.hex(), "5a2fdfb73fa7ca")

    def test_roundtrip_random(self):
        import random
        rnd = random.Random(1)
        for _ in range(300):
            d = bytes(rnd.randrange(256) for _ in range(7))
            self.assertEqual(codec.decode(codec.encode(d)), d)


if __name__ == "__main__":
    unittest.main()
