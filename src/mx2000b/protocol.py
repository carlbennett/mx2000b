"""Build the write sequence for the MX-2000B from a configuration.

An Apply is 209 writes, in the order the Windows app sends them:

  1      report 7: fixed setup command (meaning unknown)
  2      report 7: operating mode, normal
  3      report 7: sensitivity
  4      report 7: start of the button table (64 bytes)
  5-12   input2: button table, 8 packets x 2 records of (type, code, lo, hi)
  13     report 7: start of the macros (1536 bytes)
  14-205 input2: 16 macro blocks of 12 packets
  206    report 7: LED colour
  207    report 7: LED pulsing
  208    report 7: LED brightness
  209    report 7: DPI level

A write is (kind, payload): kind "feature" = HID feature report 7 on
interface 1 (payload = 07 + 7 wire bytes); kind "output" = output report on
interface 2 (payload = prefix byte + 7 wire bytes).

The polling rate is not part of an Apply: it is its own report 7 command
(cmd_polling) and makes the mouse disconnect and re-enumerate with a new
USB endpoint interval.
"""
from dataclasses import dataclass, field

from . import codec
from .keys import MOUSE, consumer_code, key_code

DPI_LEVELS = (500, 1000, 1500, 2000, 3000, 4000, 5000)
POLLING = {1000: 1, 500: 2, 250: 4, 125: 8}  # value = report interval in ms (= USB bInterval)
SENSITIVITY = range(1, 11)  # per axis; 10 = full speed, the app's default
LEVELS = {"brightness": ("off", "low", "middle", "high"),
          "pulse": ("steady", "slow", "middle", "fast")}

# Button names -> record index in the table. The Windows app numbers them
# 1..11 (Main Setting): left 1, tilt_left 2, middle 3, forward 4, back 5,
# button6 6, right 7, button8 8, tilt_right 9, dpi_up 10, dpi_down 11.
RECORDS = {"left": 0, "right": 1, "middle": 2, "forward": 3, "back": 4,
           "tilt_left": 5, "tilt_right": 6, "dpi_up": 7, "dpi_down": 8,
           "button8": 9, "button6": 10}
MACRO_EVENTS_MAX = 12 * 4 - 1  # 12 lines x 4 events, minus the header
DELAY_STEP = 50  # ms


def feature(digits):
    return ("feature", b"\x07" + codec.encode(digits))


def cmd_polling(hz):
    if hz not in POLLING:
        raise ValueError(f"polling must be one of {sorted(POLLING)}")
    return feature(bytes([0, 0, 0, 0, 0, POLLING[hz], 0x01]))


def cmd_dpi(dpi):
    if dpi not in DPI_LEVELS:
        raise ValueError(f"dpi must be one of {DPI_LEVELS}")
    return feature(bytes([0, 0, 0, 0, 0, DPI_LEVELS.index(dpi) + 1, 0x09]))


def cmd_sensitivity(x, y):
    for v in (x, y):
        if type(v) is not int or v not in SENSITIVITY:
            raise ValueError("sensitivity x and y must be whole numbers from 1 to 10")
    return feature(bytes([0, 0, 0, 0, x, y, 0x12]))


def cmd_color(rgb):
    r, g, b = rgb
    return feature(bytes([0, 0, 0, b, r, g, 0x0A]))


def cmd_level(kind, name):
    levels = LEVELS[kind]
    if name not in levels:
        raise ValueError(f"{kind} must be one of {levels}")
    return feature(bytes([0, 0, 0, 0, 0, levels.index(name) + 1,
                          0x0B if kind == "pulse" else 0x0C]))


SETUP = {1: bytes([0, 0, 0, 0, 0, 1, 0x03]),
         2: bytes([0, 0, 0, 0, 0, 1, 0x02]),
         4: bytes([0, 0, 0, 0, 0x40, 1, 0x04]),
         13: bytes([0, 0, 0, 0x06, 0, 1, 0x05])}


READ_SETTINGS = (0x01, 0x09, 0x0A, 0x0B, 0x0C, 0x12)  # polling, DPI, colour, pulsing, brightness, sensitivity


def read_request(cmd):
    """Command | 0x80 reads instead of writing. Limited to the commands tested on the mouse."""
    if cmd in READ_SETTINGS:
        d = bytes(7)
    elif cmd in (0x04, 0x05):  # same size fields as for writing
        d = SETUP[4 if cmd == 0x04 else 13]
    else:
        raise ValueError(f"reading command {cmd:#04x} is not supported")
    return feature(d[:6] + bytes([cmd | 0x80]))


@dataclass
class Function:
    """One button record: (type, code, lo, hi) plus macro events if type is 0x53."""
    type: int = 0
    code: int = 0
    lo: int = 0
    hi: int = 0
    events: list = field(default_factory=list)


