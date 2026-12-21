"""Turn what was read from the mouse back into a Config, TOML text and a comparison."""
from . import codec, protocol
from .keys import CONSUMER, KEYS, MOUSE
from .protocol import DELAY_STEP, DPI_LEVELS, LEVELS, POLLING, RECORDS, Config, Function

KEY_NAMES = {v: k for k, v in KEYS.items()} | {v: "mouse_" + k for k, v in MOUSE.items()}
MEDIA_NAMES = {v: k for k, v in CONSUMER.items()}


def plain(report):
    """8-byte input report -> its bytes in natural order: first byte, d6 .. d0."""
    return report[:1] + codec.decode(report[1:8])[::-1]


def parse(settings, table, macros):
    """settings: {command: 7 plain bytes}; table: 8 reports; macros: 192 reports. -> Config.
    A value this tool does not know becomes "unknown (N)"."""
    def name(cmd, names):
        v = settings[cmd][0]
        return names.get(v, f"unknown ({v})")

    tab = b"".join(plain(r) for r in table)
    mac = b"".join(plain(r) for r in macros)
    buttons = {}
    for rec in range(16):
        typ, code, hi, lo = tab[4 * rec:4 * rec + 4]
        if typ == 0x53:  # lo = 2 + 2 * number of events, hi = macro block
            if hi > 15 or lo % 2 or not 2 <= lo <= 96:
                raise ValueError(f"button record {rec}: bad macro reference {hi:02x} {lo:02x}")
            block = mac[96 * hi:96 * hi + lo]
            f = Function(0x53, code, events=[(block[i], block[i + 1]) for i in range(2, lo, 2)])
        else:
            f = Function(typ, code, lo, hi)
        buttons[rec] = f
    level = lambda kind: {i: n for i, n in enumerate(LEVELS[kind], 1)}
    y, x = settings[0x12][:2]
    g, r, b = settings[0x0A][:3]
    return Config(polling=name(0x01, {ms: hz for hz, ms in POLLING.items()}),
                  dpi=name(0x09, dict(enumerate(DPI_LEVELS, 1))), sensitivity=(x, y), color=(r, g, b),
                  brightness=name(0x0C, level("brightness")), pulse=name(0x0B, level("pulse")), buttons=buttons)


def macro_steps(events):
    """[(flag, code)] -> macro tokens, the inverse of protocol.parse_events."""
    out = []
    i = 0
    while i < len(events):
        flag, code = events[i]
        key = KEY_NAMES.get(code, f"{code:#04x}")
        if flag == 0 and i + 1 < len(events) and events[i + 1][1] == code and events[i + 1][0] & 0x80:
            out.append(key)  # press and release right after each other: a tap
            i += 1
            flag = events[i][0]
        else:
            out.append(("-" if flag & 0x80 else "+") + key)
        if flag & 0x7F:
            out.append(f"wait:{(flag & 0x7F) * DELAY_STEP}")
        i += 1
    return out


def function_spec(f):
    """Function -> (button spec, macro steps or None); spec None if this tool has no name for it."""
    if f.type == 0x53:
        n = len(f.events) // 2
        chord = "key:" + "+".join(KEY_NAMES.get(c, f"{c:#04x}") for _, c in f.events[:n])
        for spec in ("double_click", chord):
            if n > 1 and protocol.parse_function(spec) == f:
                return spec, None
        return "macro", macro_steps(f.events)
    if f == Function():
        return "disabled", None
    mouse = {v: k for k, v in MOUSE.items()}
    usage = f.lo | f.hi << 8
    spec = None
    if f.type == 0:
        spec = f"mouse:{mouse[f.code]}" if f.code in mouse else f"key:{KEY_NAMES.get(f.code, f'{f.code:#04x}')}"
    elif f.type == 0x04:
        spec = {0xF3: "scroll:left", 0xF4: "scroll:right"}.get(usage) or f"media:{MEDIA_NAMES.get(usage, f'{usage:#x}')}"
    elif f.type == 0x71:
        spec = {1: "dpi:up", 2: "dpi:down"}.get(f.code)
    elif f.type == 0x72 and f.code == 1:
        spec = "led:cycle"
    try:
        return (spec, None) if spec and protocol.parse_function(spec) == f else (None, None)
    except ValueError:
        return None, None


def raw(f):
    return f"unknown ({f.type:02x} {f.code:02x} {f.hi:02x} {f.lo:02x})"


def to_toml(cfg):
    """Config -> TOML that config.load reads back; what it cannot express becomes a comment."""
    def line(key, v):
        text = f"{key} = {v}" if isinstance(v, int) else f'{key} = "{v}"'
        return "# " + text if str(v).startswith("unknown") else text

    x, y = cfg.sensitivity
    out = [line("polling", cfg.polling), line("dpi", cfg.dpi), "", "[sensitivity]", line("x", x), line("y", y), "",
           "[led]", line("color", bytes(cfg.color).hex()), line("brightness", cfg.brightness), line("pulse", cfg.pulse),
           "", "[buttons]"]
    macros = []
    for name, rec in RECORDS.items():
        f = cfg.buttons.get(rec, Function())
        spec, steps = function_spec(f)
        if steps is not None:
            spec = f"macro:{name}"
            macros.append(f"{name} = [" + ", ".join(f'"{s}"' for s in steps) + "]")
        out.append(line(name, spec or raw(f)))
    if macros:
        out += ["", "[macros]"] + macros
    return "\n".join(out) + "\n"


def differences(mouse, file):
    """Lines describing every setting where two Configs differ."""
    def show(f):
        spec, steps = function_spec(f)
        return f"macro {' '.join(steps)}" if steps is not None else spec or raw(f)

    rows = [(k, getattr(mouse, k), getattr(file, k)) for k in ("polling", "dpi")]
    rows += [(f"sensitivity {a}", mouse.sensitivity[i], file.sensitivity[i]) for i, a in enumerate("xy")]
    rows.append(("led color", bytes(mouse.color).hex(), bytes(file.color).hex()))
    rows += [(f"led {k}", getattr(mouse, k), getattr(file, k)) for k in ("brightness", "pulse")]
    names = {rec: name for name, rec in RECORDS.items()}
    for rec in range(16):
        a, b = mouse.buttons.get(rec, Function()), file.buttons.get(rec, Function())
        if a != b:
            rows.append((names.get(rec, f"button record {rec}"), show(a), show(b)))
    return [f"{k}: mouse {a}, file {b}" for k, a, b in rows if a != b]
