"""mx2000b: configure a Perixx MX-2000B (Holtek 04d9:a067) gaming mouse on Linux."""
import argparse
import sys
import time

from . import config, device, protocol, readback


def seq_lines(seq):
    """The write sequence as text, one write per line (for --dry-run and diffing)."""
    out = []
    for kind, p in seq:
        if kind == "feature":
            out.append("0307 1 " + p.hex(" "))
        else:
            out.append("0200 2 " + p.hex(" "))
    return out


def send(seq):
    m = device.Mouse()
    try:
        m.send(seq)
    finally:
        m.close()


def set_polling(hz):
    """Change the polling rate if needed. The mouse disconnects and re-enumerates."""
    if device.polling_hz() == hz:
        return False
    before = device.interface_paths()
    m = device.Mouse()
    try:
        m.write(*protocol.cmd_polling(hz))
    except OSError:
        pass  # the mouse can drop off the bus before the write completes
    finally:
        m.close()
    print(f"polling rate set to {hz} Hz; waiting for the mouse to reconnect", file=sys.stderr)
    if not device.wait_for_change(before) or not device.wait_until_writable():
        raise SystemExit("mouse did not come back writable; is udev/70-mx2000b.rules installed?")
    end = time.time() + 3
    while device.polling_hz() != hz and time.time() < end:
        time.sleep(0.2)  # sysfs can lag the hidraw nodes
    if device.polling_hz() != hz:
        raise SystemExit(f"mouse reconnected at {device.polling_hz()} Hz, not {hz} Hz")
    return True


def change_button(name, spec, dry_run=False):
    """Read everything from the mouse, change one button and write it all back.

    The mouse only takes the button table and macros as a whole upload, so this is
    a full Apply built from what the mouse holds now. Buttons and macros go back
    byte for byte; it refuses if DPI or an LED setting has a value it has no name for."""
    if name not in protocol.RECORDS:
        raise SystemExit(f"unknown button {name!r}; buttons: {', '.join(protocol.RECORDS)}")
    if spec.strip().lower().startswith("macro:"):
        raise SystemExit("macro:NAME needs a [macros] section; use apply with a configuration file")
    try:
        new = protocol.parse_function(spec)
    except (KeyError, ValueError, TypeError) as e:
        raise SystemExit(f"bad function {spec!r}: {e}")
    m = device.Mouse()
    try:
        cfg = readback.parse(*m.read_all())
    finally:
        m.close()
    unknown = [k for k in ("dpi", "brightness", "pulse") if str(getattr(cfg, k)).startswith("unknown")]
    if unknown:
        raise SystemExit("not changed: the mouse holds settings this tool cannot write back ("
                         + ", ".join(unknown) + "); use apply with a full configuration")
    rec = protocol.RECORDS[name]
    old = cfg.buttons.get(rec, protocol.Function())
    cfg.buttons[rec] = new
    seq = protocol.apply_sequence(cfg)
    def show(f):
        spec, steps = readback.function_spec(f)
        return f"macro {' '.join(steps)}" if steps is not None else spec or readback.raw(f)

    print(f"{name}: {show(old)} -> {show(new)}", file=sys.stderr)
    if dry_run:
        print("\n".join(seq_lines(seq)))
    else:
        send(seq)


def main(argv=None):
    ap = argparse.ArgumentParser(prog="mx2000b", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("apply", help="write a whole configuration (buttons, macros, LED, DPI, polling)")
    a.add_argument("config", help="TOML file, see examples/")
    a.add_argument("-n", "--dry-run", action="store_true", help="print the 209 writes instead of sending")
    c = sub.add_parser("color", help="set the LED colour only")
    c.add_argument("rgb", help="RRGGBB")
    b = sub.add_parser("brightness", help="set the LED brightness only")
    b.add_argument("level", choices=protocol.LEVELS["brightness"])
    p = sub.add_parser("pulse", help="set the LED pulsing only")
    p.add_argument("level", choices=protocol.LEVELS["pulse"])
    pr = sub.add_parser("polling", help="set the polling rate only (the mouse reconnects)")
    pr.add_argument("hz", type=int, choices=sorted(protocol.POLLING))
    d = sub.add_parser("dpi", help="set the DPI only (the DPI buttons still step from here)")
    d.add_argument("dpi", type=int, choices=protocol.DPI_LEVELS)
    se = sub.add_parser("sensitivity", help="set the X and Y sensitivity only")
    se.add_argument("x", type=int, choices=protocol.SENSITIVITY, metavar="X", help="left and right, 1 (slowest) to 10 (full speed)")
    se.add_argument("y", type=int, nargs="?", choices=protocol.SENSITIVITY, metavar="Y", help="up and down; same as X if left out")
    bt = sub.add_parser("button", help="change one button, keeping everything else the mouse holds")
    bt.add_argument("name", help="button name, as in the configuration file")
    bt.add_argument("function", help="e.g. mouse:back, media:mute, key:ctrl+c, dpi:up, disabled")
    bt.add_argument("-n", "--dry-run", action="store_true", help="print the writes instead of sending")
    r = sub.add_parser("read", help="show what is stored in the mouse, as a TOML configuration")
    r.add_argument("config", nargs="?", help="compare with this TOML file instead (exit status 1 if different)")
    sub.add_parser("find", help="show the mouse's hidraw nodes and polling rate")
    args = ap.parse_args(argv)

    if args.cmd == "find":
        n = device.find_nodes()
        if not n:
            raise SystemExit("MX-2000B (04d9:a067) not found")
        for k in sorted(n):
            print(f"interface {k}: {n[k]}")
        print(f"polling: {device.polling_hz()} Hz")
        return
    if args.cmd == "read":
        want = config.load(args.config) if args.config else None
        m = device.Mouse()
        try:
            got = readback.parse(*m.read_all())
        finally:
            m.close()
        if want is None:
            print(readback.to_toml(got), end="")
            return
        diff = readback.differences(got, want)
        print("\n".join(diff) if diff else f"The mouse matches {args.config}.")
        if diff:
            raise SystemExit(1)
        return
    if args.cmd == "apply":
        cfg = config.load(args.config)
        seq = protocol.apply_sequence(cfg)
        if args.dry_run:
            print("\n".join(seq_lines(seq)))
        else:
            set_polling(cfg.polling)
            send(seq)
        return
    if args.cmd == "button":
        change_button(args.name, args.function, args.dry_run)
        return
    if args.cmd == "polling":
        if not set_polling(args.hz):
            print(f"already at {args.hz} Hz")
        return
    if args.cmd == "color":
        seq = [protocol.cmd_color(config.parse_color(args.rgb))]
    elif args.cmd == "sensitivity":
        seq = [protocol.cmd_sensitivity(args.x, args.x if args.y is None else args.y)]
    elif args.cmd in ("brightness", "pulse"):
        seq = [protocol.cmd_level(args.cmd, args.level)]
    else:
        seq = [protocol.cmd_dpi(args.dpi)]
    send(seq)


if __name__ == "__main__":
    main()
