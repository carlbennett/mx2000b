# Perixx MX-2000B protocol

How the Perixx MX-2000B (Holtek USB `04d9:a067`) stores its lighting, DPI, polling rate, buttons and macros. The Sharkoon Drakonia uses the same USB ID; this was only tested on the MX-2000B.

It was worked out from USB captures and disassembly of the vendor's Windows software, and checked by writing to the mouse from Linux. Things that are not understood are listed under [Unknowns](#unknowns), and other projects for the same USB ID under [Related projects](#related-projects). Anything taken from them is marked as such.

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
11. [Related projects](#related-projects)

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

The 7 bytes are called digits `d0` to `d6` before scrambling. The vendor's code pauses 20 ms after a setting and 10 ms after a button table or macro packet, which came out as about 15 ms in the captures. This tool waits 15 ms after every packet.

### Plain order

The digits are numbered in the order the scrambling uses them, which is backwards. Read as the first byte, then `d6` down to `d0`, every packet is in its natural order:

| Kind | First byte, `d6`, `d5`, `d4`, `d3`, `d2`, `d1`, `d0` |
|---|---|
| Settings command | `07`, command, value 1, value 2, value 3, and so on |
| Button table | `type`, `code`, `hi`, `lo` of one record, then the same for the next |
| Macro | Flag and code of 4 events, one after another |

For example, the Ctrl+A macro is `00 01`, `00 E0`, `00 04`, `80 04`, `80 E0`: the header, Ctrl down, A down, A up, Ctrl up.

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

The offsets are the text `oNgtEng` from the vendor's `HIDApi.dll`, with the two hex digits of each byte swapped (`o` is `6F`, which gives `F6`), listed here from last to first. mx3000control has had this scrambling since 2017; `oNgtEng` was pointed out by drakonia-linux and lindwurm. Their code and this tool's give identical results.

Seven zero digits encode to `3A 23 B7 B7 33 A7 B2`. The Python version is in [`codec.py`](src/mx2000b/codec.py).

### The key

The vendor's code has one more step: it XORs the 7 scrambled bytes with a key. The key is normally all zeros, which changes nothing, so the code above leaves the step out. It only matters if some software gives the mouse a [new key](#do-not-use-0f-and-8f).

```c
/* After encode() and before decode(). Doing it twice undoes it. */
void xor_key(unsigned char out[7], const unsigned char key[8])
{
    for (int r = 0; r < 7; r++)
        out[ORDER[r]] ^= key[7 - r];
}
```

The key has 8 bytes, like a packet. `key[0]` lines up with the unscrambled first byte and is not used. `codec.py` includes this step and gives the same results as the vendor's own functions, run in an emulator with random keys. It has never been tried on a mouse with a changed key.

## Settings commands

Sent as feature report 7 on interface 1. `d6` is the command. Each one can be sent alone and takes effect at once. The mouse stores them itself, with no separate save command: colour, brightness and pulsing sent this way were still there after its USB power was cut for 6 seconds.

| Command (`d6`) | `d0` | `d1` | `d2` | `d3` | `d4` | `d5` | Setting |
|---|---|---|---|---|---|---|---|
| `01` | 0 | 0 | 0 | 0 | 0 | Interval | Polling rate |
| `02` | 0 | 0 | 0 | 0 | 0 | Mode | Operating mode |
| `09` | 0 | 0 | 0 | 0 | 0 | Level | DPI |
| `0A` | 0 | 0 | 0 | Blue | Red | Green | LED colour, `00` to `FF` each |
| `0B` | 0 | 0 | 0 | 0 | 0 | Level | LED pulsing |
| `0C` | 0 | 0 | 0 | 0 | 0 | Level | LED brightness |
| `12` | 0 | 0 | 0 | 0 | X | Y | Sensitivity, 1 to 10 for each axis |

| Level | DPI (`09`) | Pulsing (`0B`) | Brightness (`0C`) |
|---|---|---|---|
| 1 | 500 | Steady | Off |
| 2 | 1000 | Slow | Low |
| 3 | 1500 | Middle | Middle |
| 4 | 2000 | Fast | High |
| 5 | 3000 | | |
| 6 | 4000 | | |
| 7 | 5000 | | |

### Operating mode

| Mode | Effect |
|---|---|
| 1 | Normal |
| 0 | Sensor off: no movement and no DPI buttons, but clicks still work |
| 2 | No movement. drakonia-linux saw no reports at all; lindwurm says clicks and the wheel still work |

Tested by drakonia-linux and lindwurm on Sharkoon Drakonia mice. Only mode 1 was sent to the MX-2000B. Sending mode 1 brings the mouse back to normal, and every Apply does that.

### Sensitivity

10 is the vendor's default and full speed; lower is slower. The vendor's software only allows values from 1 to 10, and sends the same value twice unless separate X and Y sensitivity is turned on. Tested on the mouse with Y at 2 and X at 10: only up and down got slower. On the Sharkoon Drakonia, drakonia-linux found the two values the other way round (X in `d5`, Y in `d4`). In this tool it is the `[sensitivity]` section of the configuration file.

### Polling rate

The value is the report interval in milliseconds. The mouse disconnects and comes back with that interval as its USB `bInterval`.

| Value | Rate | In the vendor's software |
|---|---|:---:|
| 1 | 1000 Hz | ✅ |
| 2 | 500 Hz | ✅ |
| 4 | 250 Hz | ✅ |
| 8 | 125 Hz | ➖ |

Only the 1000 Hz command was captured. The vendor's code uses the same values for 500 and 250 Hz. The 500, 250 and 125 Hz rates were timed on the mouse from Linux.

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
| `04` | `00` | `F3` or `F4` | 0 | Scroll left or right, only with the vendor's software running |
| `04` | `00` | `F6` | 0 | Switch profile, only with the vendor's software running (not tested) |
| `53` | `00` | Length | Record number | Macro; length is 2 + 2 × events |
| `71` | `01` or `02` | 0 | 0 | DPI up or down |
| `72` | `01` | 0 | 0 | Next LED colour |

For `F3`, `F4` and `F6` the mouse only sends that number as a media key, and the vendor's software does the rest. Linux has no use for `F3` and `F4`, so tilt scrolling does nothing there.

The vendor's software can also write type `00` with code `F8` or `F9`. When tested, the mouse sent only empty reports for both.

The vendor's software only uses real media codes up to `0xFF`. The README lists [the named media keys](README.md#media-keys) and what they did when tested.

## Macros

Each of the 16 records has its own macro block of 12 packets on interface 2, empty (all zero digits) unless the record's type is `53`. Keyboard shortcuts such as Ctrl+C and double click are stored as macros too.

A packet holds 4 events in time order. Each event is a flag and a code:

| Event in packet | Flag | Code |
|---|---|---|
| 1 | `p` | `d6` |
| 2 | `d5` | `d4` |
| 3 | `d3` | `d2` |
| 4 | `d1` | `d0` |

- **Flag:** `00` is press, `80` is release. The low 7 bits are the delay after the event, in steps of 50 ms (up to `7F`, 6.35 seconds). 0 gives the normal 50 ms.
- **Code:** a HID keyboard code (modifiers are `E0` to `E7`), or `F0` to `F4` for a mouse button.
- **Header:** the first event of the first packet is always `00 01`. It leaves room for 47 real events.

Without delays, the mouse plays one event every 50 ms. A delay replaces that gap: flags `0A`, `94`, `00` and `80` were timed on the mouse at 504, 1000 and 50 ms between events. The vendor's Insert Delay button adds 50 ms to the last recorded event. The mouse's keyboard holds at most 6 keys at once; with more than that, some releases are lost and a key can stick.

Ctrl+A, as the vendor's software writes it, is press Ctrl, press A, release A, release Ctrl:

| Packet | `p` | `d0` | `d1` | `d2` | `d3` | `d4` | `d5` | `d6` | Events |
|---|---|---|---|---|---|---|---|---|---|
| 1 | `00` | `04` | `80` | `04` | `00` | `E0` | `00` | `01` | Header, Ctrl down, A down, A up |
| 2 | `80` | `00` | `00` | `00` | `00` | `00` | `00` | `E0` | Ctrl up |

Its table record has length `0A`: 2 + 2 × 4 events.

## A full Apply

The vendor's Apply button sends 209 packets in this order. Values shown are digits `d0` to `d6`.

| Packets | To | Contents |
|---|---|---|
| 1 | Interface 1 | Setup: `00 00 00 00 00 01 03`, meaning unknown |
| 2 | Interface 1 | Operating mode, normal: `00 00 00 00 00 01 02` |
| 3 | Interface 1 | Sensitivity: `00 00 00 00 0A 0A 12` |
| 4 | Interface 1 | Start of the button table: `00 00 00 00 40 01 04` |
| 5-12 | Interface 2 | Button table |
| 13 | Interface 1 | Start of the macros: `00 00 00 06 00 01 05` |
| 14-205 | Interface 2 | 16 macro blocks of 12 packets, in record order |
| 206 | Interface 1 | LED colour |
| 207 | Interface 1 | LED pulsing |
| 208 | Interface 1 | LED brightness |
| 209 | Interface 1 | DPI |

Packets 4 and 13 give the number of bytes that follow, as a 16-bit number with the low byte in `d4` and the high byte in `d3`, and the first byte of each packet counted: `0x0040` (64) for the button table and `0x0600` (1536) for the macros. These meanings come from the vendor's code. In a test without packet 4, the mouse ignored the new button table. Other sizes have not been tried.

**Always send every packet announced.** mx3000control's author sent only part of the button table, and their MX-3000 stopped responding until it was unplugged.

**Do not leave out packet 13.** This was deliberately not tested: the macro data might carry on past the button table into unknown memory, which a normal Apply might not repair.

Packets 1 to 4 and 13 are the same in every capture. The polling rate is not part of an Apply; it is sent on its own.

## Reading back

**Add `0x80` to a command to read that setting instead of writing it.** The vendor's software never does this. The clue was an unused function in its `HIDApi.dll`, which sends command `8F` and then reads an answer. Every read command in the two tables below was tested on the mouse. `mx2000b read` uses all of them except `82` and `83`.

### Settings

1. Send the read command as feature report 7 on interface 1, with the other digits 0.
2. Get feature report 7 (ask for exactly 8 bytes) and descramble it. The first value is in `d6`, the second in `d5`, and so on; the command itself is not repeated.

Always send the read command first. Without it, the request either fails or repeats the answer for the last setting that was read or written.

| Read command (`d6`) | Packet | Answer: `d6`, `d5`, `d4` |
|---|---|---|
| `81` | `07 3A 23 B3 BF 33 A7 B2` | Polling interval in ms |
| `82` | `07 3A 23 B3 C7 33 A7 B2` | Operating mode |
| `83` | `07 3A 23 B3 CF 33 A7 B2` | Value of the unknown command `03` (1) |
| `89` | `07 3A 23 B3 FF 33 A7 B2` | DPI level |
| `8A` | `07 3A 23 B4 07 33 A7 B2` | Green, red, blue |
| `8B` | `07 3A 23 B4 0F 33 A7 B2` | Pulsing |
| `8C` | `07 3A 23 B4 17 33 A7 B2` | Brightness |
| `92` | `07 3A 23 B4 47 33 A7 B2` | Sensitivity Y, X, then `03 01 00 08` (meaning unknown) |

### Button table and macros

Send `84` or `85` with the same size as for writing. The mouse then sends the data as 8-byte input reports on interface 2, in the same format as when writing: one plain byte and 7 scrambled bytes.

| Read command | Digits `d0` to `d6` | Packet | Answer |
|---|---|---|---|
| Button table | `00 00 00 00 40 01 84` | `07 3A 2D B3 D7 33 A7 B2` | 8 reports (64 bytes) |
| Macros | `00 00 00 06 00 01 85` | `07 6A 2B B3 DF 33 A7 B2` | 192 reports (1536 bytes), about 3 seconds |

Every byte matched what had been written.

### Do not use `0F` and `8F`

The unused function sends `0F` to announce 8 bytes, then writes a new scrambling key made from the PC's clock (it replaces the zeros in the XOR step), then sends `8F`. Neither was tried: a changed key could stop the mouse understanding any tool.

### The vendor's sensor firmware check

The vendor's software also has unused code to receive data blocks from the mouse. The largest is 3072 bytes, and is almost certainly the firmware of the optical sensor, not settings. The code calls it SROM, the sensor maker's name for that firmware. The mouse is reported to use an Avago ADNS-9500 (not checked by opening one), whose [datasheet](https://datasheet.sic-components.com/ADNS-9500.pdf) gives 3K as one of its two firmware sizes. The code compares the block with a reference, then sends command `02` with mode 1 if they match or 0 (sensor off) if not. It looks like an unfinished factory test: the reference is never filled in, so it is all zeros.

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

- What command `03` does. The vendor's software sends it with `d5` = 1, followed by `02`, before most saves. drakonia-linux saw no effect from 0, 1 or 2. It is not needed for saving: new buttons and macros take effect without `03` and `02`, and a new button set that way was still there after the mouse's USB power was cut for 6 seconds.
- What `d5` = 1 means in commands `04` and `05`. No known tool sends anything else, and since both start a write to the mouse's memory, trying other values is risky.
- What the extra bytes in the sensitivity answer mean.
- What commands `0F` and `8F` do exactly; see [Reading back](#do-not-use-0f-and-8f).
- Other commands. Only the ones the vendor's software was seen sending, their read versions and the extra polling values have been tried.

## Related projects

All for USB ID `04d9:a067`:

- [mx3000control](https://github.com/gianluca-nitti/mx3000control) by Gianluca Nitti: Linux tool for the Perixx MX-3000 mouse.
- [drakonia-linux](https://github.com/ergot-lef/drakonia-linux) by ergot-lef: Python tool and libratbag driver for the Sharkoon Drakonia, with its own [PROTOCOL.md](https://github.com/ergot-lef/drakonia-linux/blob/HEAD/PROTOCOL.md).
- [lindwurm](https://github.com/glockma98/lindwurm) by glockma98: command-line, terminal and graphical tool for the Sharkoon Drakonia Black; can import the vendor's `Mouse.ini`.
- [sharkoon_drakonia_LED](https://github.com/rossinek/sharkoon_drakonia_LED) by rossinek: LED control for the Sharkoon Drakonia and Tracer Recon.

sharkoon_drakonia_LED's packets helped early on: they showed that each LED setting can be sent alone. The other three were found only after this protocol had been worked out, and added what command `02` does and where the scrambling offsets come from.
