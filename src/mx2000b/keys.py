"""Names for HID keyboard usages, consumer usages and mouse-button pseudo keys."""

KEYS = {}
for i, c in enumerate("abcdefghijklmnopqrstuvwxyz"):
    KEYS[c] = 0x04 + i
for i, c in enumerate("1234567890"):
    KEYS[c] = 0x1E + i
KEYS.update({
    "enter": 0x28, "esc": 0x29, "backspace": 0x2A, "tab": 0x2B, "space": 0x2C,
    "minus": 0x2D, "equal": 0x2E, "leftbrace": 0x2F, "rightbrace": 0x30,
    "backslash": 0x31, "semicolon": 0x33, "apostrophe": 0x34, "grave": 0x35,
    "comma": 0x36, "dot": 0x37, "slash": 0x38, "capslock": 0x39,
    "printscreen": 0x46, "scrolllock": 0x47, "pause": 0x48, "insert": 0x49,
    "home": 0x4A, "pageup": 0x4B, "delete": 0x4C, "end": 0x4D, "pagedown": 0x4E,
    "right": 0x4F, "left": 0x50, "down": 0x51, "up": 0x52, "numlock": 0x53,
    "menu": 0x65,
    "lctrl": 0xE0, "lshift": 0xE1, "lalt": 0xE2, "lmeta": 0xE3,
    "rctrl": 0xE4, "rshift": 0xE5, "ralt": 0xE6, "rmeta": 0xE7,
})
for i in range(1, 13):
    KEYS[f"f{i}"] = 0x39 + i
for i in range(13, 25):
    KEYS[f"f{i}"] = 0x68 + (i - 13)
ALIASES = {"ctrl": "lctrl", "shift": "lshift", "alt": "lalt", "meta": "lmeta",
           "super": "lmeta", "win": "lmeta", "return": "enter", "escape": "esc",
           "del": "delete", "pgup": "pageup", "pgdn": "pagedown"}

# Mouse buttons are pseudo key codes F0-F4, in the button table and in macros.
MOUSE = {"left": 0xF0, "right": 0xF1, "middle": 0xF2, "back": 0xF3, "forward": 0xF4}

CONSUMER = {
    "next": 0xB5, "previous": 0xB6, "stop": 0xB7, "play_pause": 0xCD,
    "mute": 0xE2, "volume_up": 0xE9, "volume_down": 0xEA,
    "brightness_up": 0x6F, "brightness_down": 0x70,
    "media_select": 0x183, "mail": 0x18A, "calculator": 0x192, "my_computer": 0x194,
    "web_browser": 0x196, "lock_screen": 0x19E,
    "browser_search": 0x221, "browser_home": 0x223, "browser_back": 0x224,
    "browser_forward": 0x225, "browser_stop": 0x226, "browser_refresh": 0x227,
    "browser_bookmarks": 0x22A,
}


def key_code(name):
    """HID code for a key name, a mouse_<button> name or a hex code like 0x2c."""
    n = name.strip().lower()
    n = ALIASES.get(n, n)
    if n in KEYS:
        return KEYS[n]
    if n.startswith("mouse_") and n[6:] in MOUSE:
        return MOUSE[n[6:]]
    if n.startswith("0x"):
        v = int(n, 16)
        if 0 <= v <= 0xFF:
            return v
    raise ValueError(f"unknown key {name!r}")


def consumer_code(name):
    n = name.strip().lower()
    if n in CONSUMER:
        return CONSUMER[n]
    if n.startswith("0x"):
        v = int(n, 16)
        if 0 <= v <= 0x2FFF:  # the mouse's report descriptor allows 0-0x2FFF
            return v
    raise ValueError(f"unknown consumer usage {name!r}")
