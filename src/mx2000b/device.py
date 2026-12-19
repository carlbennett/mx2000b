"""Talk to the mouse through Linux hidraw nodes."""
import fcntl
import glob
import os
import time

HID_ID = "0003:000004D9:0000A067"


def _hidiocsfeature(n):
    return (3 << 30) | (n << 16) | (ord("H") << 8) | 0x06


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
    def __init__(self):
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
        if kind == "feature":
            buf = bytearray(payload)
            fcntl.ioctl(self.cfg, _hidiocsfeature(len(buf)), buf)
        else:
            os.write(self.data, b"\x00" + payload)

    def send(self, seq, delay=0.015):
        for kind, payload in seq:
            self.write(kind, payload)
            time.sleep(delay)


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
