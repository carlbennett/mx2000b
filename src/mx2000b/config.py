"""Load a TOML configuration into a protocol.Config."""
import tomllib

from .protocol import RECORDS, Config, parse_function

DEFAULT_BUTTONS = {
    "left": "mouse:left", "right": "mouse:right", "middle": "mouse:middle",
    "forward": "mouse:forward", "back": "mouse:back",
    "tilt_left": "scroll:left", "tilt_right": "scroll:right",
    "dpi_up": "dpi:up", "dpi_down": "dpi:down",
    "button6": "double_click", "button8": "led:cycle",
}


def parse_color(s):
    s = s.strip().lstrip("#")
    if len(s) != 6:
        raise ValueError("color must be RRGGBB")
    return tuple(int(s[i:i + 2], 16) for i in (0, 2, 4))


def load(path):
    with open(path, "rb") as f:
        doc = tomllib.load(f)
    led = doc.get("led", {})
    macros = doc.get("macros", {})
    sens = doc.get("sensitivity", {})
    if not isinstance(sens, dict) or set(sens) - {"x", "y"}:
        raise ValueError("[sensitivity] takes only x and y")
    buttons = dict(DEFAULT_BUTTONS)
    for name, spec in doc.get("buttons", {}).items():
        if name not in RECORDS:
            raise ValueError(f"unknown button {name!r}; buttons: {', '.join(RECORDS)}")
        buttons[name] = spec
    unknown = set(doc) - {"polling", "dpi", "sensitivity", "led", "buttons", "macros"}
    if unknown:
        raise ValueError(f"unknown settings: {', '.join(sorted(unknown))}")
    return Config(
        polling=int(doc.get("polling", 500)),
        dpi=int(doc.get("dpi", 2000)),
        sensitivity=(sens.get("x", 10), sens.get("y", 10)),
        color=parse_color(led.get("color", "0000fe")),
        brightness=led.get("brightness", "high"),
        pulse=led.get("pulse", "steady"),
        buttons={RECORDS[n]: parse_function(s, macros) for n, s in buttons.items()},
    )
