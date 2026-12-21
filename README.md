# mx2000b

Configure a Perixx MX-2000B gaming mouse (Holtek USB `04d9:a067`) on Linux: buttons, macros, media keys, LED colour, brightness and pulsing, DPI, X and Y sensitivity and polling rate.

The kernel's `hid-holtek-mouse` driver already handles the mouse as an input device. This tool replaces the Windows configuration app. It writes the same 209 packets as the app's Apply button, byte for byte (see `tests/`), and it can also read the settings back from the mouse, which the app cannot.

## Install

```
pip install --user .
sudo cp udev/70-mx2000b.rules /etc/udev/rules.d/
sudo udevadm control --reload && sudo udevadm trigger
```

The udev rule lets the logged-in user read and write the mouse's hidraw nodes. Without it, run the tool as root.

To run it without installing, from the repository:

```
PYTHONPATH=src python3 -m mx2000b read
```

`pip install --user -e .` instead installs a command that uses the repository directly, so it needs no reinstall after a `git pull`.

## Use

```
mx2000b find                     # show the mouse's hidraw nodes
mx2000b apply examples/carl.toml # write a whole configuration
mx2000b apply -n my.toml         # print the writes instead of sending them
mx2000b read                     # show what is stored in the mouse, as TOML
mx2000b read my.toml             # list what differs between the mouse and a file
mx2000b color ff8000             # LED colour only
mx2000b brightness middle        # off, low, middle, high
mx2000b pulse slow               # steady, slow, middle, fast
mx2000b dpi 1500                 # 500 1000 1500 2000 3000 4000 5000
mx2000b sensitivity 8            # X and Y, 1 (slowest) to 10 (full speed)
mx2000b sensitivity 10 6         # X (left and right), then Y (up and down)
mx2000b button tilt_left media:mute    # change one button, keep the rest
mx2000b button back key:ctrl+c -n      # print the writes instead of sending them
mx2000b polling 1000             # 125, 250, 500 or 1000; the mouse reconnects
```

Settings are stored in the mouse and survive unplugging. `apply` rewrites everything: anything the file leaves out goes back to the app's defaults.

`button` reads everything from the mouse, changes that one button and writes it all back: the mouse only accepts the button table and macros as a whole. Buttons and macros go back exactly as read. It takes the functions listed below, but not `macro:NAME`, since that needs a `[macros]` section; use `apply` for macros.

`read` changes nothing in the mouse and takes a few seconds. Its output is a valid configuration, so `mx2000b read > my.toml` makes a backup. The mouse does not store macro names, so each macro is named after its button. Anything the tool does not recognise is printed as a comment. With a file, the exit status is 1 if anything differs.

## Configuration

See `examples/carl.toml`. Top level: `polling` (125, 250, 500 or 1000), `dpi`, `[sensitivity]`, `[led]`, `[buttons]`, `[macros]`.

`[sensitivity]` slows the pointer separately for each axis, from 1 (slowest) to 10 (full speed, the default):

```toml
[sensitivity]
x = 10   # left and right
y = 8    # up and down
```

Buttons: `left right middle forward back tilt_left tilt_right dpi_up dpi_down button6 button8`. The Windows app numbers them 1 left, 2 tilt_left, 3 middle, 4 forward, 5 back, 6 button6, 7 right, 8 button8, 9 tilt_right, 10 dpi_up, 11 dpi_down.

Button functions:

