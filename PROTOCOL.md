# Perixx MX-2000B protocol

How the Perixx MX-2000B (Holtek USB `04d9:a067`) stores its lighting, DPI, polling rate, buttons and macros. The Sharkoon Drakonia uses the same USB ID; this was only tested on the MX-2000B.

It was worked out from USB captures of the vendor's Windows software and checked by writing to the mouse from Linux. Things that are not understood are listed under [Unknowns](#unknowns).

1. [Interfaces](#interfaces)
2. [Packets](#packets)
3. [Scrambling](#scrambling)
4. [Settings commands](#settings-commands)
5. [Button table](#button-table)
6. [Macros](#macros)
7. [A full Apply](#a-full-apply)
8. [Reading back](#reading-back)
9. [Example packets](#example-packets)
10. [Unknowns](#unknowns)

## Interfaces

| Interface | Collections | Use |
|---|---|---|
| 0 | Keyboard | Key events from buttons and macros |
| 1 | Mouse, System Control, Consumer Control, vendor `0xFF00`, vendor `0xFF01` | Movement and media keys from the mouse; settings to the mouse (feature report 7, page `0xFF01`, usage `0x01`) |
| 2 | Vendor `0xFF00` | Button table and macros to the mouse (8-byte output reports, no report ID) |

Reports the mouse sends on interface 1:

| Report ID | Meaning |
|---|---|
| 1 | Buttons and movement |
| 2 | System control |
| 3 | Media key: 16-bit consumer code, low byte first; 0 on release |
| 6 | DPI changed with the DPI buttons: `06 71 LEVEL` |

## Packets

Every packet to the mouse is 8 bytes: one plain byte, then 7 scrambled bytes.

| Kind | Sent to | First byte | Other 7 bytes |
|---|---|---|---|
| Settings command | Interface 1, feature report 7 | `07`, the report ID | 7 scrambled digits |
| Button table or macro line | Interface 2, output report | A plain data byte, called `p` below | 7 scrambled digits |

The 7 bytes are called digits `d0` to `d6` before scrambling. The vendor's software and this tool leave about 15 ms between packets.

## Scrambling

Each digit gets its own offset added, modulo 256. The result is then rotated left by 3 bits across the 7 bytes, which are sent in a shuffled order. Nothing carries from one digit into the next.

| Index | 0 | 1 | 2 | 3 | 4 | 5 | 6 |
|---|---|---|---|---|---|---|---|
| `OFFSET` | `0x76` | `0xE6` | `0x54` | `0x47` | `0x76` | `0xE4` | `0xF6` |
| `ORDER` | 2 | 4 | 5 | 0 | 6 | 1 | 3 |

```c
static const unsigned char OFFSET[7] = { 0x76, 0xE6, 0x54, 0x47, 0x76, 0xE4, 0xF6 };
static const unsigned char ORDER[7]  = { 2, 4, 5, 0, 6, 1, 3 };

void encode(const unsigned char d[7], unsigned char out[7])
{
    for (int i = 0; i < 7; i++)
        out[i] = 0;
    for (int r = 0; r < 7; r++) {
        unsigned char v = (unsigned char)(d[r] + OFFSET[r]);
        out[ORDER[r]]           |= (unsigned char)(v << 3);
        out[ORDER[(r + 1) % 7]] |= (unsigned char)(v >> 5);
    }
}

void decode(const unsigned char in[7], unsigned char d[7])
{
    for (int r = 0; r < 7; r++)
        d[r] = (unsigned char)(((in[ORDER[r]] >> 3) | (in[ORDER[(r + 1) % 7]] << 5)) - OFFSET[r]);
}
```

Seven zero digits encode to `3A 23 B7 B7 33 A7 B2`. The Python version is in [`codec.py`](src/mx2000b/codec.py).

## Settings commands

Sent as feature report 7 on interface 1. `d6` is the command. Each one can be sent alone and takes effect at once.

| Command (`d6`) | `d0` | `d1` | `d2` | `d3` | `d4` | `d5` | Setting |
|---|---|---|---|---|---|---|---|
| `01` | 0 | 0 | 0 | 0 | 0 | Interval | Polling rate |
| `09` | 0 | 0 | 0 | 0 | 0 | Level | DPI |
| `0A` | 0 | 0 | 0 | Blue | Red | Green | LED colour, `00` to `FF` each |
| `0B` | 0 | 0 | 0 | 0 | 0 | Level | LED pulsing |
| `0C` | 0 | 0 | 0 | 0 | 0 | Level | LED brightness |

| Level | DPI (`09`) | Pulsing (`0B`) | Brightness (`0C`) |
|---|---|---|---|
| 1 | 500 | Steady | Off |
| 2 | 1000 | Slow | Low |
| 3 | 1500 | Middle | Middle |
| 4 | 2000 | Fast | High |
| 5 | 3000 | | |
| 6 | 4000 | | |
| 7 | 5000 | | |

### Polling rate

The value is the report interval in milliseconds. The mouse disconnects and comes back with that interval as its USB `bInterval`.

| Value | Rate | In the vendor's software |
|---|---|:---:|
| 1 | 1000 Hz | ✅ |
| 2 | 500 Hz | ✅ |
| 4 | 250 Hz | ✅ |
| 8 | 125 Hz | ➖ |

Only the 1000 Hz command was captured from the vendor's software; the other three were worked out and timed on the mouse from Linux.

Values 3, 5, 6 and 7 are accepted, but on the Linux machine used for testing the interval was rounded down to a power of two: 3 ran at 500 Hz, and 5, 6 and 7 at 250 Hz. The tool does not offer them. Values above 8 are untested.

## Button table

8 packets on interface 2 hold 16 records, two per packet. Each record is 4 bytes: `type`, `code`, `lo`, `hi`.

| Record in packet | `type` | `code` | `lo` | `hi` |
|---|---|---|---|---|
| First (even number) | `p` | `d6` | `d4` | `d5` |
| Second (odd number) | `d3` | `d2` | `d0` | `d1` |

| Record | Packet | Button | Number in the vendor's software |
|---|---|---|---|
| 0 | 0 | Left | 1 |
| 1 | 0 | Right | 7 |
| 2 | 1 | Middle | 3 |
| 3 | 1 | Forward | 4 |
| 4 | 2 | Back | 5 |
| 5 | 2 | Wheel tilt left | 2 |
| 6 | 3 | Wheel tilt right | 9 |
| 7 | 3 | DPI up | 10 |
| 8 | 4 | DPI down | 11 |
| 9 | 4 | `button8` | 8 |
| 10 | 5 | `button6` | 6 |
| 11-15 | 5-7 | Unused, all zero | |

What a record can do:

| `type` | `code` | `lo` | `hi` | Function |
|---|---|---|---|---|
| `00` | `00` | 0 | 0 | Disabled |
| `00` | Key code | 0 | 0 | One keyboard key (HID keyboard code, such as `04` for A) |
| `00` | `F0` to `F4` | 0 | 0 | Mouse button: left, right, middle, back, forward |
| `04` | `00` | Low byte | High byte | Media key (HID consumer code, `0x0` to `0x2FFF`) |
| `04` | `00` | `F3` or `F4` | 0 | Scroll left or right |
| `53` | `00` | Length | Record number | Macro; length is 2 + 2 × events |
| `71` | `01` or `02` | 0 | 0 | DPI up or down |
| `72` | `01` | 0 | 0 | Next LED colour |

The vendor's software only uses media codes up to `0xFF`. The README lists [the named media keys](README.md#media-keys) and what they did when tested.

## Macros

Each of the 16 records has its own macro block of 12 packets on interface 2, empty (all zero digits) unless the record's type is `53`. Keyboard shortcuts such as Ctrl+C and double click are stored as macros too.

A packet holds 4 events in time order. Each event is a flag and a code:

| Event in packet | Flag | Code |
|---|---|---|
| 1 | `p` | `d6` |
| 2 | `d5` | `d4` |
| 3 | `d3` | `d2` |
| 4 | `d1` | `d0` |

- **Flag:** `00` is press, `80` is release.
- **Code:** a HID keyboard code (modifiers are `E0` to `E7`), or `F0` to `F4` for a mouse button.
- **Header:** the first event of the first packet is always `00 01`. It leaves room for 47 real events.

The mouse plays one event every 50 ms. Its keyboard holds at most 6 keys at once; with more than that, some releases are lost and a key can stick.

Ctrl+A, as the vendor's software writes it, is press Ctrl, press A, release A, release Ctrl:

| Packet | `p` | `d0` | `d1` | `d2` | `d3` | `d4` | `d5` | `d6` | Events |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `00` | `04` | `80` | `04` | `00` | `E0` | `00` | `01` | Header, Ctrl down, A down, A up |
| 2 | `80` | `00` | `00` | `00` | `00` | `00` | `00` | `E0` | Ctrl up |

Its table record has length `0A`: 2 + 2 × 4 events.

## A full Apply

The vendor's Apply button sends 209 packets in this order. Setup contents are digits `d0` to `d6`.

| Packets | To | Contents |
|---|---|---|
| 1 | Interface 1 | Setup: `00 00 00 00 00 01 03` |
| 2 | Interface 1 | Setup: `00 00 00 00 00 01 02` |
| 3 | Interface 1 | Setup: `00 00 00 00 0A 0A 12` |
| 4 | Interface 1 | Setup: `00 00 00 00 40 01 04` |
| 5-12 | Interface 2 | Button table |
| 13 | Interface 1 | Setup: `00 00 00 06 00 01 05` |
| 14-205 | Interface 2 | 16 macro blocks of 12 packets, in record order |
| 206 | Interface 1 | LED colour |
| 207 | Interface 1 | LED pulsing |
| 208 | Interface 1 | LED brightness |
| 209 | Interface 1 | DPI |

The setup packets are the same in every capture. The polling rate is not part of an Apply; it is sent on its own.

## Reading back

The vendor's software never reads settings from the mouse. Reading feature report 7 only reflects the last report 7 that was written, so there is no known way to get the current settings.

## Example packets

Settings commands, with the report ID first:

| Setting | Digits `d0` to `d6` | Packet |
|---|---|---|
| Colour FF0000 | `00 00 00 00 FF 00 0A` | `07 3A 23 B0 07 33 A7 AA` |
| Colour 0000FE | `00 00 00 FE 00 00 0A` | `07 2A 23 B0 07 33 A7 B2` |
| Colour 0000A0 | `00 00 00 A0 00 00 0A` | `07 3A 23 B0 07 33 A7 B7` |
| Colour 8080C0 | `00 00 00 C0 80 80 0A` | `07 3A 27 B0 03 33 A7 B0` |
| Pulsing steady | `00 00 00 00 00 01 0B` | `07 3A 2B B0 0F 33 A7 B2` |
| Pulsing fast | `00 00 00 00 00 04 0B` | `07 3A 43 B0 0F 33 A7 B2` |
| Brightness off | `00 00 00 00 00 01 0C` | `07 3A 2B B0 17 33 A7 B2` |
| Brightness high | `00 00 00 00 00 04 0C` | `07 3A 43 B0 17 33 A7 B2` |
| DPI 2000 | `00 00 00 00 00 04 09` | `07 3A 43 B7 FF 33 A7 B2` |
| Polling 1000 Hz | `00 00 00 00 00 01 01` | `07 3A 2B B7 BF 33 A7 B2` |
| Polling 500 Hz | `00 00 00 00 00 02 01` | `07 3A 33 B7 BF 33 A7 B2` |
| Polling 250 Hz | `00 00 00 00 00 04 01` | `07 3A 43 B7 BF 33 A7 B2` |
| Polling 125 Hz | `00 00 00 00 00 08 01` | `07 3A 63 B7 BF 33 A7 B2` |

Button table and macro packets, with the plain byte `p` first:

| Contents | `p` | Digits `d0` to `d6` | Packet |
|---|---|---|---|
| Records 0 and 1: left button, right button | `00` | `00 00 F1 00 00 00 F0` | `00 3A 23 B7 37 33 2F B2` |
| Records 4 and 5: back button, previous track | `00` | `B6 00 00 04 00 00 F3` | `00 5A 23 67 4F 31 A7 B2` |
| Records 4 and 5: `0x183`, `0x185` | `04` | `85 01 00 04 83 01 00` | `04 5A 2F DF B7 3F A7 CA` |
| Records 6 and 7: next track, DPI up | `04` | `00 00 01 71 B5 00 00` | `04 C2 21 B7 B7 33 AF 5D` |
| Record 10: Ctrl+A macro | `53` | `00 00 00 00 0A 0A 00` | `53 3A 74 B7 B7 33 A7 02` |
| Ctrl+A macro, packet 1 | `00` | `04 80 04 00 E0 00 01` | `00 3A 22 D7 BF 33 C3 B2` |
| Ctrl+A macro, packet 2 | `80` | `00 00 00 00 00 00 E0` | `80 3A 23 B6 B7 33 A7 B2` |

## Unknowns

- What the five setup packets do, and whether the button table works without them. This tool always sends the full Apply.
- Delays inside macros. The vendor's software can record them, but that was never captured.
- Whether any command reads the settings back.
- Other commands. Only the ones the vendor's software was seen sending, plus the extra polling values, have been tried.
