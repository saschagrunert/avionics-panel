# Electronics

The board has four layers (signals, GND, 3V3, signals). The RP2040, W25Q16 flash, a 12 MHz crystal, an XC6206
regulator and USB-C with an ESD (electrostatic discharge) array and a fuse ([USB protection](#usb-protection))
sit on the bottom; the keys, encoders and RANGE control on the top.

[pcb/board.py](../../pcb/board.py) generates it ([Generators](generators.md)). The
[schematic](avionics-panel-rev1-schematic.pdf) (four A3 sheets: USB-C and power, RP2040, key matrix, knobs and
lights) is drawn from the same netlist by [make_schematic.py](../../pcb/make_schematic.py), which fails if any
pad of the board is missing from it. Renders: [top](../../renders/5-pcb-top.png),
[bottom](../../renders/6-pcb-bottom.png).

[pcb/check.py](../../pcb/check.py) checks the result:

- On the Gerbers: shorts, opens and copper without a net, on the copper as exact geometry; the solder mask,
  the paste, the legend and the planes; the layer and polarity each file states, and the zip against the
  files. Each file is read in the number format, unit and commands `make.py` writes, and any other is an
  error (`gerber_io.py`).
- On the design data the Gerbers are written from: the clearances of the outer copper and the holes, against
  JLCPCB's limits and the design's own.
- The files against that data, one for one: the copper Gerbers (every pad, via and trace), the drill files,
  the outline with its cutouts, a cathode bar at every diode and LED and a pin 1 mark at U1 to U4 and Y1.
- The BOM and CPL against `board.py` and each other: every part on its side with its value and LCSC number,
  each BOM line's quantity, and the hand-soldering files the bottom side of the full ones.
- The parts against JLC's own data: each footprint on our pads, each value against the name of its LCSC part,
  each pin of the RP2040, the flash, the regulator, the LED switch and the USB-C socket against its name
  in JLC's symbol.

It prints what each build reaches, and the build passes when:

| Check | Passes when |
| --- | --- |
| Shorts, opens, nets with a detour | There are none, no copper is without a net, and no contact or neck in a net is under 0.15 mm wide (a point contact is an open) |
| Traces | None narrower than 0.1 mm (JLCPCB: 0.09 mm); the narrowest is 0.16 mm |
| Plane copper | Nowhere narrower than 0.15 mm (`make.py` clears what is under 0.2 mm), and 0.3 mm from every hole of another net |
| Copper to copper | At least 0.15 mm, and 0.09 mm from another net's mask opening |
| Copper to the board edge, to an unplated hole | At least 0.5 mm (JLCPCB: 0.4 mm from a V-cut edge), 0.2 mm; the planes too, measured on their Gerbers (`make.py` pulls them back 0.7 mm) |
| Holes on different nets | At least 0.5 mm apart (JLCPCB's minimum) |
| Holes on the same net | At least 0.254 mm apart |
| Vias | None is in or within 0.1 mm of an SMD (surface-mount) pad or a paste opening, apart from the GND vias in the RP2040's exposed pad; a tented one keeps 0.13 mm of solder mask to the nearest opening |
| Paste | It is on every assembled pad, the size of the pad (on the RP2040's exposed pad, windows that cover 40 to 60 % of it), and nowhere else |
| Smallest drills | At least 0.3 mm plated, 0.5 mm unplated |
| Smallest annular rings | At least 0.075 mm on vias, 0.15 mm on pads |
| JLC's footprints | Every bottom-side part's footprint lands, mirrored, on our pads of the same number ([Assembly data](#assembly-data)) |
| Pin names | Each pin's net is the one its name in JLC's symbol asks for (RP2040: GPIO16 on GP16, DVDD on 1V1; the flash, the regulator, the LED switch's 2N7002 and the USB-C socket by their own tables), and each symbol's pin numbers are exactly the part's pads |
| BOM and CPL | They name every part of `board.py` on its side, with its value, LCSC number and quantity, and each value is the one in the name of its LCSC part (`0603WAF5101T5E` is 5.1 k); `THT-LCSC.csv` names the top side's parts, with two spare keys |

## GPIO map

| GPIO | Use |
| --- | --- |
| GP11, GP8, GP5, GP2 | Key matrix rows 0-3 |
| GP0 | Matrix row 4: RANGE A, B, C, D, com (columns 0-4), ALT/HDG push (5), FMS push (6) |
| GP1, GP3, GP4, GP6, GP7, GP9, GP10 | Key matrix columns 0-6 |
| GP18-21 | ALT/HDG encoder (outer, inner) |
| GP24/25, GP22/23 | FREQ encoder (outer, inner); GP25 through R_GP25, 1 k ([why](firmware.md#pins)) |
| GP26/27, GP16/17 | FMS encoder (outer, inner) |
| GP28/29 | RANGE encoder |
| GP13 | FREQ push (direct to GND) |
| GP12, GP14, GP15 | SHIFT light (amber), FREQ light (green), UNIT light (white, through a transistor) |
| SWCLK, SWDIO | SWD (serial wire debug) points |

SWCLK and SWDIO end on exposed pads (0.6 and 0.7 mm) on the bottom at the RP2040's north side, for thin wires
to an SWD probe; GND is on the USB-C shell. RUN stays tied to 3V3; the probe resets the chip over SWD.

35 diodes (1N4148W): one per key, five for the RANGE switches, one each for the ALT/HDG and FMS pushes. The
RANGE control's "Push" pin is common to its five switches; a centre push closes com without A to D.

Each of the seven columns has a 10 k pull-up to 3V3 (R_PU0 to R_PU6, C25804), on its bus between key rows 1
and 2. `KeyMatrix` also enables the RP2040's own pull-up (50 to 80 k) on each column, so the two together are
8.3 to 8.9 k. It drives a row low, reads the columns, drives the row high again for about 1 µs and then makes
it an input with its pull-up again before the next one (CircuitPython 9.2.9, `KeyMatrix.c`); only the pull-ups
then lift a column whose key was pressed. A column is up to 40 pF: 146 to 168 mm of trace at about 1.1 pF/cm,
five diodes and the pin; GP10's column, 84 mm long, is about 25 pF. Its time constant is then at most 0.36 µs
(8.9 k x 40 pF), well inside the 1 µs wait. The RP2040's own pull-up alone would give 1.5 to 3.2 µs, long
enough for a phantom press in the same column of the next scanned row. A pressed key draws at most 3.3 V / (10
k ∥ 50 to 80 k), 0.37 to 0.40 mA. CircuitPython drives the scanned row at 12 mA, so a pressed key reads at
most about 0.79 V (the 1N4148W's about 0.67 V at 0.4 mA, scaled down from its datasheet's 0.715 V maximum at 1
mA, plus 0.12 V across the row pin with all seven keys of its row held), under the RP2040's 0.8 V input-low
limit; the real thresholds lie well above it.

So reversed diodes cannot be made up for in the firmware:

- All 35 reversed: scanning with the roles swapped (`KeyMatrix(row_pins=COL_PINS, column_pins=ROW_PINS,
  columns_to_anodes=True)`, `boot.py` driving GP6 and reading GP2 for SHIFT) leaves the read lines on the
  weak internal pull-ups, and the phantom presses come back.
- `columns_to_anodes=False` reads the columns against internal pull-downs, which R_PU0 to R_PU6 overpower
  (every key reads pressed) until they come off the board.
- A mixed reversal cannot be scanned at all.

The encoders feed the RP2040 directly, without the RC filters Bourns suggests: CircuitPython's `rotaryio`
decodes the quadrature in one PIO (programmable I/O) state machine per ring (7 of the 8), and quadrature
decoding tolerates the contacts' bounce. The encoders' metal mounting lugs are plated slots on GND (through
the plane), an ESD path from the shaft.

## USB protection

```mermaid
flowchart LR
  vbus["J1 VBUS"] --> rin["R_IN<br>1 R, 0603"]
  rin -- VBUS_R --> f1["F1 PTC fuse<br>0.5 A hold"]
  f1 --> vbusf(["VBUS_F"])
  vbusf --> cin["C_IN 10 µF"]
  vbusf --> u3["U3 XC6206<br>3.3 V regulator"]
  vbusf --> u4vcc["U4 VCC<br>clamp to GND"]
  vbusf --> unit["UNIT light<br>R_UNIT, Q_UNIT"]
  u3 -- 3V3 --> loads["RP2040, flash,<br>SHIFT and FREQ lights, matrix"]
```

```mermaid
flowchart LR
  j1d["J1 D+ and D-<br>contacts"] --> u4["U4 SRV05-4, in line:<br>D+ pin 6 to 1, D- pin 4 to 3,<br>steering diodes to VBUS_F and GND"]
  u4 --> r27["R_DP, R_DM<br>27 R"]
  r27 --> rp["RP2040<br>USB_DP, USB_DM"]
```

| Part | Value | Job |
| --- | --- | --- |
| R_CC1, R_CC2 | 5.1 k (C23186, C25905) | Pull-downs on CC1 and CC2 (configuration channel): a USB-C source switches VBUS on only after it sees them |
| U4 | SRV05-4 ESD array, SOT-23-6 (hongjiacheng at JLCPCB, R+O at LCSC; C7420376) | Takes discharges on D+, D- and VBUS_F to GND |
| R_IN | 1 R, 0603, 0.1 W (C22936, basic) | Damps VBUS at a hot plug; opens first on a short on VBUS_F |
| F1 | Bourns MF-NSMF050-2 PTC (resettable) fuse, 1206, 13.2 V, 100 A (C75464) | Sustained overloads |
| C_IN | 10 µF, 10 V X5R, 0603 (C19702) | U3's input capacitor |
| U3 | XC6206P332MR regulator, SOT-23 (C5446) | 3.3 V for every load; its current limit covers faults on 3V3 |

U4 has four channels of steering diodes to its VCC pin and a clamp from VCC to GND.

| U4 | Value |
| --- | --- |
| Working voltage | 5.0 V (VBUS may reach 5.25 V, 5.5 V under USB 2.0's VBUS Max Limit ECN (engineering change notice) and USB-C) |
| Breakdown | At least 6.0 V at 1 mA |
| Capacitance | 1.0 pF per channel to GND |
| ESD | ±30 kV contact discharge (IEC 61000-4-2) |
| Surge (8/20 µs) | 4 A at 13.5 V typical, 15 V maximum |

- In line: D+ and D- each run through two channels, in at one pad and out at the opposite one, so the array
  has no stub and each line sees 2 pF, far less than full speed tolerates.
- Behind the fuse: VCC is on VBUS_F (over the top layer to a via on the line from the fuse to the regulator),
  GND on a via under the body. A clamp that fails short, or U4 placed turned by 180° (its VCC on GND, the
  clamp diode forward across VBUS_F), then sits behind R_IN and the fuse instead of shorting the host's VBUS
  (see below for what gives way).
- Part: JLC's datasheet link for C7420376 opens another part; R+O's SRV05-4 datasheet has the pinout (I/O on
  pins 1, 3, 4 and 6, GND on 2, VCC on 5).
- Checked: `check.py` cuts U4's pads out of the bottom copper and checks that J1's contacts then no longer
  reach the 27 R resistors (no copper runs past the array), and that U4 is at most 5 mm of copper from J1.

| Limit | Value |
| --- | --- |
| F1's hold current | 0.5 A at 23 °C, 0.40 A at 50 °C |
| F1's trip current | 1.0 A at 23 °C |
| Series resistance | F1 0.15 to 0.7 ohm; with R_IN at most 1.7 ohm |
| U3's input | 6.0 V operating maximum (Torex's datasheet, p. 4), 7.0 V absolute maximum (p. 3) |
| U3's dropout | At most 0.68 V at 100 mA |
| U3's output | 200 mA guaranteed; folds back at about 0.35 to 0.5 A (Torex's curve for the 3.0 V type), about 0.1 A into a short |
| Capacitance on VBUS at attach | 10 µF (USB 2.0, 7.2.4.1), which C_IN alone reaches |

The board draws about 110 mA at most (RP2040 a few tens of mA, flash up to 25 mA writing, the SHIFT and FREQ
lights up to 17.2 mA each at full duty, the UNIT light up to 14.2 mA from VBUS_F past U3, 0.4 mA per pressed
key), about 75 mA at the firmware's duties. From 4.40 V, the lowest VBUS of a USB 2.0 port, R_IN, F1 and U3's
dropout still leave 3.3 V out at 100 mA, more than U3 carries. From 5.25 V, U3 dissipates
under 0.2 W of the 0.25 W its SOT-23 takes. The capacitors behind U3 add to C_IN while VBUS comes up, which
puts the board over the intent of the attach limit; U3's current limit, behind R_IN and F1, limits that
inrush, and on PC ports it is no practical issue.
The 110 mA worst case is just over the 100 mA CircuitPython declares to the host, and in USB suspend the panel
draws tens of mA (the lights go dark, the RP2040 runs on) against USB 2.0's 2.5 mA; PC hosts enforce neither.

What gives way on a fault:

- A short on VBUS_F (a bridge across C_IN, a failed U3, U4 shorted or placed turned): R_IN opens, or drifts or
  scorches, before F1 trips in practically every case. At 1 to 3.5 A, F1 takes about 7 s to 25 ms, and R_IN
  takes 1 to 12 W meanwhile; a port that limits its current at 0.5 to 1 A may never trip F1 and leaves R_IN at
  0.25 to 1 W. The host's port and the cable are protected. Afterwards replace R_IN, perhaps F1, and U4 if it
  was turned or shorted.
- A sustained overload under about 1 A: F1 (only 1.0 A and more is a guaranteed trip; R_IN already runs over
  its 0.1 W from about 0.32 A).
- A fault on 3V3: U3's current limit, about 0.1 A into a short. That is about 0.5 W in U3, twice what its
  SOT-23 takes: it gets hot, and after a sustained short it may need replacing. F1 will not reliably trip.

That is an accepted limitation of rev 1: the chain protects the host's port and the cable, not the board, which
may need R_IN, F1 or U3 replaced after a fault. The first plug-in in
[Flash and test](../building/bring-up.md#flash-and-test) is made from a current-limited supply where one is at
hand, otherwise from a hub or a charger, and unplugged at the first smell or heat.

`check.py` checks that each net of the chain holds only its pads (VBUS: J1 and R_IN; VBUS_R: R_IN and F1;
VBUS_F: F1, C_IN, U3, U4's VCC and R_UNIT; `CHAIN_PADS` and `LOADS`) and that R_IN and F1 each sit between
their two nets (`VBUS_CHAIN`). Copper past or across either part would join two of these nets, a short that
the electrical check finds.

Hot plug: a live USB-A port (with an A to C cable) switches VBUS on hard, where a USB-C source ramps it with a
controlled slope. The cable's inductance then rings with C_IN, a ceramic capacitor with next to no loss. R_IN
damps it: with the cable's and F1's resistance, 1 R takes the circuit to critical damping or past it
(2 x √(L / C) is 0.8 to 1.3 ohm up to 1 µH).

A step simulation of the circuit gives the peaks on VBUS_F. It is not kept in the repository: there is no
model to run, only its assumptions and results, given here. It assumes a 5.25 V step, no load, no contact
bounce, no U4 clamp and C_IN's DC-bias loss (about 3 µF at 5 V and 2.3 to 2.5 µF at 7 V; a pessimistic curve
1.8 µF at 5 V and 1.4 µF at 7 V). The cable and fuse ranges are in the comment at C_IN in
[board.py](../../pcb/board.py). With 1 R the peak stays within 0.05 V of 5.25 V up to 1 µH of cable. On 2 to
3 µH with little resistance it reaches 5.8 V with the nominal curve and 6.6 V with the pessimistic one; with a
5.5 V step the pessimistic worst case scales to about 6.9 V. The peaks over 6.0 V exceed U3's operating input
for a few µs, under its 7.0 V absolute maximum.

- Value: without R_IN, a short, low-resistance cable peaks above the 7.0 V maximum for a few µs. 1 R is the
  lowest basic value.
- Pulse: R_IN takes the inrush: at most 4.1 A, about 17 W at its peak and above half that current for 5 to
  7 µs, under 0.1 mJ in all. An 0603 thick-film resistor takes about 25 W for a 5 µs single pulse (Vishay's
  CRCW0603 pulse curve, as a stand-in for the Uniroyal part).

## Crystal

The crystal (Abracon ABM8-272-T3) has the crystal itself on pins 1 and 3, diagonally opposite, and GND on 2
and 4. R_X (1 k) sits between XOUT and XO_R; the load capacitors (15 pF) are C_X1 on XIN and C_X2 on XO_R.
Seen from the top, the bottom-side part has pin 1 (XO_R) bottom-right, 2 (GND) bottom-left, 3 (XIN) top-left
and 4 (GND) top-right. The nets are hand-routed, as described in `add_crystal` in `board.py`.

## Decoupling

Decoupling follows Raspberry Pi's minimal design except at pins 22 and 33: a capacitor at each other IOVDD pin
and at each DVDD pin, each on a trace of its own from the pin; the 100 nF ones at the pins are 0402 (C1525).
Where each capacitor sits is described in `add_io_caps` and `add_core_caps` in `board.py`; `check.py` prints
each pin's copper path.

| RP2040 pin | Capacitor |
| --- | --- |
| 1, 10 (IOVDD) | C_IO1, C_IO10: 100 nF |
| 42 (IOVDD), 43 (ADC_AVDD), 44 (VREG_VIN) | C_D2: 1 µF |
| 48 (USB_VDD), 49 (IOVDD) | C_IO49: 100 nF |
| 45 (VREG_VOUT) | C_1V0 (1 µF) and C_1V2 (100 nF) |
| 23 (DVDD) | C_DV23: 100 nF |
| 50 (DVDD) | C_1V1: 100 nF |
| On the 3V3 plane | C_BULK (1 µF, on the matrix side of the chip), C_D1 and C_D3 (100 nF) |

- Pin 33 (IOVDD): no room for a capacitor, as east of its fan-out lane is the only way north for the ALT/HDG
  and FREQ lines. It drops into the 3V3 plane through its via under the chip and shares the capacitors there.
- Pin 22 (IOVDD): into the 3V3 plane the same way. The one gap on the north side, above pins 22 and 23 between
  the crystal and the fan-out, holds C_DV23 for DVDD pin 23 instead: the datasheet (2.9.2) asks for 100 nF
  close to each DVDD pin, and 1V1 has no plane, so without it pin 23 reached the 1V1 capacitors only over 10
  mm of top-layer trace. Pins 22 and 33 thus go without the 100 nF that the datasheet (2.9.1) and Raspberry
  Pi's minimal design put at each IOVDD pin: 3V3 can afford that, with its plane and the capacitors on it 7.7
  to 9.2 mm away, where 1V1 could not. Pin 22 is the IOVDD pin next to XIN and XOUT.
- Pin 26 (RUN, tied to 3V3): into the 3V3 plane the same way.
- Pin 23 (DVDD): C_DV23 at the pin, and over the top layer through the 1V1 vias under the chip to the other 1V1
  pins and their capacitors.

The rules `check.py` holds, with their reasons in the comment above `OWN_CAP_MAX`:

| Rule | Pins | Limit |
| --- | --- | --- |
| Copper to the nearest capacitor (trace, plus via to via through a plane) | Every supply pin with a capacitor of its own | At most 6 mm |
| Copper to a capacitor of its own over the outer layers, none shared | IOVDD but 22 and 33 | At most 6 mm |
| Copper to the 3V3 plane | 1, 10, 22, 26, 33, 48, 49 | At most 2 mm |
| Capacitance of the nearest capacitor | 44 (VREG_VIN), 45 (VREG_VOUT) | At least 1 µF (RP2040 datasheet 2.9.3, 2.10.1) |
| Own GND via, and own 3V3 via where there is one, to the pad | Every decoupling capacitor | At most 1 mm |

## Lights

The three lights are reverse-mount 1206 LEDs in LiteOn's C230 package, on the bottom with the other SMD parts,
so JLCPCB fits them in both assembly variants.

| | SHIFT light | UNIT light | FREQ light |
| --- | --- | --- | --- |
| LED | LTST-C230KSKT (C125108), amber (LiteOn: yellow, 587 nm) | LTW-C230DS (C575513), white | LTST-C230KGKT (C125106), green (LiteOn: AlInGaP green, 571 nm, a yellowish green) |
| Intensity at 20 mA | 30 mcd minimum, 60 typical | 180 to 450 mcd | 20 mcd minimum, 35 typical |
| Forward voltage at 20 mA | 2.0 V typical, 2.4 V at most | 2.8 to 3.6 V, in four bins of ±0.1 V | 2.0 V typical, 2.4 V at most |
| Rated DC current | 30 mA | 20 mA | 30 mA (LiteOn's LTST-C230KGKT datasheet, p. 2) |
| GPIO | GP12 | GP15, through Q_UNIT (2N7002, C8545) with a 10 k gate pull-down (R_UNIT_PD) | GP14 |
| Series resistor | 75 R (C4275, basic), from the GPIO | 390 R (C23151, basic), from VBUS_F | 75 R (C4275, basic), from the GPIO |
| Current at full duty | About 13.5 mA typical, 6.8 to 17.2 mA | About 5.0 mA typical, 2.2 to 7.7 mA; under 14.2 mA whatever the LED | About 13.5 mA typical, 6.8 to 17.2 mA |
| Firmware duty | 0x4800 (28 %) | 0x5500 (33 %) | 0x7B00 (48 %): about half the amber's intensity, so about as bright |
| Position | 5.75 mm below the SHIFT key's centre | Midway between the HOME and SHIFT rows, 5.5 mm east of their column | At the bottom of the RADIO box, midway between its columns, between VFR/IDENT and NAV ⇆/ADF ⇆ |
| Plate web to the next key hole (at least 0.8 mm, JLCCNC's recommended wall) | 1.00 mm (0.80 mm at tolerance) | 1.23 mm (1.03 mm at tolerance) | 2.23 mm (2.03 mm at tolerance) |
| Layout | Cathode west, resistor east | Cathode east, resistor west; Q_UNIT 12 mm north, between key rows 1 and 2 | Cathode east, resistor west |

The current ranges, with their assumptions, are in `add_led` in `board.py`, the positions at `LEDS`, the
layout at `LED_CATHODE_EAST` and `LED_SWITCH`.

- Cutout: each LED shines up through a cutout in the board, 2.2 mm along the pads by 2.6 mm across, with
  R0.5 corners, round its 1.5 x 1.6 mm lens (`board.LED_CUTOUT`, `stack.LED_LENS`). The lens stays inside the
  board, so the light pipe stands on the board over it ([Mechanics](mechanics.md#light-pipes)). With the lens
  at its tolerance, the cutout routed 0.1 mm small per side and the LED placed 0.1 mm off and turned 2°, the
  lens clears the cutout's corners by 0.05 mm (`check_fit.py`).
- Copper: the pads (1.15 x 1.6 mm) and the other outer copper stop 0.2 mm short of the cutouts (JLCPCB's
  minimum from copper to a routed edge), the planes 0.4 mm; `check.py` holds the outer copper to
  0.2 mm and the planes to 0.3 mm. JLCPCB routes a cutout within ±0.2 mm on its size, taken as ±0.1 mm per
  side (`stack.PCB_CUTOUT_TOL`), so the routed edge stays 0.1 mm off the pads.
- Resistors: in line with each LED beyond its anode pad, not below it: the SHIFT light is 5.25 mm from the
  board edge, and every part body but J1's keeps 2.5 mm from it, as JLCPCB's assembly terms ask.
- Drive: `code.py` sets GP12 and GP14 to 12 mA drive strength (at most 57 ohm output resistance), so the
  resistors set the SHIFT and FREQ lights' currents, together at most 34.4 mA of the 50 mA all of the RP2040's
  GPIOs may source. GP15 only drives Q_UNIT's gate and keeps the 4 mA default.
- PWM: GP14 and GP15 are the two channels of the RP2040's PWM slice 7 (7A and 7B), so the FREQ and UNIT
  lights share its frequency: `code.py` runs all three lights at a fixed 1 kHz, and the simulator's stand-in
  refuses two frequencies on one slice, as the board does. GP12 is slice 6.
- FREQ: GP14 was the last free GPIO, its fan-out end boxed in near the RP2040; a short stub runs north to a
  small via, the routing point, from which the line runs on, mostly on the bottom layer. The light's place at
  the bottom of the RADIO box has about 0.2 mm in y: GP6's fixed lane above keeps the cutout's copper
  clearance from y 29.825 mm, and below it the plate hole nears the FMS box's frame line
  ([Mechanics](mechanics.md#plate-and-body)); it sits at 29.9 mm.
- UNIT: the white LED's forward voltage, 2.8 to 3.6 V by bin, is too close to the 3.3 V supply for a GPIO,
  so it runs from VBUS_F and Q_UNIT switches its cathode to GND. GP15 high turns it on (at most 2.5 V
  threshold), and the pull-down keeps it off while the pin floats from reset until `code.py` drives it.
- Brightness: the intensity bins span a factor of two and more. The firmware's duties leave two to three and
  a half times up to full duty, and the level that reads well behind the pipe is set on the first board
  ([Bring-up](../building/bring-up.md#light-brightness)).

## Placement and legend

The placement keeps these rules:

- Bodies: each bottom-side part's body at least 0.2 mm from every other body and from every pad of another
  part (`precheck.py`, before routing; the nominal sizes and their sources are in `board.BODY`).
- Mounting holes: no copper on either outer layer, and no bottom-side body, within 3.6 mm of each of the five
  hole centres (`board.MOUNT_KEEPOUT`). The plate's boss presses on the top inside that; the body's boss, 4 mm
  in radius, presses on the bottom past it, on solder mask over copper, and `check_fit.py` keeps it clear of
  every bare pad.
- J1: nothing but its own pads under its grounded shell, which has only the solder mask between it and the
  bottom copper. The router keeps out of the whole body on the bottom; `check.py` checks it on the Gerbers.
- Fiducials: three bare copper dots on the bottom for JLCPCB's placement machines, 1 mm across in 2 mm mask
  openings, 8.5 mm in from three corners of the board (`board.FIDUCIALS`). They have no net and no paste, and
  the router keeps all other copper on the bottom out of the openings; past them a trace may run by under the
  solder mask.

The legend:

- Size: capitals and the x-height of lowercase at least 1.0 mm, measured on the font, and every stroke and
  neck at least 0.153 mm wide (6 mil; JLCPCB's minimum is 0.15 mm). `make.py` measures the thinnest stroke of
  each text on its outlines and sizes the text from it; `check.py` measures the legend Gerbers the same way
  (0.154 mm on both sides). Text is 1.4 mm, 1.45 mm with "<" or ">", 1.5 mm with a "/" and 1.85 to 2.35 mm
  with lowercase, whose thinnest spot is where a bowl meets its stem.
- Clearance: 0.15 mm from every mask opening and hole, 0.3 mm inside the board outline and round the three LED
  cutouts, and 0.6 mm inside each edge that may take JLCPCB's rail (the two short edges and the long one away
  from J1), which may be V-cut to ±0.4 mm with a groove reaching 0.12 mm in on each face (`geom.SILK_VCUT`;
  `check.py` holds 0.55 mm, its `SILK_VCUT_MIN`, and fails at once if `make.py` places the legend closer than
  its limits).
- Bottom side: mirrored, so it reads from below; `check.py` compares the board's title with its text drawn
  both ways.
- Placement: a part name or key legend that a via lands on, or that comes too near the edge, moves to the
  nearest free spot; a diode's cathode bar that a via would cut short moves up to 0.3 mm sideways, and
  `check.py` wants it alongside at least half of its pad's edge.

## Routing

No net takes a detour: `check.py` fails any net whose routed length exceeds 1.5 times its shortest 8-direction
tree plus 15 mm (`DETOUR_FACTOR` in `geom.py`), and the router rips up and reroutes such a net like a failed
one. USB: D+ and D- ([USB protection](#usb-protection)) are limited to 50 mm each and 10 mm of skew
(`USB_SKEW` in `geom.py`), each measured along its signal path, from the USB-C contact through the ESD array
and the 27 R resistor to the RP2040's pin, and compared on the same row of contacts, the one a plug uses (the
other row's contact is a stub); the router treats a pair over those limits like a detour. All trace on each
line's nets, stubs included, stays within 50 mm too. Vias count 0 mm, on the paths and in the totals: D+
crosses four vias from row A (two from row B) and has four on its nets, D- two, about 6.4 and 3.2 mm of
barrel in the 1.6 mm board that the limits leave out. The limits catch router detours, not a timing budget:
full-speed USB tolerates far more. As routed, from pad centres: D+ 48.2 mm and D- 41.4 mm from row A, 47.3
and 40.4 mm from row B.

R_DP and R_DM are 27 R (C25190), the value in Raspberry Pi's datasheet and minimal design: with the
RP2040's driver it sets the source impedance the full-speed specification asks for (28 to 44 ohm per line).

## Solder mask

The solder mask is black, with JLCPCB's white legend on it: green would show as a thin line in the gap round
each key cap and through the USB-C opening. Black needs pads further apart for a mask dam than green (JLCPCB's
capabilities page, with 1 oz outer copper: a pad spacing of at least 0.13 mm for black or white mask, 0.10 mm
for green). The closest pads (the RP2040's, the USB-C contacts, C_X2 and R_X) are 0.2 mm apart, over that rule.
The openings are also sized so that the mask between them is 0.13 mm wide, in case the rule is applied to the
dam itself: every opening is its pad plus 0.035 mm per side, not the usual 0.05. The comment at
`MASK_GROW` in `board.py` says why JLCPCB's exposure and alignment allow it. `check.py` measures every dam,
prints how many are exactly 0.13 mm, and checks that each opening clears its pad by at least 0.025 mm. JLCPCB
removes a dam it cannot hold rather than asking, so the order asks for the production file to be confirmed and
the dams checked there; the fallback is green ([Ordering](../building/ordering.md#review-questions)).

The Gerbers tent the vias: the mask covers every via on both sides, except:

- The three 1V1 vias under the RP2040: probe points, open on the top and tented underneath.
- The four GND vias in the RP2040's exposed pad: in that pad's mask opening, clear of its paste windows.

JLCPCB's form greys out Via Covering Tented for this board and upgrades it to Plugged for free, so the order
says Plugged: the vias are plugged with mask ink as well as covered. JLCPCB keeps both exceptions, because the
mask Gerber decides for a Gerber order. Should it plug or tent them as well, only the 1V1 probe points are
lost.

The pads are ENIG: flat for the RP2040's 0.4 mm QFN, which HASL is not, and JLCPCB's choice for slot rings
under 0.3 mm, as round J1's shell slots (0.2 mm).

## Through-hole parts

The through-hole parts are soldered from the bottom, among the SMD parts: by JLCPCB in full assembly, by hand
otherwise. `check.py` keeps every exposed SMD pad of another net at least 1.0 mm (copper to copper) from every
through-hole pad and from J1's four shell tabs, room for the iron and a fillet without a bridge, and
through-hole pads of different nets 0.5 mm apart (the closest 0.70 mm), apart from the RKJXT's COM and ECOM
at 0.38 mm ([Hand-soldering](../building/hand-soldering.md#soldering)).

The four J1 shell tabs get paste over their pads (pin-in-paste), but the stencil leaves about 0.12 mm³ of
solder for about 0.8 mm³ of slot round each tab: a fillet on the bottom at most. The tabs carry the plug's
load, so they are soldered from the top as well: by JLCPCB in full assembly (its PCBA remark), by hand
otherwise ([Hand-soldering](../building/hand-soldering.md#soldering)).

Our drills follow the datasheets; `check.py` wants each plated hole inside its datasheet's band and within
0.21 mm of JLC's footprint ([Assembly data](#assembly-data)), the span of JLCPCB's plated-hole tolerance. The
one exception is the encoders' lug slots, drawn 0.4 mm longer than both for JLCPCB's 2:1 slot rule: `check.py`
holds their length to the drawn 3.0 mm and to JLC's 2.6 mm plus those 0.4 mm (`TH_SHEET`, `TH_SLOT_EXTRA`):

| Hole | Ours | JLC's | Datasheet |
| --- | --- | --- | --- |
| Key pins (TE 1-1825910-4) | 1.0 mm | 1.2 mm | 0.99 ±0.05 mm, on 6.50 x 4.50 mm |
| Encoder pins (Bourns PEC11D) | 1.2 mm | 1.1 mm | 1.2 +0.1/-0 mm |
| Encoder lug slots | 1.5 x 3.0 mm (JLCPCB's 2:1 for slots), in 2.5 x 4.0 mm pads (0.5 mm ring) | 1.5 x 2.6 mm | 1.5 x 2.6 mm |
| RANGE control terminals (Alps RKJXT1F42001, RKJXT below) | 1.1 mm | 1.2 mm | 1.0 +0.2/-0 mm |
| RKJXT locating peg (Ø1 -0.1) | 1.3 mm, unplated | 1.3 mm | 1.1 +0.1/-0 mm |

- RKJXT terminals: drilled 1.1 mm, as JLCPCB's plated holes can finish up to 0.08 mm under the drill.
- RKJXT peg: the 1.3 mm hole follows JLC's footprint, not Alps, as JLCPCB's ±0.2 mm on unplated holes cannot
  hold Alps' size. The part then floats up to 0.26 mm on its pins, which the plate allows for
  ([Mechanics](mechanics.md#plate-and-body)).

The derivations of both are in `board.py`, above `RKJXT_HOLES`.

## Assembly data

JLCPCB places the bottom-side parts by its own library footprints. [pcb/footprints/](../../pcb/footprints/)
keeps each one: its pads (number, position, size) and the pin names of JLC's symbol, saved from JLC's EasyEDA
library by `footprints/fetch.py`, with source and date in each file. `check.py` fits them onto our pads at the
place and rotation in the CPL (placement file), offline: every JLC pad must land on our pad with the same
number, centres within 0.15 mm and edges within 0.25 mm, and on a narrow pad within 0.3 of its narrow side
(0.06 mm on the RP2040's pads, 0.09 mm on J1's contacts). A footprint that is not mirrored cannot be fixed by
a rotation; this fit catches one.

- LEDs: our pads stop 0.2 mm short of the board cutout, where JLC's footprints run further in, so the fit
  allows the LEDs more at the pad's centre and inner edge (`FP_TOL` in `check.py`).
- Polarity: we name the pads of the diodes and the LEDs K and A. `check.py` reads which of JLC's pads is the
  cathode from the stored pin names, not from a fixed pairing.

The CPL follows JLCPCB's convention for the bottom side (180 minus KiCad's bottom angle; the convention's
sources are in the module docstring of `board.py`): seen from the bottom, the part is JLC's footprint turned
counter-clockwise by the rotation.

| Parts | CPL rotation |
| --- | --- |
| U1, U3, J1 | 180 |
| U2, U4, Y1, the diodes | 0 |
| Resistors, capacitors, F1 | 180 (horizontal) or 270 (vertical) |
| R_SHIFT | 0 (pad 1, its GPIO end, to the east) |
| R_UNIT, R_FREQ | 180 (the VBUS_F or GPIO end to the west) |
| LED_SHIFT | 180 (pin 1, the cathode, to the west) |
| LED_UNIT, LED_FREQ | 0 (the cathode to the east) |
| Q_UNIT | 90 (pin 3, the drain, to the south, towards LED_UNIT) |

The bottom legend has a pin 1 corner mark at U1, pin 1 dots at U2, U3, U4 and Y1, and a cathode bar at each
diode and LED, for the [placement preview](../building/ordering.md#placement-preview). `check.py` wants each
mark on the legend Gerber: a bar beyond the cathode pad of every diode and LED in `board.PARTS`, and at each
of the five parts a mark that is at least 0.3 mm nearer to pin 1 than to any other pad (at Y1 to pin 1 or
pin 3, the crystal's two ends).

In full assembly JLCPCB also places the through-hole parts on the top, from the same CPL (`CPL-full.csv`,
Layer "Top"). It uses its top-side convention: seen from the top, the part is JLC's footprint turned
counter-clockwise by the rotation, the footprint origin on the CPL position. The keys, encoders and RANGE
control are at 0; the encoders' CPL position is JLC's footprint origin, 1 mm north of the shaft. `check.py`
fits each JLC footprint there onto our holes pin by pin (`TH_PIN`), so an encoder placed the wrong way round
fails the build.