def parse_events(tokens):
    """Macro tokens -> [(flag, code)]. "+x" press, "-x" release, "x" tap,
    "ctrl+c" chord tap (modifiers held around the last key), "wait:MS" time from
    the event before it to the next one (low 7 bits of that event's flag)."""
    ev = []
    for t in tokens:
        t = t.strip()
        if t.startswith("wait:"):
            ms = int(t[5:]) if t[5:].isdecimal() else 0
            if ms % DELAY_STEP or not 1 <= ms // DELAY_STEP <= 0x7F:
                raise ValueError(f"{t!r}: a wait is {DELAY_STEP} to {0x7F * DELAY_STEP} ms in steps of {DELAY_STEP}")
            if not ev or ev[-1][0] & 0x7F:
                raise ValueError(f"{t!r}: a wait must follow a key or mouse button step")
            ev[-1] = (ev[-1][0] | ms // DELAY_STEP, ev[-1][1])
            continue
        if t.startswith("+") and len(t) > 1:
            ev.append((0x00, key_code(t[1:])))
        elif t.startswith("-") and len(t) > 1:
            ev.append((0x80, key_code(t[1:])))
        else:
            parts = [key_code(p) for p in t.split("+")]
            ev += [(0x00, c) for c in parts] + [(0x80, c) for c in reversed(parts)]
    if len(ev) > MACRO_EVENTS_MAX:
        raise ValueError(f"a macro holds at most {MACRO_EVENTS_MAX} events, got {len(ev)}")
    return ev


def parse_function(spec, macros=None):
    """Button spec -> Function. See README for the syntax."""
    s = spec.strip()
    kind, _, arg = s.partition(":")
    kind = kind.lower()
    if kind == "disabled":
        return Function()
    if kind == "mouse":
        if arg not in MOUSE:
            raise ValueError(f"mouse button must be one of {list(MOUSE)}")
        return Function(code=MOUSE[arg])
    if kind == "key":
        if "+" in arg.strip("+"):  # a chord is stored as a macro, like the app's shortcuts
            return Function(0x53, events=parse_events([arg]))
        return Function(code=key_code(arg))
    if kind in ("media", "consumer"):
        u = consumer_code(arg)
        return Function(0x04, 0, u & 0xFF, u >> 8)
    if kind == "scroll":
        return Function(0x04, 0, {"left": 0xF3, "right": 0xF4}[arg])
    if kind == "dpi":
        return Function(0x71, {"up": 1, "down": 2}[arg])
    if kind == "led" and arg == "cycle":
        return Function(0x72, 1)
    if kind == "double_click":
        return Function(0x53, events=[(0, 0xF0), (0x80, 0xF0), (0, 0xF0), (0x80, 0xF0)])
    if kind == "macro":
        if not macros or arg not in macros:
            raise ValueError(f"no macro named {arg!r}")
        return Function(0x53, events=parse_events(macros[arg]))
    raise ValueError(f"unknown button function {spec!r}")


def table_packets(functions):
    """functions: dict record index -> Function. Returns 8 (prefix, wire) packets."""
    out = []
    for p in range(8):
        d = [0] * 7
        prefix = 0
        for half in (0, 1):
            rec = 2 * p + half
            f = functions.get(rec, Function())
            lo, hi = f.lo, f.hi
            if f.type == 0x53:
                lo, hi = 2 + 2 * len(f.events), rec
            if half == 0:
                prefix, d[6], d[4], d[5] = f.type, f.code, lo, hi
            else:
                d[3], d[2], d[0], d[1] = f.type, f.code, lo, hi
        out.append((prefix, codec.encode(d)))
    return out


def macro_packets(events):
    """12 (prefix, wire) packets for one macro block; [] events -> empty block."""
    if not events:
        return [(0, codec.EMPTY)] * 12
    ev = [(0x00, 0x01)] + list(events)
    ev += [(0, 0)] * (48 - len(ev))
    out = []
    for i in range(0, 48, 4):
        e1, e2, e3, e4 = ev[i:i + 4]
        d = [0] * 7
        d[6] = e1[1]
        d[5], d[4] = e2
        d[3], d[2] = e3
        d[1], d[0] = e4
        if not any(d) and e1[0] == 0:
            out.append((0, codec.EMPTY))
        else:
            out.append((e1[0], codec.encode(d)))
    return out


@dataclass
class Config:
    polling: int = 500
    dpi: int = 2000
    sensitivity: tuple = (10, 10)  # x, y
    color: tuple = (0, 0, 0xFE)
    brightness: str = "high"
    pulse: str = "steady"
    buttons: dict = field(default_factory=dict)   # record index -> Function


def apply_sequence(cfg):
    seq = [feature(SETUP[1]), feature(SETUP[2]), cmd_sensitivity(*cfg.sensitivity), feature(SETUP[4])]
    seq += [("output", bytes([pfx]) + w) for pfx, w in table_packets(cfg.buttons)]
    seq.append(feature(SETUP[13]))
    for rec in range(16):
        f = cfg.buttons.get(rec)
        ev = f.events if f is not None and f.type == 0x53 else []
        seq += [("output", bytes([pfx]) + w) for pfx, w in macro_packets(ev)]
    seq += [cmd_color(cfg.color), cmd_level("pulse", cfg.pulse),
            cmd_level("brightness", cfg.brightness), cmd_dpi(cfg.dpi)]
    assert len(seq) == 209
    return seq
