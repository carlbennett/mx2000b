"""mx2000b: configure a Perixx MX-2000B (Holtek 04d9:a067) gaming mouse on Linux."""
import argparse
import sys
import time

from . import config, device, protocol


def seq_lines(seq):
    """The write sequence as text, one write per line (for --dry-run and diffing)."""
    out = []
    for kind, p in seq:
        if kind == "feature":
            out.append("0307 1 " + p.hex(" "))
        else:
            out.append("0200 2 " + p.hex(" "))
    return out


def send(seq, polling_first=True):
    """Send writes. A full Apply starts with the polling rate; if that changes
    the rate the mouse resets and re-enumerates (the rest of the writes would
    be lost), so wait for it to come back before sending the rest."""
    m = device.Mouse()
    if not polling_first:
        try:
            m.send(seq)
        finally:
            m.close()
        return
    before = device.interface_paths()
    try:
        m.write(*seq[0])
    except OSError:
        pass  # the mouse may drop off the bus before the write completes
    finally:
        m.close()
    time.sleep(1.5)
    if device.interface_paths() != before:
        print("polling rate changed, the mouse reset; waiting for it to reconnect", file=sys.stderr)
    if not device.wait_until_writable():
        raise SystemExit("mouse did not come back writable; is udev/70-mx2000b.rules installed? "
                         "Run the command again to finish")
    m = device.Mouse()
    try:
        m.send(seq[1:])
    finally:
        m.close()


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
    d = sub.add_parser("dpi", help="set the DPI only (the DPI buttons still step from here)")
    d.add_argument("dpi", type=int, choices=protocol.DPI_LEVELS)
    sub.add_parser("find", help="show the mouse's hidraw nodes")
    args = ap.parse_args(argv)

    if args.cmd == "find":
        n = device.find_nodes()
        if not n:
            raise SystemExit("MX-2000B (04d9:a067) not found")
        for k in sorted(n):
            print(f"interface {k}: {n[k]}")
        return
    if args.cmd == "apply":
        seq = protocol.apply_sequence(config.load(args.config))
        if args.dry_run:
            print("\n".join(seq_lines(seq)))
        else:
            send(seq)
        return
    if args.cmd == "color":
        seq = [protocol.cmd_color(config.parse_color(args.rgb))]
    elif args.cmd in ("brightness", "pulse"):
        seq = [protocol.cmd_level(args.cmd, args.level)]
    else:
        seq = [protocol.cmd_dpi(args.dpi)]
    send(seq, polling_first=False)


if __name__ == "__main__":
    main()
