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
    m = device.Mouse()
    try:
        if polling_first:
            m.write(*seq[0])
            time.sleep(0.5)
            try:
                m.write(*seq[1])     # fails if the mouse reset after a rate change
            except OSError:
                m.close()
                print("polling rate changed, waiting for the mouse to reconnect", file=sys.stderr)
                if not device.wait_for_reset(m.paths):
                    raise SystemExit("mouse did not come back; run the command again")
                m = device.Mouse()
                m.send(seq[:1])
                time.sleep(0.5)
                m.send(seq[1:2])
            m.send(seq[2:])
        else:
            m.send(seq)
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
