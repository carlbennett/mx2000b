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

    def test_roundtrip_random(self):
        import random
        rnd = random.Random(1)
        for _ in range(300):
            d = bytes(rnd.randrange(256) for _ in range(7))
            self.assertEqual(codec.decode(codec.encode(d)), d)


if __name__ == "__main__":
    unittest.main()
