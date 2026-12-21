"""Talk to the mouse through Linux hidraw nodes."""
import fcntl
import glob
import os
import select
import time

from . import codec, protocol

HID_ID = "0003:000004D9:0000A067"


def _hidiocsfeature(n):
    return (3 << 30) | (n << 16) | (ord("H") << 8) | 0x06


def _hidiocgfeature(n):
    return (3 << 30) | (n << 16) | (ord("H") << 8) | 0x07


def find_nodes():
    """{interface number: /dev/hidrawN} for the mouse."""
    nodes = {}
    for h in glob.glob("/sys/class/hidraw/hidraw*"):
        try:
            u = open(os.path.join(h, "device", "uevent")).read()
        except OSError:
            continue
        if f"HID_ID={HID_ID}" not in u:
            continue
        for line in u.splitlines():
            if line.startswith("HID_PHYS=") and "/input" in line:
                nodes[int(line.rsplit("/input", 1)[1])] = "/dev/" + os.path.basename(h)
    return nodes


class Mouse:
    def __init__(self, key=codec.NO_KEY):
        """``key``: the mouse's scrambling key; only needed if some software changed it.
        This class never changes it. With the wrong key the mouse gets garbage commands."""
        codec.xor_key(bytes(7), key)  # reject a bad length before anything is sent
        self.key = key
        n = find_nodes()
        if 1 not in n or 2 not in n:
            raise SystemExit("MX-2000B (04d9:a067) not found")
        self.paths = n
        try:
            self.cfg = os.open(n[1], os.O_RDWR)
            self.data = os.open(n[2], os.O_RDWR)
        except PermissionError as e:
            raise SystemExit(f"{e.filename}: permission denied (see udev/70-mx2000b.rules)")

    def close(self):
        os.close(self.cfg)
        os.close(self.data)

    def write(self, kind, payload):
        payload = payload[:1] + codec.xor_key(payload[1:], self.key)
        if kind == "feature":
            buf = bytearray(payload)
            fcntl.ioctl(self.cfg, _hidiocsfeature(len(buf)), buf)
        else:
            os.write(self.data, b"\x00" + payload)

    def send(self, seq, delay=0.015):
        for kind, payload in seq:
            self.write(kind, payload)
            time.sleep(delay)

    def read_setting(self, cmd):
        """Value of a settings command: 7 plain bytes, first value first."""
        self.send([protocol.read_request(cmd)])
        buf = bytearray(8)
        buf[0] = 7
        fcntl.ioctl(self.cfg, _hidiocgfeature(len(buf)), buf)
        return codec.decode(bytes(buf[1:]), self.key)[::-1]

    def read_block(self, cmd, count, timeout=1.0):
        """Ask for the button table (04) or the macros (05): ``count`` 8-byte reports."""
        while select.select([self.data], [], [], 0)[0]:
            os.read(self.data, 64)  # drop anything left over
        self.write(*protocol.read_request(cmd))
        out = []
        while len(out) < count:
            if not select.select([self.data], [], [], timeout)[0]:
                raise SystemExit(f"the mouse stopped answering after {len(out)} of {count} packets; try again")
            r = os.read(self.data, 64)
            if len(r) != 8:
                raise SystemExit(f"unexpected {len(r)}-byte packet from the mouse")
            out.append(r[:1] + codec.xor_key(r[1:], self.key))
        return out

    def read_all(self):
        """(settings, table, macros) for readback.parse. Writes no setting."""
        return ({c: self.read_setting(c) for c in protocol.READ_SETTINGS},
                self.read_block(0x04, 8), self.read_block(0x05, 192))


def polling_hz():
    """Current polling rate, from the USB bInterval Linux read when the mouse connected."""
    for h in glob.glob("/sys/class/hidraw/hidraw*"):
        try:
            u = open(os.path.join(h, "device", "uevent")).read()
        except OSError:
            continue
        if f"HID_ID={HID_ID}" not in u or "/input1\n" not in u + "\n":
            continue
        intf = os.path.dirname(os.path.realpath(os.path.join(h, "device")))
        for ep in glob.glob(os.path.join(intf, "ep_8*")):
            ms = int(open(os.path.join(ep, "bInterval")).read(), 16)
            return 1000 // ms if ms else None
    return None


def interface_paths():
    """Sysfs device paths of the mouse's hidraw nodes; they change when it re-enumerates."""
    out = set()
    for h in glob.glob("/sys/class/hidraw/hidraw*"):
        try:
            u = open(os.path.join(h, "device", "uevent")).read()
        except OSError:
            continue
        if f"HID_ID={HID_ID}" in u:
            out.add(os.path.realpath(os.path.join(h, "device")))
    return out


def wait_for_change(before, timeout=5.0):
    """Wait until the mouse's sysfs devices differ from ``before`` (it re-enumerated)."""
    end = time.time() + timeout
    while time.time() < end:
        now = interface_paths()
        if now and now != before:
            return True
        time.sleep(0.1)
    return False


def wait_until_writable(timeout=10.0):
    """Wait until interfaces 1 and 2 exist and can be opened for writing."""
    end = time.time() + timeout
    while time.time() < end:
        n = find_nodes()
        if 1 in n and 2 in n:
            try:
                for i in (1, 2):
                    os.close(os.open(n[i], os.O_RDWR))
                return True
            except OSError:
                pass
        time.sleep(0.2)
    return False
