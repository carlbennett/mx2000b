"""The tool must reproduce the Windows app's writes byte for byte (fixtures are USB captures)."""
import os
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "src"))

from mx2000b import cli, codec, config, protocol, readback  # noqa: E402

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


class Readback(unittest.TestCase):
    """The mouse returns the table and macros exactly as written, so an Apply stands in for it."""

    def read(self, cfg):
        seq = [p for _, p in protocol.apply_sequence(cfg)] + [protocol.cmd_polling(cfg.polling)[1]]
        plain = [codec.decode(p[1:])[::-1] for p in seq]
        settings = {d[0]: d[1:] + b"\0" for i, d in enumerate(plain) if i in (2, 205, 206, 207, 208, 209)}
        self.assertEqual(set(settings), set(protocol.READ_SETTINGS))
        return readback.parse(settings, seq[4:12], seq[13:205])

    def check(self, cfg):
        got = self.read(cfg)
        self.assertEqual(readback.differences(got, cfg), [])
        again = load_text(readback.to_toml(got))
        self.assertEqual(protocol.apply_sequence(again), protocol.apply_sequence(cfg))
        self.assertEqual(again.polling, cfg.polling)

    def test_roundtrip(self):
        self.check(config.load(os.path.join(HERE, "..", "examples", "carl.toml")))
        self.check(load_text(""))
        for name, (fwd, macros) in CASES.items():
            with self.subTest(name):
                self.check(load_text(APP_DEFAULTS.format(forward=fwd, macros=macros)))
        for hz in protocol.POLLING:
            self.check(load_text(f"polling = {hz}\n[sensitivity]\nx = 3\ny = 8"))
        for steps in (["a", "wait:500", "+b", "wait:50", "-b"], ["+a", "+a", "-a"], ["0x99", "mouse_left"], [],
                      ["ctrl+c", "wait:6350"], ["a"] * 23 + ["+b"]):
            with self.subTest(steps):
                self.check(load_text(f"[macros]\nm = {steps}\n[buttons]\nbutton6 = 'macro:m'".replace("'", '"')))
        for spec in ("disabled", "key:0x99", "media:0x18E", "media:0x0", "key:a+b+c", "mouse:middle"):
            with self.subTest(spec):
                self.check(load_text(f'[buttons]\nleft = "{spec}"'))

    def test_differences(self):
        a, b = load_text(""), load_text('dpi = 500\n[led]\ncolor = "ff0000"\n[buttons]\nback = "key:a"')
        self.assertEqual(readback.differences(self.read(a), b), [
            "dpi: mouse 2000, file 500", "led color: mouse 0000fe, file ff0000", "back: mouse mouse:back, file key:a"])

    def test_unknown_values_are_comments(self):
        cfg = load_text("")
        cfg.dpi, cfg.buttons[0] = "unknown (9)", protocol.Function(0x99, 1, 2, 3)
        text = readback.to_toml(cfg)
        self.assertIn('# dpi = "unknown (9)"', text)
        self.assertIn('# left = "unknown (99 01 03 02)"', text)
        load_text(text)

    def test_read_requests(self):
        # Packets that worked on the mouse; untested commands are refused.
        for cmd, wire in ((0x09, "073a23b3ff33a7b2"), (0x04, "073a2db3d733a7b2"), (0x05, "076a2bb3df33a7b2")):
            self.assertEqual(protocol.read_request(cmd)[1].hex(), wire)
        for cmd in (0x0F, 0x8F, 0x07):
            with self.assertRaises(ValueError):
                protocol.read_request(cmd)

    def raw_reads(self, cfg):
        """What Mouse.read_all returns for a mouse holding cfg."""
        seq = [p for _, p in protocol.apply_sequence(cfg)] + [protocol.cmd_polling(cfg.polling)[1]]
        plain = [codec.decode(p[1:])[::-1] for p in seq]
        settings = {d[0]: d[1:] + b"\0" for i, d in enumerate(plain) if i in (2, 205, 206, 207, 208, 209)}
        return settings, seq[4:12], seq[13:205]

    def run_cli(self, reads, *argv):
        sent = []

        class FakeMouse:
            def read_all(self):
                return reads

            def send(self, seq):
                sent.extend(seq)

            def close(self):
                pass
        saved, cli.device.Mouse = cli.device.Mouse, FakeMouse
        try:
            cli.main(list(argv))
        finally:
            cli.device.Mouse = saved
        return sent

    def test_button_command(self):
        # Changing one button = a full Apply of what the mouse holds, with only that button changed.
        mouse = config.load(os.path.join(HERE, "..", "examples", "carl.toml"))
        mouse.buttons[4] = protocol.parse_function("key:ctrl+a")  # a macro that must survive
        reads = self.raw_reads(mouse)
        for name, spec in (("tilt_left", "media:mute"), ("button6", "key:ctrl+c"), ("back", "disabled")):
            with self.subTest(name):
                want = config.load(os.path.join(HERE, "..", "examples", "carl.toml"))
                want.buttons.update(mouse.buttons)
                want.buttons[protocol.RECORDS[name]] = protocol.parse_function(spec)
                self.assertEqual(self.run_cli(reads, "button", name, spec), protocol.apply_sequence(want))
        for argv in (("button", "nope", "disabled"), ("button", "back", "macro:x"), ("button", "back", "bogus:x")):
            with self.subTest(argv), self.assertRaises(SystemExit):
                self.run_cli(reads, *argv)
        settings, table, macros = reads
        odd = dict(settings)
        odd[0x09] = b"\x09" + odd[0x09][1:]  # a DPI level the tool has no name for
        with self.assertRaises(SystemExit):
            self.run_cli((odd, table, macros), "button", "back", "disabled")

    def test_sensitivity_command(self):
        self.assertEqual(self.run_cli(None, "sensitivity", "4"), [protocol.cmd_sensitivity(4, 4)])
        self.assertEqual(self.run_cli(None, "sensitivity", "10", "3"), [protocol.cmd_sensitivity(10, 3)])
        with self.assertRaises(SystemExit):
            self.run_cli(None, "sensitivity", "11")


class Codec(unittest.TestCase):
    def test_roundtrip_all_fixture_packets(self):
        for name in os.listdir(os.path.join(HERE, "fixtures")):
            for line in fixture(name):
                wire = bytes.fromhex(line.split(None, 3)[3].replace(" ", ""))
                self.assertEqual(codec.encode(codec.decode(wire)), wire)

    def test_key(self):
        # Results of the vendor's own Encode (HIDApi.dll, run in an emulator) with a non-zero key.
        key, digits = bytes.fromhex("0123456789abcdef"), bytes([0, 0, 0, 0xFE, 0, 0, 0x0A])
        wire = codec.encode(digits, key)
        self.assertEqual(wire.hex(), "a3665f24fe0cd5")
        self.assertEqual(codec.decode(wire, key), digits)
        self.assertEqual(codec.encode(digits, bytes([0xFF]) + bytes(7)), codec.encode(digits))  # byte 0 is unused
        with self.assertRaises(ValueError):
            codec.encode(digits, bytes(7))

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