| Spec | Does |
|---|---|
| `mouse:left` … `mouse:forward` | a mouse button (`left right middle back forward`) |
| `key:a`, `key:f12`, `key:rctrl` | one keyboard key |
| `key:ctrl+c` | a chord, stored as a macro like the app's shortcuts |
| `media:volume_up`, `media:0x192` | a media key, by name or HID consumer code; see [Media keys](#media-keys) |
| `scroll:left`, `scroll:right` | horizontal scroll (the tilt defaults), only with the vendor's Windows app running; does nothing on Linux |
| `dpi:up`, `dpi:down` | step the DPI |
| `led:cycle` | switch LED colour |
| `double_click` | two left clicks |
| `macro:NAME` | a macro from `[macros]` |
| `disabled` | nothing |

Macros are lists of steps: `"a"` taps a key, `"ctrl+a"` taps a chord, `"+shift"` presses and `"-shift"` releases. Mouse buttons are `mouse_left` … `mouse_forward`. The mouse plays one event every 50 ms. `"wait:500"` makes the gap after the step before it 500 ms instead; it can be 50 to 6350, in steps of 50, and does not count as an event. A macro holds at most 47 events, and as a 6-key-rollover keyboard the mouse loses releases when more than 6 keys are held at once.

```toml
[macros]
greet = ["+shift", "h", "-shift", "i"]
slow = ["a", "wait:500", "b", "wait:1000", "+c", "wait:2000", "-c"]   # holds c for 2 seconds

[buttons]
button6 = "macro:greet"
```

### Media keys

Use these as `media:NAME`. Keys marked ✅ under "Vendor" are in the vendor's Windows app, in its Media menu. The app does not offer the others (➖), but the mouse can send them. Each group is in code order.

| Name | Code | Key | Vendor |
|---|---|---|:---:|
| `next` | `0xB5` | Next track | ✅ |
| `previous` | `0xB6` | Previous track | ✅ |
| `stop` | `0xB7` | Stop | ✅ |
| `play_pause` | `0xCD` | Play/pause | ✅ |
| `mute` | `0xE2` | Mute | ✅ |
| `volume_up` | `0xE9` | Volume up | ✅ |
| `volume_down` | `0xEA` | Volume down | ✅ |
| `brightness_up` | `0x6F` | Screen brightness up | ➖ |
| `brightness_down` | `0x70` | Screen brightness down | ➖ |
| `media_select` | `0x183` | Media player on Windows, Settings on GNOME | ➖ |
| `mail` | `0x18A` | Email | ➖ |
| `calculator` | `0x192` | Calculator | ➖ |
| `my_computer` | `0x194` | File manager / My Computer | ➖ |
| `web_browser` | `0x196` | Open the web browser | ➖ |
| `lock_screen` | `0x19E` | Lock the screen | ➖ |
| `browser_search` | `0x221` | Browser search | ➖ |
| `browser_home` | `0x223` | Browser home page | ➖ |
| `browser_back` | `0x224` | Browser back | ➖ |
| `browser_forward` | `0x225` | Browser forward | ➖ |
| `browser_stop` | `0x226` | Browser stop | ➖ |
| `browser_refresh` | `0x227` | Browser refresh | ➖ |
| `browser_bookmarks` | `0x22A` | Browser bookmarks | ➖ |

Every key in the table was tested: the mouse sends the right code. What a key does, if anything, depends on the operating system and desktop. On GNOME 51 with Firefox 160 (Wayland):

- `media_select` opens Settings, `calculator` the calculator, `my_computer` the home folder, `web_browser` the default browser and `browser_search` the Activities overview. `media_select` and `browser_search` do the same even with Firefox focused.
- `browser_home`, `browser_back`, `browser_forward`, `browser_refresh` and `browser_bookmarks` work in Firefox when it is focused.
- `browser_stop` did not stop a loading page.
- `lock_screen` did nothing. `key:meta+l` does lock the screen.
- `brightness_up` and `brightness_down` did nothing on a desktop PC without an adjustable backlight.

Any other HID consumer code from `0x0` to `0x2FFF` can be given as a number, such as `media:0x18E`; the vendor's app does not offer those either. Where to look codes up:

- [HID Usage Tables 1.7](https://www.usb.org/sites/default/files/hut1_7.pdf), chapter 15, "Consumer Page (0x0C)": every code in the USB standard.
- [hid-input.c](https://github.com/torvalds/linux/blob/master/drivers/hid/hid-input.c) in the Linux kernel: the codes Linux turns into keys. The mouse can send others, but on Linux they are unlikely to do anything.

## Protocol

[PROTOCOL.md](PROTOCOL.md) documents the whole protocol: scrambling, every known command, the button table, macros and example packets. In short:

Writes go to two interfaces: HID feature report 7 on interface 1 (LED, DPI, sensitivity, polling, setup) and 8-byte output reports on interface 2 (button table and macro blocks). Each packet's 7 payload bytes are scrambled; `src/mx2000b/codec.py` has the exact scheme. `src/mx2000b/protocol.py` lists the 209 writes of an Apply.

Adding `0x80` to a command reads that setting instead. Settings come back as feature report 7, the button table and macros as input reports on interface 2; see [Reading back](PROTOCOL.md#reading-back).

The polling rate is not part of an Apply. After a change, the mouse disconnects and comes back at the new rate, so the tool reads the current rate from sysfs, changes it only when needed, and waits for the mouse to return. The new device nodes need the udev rule; manual ACLs are lost. 125 Hz works, but the vendor's Windows app does not offer it.

## Related projects

Other tools for mice with the same USB ID: [mx3000control](https://github.com/gianluca-nitti/mx3000control) (Perixx MX-3000), [drakonia-linux](https://github.com/ergot-lef/drakonia-linux) and [lindwurm](https://github.com/glockma98/lindwurm) (Sharkoon Drakonia), and [sharkoon_drakonia_LED](https://github.com/rossinek/sharkoon_drakonia_LED) (LED only). [PROTOCOL.md](PROTOCOL.md#related-projects) says what it takes from them.

## License

Copyright (C) 2026 Carl Bennett

This program is free software: you can redistribute it and/or modify it under the terms of the GNU General Public License as published by the Free Software Foundation, either version 3 of the License, or (at your option) any later version. See [LICENSE](LICENSE).
